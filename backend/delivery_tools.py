"""Preflight and editable handoff ZIP; never install or write a client game pack."""
from pathlib import Path
import json,copy,hashlib,zipfile,os
import engine as e,native_library as lib
from project_safety import app,payload,dependencies
from collision_policy import tags
import wb_codec as wb

def preflight(scene):
 blockers=[];warnings=[];stats={}
 try:stats=e.validate(scene,placement=True);e.require_export_ready(scene)
 except (ValueError,KeyError,OSError) as ex:blockers.append(str(ex))
 try:
  deps=dependencies(scene)
  blockers.extend('缺'+row['kind']+':'+str(row['id']) for row in deps['missing'])
 except (ValueError,KeyError,OSError) as ex:deps={};blockers.append('依賴無法完整檢查:'+str(ex))
 groups={}
 for o in scene.get('objects',[]):
  if o.get('runtime_role')=='per_exit_start_boundary':groups.setdefault(o.get('gate_group',''),[]).append(o)
 if groups:
  try:
   import per_exit_walls
   stats['per_exit']=per_exit_walls.validate(scene)
  except (ValueError,KeyError,OSError) as ex:blockers.append('原生逐出口結構:'+str(ex))
 if not groups:warnings.append('未配置本版逐出口重生牆；是否符合玩法請人工確認')
 warnings.extend(['未驗證710實機載入、貼牆／翻牆、原生開戰控制及多人服相容','服主需依自己版本決定地圖ID、模式與資源表；不得直接覆蓋其現有資源'])
 return dict(ready=not blockers,blockers=blockers,warnings=warnings,dependencies=deps,stats=stats,game_verified=False)
def obj_export(scene,out):
 out.mkdir(parents=True,exist_ok=True);lib.register_scene_assets(scene);lines=['# Editable visual mesh; right-handed OBJ, Y up; native Z reflected','mtllib scene.mtl'];materials=[];idx=1;mi=0
 for o in scene['objects']:
  if o['id']=='floor' and o.get('bounds_only'):continue
  if o['prefab'] in ['spawn','reference']:continue
  if o['prefab']=='native':parts=[(p,vs,p['faces']) for p,vs,ns in lib.parts(o)]
  else:parts=[(dict(uv=None,texture_id=o.get('texture_id')),vs,fs) for n,vs,fs in e.geometries(o)]
  for part,vs,faces in parts:
   if 'ignoreRender' in tags(wb.display(part.get('material',{}).get('property_hex',''))):continue
   name='material_'+str(mi);mi+=1;lines+=['o '+o['id']+'_'+str(mi),'usemtl '+name];materials+=['newmtl '+name,'Kd 1 1 1']
   tid=part.get('texture_id')
   if tid:
    filename=hashlib.sha256(tid.encode()).hexdigest()[:20]+'.png';tex=out/'textures';tex.mkdir(exist_ok=True);lib.image(tid).save(tex/filename);materials.append('map_Kd textures/'+filename)
   for face in faces:
    # Duplicate corners to preserve native per-corner UVs and hard material seams.
    for i in reversed(face):
     v=vs[i];uv=part.get('uv');uv=uv[i] if uv and i<len(uv) else e.face_uv(vs,face)[list(face).index(i)]
     lines.append('v %.12g %.12g %.12g'%(v[0],v[1],-v[2]));lines.append('vt %.12g %.12g'%(uv[0],1-uv[1]))
    lines.append('f '+' '.join(str(i)+'/'+str(i) for i in range(idx,idx+len(face))));idx+=len(face)
 (out/'scene.obj').write_text('\n'.join(lines)+'\n','utf-8');(out/'scene.mtl').write_text('\n'.join(materials)+'\n','utf-8')
 return dict(vertices=idx-1,materials=mi)
def package(scene,r):
 report=preflight(scene)
 if not report['ready']:raise ValueError('匯出被阻擋:'+ '; '.join(report['blockers']))
 map_id=r.get('map_id',201)
 if isinstance(map_id,bool) or not isinstance(map_id,(int,float)) or int(map_id)!=map_id or not 1<=map_id<=9999:raise ValueError('地圖ID需1–9999整數')
 out=Path(r['work'])/'owner-handoff';out.mkdir(parents=True,exist_ok=True);e.save_json(out/'editable.bfmap.json',scene);e.save_json(out/'preflight.json',report)
 model=obj_export(scene,out/'editable-model');e.export_scene(scene,out/'game-loose',map_id=int(map_id))
 assets=out/'native-models';assets.mkdir(exist_ok=True);seen=set()
 for o in scene['objects']:
  if o['prefab']=='native' and o['asset_id'] not in seen:
   seen.add(o['asset_id']);asset=lib.asset(o['asset_id']);name=hashlib.sha256(o['asset_id'].encode()).hexdigest()[:20]+'.json';e.save_json(assets/name,asset)
 (out/'README-服主先讀.txt').write_text('可編輯來源：editable.bfmap.json（保留原生屬性、UV、動畫綁定資料）；editable-model/scene.obj + scene.mtl + textures可在建模工具修改外觀。OBJ不含遊戲碰撞、機關與原生動畫，這些以工程JSON與native-models為準。\n\ngame-loose是本次匯出的原生X/WB/貼圖等鬆散資源，不是已安裝的PKN。服主需依自己的客戶端與伺服器版本自行合併資源表、模式與地圖ID，不得盲目覆蓋。此工具不會寫入遊戲包。\n\n此包未經服主環境與多人驗證；preflight不代表能進場或好玩。檔案僅供你有權使用的客戶端與資源；工程可能含本機來源路徑，不建議公開上傳。\n','utf-8')
 files={p.relative_to(out).as_posix():dict(bytes=p.stat().st_size,sha256=e.sha(p)) for p in out.rglob('*') if p.is_file()};manifest=dict(schema='BFMapBuilder.EditableHandoff.v1',map_id=int(map_id),source_sha256=hashlib.sha256(payload(scene)).hexdigest(),files=files,editable=True,native_game_tested=False,obj=model);e.save_json(out/'MANIFEST.json',manifest)
 destination=app()/'Deliveries';destination.mkdir(exist_ok=True);temp=destination/'Current-Editable-Handoff.zip.pending';target=destination/'Current-Editable-Handoff.zip'
 with zipfile.ZipFile(temp,'w',zipfile.ZIP_DEFLATED) as z:
  for p in sorted(out.rglob('*')):
   if p.is_file():z.write(p,p.relative_to(out).as_posix())
 with zipfile.ZipFile(temp) as z:
  if z.testzip() is not None:raise ValueError('ZIP驗證失敗')
  for name,row in files.items():
   if hashlib.sha256(z.read(name)).hexdigest()!=row['sha256']:raise ValueError('ZIP回讀雜湊不符')
 os.replace(temp,target)
 return dict(path=str(target),sha256=e.sha(target),bytes=target.stat().st_size,files=len(files)+1,editable=True,loose_native_files=True,installed=False,preflight=report)
def execute(r,scene):
 return preflight(scene) if r['action']=='delivery-preflight' else package(scene,r)
