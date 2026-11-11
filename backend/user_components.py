"""Portable selected-object components, never whole-project/resource-store copies."""
from pathlib import Path
import os,sys,json,copy,math,hashlib,base64,gzip,io,uuid
import native_library as lib

SCHEMA='BFMapBuilder.Component.v1'

def store():
    app=Path(sys.executable).parent.parent if getattr(sys,'frozen',False) else Path(__file__).resolve().parents[2]
    p=Path(os.environ.get('BF_COMPONENT_STORE',str(app/'UserComponents'))).resolve()
    if not p.is_relative_to(app.resolve()):raise ValueError('組件目錄須在本候選內')
    p.mkdir(parents=True,exist_ok=True);return p

def blob(asset):return base64.b64encode(gzip.compress(json.dumps(asset,ensure_ascii=False,separators=(',',':')).encode(),mtime=0)).decode()
def unblob(value):
    raw=base64.b64decode(value,validate=True)
    if len(raw)>32_000_000:raise ValueError('組件模型過大')
    with gzip.GzipFile(fileobj=io.BytesIO(raw)) as f:data=f.read(64_000_001)
    if len(data)>64_000_000:raise ValueError('組件模型解壓過大')
    return json.loads(data)

def capture(scene,ids,name):
    if not isinstance(ids,list) or not 1<=len(ids)<=128 or len(set(ids))!=len(ids):raise ValueError('組件需1–128個不同物件')
    chosen=[copy.deepcopy(o) for o in scene['objects'] if o['id'] in ids]
    if len(chosen)!=len(ids) or any(o['id']=='floor' for o in chosen):raise ValueError('選取含不存在物件或floor')
    managed={id for f in scene.get('native_features',[]) for id in f.get('bindings',[])}
    for key in ['forest_components','forest_kit']:
        for group in scene.get('metadata',{}).get(key,{}).get('groups',{}).values():managed.update(group.get('object_ids',[]))
    if any(o['id'] in managed or o.get('runtime_role') in ['per_exit_start_boundary','native_team_start_boundary'] for o in chosen):raise ValueError('受控原生／森林組件請用專用工具，不擷取部分控制器')
    lo=[math.inf]*3;hi=[-math.inf]*3
    for o in chosen:
        if len(o.get('size',[]))!=3 or len(o.get('position',[]))!=3:raise ValueError('物件缺尺寸／座標')
        values=o['size']+o['position']+[o.get('rotation',0)]
        if any(isinstance(x,bool) or not isinstance(x,(int,float)) or not math.isfinite(x) for x in values) or any(x<0 for x in o['size']):raise ValueError('組件含無效數值')
        angle=math.radians(o.get('rotation',0));c=abs(math.cos(angle));s=abs(math.sin(angle));sz=[c*o['size'][0]+s*o['size'][2],o['size'][1],s*o['size'][0]+c*o['size'][2]]
        for j in range(3):lo[j]=min(lo[j],o['position'][j]-sz[j]/2);hi[j]=max(hi[j],o['position'][j]+sz[j]/2)
    pivot=[(lo[0]+hi[0])/2,lo[1],(lo[2]+hi[2])/2];assets={};textures={};texture_ids=set();lib.register_scene_assets(scene)
    for o in chosen:
        o['position']=[o['position'][j]-pivot[j] for j in range(3)]
        if o.get('texture_id'):texture_ids.add(o['texture_id'])
        if o['prefab']=='native':
            aid=o['asset_id'];asset=lib.asset(aid);assets[aid]=scene.get('map_assets',{}).get(aid,blob(asset));texture_ids.update(p['texture_id'] for p in asset['parts'] if p.get('texture_id'))
    for tid in sorted(texture_ids):
        info=copy.deepcopy(lib.texture_info(tid));buf=io.BytesIO();lib.image(tid).save(buf,format='PNG');info['png']=base64.b64encode(buf.getvalue()).decode();info['id']=tid;textures[tid]=info
    return dict(schema=SCHEMA,name=str(name).strip()[:80] or '未命名組件',pivot='bottom_center',objects=chosen,map_assets=assets,map_textures=textures,native_flags_unchanged=True,source_client_required=False)

def insert(scene,component,anchor):
    if component.get('schema')!=SCHEMA or not isinstance(component.get('objects'),list) or not 1<=len(component['objects'])<=128:raise ValueError('不是支援的組件檔')
    if len(anchor)!=3 or any(isinstance(x,bool) or not isinstance(x,(int,float)) or not math.isfinite(x) or abs(x)>50000 for x in anchor):raise ValueError('插入座標無效')
    s=copy.deepcopy(scene);s.setdefault('map_assets',{});s.setdefault('map_textures',{});tm={};am={}
    if len(s['objects'])+len(component['objects'])>5000:raise ValueError('超出5000物件上限')
    for tid,info in component.get('map_textures',{}).items():
        raw=json.dumps(info,sort_keys=True,separators=(',',':'));new=tid
        if tid in s['map_textures'] and s['map_textures'][tid]!=info:new='CT'+hashlib.sha256(raw.encode()).hexdigest()[:20]
        tm[tid]=new;copyinfo=copy.deepcopy(info);copyinfo['id']=new;s['map_textures'][new]=copyinfo
    for aid,value in component.get('map_assets',{}).items():
        asset=unblob(value);rewritten=False
        for part in asset['parts']:
            tid=part.get('texture_id')
            if tid in tm and tm[tid]!=tid:part['texture_id']=tm[tid];rewritten=True
        new=aid
        if rewritten or (aid in s['map_assets'] and s['map_assets'][aid]!=value):new='CA'+hashlib.sha256(value.encode()).hexdigest()[:20]
        if new!=aid:asset.setdefault('original_id',aid);asset['id']=new;rewritten=True
        am[aid]=new;s['map_assets'][new]=blob(asset) if rewritten else value
    group='component_'+uuid.uuid4().hex[:12];added=[]
    for i,original in enumerate(component['objects']):
        o=copy.deepcopy(original)
        if o.get('id')=='floor' or o.get('runtime_role') in ['per_exit_start_boundary','native_team_start_boundary']:raise ValueError('組件不能插入floor或受控牆子件')
        if o.get('prefab')=='native' and o.get('asset_id') not in am:raise ValueError('組件缺內嵌原生模型')
        if len(o.get('position',[]))!=3 or len(o.get('size',[]))!=3:raise ValueError('組件物件資料缺失')
        if any(not isinstance(v,(int,float)) or isinstance(v,bool) or not math.isfinite(v) for v in o['position']+o['size']):raise ValueError('組件物件非有限數值')
        o['id']=group+'_'+str(i);o['position']=[float(o['position'][j])+anchor[j] for j in range(3)]
        if any(abs(v)>50000 for v in o['position']):raise ValueError('組件超出安全座標')
        if o.get('asset_id') in am:o['asset_id']=am[o['asset_id']]
        if o.get('texture_id') in tm:o['texture_id']=tm[o['texture_id']]
        o['editor_component_group']=group;s['objects'].append(o);added.append(o['id'])
    return s,added

def execute(request,scene,bake):
    action=request['action']
    if action=='component-list':
        rows=[]
        for p in sorted(store().glob('*.bfcomponent.json')):
            try:
                if p.is_symlink() or p.stat().st_size>64_000_000:continue
                raw=p.read_bytes();j=json.loads(raw)
                if j.get('schema')==SCHEMA:rows.append(dict(name=j['name'],path=str(p),objects=len(j['objects']),sha256=hashlib.sha256(raw).hexdigest()))
            except (ValueError,OSError,KeyError):pass
        return dict(components=rows,scene_unchanged=True)
    if action=='component-capture':
        j=capture(scene,request.get('object_ids',[]),request.get('name',''))
        p=store()/(hashlib.sha256(j['name'].encode()).hexdigest()[:20]+'.bfcomponent.json');raw=json.dumps(j,ensure_ascii=False,separators=(',',':')).encode()
        if len(raw)>64_000_000:raise ValueError('單一組件超過64MB；請拆小組件')
        temp=p.with_suffix('.pending');temp.write_bytes(raw);os.replace(temp,p)
        return dict(saved_component=dict(name=j['name'],path=str(p),objects=len(j['objects']),bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest()),scene_unchanged=True)
    if action=='component-delete':
        if request.get('confirmation')!='DELETE_COMPONENT':raise ValueError('需明確確認刪除自己的組件')
        raw_path=Path(request.get('component_path',''));p=raw_path.resolve()
        if raw_path.is_symlink() or p.parent!=store() or not p.name.endswith('.bfcomponent.json') or not p.is_file() or p.stat().st_size>64_000_000:raise ValueError('只能刪除本版組件庫內的合法組件')
        raw=p.read_bytes()
        if hashlib.sha256(raw).hexdigest()!=request.get('expected_sha256'):raise ValueError('組件已變更，請重新整理後再確認刪除')
        j=json.loads(raw)
        if j.get('schema')!=SCHEMA or not isinstance(j.get('objects'),list):raise ValueError('不是本工具可辨識的組件檔')
        p.unlink();return dict(deleted_component=dict(name=j.get('name',p.name),path=str(p)),scene_unchanged=True)
    if action!='component-insert':raise ValueError('未知組件操作')
    p=Path(request['component_path']).resolve()
    if not p.is_relative_to(store()) or p.suffix!='.json' or not p.is_file() or p.stat().st_size>64_000_000:raise ValueError('請選擇本版組件庫內的合法組件檔')
    s,ids=insert(scene,json.loads(p.read_bytes()),request.get('anchor',[0,0,0]));out=bake(s,Path(request['work'])/'runtime');out['component_inserted_ids']=ids;return out
