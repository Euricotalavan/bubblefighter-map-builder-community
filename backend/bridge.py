"""Local file-job bridge. Original v0 codec/export/install is reused, not a new exporter."""
from pathlib import Path
import json,sys,os,copy,hashlib,traceback,uuid
import engine as e,native_library as lib,advanced_prefabs as adv,wb_codec as wb
import per_exit_walls
per_exit_walls.attach(e)
from collision_policy import character_collision

def definition(o,texture_paths):
 if o['prefab']=='native':
  a=lib.asset(o['asset_id']);parts=copy.deepcopy(a['parts']);size=list(a['size']);label=a.get('label',o['asset_id']);family=a.get('family','地圖物件');category=a.get('category','map_object')
 else:
  local=copy.deepcopy(o);local.update(position=[0,0,0],rotation=0);parts=[];size=list(o['size']);label=o['prefab'];family='積木';category='basic'
  for name,vs,faces in e.geometries(local):
   points=[];uvs=[];tris=[]
   for face in faces:
    start=len(points);points.extend([vs[i] for i in face]);uvs.extend(e.face_uv(vs,face));tris.append([start,start+1,start+2])
   parts.append(dict(name=name,vertices=points,faces=tris,uv=uvs,texture_id=o.get('texture_id'),material={}))
 surface=wb.display(a.get("surface_property_hex","")) if o["prefab"]=="native" else ""
 cooked=[]
 for part in parts:
  flags=wb.display(part.get('material',{}).get('property_hex',''))
  tid=part.get('texture_id')
  if tid and tid not in texture_paths:raise ValueError('缺少貼圖 '+tid)
  cooked.append(dict(name=part['name'],vertices=part['vertices'],faces=part['faces'],uv=part['uv'],texture=texture_paths.get(tid,''),ignore_render='ignoreRender' in flags,collision=character_collision(flags,surface,native=o['prefab']=='native',background=o.get('template_background',False)),property=flags,surface_property=surface))
 return dict(size=size,parts=cooked,name=label,family=family,category=category,source_prefab=o['prefab'],asset_id=o.get('asset_id'))

def bake(scene,directory):
 e.validate(scene,placement=False);lib.register_scene_assets(scene);out=Path(directory);out.mkdir(parents=True,exist_ok=True);tex=out/'textures';tex.mkdir(exist_ok=True);paths={}
 tids=set()
 for o in scene['objects']:
  if o.get('texture_id'):tids.add(o['texture_id'])
  if o['prefab']=='native':tids.update(p['texture_id'] for p in lib.asset(o['asset_id'])['parts'] if p.get('texture_id'))
 for tid in sorted(tids):
  file=tex/(tid+'.png');lib.image(tid).save(file);paths[tid]=str(file)
 definitions={};mapping={}
 for o in scene['objects']:
  if o['prefab'] in ('spawn','reference') or o['id']=='floor':continue
  signature={k:v for k,v in o.items() if k not in ['id','position','rotation','template_background','from_river_template','from_map_library','editor_component_group']};key='G'+hashlib.sha256(json.dumps(signature,sort_keys=True).encode()).hexdigest()[:20]
  if key not in definitions:definitions[key]=definition(o,paths)
  mapping[o['id']]=key
 packet=dict(scene=scene,definitions=definitions,object_definitions=mapping,textures=paths)
 from map_bridge import catalogue_definitions
 catalogue_definitions(scene,packet,out,definition,scene.get('editor_hotbar',[]))
 file=out/'runtime.json';e.save_json(file,packet);return dict(packet=str(file),objects=len(scene['objects']),definitions=len(definitions))

def legacy(scene,request):
 import tkinter as tk
 import app
 app.DATA=Path(request.get('shared_data',request['work']))/'legacy-settings';app.DATA.mkdir(parents=True,exist_ok=True)
 settings=app.DATA/'settings.json';old=Path(os.environ.get('LOCALAPPDATA',''))/'BFMapBuilder/settings.json'
 if not settings.exists() and old.is_file():
  try:e.save_json(settings,dict(game_root=json.loads(old.read_text('utf-8')).get('game_root','')))
  except (OSError,ValueError):pass
 root=tk.Tk();editor=app.Editor(root);editor.scene=copy.deepcopy(scene);editor.filename=Path(request['scene_path']);editor.title.set(scene['title']);editor.refresh()
 root.title('v1 相容工具｜關閉後工程帶回沙盒｜v0.1.5.5')
 root.minsize(1100,650);root.geometry('1280x680')
 editor.status.set('來自v1的工程；關閉本視窗後會帶回沙盒，再按F5存檔。安裝仍須關閉遊戲並由你確認。')
 if request['action']=='legacy-smoke':root.withdraw();root.after(200,editor.close)
 root.mainloop()
 e.save_json(Path(request['work'])/'legacy-return.bfmap.json',editor.scene)
 return bake(editor.scene,Path(request['work'])/'runtime')

def ortho_home(request):
 import tkinter as tk
 import app
 from ortho_workflow import OrthoWorkflow
 app.DATA=Path(request.get('shared_data',request['work']))/'legacy-settings';app.DATA.mkdir(parents=True,exist_ok=True)
 settings=app.DATA/'settings.json';old=Path(os.environ.get('LOCALAPPDATA',''))/'BFMapBuilder/settings.json'
 if not settings.exists() and old.is_file() and not request.get('qa_auto'):
  try:e.save_json(settings,dict(game_root=json.loads(old.read_text('utf-8')).get('game_root','')))
  except (OSError,ValueError):pass
 root=tk.Tk();editor=app.Editor(root)
 root.minsize(1100,650);root.geometry('1280x740')
 if request.get('qa_auto') or request.get('explicit_project'):
  initial=json.loads(Path(request['scene_path']).read_text('utf-8'));e.validate(initial,placement=False)
  editor.scene=initial
  if request.get('explicit_project'):editor.filename=Path(request['scene_path']);editor.title.set(initial.get('title','我的地圖'))
  editor.mark_saved()
  editor.refresh();editor.fit()
 workflow=OrthoWorkflow(editor,request,bake)
 if 'native_feature_schema' in editor.scene:editor.native_panel.show()
 root.mainloop()
 recovery=Path(request['work'])/'ortho-final.bfmap.json';e.save_json(recovery,editor.scene)
 return dict(scene_path=str(recovery),preview_cycles=workflow.cycles,ui_report=str(Path(request['work'])/'workflow-ui-tests.json'))

def execute(r):
 scene=json.loads(Path(r['scene_path']).read_text('utf-8')) if r.get('scene_path') else None
 action=r['action'];work=Path(r['work']);work.mkdir(parents=True,exist_ok=True)
 if action=='animation-inspect':
  from native_animation import execute as animation
  return animation(r,scene)
 if action=='workshop-tool':
  from asset_workshop import execute as workshop
  return workshop(r,scene,bake)
 if action.startswith('delivery-'):
  from delivery_tools import execute as delivery
  return delivery(r,scene)
 if action.startswith('storage-'):
  from job_retention import execute as storage
  return storage(r)
 if action=='design-tool':
  from design_tools import execute as design
  return design(r,scene,bake)
 if action.startswith('safety-'):
  from project_safety import execute as safety
  return safety(r,scene,bake)
 if action in ['component-list','component-capture','component-insert','component-delete']:
  from user_components import execute as components
  return components(r,scene,bake)
 if action=='catalogue-cards':
  from library_cards import execute as render_cards
  return render_cards(r)
 if action in ('library-inspect','library-remember'):
  from library_setup import inspect,remember
  return remember(r['library_path'],os.environ['BFMB_HOME']) if action=='library-remember' else inspect(r['library_path'])
 if action=='catalogue-search':
  from full_catalogue import search
  return search(r)
 if action=='catalogue-asset' and str(r.get('asset_id','')).startswith('UL'):
  from full_catalogue import load
  return load(r,definition)
 if action=='catalogue-asset':
  from native_catalogue import execute as catalogue
  return catalogue(r,definition)
 if action=='exit-wall-create':
  from exit_factory import create_exit
  anchor=list(r.get('anchor',[0,0,0]))
  if r.get('snap_to_surface',True):anchor[1]=e.placement_top(scene,anchor[0],anchor[2])
  updated,group=create_exit(scene,team=r.get('team','red'),anchor=anchor,width=float(r.get('width',80)),height=float(r.get('height',42)),axis=int(r.get('normal_axis',2)))
  result=bake(updated,work/'runtime');result['exit_wall_group']=group;return result
 if action.startswith('forest-'):return e.forest_kit_dispatch(r,scene,bake,definition)
 if action in ('map-index','map-layer','map-import','map-open','map-preview'):
  from map_bridge import run_map
  return run_map(r,scene,bake,definition)
 if action=='ortho-home':return ortho_home(r)
 if action=='prepare':return bake(scene,work/'runtime')
 if action=='river':return bake(e.new_scene(),work/'runtime')
 if action=='validate':return dict(stats=e.validate(scene))
 if action=='install-preflight':
  from process_guard import game_processes
  root=e.check_game(r['game_root'],stopped=True)
  return dict(game_root=str(root),allowed=True,processes=game_processes(),read_only=True)
 if action=='export':
  target=Path(r['output'])/('BFMapExport-'+uuid.uuid4().hex[:8]);e.export_scene(scene,target);return dict(output=str(target),stats=e.validate(scene))
 if action in ('legacy','legacy-smoke'):return legacy(scene,r)
 if action=='install':
  if r.get('confirmation')!='USER_CONFIRMED_710_INSTALL':raise ValueError('尚未確認安裝')
  result=e.install(scene,r['game_root'],work/'install-job');return dict(result=result,job=str(work/'install-job'))
 if action=='rollback':
  if r.get('confirmation')!='USER_CONFIRMED_ROLLBACK':raise ValueError('尚未確認撤銷')
  return dict(result=e.commit_job(r['job'],restore=True))
 raise ValueError('未知工作 '+action)

def main():
 path=Path(sys.argv[1]);r=json.loads(path.read_text('utf-8'));response=Path(r['response'])
 try:out=dict(ok=True,action=r['action'],result=execute(r),editor_version='1.1.0-beta1-rc.2',backend_version=e.VERSION)
 except Exception as ex:
  recovery=Path(r['work'])/'legacy-return.bfmap.json'
  out=dict(ok=False,action=r.get('action'),error=str(ex),traceback=traceback.format_exc(),recovery_scene=str(recovery) if recovery.exists() else None)
 temp=response.with_suffix('.pending');e.save_json(temp,out);os.replace(temp,response)
 try:
  from job_retention import seal
  seal(r)
 except Exception as seal_error:out['retention_warning']=str(seal_error) # Never destroy a successful result because pruning provenance failed.
 print(json.dumps(out,ensure_ascii=True))
 return 0 if out['ok'] else 1
if __name__=='__main__':sys.exit(main())
