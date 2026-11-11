"""Only utility-reviewed native objects; previews never serialize the current scene."""
from pathlib import Path
import json,copy,gzip,base64,hashlib
import engine as e,native_library as lib

def execute(request,make_definition):
    index=json.loads((e.ASSETS/'alpha15_catalog.json').read_bytes())
    aid=str(request['asset_id'])
    row=next((r for r in index['templates'] if r['asset_id']==aid),None)
    if row is None:raise ValueError('此物件尚未通過Alpha15用途審查，不在一般物件庫')
    asset=copy.deepcopy(lib.asset(aid));asset.update(label=row['name'],family=row['family'],category=row['category']);directory=Path(request.get('shared_data',request['work']))/'catalogue-preview';directory.mkdir(parents=True,exist_ok=True)
    textures={};paths={}
    for part in asset['parts']:
        tid=part.get('texture_id')
        if not tid or tid in textures:continue
        info=copy.deepcopy(lib.texture_info(tid));file=directory/(tid+'.png')
        if not file.exists():lib.image(tid).save(file)
        info['png']=base64.b64encode(file.read_bytes()).decode('ascii');textures[tid]=info;paths[tid]=str(file)
    compressed=gzip.compress(json.dumps(asset,ensure_ascii=False,separators=(',',':')).encode(),mtime=0)
    bundle=dict(aid=aid,asset=base64.b64encode(compressed).decode('ascii'),textures=textures)
    lib.register_scene_assets(dict(map_assets={aid:bundle['asset']},map_textures=textures))
    definition=make_definition(lib.object_for(aid,'catalogue-preview',0,0,0),paths)
    definition.update(name=row['name'],family=row['family'],category=row['category'],keywords=row['keywords'],hint=row['hint'],catalogue_reviewed=True,lazy=False)
    for field in ['tier','family_group','group_name','variant_label','readiness','group_default_asset']:
        definition[field]=row[field]
    return dict(asset_id=aid,bundle=bundle,definition=definition,textures=paths,reviewed_native=True,scene_unchanged=True)
