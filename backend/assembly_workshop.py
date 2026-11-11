"""Lossless authoring assemblies. No game installation and no implicit source repair."""
from pathlib import Path
import copy, gzip, hashlib, json, math, re, uuid
import engine as e
import native_features as nf

VERSION=1
def canonical(x):return json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False)
def digest(x):return hashlib.sha256(canonical(x).encode()).hexdigest()
def kit_path():return e.ASSETS/'water_station_workshop.json.gz'
def load_kit():
 p=kit_path();m=json.loads(p.with_suffix('.manifest.json').read_bytes())
 if hashlib.sha256(p.read_bytes()).hexdigest()!=m['sha256']:raise ValueError('水站組件來源雜湊不符；拒絕載入')
 return json.loads(gzip.decompress(p.read_bytes()))
def groups(s):return s.get('metadata',{}).get('forest_components',{}).get('groups',{})
def closure(scene,ids):
 rows={o['id']:o for o in scene['objects']};chosen=set(ids)
 if not chosen or chosen-set(rows):raise ValueError('請選擇目前工程存在的物件')
 while True:
  old=set(chosen)
  for f in scene.get('native_features',[]):
   if chosen.intersection(f.get('bindings',[])):chosen.update(f['bindings'])
  for g in groups(scene).values():
   if chosen.intersection(g['object_ids']):chosen.update(g['object_ids'])
  for g in scene.get('assembly_instances',[]):
   if chosen.intersection(g['object_ids']):chosen.update(g['object_ids'])
  if chosen==old:break
 if chosen-set(rows):raise ValueError('來源組件有遺失子件，不能保存不完整組')
 return chosen
def capture(scene,ids,label):
 s=nf.migrate(scene);chosen=closure(s,ids)
 if 'floor' in chosen:raise ValueError('主地板不能複製成一般組件；水站底圖請用重建工作流程')
 if any(o['id'] in chosen and o['prefab']=='spawn' for o in s['objects']):raise ValueError('出生點不是裝飾組件；請用出生／基地工作流程')
 label=label.strip()
 if not label or len(label)>60:raise ValueError('組件名稱須為1～60字')
 objects=[copy.deepcopy(o) for o in s['objects'] if o['id'] in chosen]
 assets={o['asset_id'] for o in objects if o.get('prefab')=='native'}
 fs=[copy.deepcopy(f) for f in s['native_features'] if f.get('bindings') and set(f['bindings'])<=chosen]
 fragment=dict(version=VERSION,label=label,objects=objects,map_assets={i:copy.deepcopy(s.get('map_assets',{})[i]) for i in assets if i in s.get('map_assets',{})},map_textures=copy.deepcopy(s.get('map_textures',{})),native_feature_schema=1,native_features=fs,native_feature_state=dict(lightmap_signatures={i:h for i,h in s.get('native_feature_state',{}).get('lightmap_signatures',{}).items() if i in chosen}),metadata=dict(forest_components=dict(version='assembly-v1',groups={i:copy.deepcopy(g) for i,g in groups(s).items() if set(g['object_ids'])<=chosen})))
 fragment['family']='basic' if fs or any(o['prefab']!='native' for o in objects) else 'forest'
 fragment['anchor']=list(objects[0]['position']);fragment['content_sha256']=digest(fragment)
 return fragment
def verify_fragment(f):
 if f.get('version')!=VERSION or not 1<=len(f.get('objects',[]))<=5000:raise ValueError('組件格式或物件數不合法')
 x=copy.deepcopy(f);h=x.pop('content_sha256',None)
 if h!=digest(x):raise ValueError('組件內容雜湊不符')
 if len({o['id'] for o in f['objects']})!=len(f['objects']):raise ValueError('組件物件ID重複')
 if any(o['id']=='floor' or o.get('prefab')=='spawn' for o in f['objects']):raise ValueError('一般組件不得取代地板／出生點')
 nf.validate(f)
 return f
def _remap(value,mapping):
 if isinstance(value,str):return mapping.get(value,value)
 if isinstance(value,list):return [_remap(v,mapping) for v in value]
 if isinstance(value,dict):return {mapping.get(k,k):_remap(v,mapping) for k,v in value.items()}
 return value
def _pose(p,anchor,delta,yaw):
 a=math.radians(yaw);c=math.cos(a);q=math.sin(a);x=p[0]-anchor[0];z=p[2]-anchor[2]
 return [anchor[0]+x*c+z*q+delta[0],p[1]+delta[1],anchor[2]-x*q+z*c+delta[2]]
def transform(scene,ids,delta,yaw=0,anchor=None):
 if len(delta)!=3 or any(type(v) not in (int,float) or not math.isfinite(v) or abs(v)>100000 for v in list(delta)+[yaw]):raise ValueError('位移／角度須為有限數值')
 s=nf.migrate(scene);chosen=closure(s,ids)
 if 'floor' in chosen:raise ValueError('不可整組旋轉／搬動主地板')
 if not any(delta) and yaw%360==0:return copy.deepcopy(scene)
 selected=[o for o in s['objects'] if o['id'] in chosen];anchor=list(anchor or selected[0]['position'])
 if len(anchor)!=3 or any(type(v) not in (int,float) or not math.isfinite(v) for v in anchor):raise ValueError('組件錨點須為有限XYZ')
 import forest_kit
 intact={gid for gid,g in groups(s).items() if g.get('generated_object_signature')==forest_kit.group_signature(s,gid)}
 for o in selected:o['position']=_pose(o['position'],anchor,delta,yaw);o['rotation']=o.get('rotation',0)+yaw
 for f in s['native_features']:
  if chosen.intersection(f.get('bindings',[])):
   if f['kind']=='start_barrier' and yaw%90:raise ValueError('原生重生牆只允許90度旋轉')
   f['position']=_pose(f['position'],anchor,delta,yaw);f['rotation']=f.get('rotation',0)+yaw
 for g in groups(s).values():
  if not chosen.intersection(g['object_ids']):continue
  g['rotation']=g.get('rotation',0)+yaw
  if 'foot' in g:g['foot']=_pose(g['foot'],anchor,delta,yaw)
  if isinstance(g.get('anchor'),dict):
   p=_pose([g['anchor'][k] for k in ('x','y','z')],anchor,delta,yaw);g['anchor']=dict(zip(('x','y','z'),p))
  for port in g.get('ports',[]):
   if 'position' in port:port['position']=_pose(port['position'],anchor,delta,yaw)
   if 'direction' in port:port['direction']=_pose(port['direction'],[0,0,0],[0,0,0],yaw)
  for probe in g.get('section_probes',[]):
   if 'world_xz' in probe:
    p=_pose([probe['world_xz'][0],probe.get('world_floor_y',0),probe['world_xz'][1]],anchor,delta,yaw);probe['world_xz']=[p[0],p[2]]
   for key in ('world_floor_y','world_ceiling_y'):
    if probe.get(key) is not None:probe[key]+=delta[1]
  if g.get('group_id') in intact:g['generated_object_signature']=forest_kit.group_signature(s,g['group_id'])
 nf.synchronize(s);e.validate(s,placement=False);return s
def stamp(scene,fragment,delta=(0,0,0),yaw=0):
 f=verify_fragment(copy.deepcopy(fragment));s=nf.migrate(scene);used={o['id'] for o in s['objects']};mapping={}
 for o in f['objects']:
  old=o['id'];new=old
  if new in used:new='ASM_'+uuid.uuid4().hex[:16]
  used.add(new);mapping[old]=new
 for feature in f['native_features']:mapping[feature['id']]=nf.ident()
 for key in groups(f):mapping[key]='FK'+uuid.uuid4().hex[:12]
 import forest_kit
 intact={gid for gid,g in groups(f).items() if g.get('generated_object_signature')==forest_kit.group_signature(f,gid)}
 f=_remap(f,mapping)
 for gid in intact:groups(f)[mapping[gid]]['generated_object_signature']=forest_kit.group_signature(f,mapping[gid])
 for feature in f['native_features']:
  if feature['kind']=='water_surface':feature['native_binding']['native_output_name']='ani_'+feature['id']
 for key in ('map_assets','map_textures'):
  store=s.setdefault(key,{})
  for k,v in f.get(key,{}).items():
   if k in store and store[k]!=v:raise ValueError('同ID資源內容衝突，沒有覆寫：'+k)
   store[k]=copy.deepcopy(v)
 ids=[o['id'] for o in f['objects']];s['objects'].extend(f['objects']);s['native_features'].extend(f['native_features']);nf.synchronize(s)
 s.setdefault('metadata',{}).setdefault('forest_components',dict(version='assembly-v1',groups={})).setdefault('groups',{}).update(groups(f))
 s.setdefault('native_feature_state',{}).setdefault('lightmap_signatures',{}).update(f['native_feature_state'].get('lightmap_signatures',{}))
 s=transform(s,ids,list(delta),yaw,f['anchor']);e.validate(s,placement=False)
 instance=dict(id='AI_'+uuid.uuid4().hex[:12],label=f['label'],object_ids=ids)
 s.setdefault('assembly_instances',[]).append(instance);return s,instance
def start_reconstruction(kit):
 ref=kit['reference'];s={k:copy.deepcopy(v) for k,v in ref.items() if k in ('schemaVersion','coordinateSystem','units','title','editorVersion','map_assets','map_textures')}
 s['objects']=[copy.deepcopy(o) for o in ref['objects'] if o['id']=='floor' or o['prefab']=='spawn'];s['native_feature_schema']=1;s['native_features']=[];s['native_feature_state']=dict(lightmap_signatures={});s['metadata']={};s['assembly_workshop']=dict(source_sha256=kit['source_sha256'],completed=[],finalized=False)
 e.validate(s,placement=False);return s
def source_diff(scene,kit):
 ref=kit['reference'];a={o['id']:o for o in scene['objects']};b={o['id']:o for o in ref['objects']}
 return dict(missing=sorted(set(b)-set(a)),extra=sorted(set(a)-set(b)),changed=sorted(i for i in set(a)&set(b) if a[i]!=b[i]),assets_equal=scene.get('map_assets',{})==ref.get('map_assets',{}),textures_equal=scene.get('map_textures',{})==ref.get('map_textures',{}))
def add_source_module(scene,kit,key):
 if scene.get('assembly_workshop',{}).get('source_sha256')!=kit['source_sha256']:raise ValueError('請先建立本水站重建工程；不在既有工程偷偷蓋入來源')
 module=next(m for m in kit['modules'] if m['id']==key);s=copy.deepcopy(scene);used={o['id'] for o in s['objects']};ids=set(module['object_ids'])
 if used&ids:raise ValueError('組件已存在／ID衝突；不會覆寫你的修改')
 s['objects'].extend(copy.deepcopy(o) for o in kit['reference']['objects'] if o['id'] in ids);s['assembly_workshop']['completed'].append(key);s['assembly_workshop']['finalized']=False
 present={o['id'] for o in s['objects']}
 for gid,g in groups(kit['reference']).items():
  if set(g['object_ids'])<=present:s.setdefault('metadata',{}).setdefault('forest_components',dict(version='assembly-v1',groups={})).setdefault('groups',{})[gid]=copy.deepcopy(g)
 if any(o.get('runtime_role')=='native_team_start_boundary' for o in s['objects']):s['start_barrier_profile']=copy.deepcopy(kit['reference']['start_barrier_profile'])
 # Partial construction remains a literal set of pieces, not falsely complete gameplay.
 s['objects'].sort(key=lambda o:kit['object_order'].get(o['id'],5001));e.validate(s,placement=False);return s
def finalize(scene,kit):
 diff=source_diff(scene,kit)
 if any(diff[k] for k in ('missing','extra','changed')) or not diff['assets_equal'] or not diff['textures_equal']:raise ValueError('與來源仍有差異，拒絕自動覆蓋修復：'+canonical(diff))
 if scene.get('assembly_workshop',{}).get('source_sha256')!=kit['source_sha256']:raise ValueError('不是本來源的重建工程')
 for key in ('title','installation','native_minimap_artwork'):
  if key in scene and scene[key]!=kit['reference'].get(key):raise ValueError('作者設定 '+key+' 與來源不同；拒絕在完成時默默覆蓋，請先另存並自行確認。')
 if scene.get('native_features') and scene['native_features']!=kit['reference']['native_features']:raise ValueError('原生功能設定已有作者修改／額外功能；拒絕用來源設定蓋回。請另存副本並比較基本物件，不會默默重置音點、光圈或大小地圖。')
 if scene.get('start_barrier_profile') and scene['start_barrier_profile']!=kit['reference'].get('start_barrier_profile'):raise ValueError('重生牆profile與來源不同，拒絕覆蓋作者設定。')
 # User must explicitly commit settings, and exact piece equality is required first.
 s=copy.deepcopy(kit['reference']);s['objects']=[copy.deepcopy(next(o for o in scene['objects'] if o['id']==ref['id'])) for ref in kit['reference']['objects']];s['assembly_workshop']=copy.deepcopy(scene['assembly_workshop']);s['assembly_workshop']['finalized']=True
 for key,value in scene.items():
  if key not in s:s[key]=copy.deepcopy(value)
 for key,value in scene.get('metadata',{}).items():
  if key not in s.setdefault('metadata',{}):s['metadata'][key]=copy.deepcopy(value)
 e.validate(s,placement=True);return s
