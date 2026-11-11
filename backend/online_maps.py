"""Read-only local client reader. Never calls install or changes source archives."""
from pathlib import Path
import json,hashlib,copy,gzip,base64,struct,math,re,uuid
import engine as e,native_library as lib,wb_codec as wb

def source_root(path):
    root=Path(path).expanduser().resolve()
    if root.name.lower()=='packs':root=root.parent
    if not (root/'Packs').is_dir() or not any((root/'Packs').glob('Maps*.pkn')):
        raise ValueError('請選擇本機客戶端資料夾（內含 Packs/Maps*.pkn），也可直接選 Packs；此處只讀素材，不安裝地圖')
    return root

def source_signature(root):
    rows=[]
    for p in sorted((Path(root)/'Packs').glob('*.pkn')):
        if p.name.lower().startswith(('maps','ddsmaps')):
            st=p.stat();rows.append([p.name,st.st_size,st.st_mtime_ns])
    return hashlib.sha256(json.dumps(rows,separators=(',',':')).encode()).hexdigest(),rows

def cached_index(library):
    signature,stamps=source_signature(library.root)
    file=library.cache/('index-'+hashlib.sha256(str(library.root).encode()).hexdigest()[:16]+'.json')
    if file.is_file():
        try:
            value=json.loads(file.read_text('utf-8'))
            if value.get('source_signature')==signature and value.get('source_root')==str(library.root):return value
        except (OSError,ValueError):pass
    value=library.refresh_index()
    value.update(source_root=str(library.root),source_signature=signature,source_packages=stamps)
    e.save_json(file,value)
    return value

def whole_map(library,key,label,selected_layer=None):
    before,_=source_signature(library.root)
    layers=library.layers(key)
    if not layers:raise ValueError('來源沒有可讀取的 X/WB 地圖層')
    scene=dict(schemaVersion=1,coordinateSystem='game-left-handed-y-up',units='preserve-game-units',editorVersion=e.VERSION,title=(label or key).strip()[:40] or key,objects=[],map_assets={},map_textures={},reader_open_id=uuid.uuid4().hex)
    report=dict(map_key=key,source_root=str(library.root),read_only=True,imported_layers=[],skipped=[],markers=[],warnings=[],unresolved_textures=[],excluded_variants=[],static_only=True)
    geometry=[];markers=[];seen_layers=set();team_counts={'red':0,'blue':0}
    sky_layers=[v for v in layers if v.get('base_name',v['name']).lower().startswith('sky')]
    preferred_sky=next((v['name'] for v in sky_layers if v['name']==selected_layer),None) or next((v['name'] for v in sky_layers if v.get('base_name',v['name']).lower()=='skydome'),None) or (sky_layers[0]['name'] if sky_layers else None)
    for layer in layers:
        base=layer.get('base_name',layer['name'])
        if base.lower().startswith('sky') and layer['name']!=preferred_sky:
            report['excluded_variants'].append(layer['name']);continue
        if base in seen_layers:
            report['warnings'].append('同名圖層多版本未重複疊入：'+layer['name']);continue
        # If the user explicitly selected a version of this layer, use that one.
        alternatives=[v for v in layers if v.get('base_name',v['name'])==base]
        chosen=next((v for v in alternatives if v['name']==selected_layer),layer)
        seen_layers.add(base)
        if not chosen['x']:
            report['skipped'].append(dict(layer=chosen['name'],error='只有WB，沒有對應X模型'));continue
        try:
            doc=wb.decode(library.read(chosen['wb']))
            rows=library.list_objects(key,chosen['name'])
        except Exception as error:
            report['skipped'].append(dict(layer=chosen['name'],error=str(error)));continue
        report['imported_layers'].append(dict(name=chosen['name'],wb=chosen['wb'],x=chosen['x']))
        for rec in doc['records']:
            if rec['kind']!=1:continue
            vals=struct.unpack('<6f',struct.pack('<6I',*rec['transform_bits']))
            name=wb.display(rec['name_hex'])
            if all(math.isfinite(v) for v in vals):markers.append(dict(name=name,transform=list(vals),property_hex=rec['property_hex'],layer=chosen['name']))
        for row in rows:
            if len(geometry)>=4900:raise ValueError('本圖可編輯物件超過4900個，本版拒絕截斷成假完整地圖；可先逐層擷取')
            try:
                bundle=library.import_object(key,chosen['name'],row['name'],allow_missing_textures=True)
                asset=json.loads(gzip.decompress(base64.b64decode(bundle['asset'])))
                lo,hi=asset['original_bounds'];mid=[(lo[i]+hi[i])/2 for i in range(3)]
                if any(not math.isfinite(v) or abs(v)>100000 for v in mid+asset['size']):raise ValueError('原始座標／尺寸超出本版安全數值範圍')
                ident='online_'+str(len(geometry)).zfill(4)
                obj=dict(id=ident,prefab='native',asset_id=bundle['aid'],position=mid,size=asset['size'],rotation=0,source_label=chosen['name']+' / '+row['name'],from_map_library=True)
                if base.lower().startswith('sky'):obj['template_background']=True
                scene['map_assets'][bundle['aid']]=bundle['asset'];scene['map_textures'].update(bundle['textures'])
                geometry.append(obj)
                for warning in bundle.get('unresolved_textures',[]):report['unresolved_textures'].append(dict(layer=chosen['name'],object=row['name'],**warning))
            except Exception as error:report['skipped'].append(dict(layer=chosen['name'],object=row['name'],error=str(error)))
    if not geometry:raise ValueError('未能讀出任何可編輯網格；原工程未替換。'+str(report['skipped'][:3]))
    primary=[o for o in geometry if not o.get('template_background')] or geometry
    mins=[min(o['position'][i]-o['size'][i]/2 for o in primary) for i in range(3)]
    maxs=[max(o['position'][i]+o['size'][i]/2 for o in primary) for i in range(3)]
    bounds={m['name'].lower():m['transform'][:3] for m in markers}
    if '#mapminpoint' in bounds and '#mapmaxpoint' in bounds:
        low,high=bounds['#mapminpoint'],bounds['#mapmaxpoint']
        if all(high[i]>low[i] for i in [0,2]):
            report['native_playable_bounds']=[list(low),list(high)]
            # floor is explicitly an editor-only bounds handle, not the native
            # playable rectangle. Original background/props may exceed markers.
            # Keep source markers untouched; never scale native meshes to fit.
            for i in [0,2]:mins[i]=min(mins[i],low[i])-1;maxs[i]=max(maxs[i],high[i])+1
            report['editor_bounds_include_native_geometry']=True
    floor=dict(id='floor',prefab='platform',position=[(mins[0]+maxs[0])/2,mins[1]-1,(mins[2]+maxs[2])/2],size=[max(1,maxs[0]-mins[0]),1,max(1,maxs[2]-mins[2])],rotation=0,bounds_only=True)
    spawns=[]
    for marker in markers:
        match=re.match(r'^#spawn_T([12])\d+',marker['name'],re.I)
        if not match:continue
        team='red' if match[1]=='1' else 'blue'
        if team_counts[team]>=8:continue
        team_counts[team]+=1
        spawns.append(dict(id='spawn_'+team+'_'+str(team_counts[team]),prefab='spawn',team=team,position=marker['transform'][:3],size=[1,1,1],rotation=0,source_marker=marker['name'],source_transform=marker['transform']))
    for team in ['red','blue']:
        if team_counts[team]:continue
        # Clearly marked editor-only placeholders, never claimed original spawns.
        anchor=next((m['transform'][:3] for m in markers if m['name'].lower().startswith('#spawn')),[(mins[0]+maxs[0])/2,maxs[1]+20,(mins[2]+maxs[2])/2])
        spawns.append(dict(id='spawn_'+team+'_placeholder',prefab='spawn',team=team,position=list(anchor),size=[1,1,1],rotation=0,source_marker='EDITOR_PLACEHOLDER_REQUIRES_REVIEW'))
        report['warnings'].append(team+'隊沒有標準來源出生點，已放編輯用佔位點；匯出前須手動確認。')
    scene['objects']=[floor]+spawns+geometry
    scene['source_markers']=markers
    report.update(mesh_objects=len(geometry),background_objects=sum(o.get('template_background',False) for o in geometry),source_marker_count=len(markers),skipped_count=len(report['skipped']),unresolved_texture_count=len(report['unresolved_textures']),partial=bool(report['skipped'] or report['unresolved_textures']),runtime_not_imported=['animated motion/controllers','teleport and gameplay scripts','navigation','server rules'])
    if report['unresolved_textures']:report['warnings'].append('部分貼圖無法唯一解析，幾何／碰撞保留並顯示紫黑棋盤；預設阻擋匯出，除非明確接受占位貼圖。')
    scene['allow_placeholder_export']=False
    scene['source_map']=dict(key=key,label=label,game_root=str(library.root),source_signature=before,read_only=True)
    scene['import_report']=report
    after,_=source_signature(library.root)
    if before!=after:raise ValueError('讀取期間來源包發生更新，已取消；請待客戶端更新完成再讀取')
    lib.register_scene_assets(scene);e.validate(scene,placement=False)
    return scene,report
