"""Versioned, editable native functional objects. All compilation uses owned copies.
Lifecycle is a native-client binding, never an offline claim of gameplay success.
"""
from pathlib import Path
import copy,json,gzip,hashlib,math,re,uuid,threading,os
from functools import lru_cache
import native_library as lib,wb_codec as wb

SCHEMA=1
KINDS={'start_barrier':'原生重生牆組','spawn_aura':'原生出生光圈','sound_emitter':'原生環境音點','team_marker':'隊伍識別標記','minimap':'戰術大小地圖範圍','water_surface':'原生動畫水面'}
PHASES={'start_barrier':'原生 startingBoundary：等待／開戰／結束（710待驗）','spawn_aura':'原生 readyMarker：生命週期交由710；不自行猜秒數','sound_emitter':'原生 #soundPoint 識別','team_marker':'持續顯示；不是出生光圈','minimap':'編輯與導出同一投影','water_surface':'原生靜態／動畫層成對；水中人物仍待實測'}
_LOCK=threading.RLock()
def home():
 import engine as e
 return e.ASSETS/'native_features'
@lru_cache(maxsize=1)
def templates():return json.loads(gzip.decompress((home()/'templates.json.gz').read_bytes()))
@lru_cache(maxsize=1)
def sounds():return json.loads((home()/'sounds.json').read_bytes())
def verify_sources():
 manifest=json.loads((home()/'SOURCE-MANIFEST.json').read_bytes())
 for r in manifest['reference_files']:
  p=home()/r['relative']
  if not p.is_file() or hashlib.sha256(p.read_bytes()).hexdigest()!=r['sha256']:raise ValueError('原生來源缺失／雜湊不符：'+r['relative'])
 if hashlib.sha256((home()/'templates.json.gz').read_bytes()).hexdigest()!=manifest['templates_sha256']:raise ValueError('原生物件模板雜湊不符')
 if hashlib.sha256((home()/'sounds.json').read_bytes()).hexdigest()!=manifest['sounds_sha256']:raise ValueError('原生音源名錄雜湊不符')
 return manifest
def floor_bounds(scene):
 o=next(x for x in scene['objects'] if x['id']=='floor');return [o['position'][0]-o['size'][0]/2,o['position'][2]-o['size'][2]/2,o['position'][0]+o['size'][0]/2,o['position'][2]+o['size'][2]/2]
def ident():return 'NF_'+uuid.uuid4().hex[:12]
def _feature(kind,**kw):return dict(id=ident(),kind=kind,label=KINDS[kind],enabled=True,position=[0.,0.,0.],rotation=0.,scale=1.,team='red',source_profile='710-Byway-Waterfall-v1',runtime_verified=False,**kw)
def _bind(scene,f,ids):
 rows={o['id']:o for o in scene['objects']};f['bindings']=list(ids);f['base_transforms']={i:copy.deepcopy({k:rows[i][k] for k in ('position','size','rotation')}) for i in ids}
def _signature(scene):
 lib.asset.cache_clear();lib.register_scene_assets(scene);result={}
 for o in scene['objects']:
  if o.get('prefab')!='native':continue
  a=lib.asset(o['asset_id'])
  if any(p.get('baked_lightmap') for p in a['parts']):result[o['id']]=hashlib.sha256(json.dumps([list(map(float,o['position'])),list(map(float,o['size'])),float(o.get('rotation',0)),[[p['vertices'],p['faces']] for p in a['parts']]],sort_keys=True).encode()).hexdigest()
 if result:
  dynamic={i for f in scene.get('native_features',[]) if f['kind'] in ('start_barrier','spawn_aura','water_surface') for i in f.get('bindings',[])};disabled={i for f in scene.get('native_features',[]) if not f.get('enabled',True) for i in f.get('bindings',[])};rows=[]
  for o in scene['objects']:
   if o['prefab'] in ('spawn','reference') or o.get('bounds_only') or o.get('runtime_role') or o['id'] in dynamic:continue
   pose=[list(map(float,o['position'])),list(map(float,o['size'])),float(o.get('rotation',0))]
   asset=hashlib.sha256(scene.get('map_assets',{}).get(o.get('asset_id'),'').encode()).hexdigest() if o.get('prefab')=='native' else None
   rows.append([o['id'],o['prefab'],pose,o.get('asset_id'),asset,o.get('steps'),o.get('thickness'),o.get('arc'),o['id'] not in disabled])
  result['__scene__']=hashlib.sha256(json.dumps(rows,sort_keys=True,separators=(',',':')).encode()).hexdigest()
 return result
def migrate(scene):
 """Idempotent in-memory migration; callers decide whether/where to save."""
 s=copy.deepcopy(scene)
 if 'native_feature_schema' in s:
  if s['native_feature_schema']!=SCHEMA:raise ValueError('較新原生功能格式；本版拒絕覆寫或降級')
  return s
 s['native_feature_schema']=SCHEMA;s['native_features']=[];fs=s['native_features'];rows={o['id']:o for o in s['objects']};meta=s.get('metadata',{});cfg=meta.get('native_spawn_water_fix',{})
 walls=[o['id'] for o in s['objects'] if o.get('runtime_role')=='native_team_start_boundary']
 if walls:
  f=_feature('start_barrier');f['profile']=copy.deepcopy(s.get('start_barrier_profile',{}));f['team']='both';_bind(s,f,walls);fs.append(f)
  # Upgrade the supported native eight-name profile as a complete layered object.
  # Do not replace an explicitly authored unknown policy or infer gameplay success.
  from native_barrier_pipeline import POLICY
  f['profile'].setdefault('phase_pairing_policy',POLICY)
 for binding in cfg.get('spawn_auras',[]):
  o=rows[binding['object_id']];f=_feature('spawn_aura');f.update(team=binding['team'],position=list(o['position']),rotation=o.get('rotation',0),native_binding=copy.deepcopy(binding));_bind(s,f,[o['id']]);fs.append(f)
 for binding in cfg.get('water_bindings',[]):
  o=rows[binding['object_id']];f=_feature('water_surface');f.update(position=list(o['position']),rotation=o.get('rotation',0),native_binding=copy.deepcopy(binding));_bind(s,f,[o['id']]);fs.append(f)
 env=meta.get('environment_finish')
 if env:
  for em in env.get('audio_emitters',[]):
   f=_feature('sound_emitter');f.update(position=list(em['position']),sound_key=em['key'],bindings=[]);fs.append(f)
  f=_feature('minimap');f.update(bounds=floor_bounds(s),follow_floor=True,bindings=[]);fs.append(f)
 for o in s['objects']:
  if o['id'].startswith('FIN_'):
   f=_feature('team_marker');f.update(team='red' if o['position'][0]<0 else 'blue',position=list(o['position']),rotation=o.get('rotation',0));_bind(s,f,[o['id']]);fs.append(f)
 s['native_feature_state']=dict(migrated_from_legacy_metadata=True,lightmap_signatures=_signature(s),evidence=dict(offline_verified=False,native_gameplay_verified=False,water_user_failure_open=True))
 return s
def _merge(scene,fragment,feature):
 fragment=copy.deepcopy(fragment)
 if feature['kind']=='team_marker':
  # A new sign has not been baked at its new location. Never inherit another sign's UV1.
  import base64
  for o in fragment['objects']:
   a=json.loads(gzip.decompress(base64.b64decode(fragment['map_assets'][o['asset_id']])));a.pop('id',None)
   for p in a['parts']:p.pop('baked_lightmap',None)
   raw=json.dumps(a,sort_keys=True,ensure_ascii=False,separators=(',',':')).encode();i='U'+hashlib.sha256(raw).hexdigest()[:20];a['id']=i;fragment['map_assets'][i]=base64.b64encode(gzip.compress(json.dumps(a,ensure_ascii=False,separators=(',',':')).encode(),mtime=0)).decode();o['asset_id']=i
 for key in ('map_assets','map_textures'):
  store=scene.setdefault(key,{})
  for ident_,blob in fragment.get(key,{}).items():
   if ident_ in store and store[ident_]!=blob:raise ValueError('同名原生來源內容衝突：'+ident_)
   store[ident_]=copy.deepcopy(blob)
 objects=[]
 for i,old in enumerate(fragment['objects']):
  o=copy.deepcopy(old);o['id']=feature['id']+'_'+str(i);scene['objects'].append(o);objects.append(o)
 _bind(scene,feature,[o['id'] for o in objects]);return objects
def add(scene,kind,team='red'):
 if kind not in KINDS:raise ValueError('不支援的原生功能種類')
 s=migrate(scene);f=_feature(kind);f['team']=team
 if kind=='start_barrier':
  if any(x['kind']==kind for x in s['native_features']):raise ValueError('此profile每圖只允許一組8件原生重生牆控制器；請修改現有組')
  t=templates()['barrier'];_merge(s,t,f);f.update(profile=copy.deepcopy(t['profile']),team='both')
 elif kind in ('spawn_aura','water_surface','team_marker'):
  if team not in ('red','blue'):raise ValueError('隊伍須為red／blue')
  if kind=='spawn_aura' and any(x['kind']==kind and x['team']==team for x in s['native_features']):raise ValueError('同隊原生光圈名稱不可重複；請修改現有光圈')
  t=templates()[('aura_'+team) if kind=='spawn_aura' else ('marker_'+team) if kind=='team_marker' else 'water'];objects=_merge(s,t,f);o=objects[0]
  anchor=next((o['position'] for o in s['objects'] if o.get('prefab')=='spawn' and o.get('team')==team),[0,20,0]);f['position']=[anchor[0],.4,anchor[2]] if kind=='spawn_aura' else [0.,1.,0.] if kind=='water_surface' else [anchor[0],30.,anchor[2]]
  if 'binding' in t:f['native_binding']=copy.deepcopy(t['binding']);f['native_binding']['object_id']=o['id']
  if kind=='water_surface':f['native_binding']['native_output_name']='ani_'+f['id']
 elif kind=='sound_emitter':
  used={x.get('sound_key') for x in s['native_features'] if x['kind']==kind};defaults=[x['key'] for x in sounds()['defaults']];key=next((x for x in defaults if x not in used),next((x for x in sorted(sounds()['sounds']) if x not in used and re.fullmatch(r'[A-Za-z0-9_.-]{1,70}',x)),''));f.update(sound_key=key,bindings=[])
 elif kind=='minimap':
  if any(x['kind']==kind for x in s['native_features']):raise ValueError('每圖只可有一個大小地圖投影範圍')
  f.update(bounds=floor_bounds(s),follow_floor=True,bindings=[])
 s['native_features'].append(f);synchronize(s);validate(s);return s,f['id']
def owner(scene,object_id):return next((f['id'] for f in scene.get('native_features',[]) if object_id in f.get('bindings',[])),None)
def update(scene,feature_id,values):
 s=migrate(scene);f=next((f for f in s['native_features'] if f['id']==feature_id),None)
 if f is None:raise ValueError('原生功能物件已不存在')
 allowed={'label','enabled','position','rotation','scale','team','sound_key','bounds','follow_floor','red_offset','blue_offset'}
 if set(values)-allowed:raise ValueError('不可從屬性面板改寫原生來源／動畫／階段綁定')
 if 'team' in values and values['team']!=f['team']:raise ValueError('換隊需要使用另一隊完整原生來源；請新增對應隊光圈再移除舊物件')
 f.update(copy.deepcopy(values));synchronize(s);validate(s);return s
def delete(scene,feature_id):
 s=migrate(scene);f=next((f for f in s['native_features'] if f['id']==feature_id),None)
 if f is None:raise ValueError('原生功能物件已不存在')
 linked=set(f.get('bindings',[]));s['objects']=[o for o in s['objects'] if o['id'] not in linked];s['native_features'].remove(f);synchronize(s);validate(s);return s
def synchronize(s):
 rows={o['id']:o for o in s['objects']};auras=[];water=[];emitters=[];minimap=None;barrier=None
 for f in s.get('native_features',[]):
  ids=f.get('bindings',[])
  for i in ids:
   if i not in rows:raise ValueError(f['id']+' 缺少受控子物件 '+i)
  if f['kind']=='start_barrier':
   barrier=f
   for i in ids:
    o=rows[i];base=f['base_transforms'][i];a=math.radians(f.get('rotation',0));c=math.cos(a);q=math.sin(a);offset=f.get('red_offset' if base['position'][0]<0 else 'blue_offset',[0,0,0]);x,y,z=[base['position'][j]+offset[j] for j in range(3)];o['position']=[f['position'][0]+x*c+z*q,f['position'][1]+y,f['position'][2]-x*q+z*c];o['rotation']=base['rotation']+f.get('rotation',0)
  elif ids:
   for i in ids:
    o=rows[i];o['position']=list(f['position']);o['rotation']=f.get('rotation',0);o['size']=[x*f.get('scale',1) for x in f['base_transforms'][i]['size']]
  if not f.get('enabled',True):continue
  if f['kind']=='spawn_aura':b=copy.deepcopy(f['native_binding']);b['team']=f['team'];auras.append(b)
  elif f['kind']=='water_surface':water.append(copy.deepcopy(f['native_binding']))
  elif f['kind']=='sound_emitter':emitters.append(dict(key=f.get('sound_key',''),position=list(f['position'])))
  elif f['kind']=='minimap':minimap=dict(enabled=True,bounds=floor_bounds(s) if f.get('follow_floor') else list(f['bounds']),projection='X-right-Z-up',mini_size=[512,512],big_size=[492,216])
 meta=s.setdefault('metadata',{});old=meta.get('native_spawn_water_fix',{});old.update(spawn_auras=auras,water_bindings=water);meta['native_spawn_water_fix']=old
 env=meta.setdefault('environment_finish',{});env['audio_emitters']=emitters;env.setdefault('graphic_overrides',{});s['native_minimap']=minimap or dict(enabled=False)
 if barrier:s['start_barrier_profile']=copy.deepcopy(barrier['profile'])
 elif not any(o.get('runtime_role')=='native_team_start_boundary' for o in s['objects']):s.pop('start_barrier_profile',None)
 return s
def validate(s,strict=False):
 from native_minimap import validate_artwork
 validate_artwork(s)
 if s.get('native_feature_schema',SCHEMA)!=SCHEMA:raise ValueError('不支援的原生功能格式')
 if not isinstance(s.get('native_features',[]),list) or len(s.get('native_features',[]))>256:raise ValueError('原生功能作者資料上限為256件；不代表710客戶端容量已實測')
 rows={o['id']:o for o in s['objects']};seen=set();bound=set();unique=set();sound_keys=set()
 for f in s.get('native_features',[]):
  i=f.get('id','');kind=f.get('kind')
  if not re.fullmatch(r'NF_[A-Za-z0-9_]{1,35}',i) or i in seen or kind not in KINDS:raise ValueError('原生功能物件ID／種類重複或不合法')
  seen.add(i)
  if type(f.get('enabled')) is not bool:raise ValueError(i+' enabled須為布林值')
  for n in f.get('position',[])+[f.get('rotation',0),f.get('scale',1)]:
   if type(n) not in (int,float) or not math.isfinite(n) or abs(n)>100000:raise ValueError(i+' 座標／比例須為有限數值')
  if len(f.get('position',[]))!=3 or not .05<=f.get('scale',1)<=4:raise ValueError(i+' 比例須為0.05～4')
  if kind=='start_barrier' and (f.get('scale',1)!=1 or f.get('rotation',0)%90):raise ValueError('原生重生牆不可任意縮放；旋轉限90度，避免把實體殼改薄')
  for key in ('red_offset','blue_offset'):
   if key in f and (len(f[key])!=3 or any(type(v) not in (int,float) or not math.isfinite(v) or abs(v)>100000 for v in f[key])):raise ValueError('基地位移須為三個有限座標')
  if kind in ('spawn_aura','team_marker') and f.get('team') not in ('red','blue'):raise ValueError('隊伍須為紅或藍；原生光圈不能只換顏色旗標')
  token=(kind,f.get('team')) if kind=='spawn_aura' else (kind,None)
  if kind in ('start_barrier','spawn_aura','minimap'):
   if token in unique:raise ValueError('原生控制名稱／投影重複')
   unique.add(token)
  for i in f.get('bindings',[]):
   if i in bound or i not in rows:raise ValueError('功能子物件遺失或被兩個控制器共用：'+i)
   bound.add(i)
  if kind=='start_barrier' and len(f.get('bindings',[]))!=8:raise ValueError('重生牆須保留已驗證來源的完整8件')
  if kind in ('spawn_aura','team_marker','water_surface') and len(f.get('bindings',[]))!=1:raise ValueError('原生渲染功能須保留單一邏輯資產綁定')
  if kind=='sound_emitter':
   k=f.get('sound_key','')
   if k not in sounds()['sounds'] or not re.fullmatch(r'[A-Za-z0-9_.-]{1,70}',k):raise ValueError('音點識別不在710原生音源名錄：'+k)
   if f.get('enabled') and k in sound_keys:raise ValueError('同一原生音點識別不可重複：'+k)
   if f.get('enabled'):sound_keys.add(k)
  if kind=='minimap':
   b=floor_bounds(s) if f.get('follow_floor') else f.get('bounds',[])
   if len(b)!=4 or any(type(x) not in (int,float) or not math.isfinite(x) or abs(x)>100000 for x in b) or b[0]>=b[2] or b[1]>=b[3]:raise ValueError('大小地圖範圍須為有限且遞增的X/Z邊界')
 if strict:
  lib.asset.cache_clear();lib.register_scene_assets(s)
  for f in s.get('native_features',[]):
   if f['kind']!='start_barrier' or not f.get('enabled'):continue
   for i in f['bindings']:
    o=rows[i];a=lib.asset(o['asset_id']);name=a.get('source',{}).get('mesh','')
    if name not in ('ani_teamready03','ani_teamready05'):continue
    team='red' if f['base_transforms'][i]['position'][0]<0 else 'blue';angle=-math.radians(o.get('rotation',0));c=math.cos(angle);q=math.sin(angle)
    for spawn in (p for p in s['objects'] if p.get('prefab')=='spawn' and p.get('team')==team):
     dx=spawn['position'][0]-o['position'][0];dz=spawn['position'][2]-o['position'][2];x=dx*c+dz*q;z=-dx*q+dz*c
     if abs(x)>o['size'][0]/2-18 or abs(z)>o['size'][2]/2-18:raise ValueError('出生點 '+spawn['id']+' 與本隊重生牆脫鉤／距邊不足18；請同步調整基地或出生點。這是離線保守檢查，不是710膠囊實測。')
  old=s.get('native_feature_state',{}).get('lightmap_signatures',{});current=_signature(s)
  if current and '__scene__' not in old:
   known=home()/'KNOWN-BAKED-SCENES.json';approved=json.loads(known.read_bytes()).get('scene_signatures',[]) if known.is_file() else []
   if current.get('__scene__') not in approved:raise ValueError('此舊工程沒有整場景烘焙簽章，無法排除新增／移動遮蔽物；請明確清除烘焙或重新烘焙，不能默認光照仍有效。')
  changed=[i for i,h in old.items() if i in current and current[i]!=h]
  if changed:raise ValueError('烘焙已過期，請重烘焙或在原生面板清除烘焙後再導出：'+','.join(changed[:8]))
 return dict(features=len(seen),profile='710',runtime_verified=False,water_regression_pending=True)
def compiled(scene):
 s=migrate(scene);synchronize(s);validate(s,strict=True)
 disabled={i for f in s['native_features'] if not f['enabled'] for i in f.get('bindings',[])};s['objects']=[o for o in s['objects'] if o['id'] not in disabled]
 s['native_features']=[f for f in s['native_features'] if f['enabled']]
 if not any(o.get('runtime_role')=='native_team_start_boundary' for o in s['objects']):s.pop('start_barrier_profile',None)
 return s
def clear_lightmaps(scene):
 s=migrate(scene);lib.asset.cache_clear();lib.register_scene_assets(s)
 import base64
 for o in s['objects']:
  if o.get('prefab')!='native':continue
  a=copy.deepcopy(lib.asset(o['asset_id']))
  if not any(p.get('baked_lightmap') for p in a['parts']):continue
  for p in a['parts']:p.pop('baked_lightmap',None)
  a.pop('id',None);encoded=json.dumps(a,sort_keys=True,ensure_ascii=False,separators=(',',':')).encode();i='U'+hashlib.sha256(encoded).hexdigest()[:20];a['id']=i;s['map_assets'][i]=base64.b64encode(gzip.compress(json.dumps(a,ensure_ascii=False,separators=(',',':')).encode(),mtime=0)).decode();o['asset_id']=i
 s['native_feature_state']['lightmap_signatures']={};return s
def export(scene,out,map_id,key,base):
 import native_environment_pipeline,native_effects_pipeline
 output=Path(out)
 if output.exists():raise FileExistsError('輸出已存在，拒絕覆寫；請選新的隔離輸出：'+str(output))
 with _LOCK:
  s=compiled(scene);verify_sources();pipeline=native_effects_pipeline.wrap(native_environment_pipeline.wrap(base));stage=output.with_name(output.name+'.pending-'+uuid.uuid4().hex[:8])
  try:
   r=pipeline(s,stage,map_id,key);validate_output(stage,r['key'],s);os.replace(stage,output)
  except Exception as ex:
   if stage.exists():(stage/'EXPORT-INCOMPLETE.json').write_text(json.dumps(dict(complete=False,error=str(ex),native_gameplay_verified=False),ensure_ascii=False),'utf-8')
   raise
  r['paths']={k:output/Path(v).relative_to(stage) for k,v in r['paths'].items()};r['output']=str(output);report=dict(schema='NativeFeatures.ExportEvidence.v1',profile='710',feature_objects=s['native_features'],disabled_features=[f['id'] for f in scene.get('native_features',[]) if not f.get('enabled',True)],source_manifest=json.loads((home()/'SOURCE-MANIFEST.json').read_bytes()),native_gameplay_verified=False,water_user_failure_open=True,render_and_collision_are_separate=True,engine_version='0.1.6.0',export_complete=True)
  import engine as e
  e.save_json(output/'project.bfmap.json',migrate(scene)) # Keep disabled objects in the editable source snapshot.
  cleanup=output/'static-export-cleanup.json'
  if cleanup.exists():
   notes=json.loads(cleanup.read_bytes());notes.update(scope='ordinary static meshes only; native functional animations compiled separately',functional_animations_preserved=True,native_gameplay_verified=False);e.save_json(cleanup,notes)
  (output/'native-feature-evidence.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),'utf-8');return r
def validate_output(root,key,s):
 import x_native
 docs={};records={}
 for layer,suffix in [('track','.wb'),('track_ani','.wb'),('Skydome','.WB')]:
  folder=Path(root)/'Maps'/key;raw=(folder/(layer+suffix)).read_bytes();doc=wb.decode(raw)
  if wb.encode(doc)!=raw:raise ValueError('原生WB回環失敗')
  x=x_native.Document((folder/(layer+'.x')).read_bytes());rs={wb.display(r['name_hex']):r for r in doc['records'] if r['kind']==0}
  if x.duplicates or set(rs)!=set(x.meshes):raise ValueError('X/WB網格、材質或名稱配對不一致：'+layer)
  docs[layer]=x;records[layer]=rs
  if layer=='track_ani':
   frames=[f for f in x.blocks if f['kind']=='Frame'];roots=[f['name'] for f in frames if not any(g['start']<f['start']<g['end'] for g in frames)]
   if roots!=['Frame_World']:raise ValueError('動畫層必須只有一個 Frame_World 根節點；多根節點在710水站載入失敗')
 cfg=s.get('metadata',{}).get('native_spawn_water_fix',{})
 for b in cfg.get('spawn_auras',[]):
  for n in b['native_names']:
   for layer in ['track','track_ani']:
    if n not in records[layer] or '<readyMarker' not in wb.display(records[layer][n]['surface_property_hex']):raise ValueError('出生光圈缺少原生層／readyMarker')
  if not any(t==(1,'AnimationSet') for t in docs['track_ani'].tx):raise ValueError('出生光圈模型動畫缺失')
 for b in cfg.get('water_bindings',[]):
  n=b['native_output_name']
  for layer in ['track','track_ani']:
   if n not in records[layer] or not any(c['count'] for c in records[layer][n]['materials'][0]['animation']['channels']):raise ValueError('水面靜態／動畫配對或UV動畫缺失')
 walls={f'ani_teamready0{i}' for i in range(8)}
 if any(o.get('runtime_role')=='native_team_start_boundary' for o in s['objects']):
  if not all(walls<=set(records[x]) for x in ['track','track_ani']):raise ValueError('重生牆原生繪製層缺件')
 return True
