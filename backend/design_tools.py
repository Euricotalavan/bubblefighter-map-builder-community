"""Explicit static design evidence. Geometry tests are not native gameplay proof."""
from pathlib import Path
import json,math,copy,hashlib,uuid
import engine as e,native_library as lib,wb_codec as wb
from collision_policy import tags,character_collision
from project_safety import payload,safe_target,load_project
from user_components import blob
DISCLAIMER='靜態幾何與設計輔助；未驗證710視角淡出、貼牆、斜坡跳、無敵計時或好玩程度。'
def number(v,name,lo=-50000,hi=50000):
 if isinstance(v,bool) or not isinstance(v,(int,float)) or not math.isfinite(v) or not lo<=v<=hi:raise ValueError(name+'數值無效')
 return float(v)
def point(p):
 if not isinstance(p,list) or len(p)!=3:raise ValueError('座標須為三個數')
 return [number(v,'座標') for v in p]
def selected(scene,ids):
 if not isinstance(ids,list) or not ids or len(set(ids))!=len(ids):raise ValueError('請先選取物件')
 result=[o for o in scene['objects'] if o['id'] in ids]
 if len(result)!=len(ids) or any(o['id']=='floor' for o in result):raise ValueError('選取不存在或包含floor')
 return result
def mutable(scene,ids):
 result=selected(scene,ids)
 if set(ids)&set(scene.get('editor_design',{}).get('locked_ids',[])):raise ValueError('選取含鎖定物件；先明確解鎖')
 managed={i for f in scene.get('native_features',[]) for i in f.get('bindings',[])}
 for k in ['forest_components','forest_kit']:
  for g in scene.get('metadata',{}).get(k,{}).get('groups',{}).values():managed.update(g.get('object_ids',[]))
 if any(o['id'] in managed or o.get('runtime_role') in ['per_exit_start_boundary','native_team_start_boundary'] for o in result):raise ValueError('受控組件不可拆改，請用專用整組工具')
 return result
def bounds(o):
 p=o['position'];s=o['size'];r=math.radians(o.get('rotation',0));c=abs(math.cos(r));q=abs(math.sin(r));z=[c*s[0]+q*s[2],s[1],q*s[0]+c*s[2]]
 return [p[i]-z[i]/2 for i in range(3)],[p[i]+z[i]/2 for i in range(3)]
def triangles(scene,mode='visible',ids=None):
 lib.register_scene_assets(scene);count=0
 for o in scene['objects']:
  if o['id']=='floor' or o['prefab'] in ['spawn','reference'] or (ids is not None and o['id'] not in ids):continue
  if o['prefab']=='native':
   a=lib.asset(o['asset_id']);surface=wb.display(a.get('surface_property_hex',''))
   parts=[(p,vs,p['faces']) for p,vs,ns in lib.parts(o)]
  else:surface='';parts=[({},vs,fs) for _,vs,fs in e.geometries(o)]
  for part,vs,faces in parts:
   flags=wb.display(part.get('material',{}).get('property_hex',''));alltags=tags(flags)|tags(surface)
   if mode=='visible' and 'ignoreRender' in alltags:continue
   if mode=='bullet' and 'ignoreBullet' in alltags:continue
   if mode=='character' and not character_collision(flags,surface,native=o['prefab']=='native',background=o.get('template_background',False)):continue
   for face in faces:
    if len(face)!=3:raise ValueError('來源有非三角面，停止檢查')
    count+=1
    if count>300000:raise ValueError('超過30萬三角面檢查上限，請縮小選取範圍')
    yield o['id'],[vs[i] for i in face],alltags

def segment_triangle(start,end,tri):
 d=e.sub(end,start);a,b,c=tri;ab=e.sub(b,a);ac=e.sub(c,a);p=e.cross(d,ac);det=e.dot(ab,p)
 if abs(det)<1e-10:return None
 inv=1/det;t=e.sub(start,a);u=e.dot(t,p)*inv
 if u< -1e-8 or u>1+1e-8:return None
 q=e.cross(t,ab);v=e.dot(d,q)*inv
 if v< -1e-8 or u+v>1+1e-8:return None
 t=e.dot(ac,q)*inv
 return t if 1e-7<t<1-1e-7 else None

def route(points,speed=0,invincible=0):
 if not isinstance(points,list) or not 2<=len(points)<=256:raise ValueError('路線需2–256個點')
 points=[point(p) for p in points];speed=number(speed,'速度',0,50000);invincible=number(invincible,'無敵秒數',0,600)
 legs=[math.dist(a,b) for a,b in zip(points,points[1:])];distance=sum(legs)
 return dict(distance_3d=distance,distance_xz=sum(math.hypot(a[0]-b[0],a[2]-b[2]) for a,b in zip(points,points[1:])),legs=legs,estimated_seconds=distance/speed if speed else None,assumed_speed=speed,assumed_invincible_seconds=invincible or None,assumed_invincible_distance=speed*invincible if speed and invincible else None,invincible_remaining_at_end=max(0,invincible-distance/speed) if speed and invincible else None,classification='measurement+user_assumption',native_movement_not_verified=True)
def sight(scene,points,mode='visible',ids=None):
 if mode not in ['visible','character','bullet']:raise ValueError('視線模式無效')
 if len(points)!=2:raise ValueError('視線需兩個點')
 start,end=[point(p) for p in points];hits={};tested=0
 for oid,tri,flags in triangles(scene,mode,ids):
  tested+=1;t=segment_triangle(start,end,tri)
  if t is not None and (oid not in hits or t<hits[oid]):hits[oid]=t
 return dict(blocked=bool(hits),mode=mode,triangles_tested=tested,hits=[dict(object=k,fraction=v,point=[start[i]+v*(end[i]-start[i]) for i in range(3)]) for k,v in sorted(hits.items(),key=lambda x:x[1])],camera_alpha_and_one_way_game_rules_not_simulated=True)
def _polygon_area(poly):
 return abs(sum(a[0]*b[1]-a[1]*b[0] for a,b in zip(poly,poly[1:]+poly[:1])))/2 if len(poly)>=3 else 0

def _triangle_overlap(a,b,normal):
 # Convex polygon clipping in the dominant plane; convert area back to world units.
 axis=max(range(3),key=lambda i:abs(normal[i]));keep=[i for i in range(3) if i!=axis]
 subject=[[p[i] for i in keep] for p in a];clip=[[p[i] for i in keep] for p in b]
 signed=sum(x[0]*y[1]-x[1]*y[0] for x,y in zip(clip,clip[1:]+clip[:1]));direction=1 if signed>=0 else -1
 for u,v in zip(clip,clip[1:]+clip[:1]):
  if not subject:break
  def side(p):return direction*((v[0]-u[0])*(p[1]-u[1])-(v[1]-u[1])*(p[0]-u[0]))
  out=[]
  for x,y in zip(subject,subject[1:]+subject[:1]):
   sx,sy=side(x),side(y);ix,iy=sx>=-1e-9,sy>=-1e-9
   if ix:out.append(x)
   if ix!=iy:
    t=sx/(sx-sy);out.append([x[i]+t*(y[i]-x[i]) for i in range(2)])
  subject=out
 return _polygon_area(subject)/abs(normal[axis])

def _surface_materials(scene,o):
 if o['prefab']=='native':
  return sorted({str(p.get('texture_id') or '(no texture)') for p in lib.asset(o['asset_id'])['parts'] if 'ignoreRender' not in tags(wb.display(p.get('material',{}).get('property_hex','')))})
 return [str(o.get('texture_id') or '(basic color)')]

def surface_scale(scene,o):
 lib.register_scene_assets(scene);rows=[]
 if o['prefab']=='native':parts=[(p,vs,p['faces']) for p,vs,ns in lib.parts(o)]
 else:parts=[({},vs,fs) for name,vs,fs in e.geometries(o)]
 for part,vs,faces in parts:
  if 'ignoreRender' in tags(wb.display(part.get('material',{}).get('property_hex',''))):continue
  world_area=0;uv_area=0
  for f in faces:
   a,b,c=[vs[i] for i in f];cross=e.cross(e.sub(b,a),e.sub(c,a));world_area+=math.sqrt(e.dot(cross,cross))/2
   uv=part.get('uv');uv=[uv[i] for i in f] if uv and max(f)<len(uv) else (e.face_uv(vs,f) if o['prefab']!='native' else [])
   if uv:uv_area+=_polygon_area(uv)
  rows.append(dict(part=part.get('name','basic'),texture_id=part.get('texture_id',o.get('texture_id')),world_triangle_area=world_area,uv_triangle_area=uv_area,aggregate_units_per_uv=math.sqrt(world_area/uv_area) if uv_area>1e-10 else None,interpretation='面積加權整體比例；不是各方向伸展或貼圖視覺品質判定'))
 return rows

def seams(scene,ids,tolerance=.2):
 chosen=selected(scene,ids);tol=number(tolerance,'接縫容差',0,5);issues=[];narrow_tests=0
 if len(chosen)>128:raise ValueError('接縫檢查最多128件，請按區域縮小選取')
 lib.register_scene_assets(scene);surfaces={}
 for i,a in enumerate(chosen):
  lo,hi=bounds(a)
  for b in chosen[i+1:]:
   bl,bh=bounds(b);gaps=[max(0,lo[j]-bh[j],bl[j]-hi[j]) for j in range(3)];overlap=[min(hi[j],bh[j])-max(lo[j],bl[j]) for j in range(3)]
   if max(gaps)>tol:continue
   for o in [a,b]:
    if o['id'] not in surfaces:surfaces[o['id']]=[tri for oid,tri,flags in triangles(scene,'visible',[o['id']])]
   plane_hits=[]
   for ta in surfaces[a['id']]:
    na=e.cross(e.sub(ta[1],ta[0]),e.sub(ta[2],ta[0]));la=math.sqrt(e.dot(na,na))
    if la<1e-9:continue
    na=[v/la for v in na]
    for tb in surfaces[b['id']]:
     narrow_tests+=1
     if narrow_tests>200000:raise ValueError('接縫窄相檢查超過20萬面對，請縮小區域；未產出假通過')
     nb=e.cross(e.sub(tb[1],tb[0]),e.sub(tb[2],tb[0]));lb=math.sqrt(e.dot(nb,nb))
     if lb<1e-9 or abs(e.dot(na,nb)/lb)<.999999:continue
     distances=[abs(e.dot(na,e.sub(v,ta[0]))) for v in tb];gap=max(distances)
     if gap>max(tol,1e-7):continue
     area=_triangle_overlap(ta,tb,na)
     if area>1e-7:plane_hits.append(dict(plane_gap=gap,projected_overlap_world_area=area,kind='coplanar_surface_overlap' if gap<1e-5 else 'close_parallel_surface_overlap'))
   mats=[_surface_materials(scene,o) for o in [a,b]]
   issues.append(dict(objects=[a['id'],b['id']],aabb_gap=gaps,overlap=overlap,kind='overlap_candidate' if min(overlap)>tol else 'near_or_coplanar_candidate',texture_relation='same' if mats[0]==mats[1] else 'different',visible_texture_ids=mats,surface_scale=[surface_scale(scene,o) for o in [a,b]],narrowphase=dict(parallel_overlap_pairs=len(plane_hits),minimum_plane_gap=min((p['plane_gap'] for p in plane_hits),default=None),maximum_overlap_world_area=max((p['projected_overlap_world_area'] for p in plane_hits),default=0),samples=plane_hits[:16]),requires_game_review=True))
 return dict(candidates=issues,method='rotated_bbox_then_actual_triangle_parallel_overlap',triangle_pairs_tested=narrow_tests,does_not_prove_z_fighting_or_walkability=True,tolerance=tol,interpretation='共面重疊是幾何事實，但也可能是刻意的結構接合；材質不同不是自動判錯。卡人、陰影、貼圖接縫與可通行仍需目視及實機。')

def boundary(scene,margin=20,ids=None):
 floor=next(o for o in scene['objects'] if o['id']=='floor');lo,hi=bounds(floor);margin=number(margin,'邊界距離',0,500);items={};tested=0
 for oid,tri,flags in triangles(scene,'character',ids):
  tested+=1;n=e.cross(e.sub(tri[1],tri[0]),e.sub(tri[2],tri[0]));length=math.sqrt(e.dot(n,n))
  if length<1e-9:continue
  up=abs(n[1])/length;center=[sum(p[j] for p in tri)/3 for j in range(3)];edge=min(abs(center[0]-lo[0]),abs(center[0]-hi[0]),abs(center[2]-lo[2]),abs(center[2]-hi[2]))
  if edge<=margin and 1e-7<up<.99999:
   row=items.setdefault(oid,dict(object=oid,sloped_faces=0,max_slope_degrees=0,near_floor_boundary=True));row['sloped_faces']+=1;row['max_slope_degrees']=max(row['max_slope_degrees'],math.degrees(math.acos(min(1,up))))
 return dict(candidates=list(items.values()),triangles_tested=tested,warning='陡坡也可能斜坡跳；直壁亦不能僅靠此檢查保證不出界。',unseen_step_chains_and_native_jump_not_verified=True)
def mirror(scene,ids,axis='x',offset=0,duplicate=True):
 if axis not in ['x','z']:raise ValueError('鏡像軸需x或z')
 offset=number(offset,'鏡像中心');chosen=mutable(scene,ids);s=copy.deepcopy(scene);newids=[];axisidx=0 if axis=='x' else 2;lib.register_scene_assets(s)
 for old in chosen:
  o=copy.deepcopy(old);o['id']='mirror_'+uuid.uuid4().hex[:16] if duplicate else old['id'];o['position'][axisidx]=2*offset-o['position'][axisidx];o['rotation']=(-o.get('rotation',0))%360
  if o['prefab']=='native':
   a=copy.deepcopy(lib.asset(o['asset_id']));a['id']='M'+uuid.uuid4().hex[:20];a['mirrored_from']=o['asset_id'];a['animation_preview_disabled']='鏡像幾何未重建原生動畫層級，不套用原Frame'
   if 'source_center_offset' in a:a['source_center_offset'][axisidx]*=-1
   config=a.get('authoring',{})
   if config.get('kind')=='height_grid':
    n=config['segments'];old=config['heights'];config['heights']=[old[j*(n+1)+(n-i)] if axis=='x' else old[(n-j)*(n+1)+i] for j in range(n+1) for i in range(n+1)]
    config['base_center'][axisidx]*=-1
   for part in a['parts']:
    if 'native_center_offset' in part:part['native_center_offset'][axisidx]*=-1
    for vertex in part['vertices']:vertex[axisidx]=-vertex[axisidx]
    for normal in part.get('normals',[]):normal[axisidx]=-normal[axisidx]
    part['faces']=[list(reversed(face)) for face in part['faces']]
   s.setdefault('map_assets',{})[a['id']]=blob(a);o['asset_id']=a['id']
  elif o['prefab'] in ['box','wall','platform','ramp','stairs','spawn','reference']:
   if axis=='z':o['rotation']=(180-old.get('rotation',0))%360
  else:raise ValueError('此進階生成形狀尚不能安全鏡像，請改用組件與旋轉')
  if o.get('team') in ['red','blue']:o['team']='blue' if o['team']=='red' else 'red'
  if duplicate:s['objects'].append(o)
  else:s['objects']=[o if x['id']==old['id'] else x for x in s['objects']]
  newids.append(o['id'])
 e.validate(s,placement=False);return s,newids

def rotate_symmetry(scene,ids,center=None,duplicate=True):
 chosen=mutable(scene,ids);center=point(center or [0,0,0]);s=copy.deepcopy(scene);new=[]
 for original in chosen:
  o=copy.deepcopy(original);o['id']='symmetric_'+uuid.uuid4().hex[:16] if duplicate else o['id'];o['position'][0]=2*center[0]-o['position'][0];o['position'][2]=2*center[2]-o['position'][2];o['rotation']=(o.get('rotation',0)+180)%360
  if o.get('team') in ['red','blue']:o['team']='blue' if o['team']=='red' else 'red'
  if duplicate:s['objects'].append(o)
  else:s['objects']=[o if row['id']==original['id'] else row for row in s['objects']]
  new.append(o['id'])
 e.validate(s,placement=False);return s,new

def difference(before,after):
 a={o['id']:o for o in before['objects']};b={o['id']:o for o in after['objects']};changes=[]
 for key in a.keys()&b.keys():
  fields=[f for f in sorted(a[key].keys()|b[key].keys()) if a[key].get(f)!=b[key].get(f)]
  if fields:changes.append(dict(object=key,fields=fields,before={k:a[key].get(k) for k in fields},after={k:b[key].get(k) for k in fields}))
 assets=[]
 for k in sorted(before.get('map_assets',{}).keys()|after.get('map_assets',{}).keys()):
  x=before.get('map_assets',{}).get(k);y=after.get('map_assets',{}).get(k)
  if x!=y:assets.append(dict(id=k,before_sha=hashlib.sha256(str(x).encode()).hexdigest() if x else None,after_sha=hashlib.sha256(str(y).encode()).hexdigest() if y else None))
 return dict(added=sorted(b.keys()-a.keys()),removed=sorted(a.keys()-b.keys()),changed=sorted(changes,key=lambda x:x['object']),assets_changed=assets,metadata_changed=before.get('editor_design',{})!=after.get('editor_design',{}),installation_unchanged=before.get('installation')==after.get('installation'))
def execute(r,scene,bake):
 action=r['tool'];params=r.get('parameters',{});ids=r.get('ids',[]);points=r.get('points',[]);after=None;newids=ids
 if action=='route':report=route(points,params.get('speed',0),params.get('invincible',0))
 elif action=='sight':report=sight(scene,points[:2],params.get('mode','visible'),ids or None)
 elif action=='seams':report=seams(scene,ids,params.get('tolerance',.2))
 elif action=='boundary':report=boundary(scene,params.get('margin',20),ids or None)
 elif action=='mirror':after,newids=mirror(scene,ids,params.get('axis','x'),params.get('offset',0),params.get('duplicate',True));report=dict(changed=newids,original_assets_preserved=True)
 elif action=='rotate-symmetry':after,newids=rotate_symmetry(scene,ids,[params.get('center_x',0),0,params.get('center_z',0)],params.get('duplicate',True));report=dict(changed=newids,half_turn_degrees=180,original_assets_preserved=True)
 elif action=='difference':
  p=Path(params['other_path']);before,raw=load_project(p);report=difference(before,scene);report['source_sha256']=hashlib.sha256(raw).hexdigest()
 elif action=='bookmark':
  after=copy.deepcopy(scene);design=after.setdefault('editor_design',{});bookmarks=design.setdefault('bookmarks',[])
  if len(bookmarks)>=100:raise ValueError('最多100個問題書籤')
  item=dict(id='note_'+uuid.uuid4().hex[:12],name=str(params.get('name','問題位置'))[:80],note=str(params.get('note',''))[:1000],camera=r.get('camera',{}),object_ids=ids,points=[point(p) for p in points]);bookmarks.append(item);report=item
 elif action=='test-copy':
  if not points:raise ValueError('先加入一個測試出生點位置')
  after=copy.deepcopy(scene);after.pop('installation',None);p=point(points[0]);floor=next(o for o in scene['objects'] if o['id']=='floor')
  geoms=[(oid,tri,[[0,1,2]]) for oid,tri,flags in triangles(scene,'character')]
  if not floor.get('bounds_only'):geoms.extend(e.geometries(floor))
  ground=e.surface_y(geoms,p[0],p[2],p[1]+.2)
  if ground is None:raise ValueError('測試點下方沒有實際角色碰撞支撐；請選表面上方的位置')
  spawn=dict(id='test_spawn_'+uuid.uuid4().hex[:12],prefab='spawn',team='red',position=[p[0],ground+20,p[2]],size=[1,1,1],rotation=0)
  after['objects']=[o for o in after['objects'] if not (o['prefab']=='spawn' and o.get('team')=='red')]+[spawn];after.setdefault('editor_design',{})['test_only']=True
  e.validate(after,placement=True)
  from project_safety import save,app
  result=save(after,app()/'TestProjects/current-test-copy.bfmap.json');return dict(report=dict(test_copy=result,test_spawn=spawn,support_height=ground,original_unchanged=True,not_installed=True,native_spawn_clearance_not_verified=True),disclaimer=DISCLAIMER)
 else:raise ValueError('未知設計工具')
 result=dict(report=report,disclaimer=DISCLAIMER,source_scene_sha256=hashlib.sha256(payload(scene)).hexdigest(),source_facts='native geometry/attributes; scene units',inference='candidate issues and timing assumptions only',pending_test='native gameplay')
 if after is not None:
  result.update(bake(after,Path(r['work'])/'design-runtime'));result['changed_ids']=newids
 return result
