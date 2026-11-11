"""Paged all-source catalogue. Store is read-only; selected bundles are portable."""
from pathlib import Path
import sys,os,sqlite3,json,gzip,base64,copy,hashlib,math
import native_library as lib
from native_labels import describe

def root():
    default=(Path(sys.executable).parent.parent if getattr(sys,'frozen',False) else Path(__file__).resolve().parents[2])/'ObjectLibrary'
    return Path(os.environ.get('BF_OBJECT_LIBRARY',str(default)))

def connection():
    p=root()/'catalogue.sqlite'
    if not p.is_file():raise ValueError('社群版不附原生素材。可繼續使用基礎物件，或將 BFMB_LIBRARY 指向自備、相容且含 catalogue.sqlite 的物件庫後重開。')
    c=sqlite3.connect(p.as_uri()+'?mode=ro&immutable=1',uri=True);c.row_factory=sqlite3.Row;return c


# Numeric bounding-box volume, never a lexicographic label or mesh solid-volume guess.
def volume_for_size(size):
    if not isinstance(size,list) or len(size)!=3:return None
    if any(isinstance(v,bool) or not isinstance(v,(int,float)) or not math.isfinite(v) for v in size):return None
    volume=abs(float(size[0])*float(size[1])*float(size[2]))
    return volume if math.isfinite(volume) else None

_VOLUME_PRODUCT="(CAST(json_extract(size_json,'$[0]') AS REAL)*CAST(json_extract(size_json,'$[1]') AS REAL)*CAST(json_extract(size_json,'$[2]') AS REAL))"
VOLUME_SQL="CASE WHEN json_valid(size_json) THEN CASE WHEN json_type(size_json,'$[0]') IN ('integer','real') AND json_type(size_json,'$[1]') IN ('integer','real') AND json_type(size_json,'$[2]') IN ('integer','real') AND abs("+_VOLUME_PRODUCT+")<=1.7976931348623157e308 THEN abs("+_VOLUME_PRODUCT+") END END"

def metadata(r):
    r=dict(r);size=json.loads(r['size_json']);volume=r.get('sort_volume',volume_for_size(size))
    return dict(kind='native:'+r['asset_id'],asset_id=r['asset_id'],name=r['name'],family=r['family'],category=r['category'],
        size=size,volume=volume,parts=[],lazy=True,full_library=True,catalogue_reviewed=False,
        source_prefab='native',keywords=r['keywords'],available=bool(r['available']),source_map=r['source_map'],source_mesh=r['source_object'],
        hint=r['name']+'\n來源 '+r['source_map']+' / '+r['source_object']+'\n'+('原生來源；分類依使用者規則，未作遊戲功能驗收' if r['available'] else '舊快取待補讀；選取後由唯讀原生來源重新讀取，不冒用貼圖：'+r['error']))

def search(request):
    if request.get("collection_mode",False):return collection_search(request)
    sort=str(request.get('sort','source'))
    if sort not in ['source','volume_asc','volume_desc']:raise ValueError('未知物件排序方式：'+sort)
    c=connection();family=str(request.get('family','全部系列'));query=str(request.get('query',''))[:200]
    category=str(request.get('category','全部類別'));conditions=[];args=[]
    if family not in ['全部系列','']:
        if family=='森林系列':family='森林'
        conditions.append('family=?');args.append(family)
    if category not in ['全部類別','']:conditions.append('category=?');args.append(category)
    if query:conditions.append('keywords LIKE ?');args.append('%'+query+'%')
    ids=request.get('asset_ids')
    if ids is not None:
        if not isinstance(ids,list) or len(ids)>4096 or any(not isinstance(x,str) for x in ids):raise ValueError('Invalid personal-library ID filter')
        ids=list(dict.fromkeys(ids))
        conditions.append('id IN (SELECT value FROM json_each(?))' if ids else '0')
        if ids:args.append(json.dumps(ids))
    excluded=request.get('exclude_asset_ids',[])
    if excluded:
        if not isinstance(excluded,list) or len(excluded)>20000 or any(not isinstance(x,str) for x in excluded):raise ValueError('Invalid exclusion filter')
        conditions.append('id NOT IN (SELECT value FROM json_each(?))');args.append(json.dumps(excluded))

    where=' WHERE '+' AND '.join(conditions) if conditions else ''
    total=c.execute('SELECT count(*) FROM entries'+where,args).fetchone()[0]
    limit=min(100,max(1,int(request.get('limit',60))));pages=max(1,math.ceil(total/limit));page=min(pages-1,max(0,int(request.get('page',0))))
    order='rowid_source ASC' if sort=='source' else 'sort_volume IS NULL ASC, sort_volume '+('ASC' if sort=='volume_asc' else 'DESC')+', rowid_source ASC'
    order_args=[]
    if ids and request.get('personal_order',False) and sort=='source':
        order='CASE id '+ ' '.join('WHEN ? THEN '+str(i) for i in range(len(ids)))+' END, rowid_source ASC';order_args=ids
    # WHERE -> ORDER BY the entire matching set -> LIMIT/OFFSET. Never sort just one page.
    # Sort only lightweight IDs/volumes; materialize the60large metadata rows after
    # global ordering. Sorting SELECT* forced124MB of metadata through temp-sort IO.
    page_rows=c.execute('SELECT id, rowid_source, '+VOLUME_SQL+' AS sort_volume FROM entries'+where+' ORDER BY '+order+' LIMIT ? OFFSET ?',args+order_args+[limit,page*limit]).fetchall()
    payload={r['id']:dict(r) for r in c.execute('SELECT * FROM entries WHERE id IN ('+','.join('?' for _ in page_rows)+')',[r['id'] for r in page_rows])} if page_rows else {}
    rows=[dict(payload[r['id']],sort_volume=r['sort_volume']) for r in page_rows]
    result=dict(templates=[metadata(r) for r in rows],total=total,page=page,pages=pages,limit=limit,full_catalogue=True,
        families=[r[0] for r in c.execute('SELECT DISTINCT family FROM entries ORDER BY family')],
        categories=[r[0] for r in c.execute('SELECT DISTINCT category FROM entries ORDER BY category')],
        query=query,family=family,category=category,sort=sort,volume_definition='abs(X*Y*Z), native bounding-box units cubed',request_token=request.get('request_token',0))
    c.close();return result

def read_file(relative):
    p=(root()/relative).resolve()
    if not p.is_relative_to(root().resolve()):raise ValueError('不合法的素材路徑')
    return p.read_bytes()

def load(request,make_definition):
    aid=str(request['asset_id']);c=connection();row=c.execute('SELECT * FROM entries WHERE id=?',(aid,)).fetchone();c.close()
    if row is None:raise ValueError('未知的全量物件 ID '+aid)
    r=dict(row)
    recovered=not bool(r['available']);live_textures={}
    if recovered:
        from map_objects import MapLibrary
        configured=root()/'source.json'
        source_root=str(request.get('game_root','')).strip()
        if configured.is_file():
            bound=json.loads(configured.read_bytes()).get('root','')
            if bound and Path(bound).is_dir():source_root=bound
        if not source_root or not Path(source_root).is_dir():raise ValueError('這筆需要補讀原生來源；請在原生讀取器選擇素材來源目錄。\n'+r['error'])
        cache=Path(request.get('shared_data',request.get('work',root().parent/'Data')))/'map-cache'
        bundle=MapLibrary(source_root,cache).import_object(r['source_map'],r['layer'],r['source_object'])
        asset=json.loads(gzip.decompress(base64.b64decode(bundle['asset'])))
        live_textures=bundle['textures']
    else:
        asset=json.loads(gzip.decompress(read_file(r['model_file'])))
    material=[bytes.fromhex(p.get('material',{}).get('property_hex','')).decode('utf-8','replace') for p in asset['parts']]
    label=describe(material,asset.get('surface_property_hex',''),asset['size'],r['source_map'],r['family'])
    if label['name']!=r['name']:raise ValueError('來源物件屬性與分類索引不一致，拒絕靜默套用：'+aid)
    asset['original_id']=asset['id'];asset['id']=aid;asset.setdefault('original_label',asset.get('label',''))
    asset.update(label=r['name'],family=r['family'],category=r['category'],classification_policy=label['classification_policy'])
    textures={};paths={};mapping={}
    texture_rows=live_textures if recovered else json.loads(r['textures_json'])
    for original_tid,file in texture_rows.items():
        if recovered:
            info=copy.deepcopy(file)
            file='live:'+hashlib.sha256(json.dumps(info,sort_keys=True,separators=(',',':')).encode()).hexdigest()
        else:info=json.loads(gzip.decompress(read_file(file)))
        tid='QL'+hashlib.sha256(file.encode()).hexdigest()[:24];mapping[original_tid]=tid
        info['original_texture_id']=info.get('id',original_tid);info['id']=tid
        if '_png_file' in info:
            pngfile=info.pop('_png_file');png=read_file(pngfile);info['png']=base64.b64encode(png).decode('ascii');paths[tid]=str(root()/pngfile)
        elif 'png' in info:
            directory=Path(request.get('shared_data',request.get('work',root().parent/'Data')))/'full-library-textures';directory.mkdir(parents=True,exist_ok=True)
            p=directory/(tid+'.png')
            if not p.exists():p.write_bytes(base64.b64decode(info['png']))
            paths[tid]=str(p)
        else:raise ValueError('原生貼圖沒有可預覽的PNG：'+original_tid)
        if '_dds_file' in info:info['native_dds_base64']=base64.b64encode(read_file(info.pop('_dds_file'))).decode('ascii')
        textures[tid]=info
    for part in asset['parts']:
        if part.get('texture_id'):
            part['original_texture_id']=part['texture_id'];part['texture_id']=mapping[part['texture_id']]
    packed=base64.b64encode(gzip.compress(json.dumps(asset,ensure_ascii=False,separators=(',',':')).encode(),mtime=0)).decode('ascii')
    lib.asset.cache_clear();lib.image.cache_clear();lib.register_scene_assets(dict(map_assets={aid:packed},map_textures=textures))
    definition=make_definition(lib.object_for(aid,'full_catalogue_preview',0,0,0),paths)
    definition.update(metadata(r));definition.update(parts=make_definition(lib.object_for(aid,'full_catalogue_preview',0,0,0),paths)['parts'],lazy=False)
    definition['available']=True;definition['recovered_from_source']=recovered
    if definition.get('parts') and all(p.get('ignore_render',False) for p in definition['parts']):
        definition['hint']+='\n這是原生不可視碰撞／控制幾何，不是貼圖載入失敗。'
    return dict(asset_id=aid,bundle=dict(aid=aid,asset=packed,textures=textures),definition=definition,textures=paths,
        full_library=True,scene_unchanged=True,source_flags_unchanged=True,recovered_from_source=recovered)


def collection_search(request):
    """One global mixed native/basic collection order, then page;no resource copies."""
    ids=request.get('asset_ids',[]);extras=request.get('personal_templates',[])
    if not isinstance(ids,list) or len(ids)>20000 or any(not isinstance(x,str) or len(x)>200 for x in ids):raise ValueError('分類清單超出安全範圍')
    if not isinstance(extras,list) or len(extras)>512:raise ValueError('分類基礎物件資料過多')
    ids=list(dict.fromkeys(ids));c=connection();native=[x for x in ids if x.startswith('UL')]
    rows=[metadata(r) for r in c.execute('SELECT id,asset_id,name,family,category,size_json,keywords,available,source_map,source_object,error,rowid_source FROM entries WHERE id IN (SELECT value FROM json_each(?))',[json.dumps(native)])]
    for value in extras:
        if not isinstance(value,dict) or value.get('asset_id') not in ids:continue
        row={k:value.get(k) for k in ['kind','asset_id','name','family','category','size','source_prefab']}
        if any(not isinstance(row[k],str) or len(row[k])>200 for k in ['kind','asset_id','name','family','category','source_prefab']) or volume_for_size(row['size']) is None:raise ValueError('分類物件描述無效')
        row.update(volume=volume_for_size(row['size']),parts=[],lazy=False,available=True,full_library=False,catalogue_reviewed=False,hint='自訂分類中的基礎／既有物件；不複製或改寫原生資源',keywords=row['name']+' '+row['kind'])
        if row['asset_id']=='exit:per_exit':row['slot_hint']=-100001
        rows.append(row)
    families=sorted(set([r[0] for r in c.execute('SELECT DISTINCT family FROM entries')]+[r['family'] for r in rows]));categories=sorted(set([r[0] for r in c.execute('SELECT DISTINCT category FROM entries')]+[r['category'] for r in rows]));c.close()
    family=str(request.get('family','全部系列'));category=str(request.get('category','全部類別'));q=str(request.get('query','')).lower()[:200]
    rows=[r for r in rows if (family in ['', '全部系列'] or r['family']==family or (family=='森林系列' and '森林' in r['family']) or (family=='基本物件' and r['family'] in ['積木','基本物件','基礎物件'])) and (category in ['', '全部類別'] or r['category']==category) and (not q or q in (r['name']+' '+r.get('keywords','')+' '+r['asset_id']).lower())]
    rank={v:i for i,v in enumerate(ids)};sort=str(request.get('sort','source'))
    if sort not in ['source','volume_asc','volume_desc']:raise ValueError('未知排序')
    rows.sort(key=lambda r:rank.get(r['asset_id'],len(ids)))
    if sort!='source':rows.sort(key=lambda r:(r.get('volume') is None,(r.get('volume') or 0)*(1 if sort=='volume_asc' else -1)))
    total=len(rows);limit=min(100,max(1,int(request.get('limit',60))));pages=max(1,math.ceil(total/limit));page=min(pages-1,max(0,int(request.get('page',0))))
    return dict(templates=rows[page*limit:(page+1)*limit],total=total,page=page,pages=pages,limit=limit,full_catalogue=True,collection_mode=True,families=families,categories=categories,request_token=request.get('request_token',0),sort=sort)
