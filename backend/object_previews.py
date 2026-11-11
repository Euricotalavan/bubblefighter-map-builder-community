"""A layer's small shape proxies in one read; full material preview cached separately.
No per-selection whole-project serialization/bake and no source-client writes.
"""
from pathlib import Path
import json,math,hashlib,time
import engine as e,native_library as lib

def layer_previews(library,key,layer):
    rows=library.list_objects(key,layer)
    _,_,_,document,_=library.layer_payload(key,layer)
    for row in rows:
        if '[同名#' in row['name']:continue
        try:
            geo=document.read(row['name']);vs=geo['vertices']
            low=[min(v[i] for v in vs) for i in range(3)];high=[max(v[i] for v in vs) for i in range(3)]
            mid=[(low[i]+high[i])/2 for i in range(3)];triangles=[]
            for poly in geo['polygons']:
                for j in range(1,len(poly)-1):triangles.append([poly[0],poly[j],poly[j+1]])
            step=max(1,math.ceil(len(triangles)/128));chosen=triangles[::step];used=sorted({v for t in chosen for v in t});mapping={v:i for i,v in enumerate(used)}
            vertices=[[vs[v][i]-mid[i] for i in range(3)] for v in used]
            from native_labels import describe
            label=describe(row.get('material_properties',[]),row.get('surface_hex',''),[high[i]-low[i] for i in range(3)],key)
            row['display_name']=label['name'];row['category']=label['category'];row['classification_policy']=label['classification_policy']
            row['preview']=dict(size=[high[i]-low[i] for i in range(3)],name=label['name'],family=label['family'],category=label['category'],source_prefab='native',proxy=True,source_faces=len(triangles),parts=[dict(name='shape',vertices=vertices,faces=[[mapping[v] for v in t] for t in chosen],uv=[[0,0]]*len(vertices),texture='',collision='ground' in row['flags'],ignore_render=False,property='<property><ground/></property>' if 'ground' in row['flags'] else '<property/>')])
        except Exception as error:row['preview_error']=str(error)
    return rows

def material_preview(library,key,layer,name,work,make_definition):
    from online_maps import source_signature
    before,_=source_signature(library.root)
    token=hashlib.sha256(json.dumps([str(library.root),before,key,layer,name,'auto-classified-volume-lt15-v7'],ensure_ascii=False).encode()).hexdigest()
    directory=library.cache/('preview-'+token);cached=directory/'preview.json'
    if cached.is_file():
        try:
            result=json.loads(cached.read_text('utf-8'))
            if all(Path(p).is_file() for p in result['textures'].values()):
                result['cache_hit']=True;return result
        except (ValueError,OSError,KeyError):pass
    started=time.perf_counter();bundle=library.import_object(key,layer,name,allow_missing_textures=True)
    directory.mkdir(exist_ok=True);paths={}
    lib.register_scene_assets(dict(map_assets={bundle['aid']:bundle['asset']},map_textures=bundle['textures']))
    for tid in bundle['textures']:
        file=directory/(tid+'.png');lib.image(tid).save(file);paths[tid]=str(file)
    obj=lib.object_for(bundle['aid'],'preview_only',0,0,0)
    definition=make_definition(obj,paths)
    if source_signature(library.root)[0]!=before:raise ValueError('來源包變更，已取消預覽；請重新掃描來源')
    result=dict(bundle=bundle,definition=definition,textures=paths,source_signature=before,source_root=str(library.root),cache_hit=False,seconds=time.perf_counter()-started,game_written=False)
    e.save_json(cached,result)
    # Keep disk caches bounded; eviction never touches user projects/source packs.
    dirs=sorted(library.cache.glob('preview-*'),key=lambda p:p.stat().st_mtime)
    sizes={p:sum(f.stat().st_size for f in p.rglob('*') if f.is_file()) for p in dirs if p.is_dir()}
    total=sum(sizes.values())
    import shutil
    for index,old in enumerate(dirs):
        if len(dirs)-index<=48 and total<=96_000_000:break
        if old in sizes and old.resolve().is_relative_to(library.cache.resolve()) and old!=directory:
            shutil.rmtree(old);total-=sizes[old]
    return result
