"""GPU editor adapter for the original v0 all-map object reader. Source packs read-only."""
from pathlib import Path
import json,copy
import engine as e,native_library as lib
from map_objects import MapLibrary,seed

def catalogue_definitions(scene,packet,runtime,make_definition,kinds):
    paths=packet['textures'];runtime=Path(runtime);(runtime/'textures').mkdir(exist_ok=True)
    for kind in dict.fromkeys(kinds):
        if not isinstance(kind,str) or not kind.startswith('native:'):continue
        aid=kind.split(':',1)[1]
        if aid.startswith('U') and aid not in scene.get('map_assets',{}):continue
        asset=lib.asset(aid)
        for part in asset['parts']:
            tid=part.get('texture_id')
            if tid and tid not in paths:
                file=runtime/'textures'/(tid+'.png');lib.image(tid).save(file);paths[tid]=str(file)
        obj=lib.object_for(aid,'catalogue_preview',0,0,0)
        packet['definitions'][kind]=make_definition(obj,paths)

def run_map(request,scene,bake,make_definition):
    action=request['action'];work=Path(request['work']);cache=Path(request.get('shared_data',work))/'map-cache'
    if action=='map-index':
        root=request.get('game_root','').strip()
        library=MapLibrary(root,cache) if root else None
        index=library.index if library else seed();keys=sorted({r['path'].split('/')[1] for r in index['files'] if r['path'].lower().endswith('.wb') and len(r['path'].split('/'))>=3})
        maps=[]
        for key in keys:
            layers=[r['name'] for r in library.layers(key)] if library else sorted({Path(r['path']).stem for r in index['files'] if r['path'].split('/')[1:2]==[key] and r['path'].lower().endswith('.wb')},key=lambda s:(s.lower()!='track',s.lower()))
            maps.append(dict(key=key,label=index['names'].get(key,key),layers=layers))
        return dict(maps=maps,source='actual local client packages' if library else 'built-in index; select a client to scan actual packages',source_root=str(library.root) if library else None,source_signature=index.get('source_signature'),warnings=index.get('source_warnings',[]),game_written=False)
    library=MapLibrary(request['game_root'],cache)
    key=request['map_key'];layer=request['layer']
    if action=='map-layer':
        from object_previews import layer_previews
        return dict(objects=layer_previews(library,key,layer),source_signature=library.index.get('source_signature'),source_root=str(library.root),commands=library.commands,game_written=False)
    if action=='map-preview':
        from object_previews import material_preview
        return material_preview(library,key,layer,request['object_name'],work,make_definition)
    if action=='map-open':
        from online_maps import whole_map
        scene,report=whole_map(library,key,request.get('map_label',key),layer)
        saved=work/'imported-map.bfmap.json';e.save_json(saved,scene);e.save_json(work/'IMPORT-REPORT.json',report)
        result=bake(scene,work/'runtime');result.update(import_report=report,project_path=str(saved),report_path=str(work/'IMPORT-REPORT.json'),commands=library.commands,game_written=False)
        return result
    if action!='map-import':raise ValueError('Unknown map action')
    bundle=library.import_object(key,layer,request['object_name'])
    scene=copy.deepcopy(scene)
    scene.setdefault('map_assets',{})[bundle['aid']]=bundle['asset'];scene.setdefault('map_textures',{}).update(bundle['textures']);lib.register_scene_assets(scene)
    result=bake(scene,work/'runtime');packet=json.loads(Path(result['packet']).read_text('utf-8'));kind='native:'+bundle['aid']
    catalogue_definitions(scene,packet,work/'runtime',make_definition,[kind]);e.save_json(result['packet'],packet)
    result.update(library_kind=kind,summary=bundle['summary'],commands=library.commands,game_written=False)
    return result
