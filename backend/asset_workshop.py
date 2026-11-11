"""Private native edits and bounded procedural authoring. Original blobs stay intact."""
from pathlib import Path
import math,json,copy,uuid,hashlib,base64,io
import engine as e,native_library as lib,wb_codec as wb
from user_components import blob,capture,insert
from design_tools import mutable,selected,point,number,bounds,difference,DISCLAIMER
from project_safety import app,payload,load_project
from forest_kit import authored_material,normal

def identifier():return 'UEDIT_'+uuid.uuid4().hex[:20]
def texture(scene,tid):
 if not tid:return
 info=copy.deepcopy(lib.texture_info(tid));buf=io.BytesIO();lib.image(tid).save(buf,format='PNG');info.update(id=tid,png=base64.b64encode(buf.getvalue()).decode());scene.setdefault('map_textures',{})[tid]=info

def asset_of(scene,oid):
 o=next((x for x in scene['objects'] if x['id']==oid),None)
 if o is None or o.get('prefab')!='native':raise ValueError('請選取一件原生物件')
 lib.register_scene_assets(scene);return o,copy.deepcopy(lib.asset(o['asset_id']))
def install_asset(s,o,a,recenter=False):
 a['id']=identifier()
 if recenter:
  vertices=[v for p in a['parts'] for v in p['vertices']]
  if not vertices:raise ValueError('拆件結果沒有頂點')
  lo=[min(v[i] for v in vertices) for i in range(3)];hi=[max(v[i] for v in vertices) for i in range(3)];c=[(lo[i]+hi[i])/2 for i in range(3)];oldsize=a['size'];scale=[o['size'][i]/oldsize[i] if abs(oldsize[i])>1e-6 else 1 for i in range(3)];shift=lib.rotate([c[i]*scale[i] for i in range(3)],math.radians(o.get('rotation',0)))
  for p in a['parts']:
   p['vertices']=[[v[i]-c[i] for i in range(3)] for v in p['vertices']]
   if p.get('native_center_offset'):p['native_center_offset']=[p['native_center_offset'][i]-c[i] for i in range(3)]
  if 'original_bounds' in a:
   mid=[sum(a['original_bounds'][k][i] for k in range(2))/2 for i in range(3)];a['original_bounds']=[[mid[i]+lo[i] for i in range(3)],[mid[i]+hi[i] for i in range(3)]]
  a['source_center_offset']=[a.get('source_center_offset',[0,0,0])[i]-c[i] for i in range(3)];a['size']=[hi[i]-lo[i] for i in range(3)];o['size']=[a['size'][i]*scale[i] for i in range(3)];o['position']=[o['position'][i]+shift[i] for i in range(3)]
 s.setdefault('map_assets',{})[a['id']]=blob(a);o['asset_id']=a['id'];return a['id']
def info(scene,oid):
 o,a=asset_of(scene,oid);rows=[]
 for i,p in enumerate(a['parts']):
  rows.append(dict(index=i,name=p['name'],vertices=len(p['vertices']),triangles=len(p['faces']),texture_id=p.get('texture_id'),material_property=wb.display(p['material'].get('property_hex','')),material_sha256=hashlib.sha256(json.dumps(p['material'],sort_keys=True).encode()).hexdigest(),animation=p['material'].get('animation',{})))
 return dict(object=oid,asset_id=o['asset_id'],source=a.get('source',{}),asset_sha256=hashlib.sha256(blob(a).encode()).hexdigest(),parts=rows,static_geometry_only=True,controlled=any(oid in f.get('bindings',[]) for f in scene.get('native_features',[])))
def extract(scene,ids,indices):
 chosen=mutable(scene,ids)
 if len(chosen)!=1:raise ValueError('拆件一次選一件原生模型')
 s=copy.deepcopy(scene);o,a=asset_of(s,ids[0])
 if not isinstance(indices,list) or not indices or any(type(i) is not int or i<0 or i>=len(a['parts']) for i in indices):raise ValueError('分件索引無效')
 a['parts']=[copy.deepcopy(a['parts'][i]) for i in sorted(set(indices))];a['authoring_note']='Private static subset; original source blob retained';a['animation_preview_disabled']='靜態拆件需要重新綁定動畫，不能套用原完整模型Frame';install_asset(s,o,a,recenter=True);e.validate(s,placement=False);return s,ids

def static_animation_copy(scene,ids,confirmation):
 if confirmation!='STATIC_COPY':raise ValueError('請填STATIC_COPY明確同意建立靜態副本；原生動畫來源仍保留')
 mutable(scene,ids);s=copy.deepcopy(scene)
 for ident in ids:
  o,a=asset_of(s,ident);a['static_animation_source_asset']=o['asset_id'];a['static_animation_confirmed']=True;a['animation_preview_disabled']='使用者明確建立靜態副本，原生動畫資源仍留在工程，不套用來源Frame'
  for part in a['parts']:
   if 'animation' in part.get('material',{}):part['material']['animation']=dict(scale_bits=part['material']['animation'].get('scale_bits',0x3f800000),channels=[dict(count=0) for _ in range(6)])
  install_asset(s,o,a)
 e.validate(s,placement=False);return s,ids

def replace_material(scene,ids,tid,indices=None):
 mutable(scene,ids);s=copy.deepcopy(scene);lib.register_scene_assets(s);texture(s,tid)
 for o in s['objects']:
  if o['id'] not in ids:continue
  if o['prefab']=='native':
   a=copy.deepcopy(lib.asset(o['asset_id']))
   for i,p in enumerate(a['parts']):
    if indices is None or i in indices:p['texture_id']=tid
   install_asset(s,o,a)
  else:o['texture_id']=tid
 e.validate(s,placement=False);return s,ids

def generated(scene,label,vs,faces,tid,flags,metadata=None):
 if not vs or not faces or len(faces)>50000:raise ValueError('生成網格數量無效或過大')
 lo=[min(v[i] for v in vs) for i in range(3)];hi=[max(v[i] for v in vs) for i in range(3)];center=[(lo[i]+hi[i])/2 for i in range(3)];mat=authored_material();mat['property_hex']=wb.text('<property>'+flags+'</property>');part=dict(name='authored',vertices=[],normals=[],faces=[],uv=[],texture_id=tid or None,material=mat,material_values=[1,1,1,1,0,0,0,0,0,0,0])
 for face in faces:
  tri=[vs[i] for i in face];n=normal(*tri);start=len(part['vertices']);part['vertices'].extend([[p[j]-center[j] for j in range(3)] for p in tri]);part['faces'].append([start,start+1,start+2]);part['normals'].extend([n]*3);part['uv'].extend(e.face_uv(vs,face))
 a=dict(id=identifier(),label=label,family='自製元件',category='terrain',size=[max(.001,hi[i]-lo[i]) for i in range(3)],source_center_offset=[0,0,0],surface_property_hex='',source=dict(authoring='MapBuilder1.1',mesh=label,portable=True),unresolved_textures=[],parts=[part],authoring=metadata or {})
 scene.setdefault('map_assets',{})[a['id']]=blob(a);texture(scene,tid);o=dict(id='authored_'+uuid.uuid4().hex[:16],prefab='native',asset_id=a['id'],position=center,size=a['size'],rotation=0);scene['objects'].append(o);return o

def collision(scene,ids,size,offset,disable_original=True,shape="box",rotation=0):
 chosen=mutable(scene,ids)
 if len(chosen)!=1:raise ValueError('碰撞工具一次選一件可視物件')
 size=[number(v,'碰撞尺寸',1,10000) for v in size];offset=point(offset);s=copy.deepcopy(scene);o=next(x for x in s['objects'] if x['id']==ids[0])
 if o['prefab']!='native':raise ValueError('先使用原生物件；基本積木本身就是碰撞形狀')
 if disable_original:
  a=copy.deepcopy(lib.asset(o['asset_id']))
  for p in a['parts']:
   raw=wb.display(p['material'].get('property_hex',''))
   if 'ignoreCollision' not in raw:raw=raw.replace('</property>','<ignoreCollision/></property>') if '</property>' in raw else '<property>'+raw+'<ignoreCollision/></property>'
   p['material']['property_hex']=wb.text(raw)
  install_asset(s,o,a)
 if shape not in ['box','ramp']:raise ValueError('碰撞形狀只接受box或ramp')
 pose=dict(id='proxy',prefab=shape,position=[o['position'][i]+offset[i] for i in range(3)],size=size,rotation=number(rotation,'碰撞旋轉',-3600,3600));geometry=e.geometries(pose)
 vs=[];fs=[]
 for _,pv,pf in geometry:
  start=len(vs);vs.extend(pv);fs.extend([[i+start for i in face] for face in pf])
 c=generated(s,'CollisionProxy',vs,fs,None,'<ground/><ignoreRender/><ignoreBullet/>',dict(collision_proxy_for=o['id'],visual_not_modified=True,shape=shape));e.validate(s,placement=False);return s,[o['id'],c['id']]

def ribbon(scene,points,width=40,thickness=2,tid='',water=False,uv_scale=30):
 if not isinstance(points,list) or not 2<=len(points)<=128:raise ValueError('帶狀建模需2–128點')
 points=[point(p) for p in points];width=number(width,'寬度',1,1000);thickness=number(thickness,'厚度',.1,500);uv_scale=number(uv_scale,'紋理原生單位/格',.1,10000);normals=[]
 for a,b in zip(points,points[1:]):
  dx=b[0]-a[0];dz=b[2]-a[2];n=math.hypot(dx,dz)
  if n<.1:raise ValueError('連續路徑點XZ太近')
  normals.append([-dz/n,dx/n])
 vs=[]
 for i,p in enumerate(points):
  n=normals[0] if i==0 else normals[-1] if i==len(points)-1 else [normals[i-1][j]+normals[i][j] for j in range(2)];length=math.hypot(*n)
  if length<.1:raise ValueError('路徑急回頭，請增加過渡點')
  n=[x/length for x in n];den=sum(n[j]*normals[min(i,len(normals)-1)][j] for j in range(2))
  if den<.5:raise ValueError('轉角過尖，拒絕生成交疊尖刺')
  half=width/(2*den);left=[p[0]+n[0]*half,p[1],p[2]+n[1]*half];right=[p[0]-n[0]*half,p[1],p[2]-n[1]*half];vs.extend([left,right,[left[0],p[1]-thickness,left[2]],[right[0],p[1]-thickness,right[2]]])
 fs=[]
 for i in range(len(points)-1):
  a=i*4;b=a+4
  fs.extend([(a,b,b+1),(a,b+1,a+1),(a+2,a+3,b+3),(a+2,b+3,b+2),(a+2,b+2,b),(a+2,b,a),(a+3,a+1,b+1),(a+3,b+1,b+3)])
 last=(len(points)-1)*4;fs.extend([(2,0,1),(2,1,3),(last+2,last+3,last+1),(last+2,last+1,last)])
 s=copy.deepcopy(scene);flags='<groundAttributeWater/><ignoreCollision/><ignoreBullet/><twosided/>' if water else '<ground/><road/>';o=generated(s,'RiverRibbon' if water else 'RoadRibbon',vs,fs,tid,flags,dict(kind='ribbon',points=points,width=width,thickness=thickness,water=water,uv_scale=uv_scale,texture_id=tid))
 lib.register_scene_assets(s);asset=copy.deepcopy(lib.asset(o['asset_id']));distance=[0]
 for a,b in zip(points,points[1:]):distance.append(distance[-1]+math.dist(a,b))
 uv=[]
 for face in fs:
  side=all(i%4 in [0,2] for i in face) or all(i%4 in [1,3] for i in face)
  end=len({i//4 for i in face})==1
  for i in face:
   station=i//4;corner=i%4
   if side:uv.append([distance[station]/uv_scale,(thickness if corner>=2 else 0)/uv_scale])
   elif end:uv.append([(width if corner%2 else 0)/uv_scale,(thickness if corner>=2 else 0)/uv_scale])
   else:uv.append([(width if corner%2 else 0)/uv_scale,distance[station]/uv_scale])
 asset['parts'][0]['uv']=uv;s['map_assets'][asset['id']]=blob(asset);e.validate(s,placement=False);return s,[o['id']]

def array(scene,ids,rows=1,columns=2,dx=50,dz=50,rotation_step=0):
 chosen=mutable(scene,ids);rows=number(rows,'列數',1,32);columns=number(columns,'欄數',1,32)
 if rows!=int(rows) or columns!=int(columns):raise ValueError('陣列列／欄數需整數')
 rows=int(rows);columns=int(columns);dx=number(dx,'X間距');dz=number(dz,'Z間距');rotation_step=number(rotation_step,'旋轉間距',-360,360)
 if rows*columns*len(chosen)>1000:raise ValueError('一次陣列最多1000物件')
 s=copy.deepcopy(scene);new=[]
 for row in range(rows):
  for col in range(columns):
   if row==col==0:continue
   for original in chosen:
    o=copy.deepcopy(original);o['id']='array_'+uuid.uuid4().hex[:16];o['position'][0]+=col*dx;o['position'][2]+=row*dz;o['rotation']=(o.get('rotation',0)+(row*columns+col)*rotation_step)%360;s['objects'].append(o);new.append(o['id'])
 e.validate(s,placement=False);return s,new

def arc_array(scene,ids,count=6,radius=100,start=0,sweep=180,center=None,follow=True):
 chosen=mutable(scene,ids);count=number(count,'弧線組數',1,1000)
 if count!=int(count) or count*len(chosen)>1000:raise ValueError('弧線陣列需整數且最多新增1000件')
 count=int(count);radius=number(radius,'半徑',.1,50000);start=number(start,'起始角',-3600,3600);sweep=number(sweep,'弧度',-360,360);center=point(center or [0,0,0]);bb=[bounds(o) for o in chosen];origin=[(min(b[0][j] for b in bb)+max(b[1][j] for b in bb))/2 for j in range(3)];s=copy.deepcopy(scene);new=[]
 for i in range(count):
  degrees=start+(sweep*i/(count-1) if count>1 else 0);angle=math.radians(degrees);target=[center[0]+radius*math.cos(angle),center[1],center[2]+radius*math.sin(angle)]
  for original in chosen:
   o=copy.deepcopy(original);o['id']='arc_'+uuid.uuid4().hex[:16];local=[original['position'][j]-origin[j] for j in range(3)];local=lib.rotate(local,-angle) if follow else local;o['position']=[target[j]+local[j] for j in range(3)];o['rotation']=(original.get('rotation',0)-degrees if follow else original.get('rotation',0))%360;s['objects'].append(o);new.append(o['id'])
 e.validate(s,placement=False);return s,new

def array_plan(scene,ids,p,arc=False,center=None):
 params={k:v for k,v in p.items() if k not in ['token','preview_only']};token=hashlib.sha256(payload(scene)+json.dumps([ids,params,arc,center],sort_keys=True,allow_nan=False).encode()).hexdigest()
 apply=not p.get('preview_only',True)
 if apply and p.get('token')!=token:raise ValueError('陣列工程、範圍或參數改變；請先重新預覽並確認token')
 if arc:candidate,new=arc_array(scene,ids,p.get('count',6),p.get('radius',100),p.get('start',0),p.get('sweep',180),center,p.get('follow',True))
 else:candidate,new=array(scene,ids,p.get('rows',1),p.get('columns',2),p.get('dx',50),p.get('dz',50),p.get('rotation_step',0))
 return candidate,new,dict(token=token,applied=apply,new_objects=len(new),transform_preview=[dict(position=o['position'],rotation=o.get('rotation',0),size=o['size']) for o in candidate['objects'] if o['id'] in new],preview_kind='數值位置／方向預覽，套用後可一次復原；不是遊戲可玩性證明')

def material_usage(scene,tid):
 lib.register_scene_assets(scene);rows=[]
 for o in scene['objects']:
  if o['prefab']=='native':
   indices=[i for i,p in enumerate(lib.asset(o['asset_id'])['parts']) if p.get('texture_id')==tid]
   if indices:rows.append(dict(object=o['id'],part_indices=indices))
  elif o.get('texture_id')==tid:rows.append(dict(object=o['id'],part_indices=[]))
 return dict(texture_id=tid,instances=rows,count=len(rows),source_sha256=hashlib.sha256(json.dumps(lib.texture_info(tid),sort_keys=True).encode()).hexdigest() if tid else None,scene_unchanged=True)

def ribbon_update(scene,ids,points,width=40,thickness=2,tid='',water=False,uv_scale=30):
 mutable(scene,ids)
 if len(ids)!=1:raise ValueError('只選一件本版帶狀道路／河道')
 o,a=asset_of(scene,ids[0])
 if a.get('authoring',{}).get('kind')!='ribbon':raise ValueError('選取不是本版生成的道路／河道')
 s,new=ribbon(scene,points,width,thickness,tid,water,uv_scale);replacement=next(x for x in s['objects'] if x['id']==new[0]);replacement['id']=ids[0];s['objects']=[replacement if x['id']==ids[0] else x for x in s['objects'][:-1]];e.validate(s,placement=False);return s,ids

def merge(scene,path,source_ids=None,offset=None):
 p=Path(path);other,raw=load_project(p);lib.register_scene_assets(other);ids=source_ids or [o['id'] for o in other['objects'] if o['id']!='floor' and o['prefab'] not in ['spawn','reference']];chosen=mutable(other,ids);s=copy.deepcopy(scene);new=[];offset=point(offset or [0,0,0])
 # Capture dependencies per bounded chunk; namespace collisions via tested component insertion.
 for first in range(0,len(chosen),128):
  chunk=chosen[first:first+128];c=capture(other,[o['id'] for o in chunk],'Merged region');bb=[bounds(o) for o in chunk];lo=[min(x[0][j] for x in bb) for j in range(3)];hi=[max(x[1][j] for x in bb) for j in range(3)];anchor=[(lo[0]+hi[0])/2+offset[0],lo[1]+offset[1],(lo[2]+hi[2])/2+offset[2]];s,added=insert(s,c,anchor);new.extend(added)
 s.setdefault('editor_design',{}).setdefault('merge_history',[]).append(dict(source=p.name,source_sha256=e.sha(p),objects=len(new)));s['editor_design']['merge_history']=s['editor_design']['merge_history'][-20:];e.validate(s,placement=False);return s,new

def merge_preview(scene,path,source_ids=None,offset=None,token=None,apply=False):
 p=Path(path);other,raw=load_project(p);offset=point(offset or [0,0,0]);ids=source_ids or [o['id'] for o in other['objects'] if o['id']!='floor' and o['prefab'] not in ['spawn','reference']]
 fingerprint=hashlib.sha256(payload(scene)+raw+json.dumps([ids,offset],sort_keys=True).encode()).hexdigest()
 if apply and token!=fingerprint:raise ValueError('合併來源、目標或參數已變更；請重新預覽確認')
 candidate,new=merge(scene,p,ids,offset)
 conflicts=dict(object_ids=sorted(set(ids)&{o['id'] for o in scene['objects']}),assets=[i for i in other.get('map_assets',{}) if i in scene.get('map_assets',{}) and other['map_assets'][i]!=scene['map_assets'][i]],textures=[i for i in other.get('map_textures',{}) if i in scene.get('map_textures',{}) and other['map_textures'][i]!=scene['map_textures'][i]])
 return candidate,new,dict(token=fingerprint,applied=apply,source_sha256=hashlib.sha256(raw).hexdigest(),objects=len(new),conflicts=conflicts,policy='所有實例使用新ID；相同素材重用，不同內容私有改名；不覆寫既有資料。先預覽後明確確認，控制器不得拆散。',difference=difference(scene,candidate))

def batch(scene,scope,operations,token=None,apply=False):
 mutable(scene,scope)
 if not isinstance(operations,list) or not 1<=len(operations)<=128:raise ValueError('批次需1–128項資料操作')
 fingerprint=hashlib.sha256(payload(scene)+json.dumps([scope,operations],sort_keys=True,allow_nan=False).encode()).hexdigest()
 if apply and token!=fingerprint:raise ValueError('工程或批次已變更；請重新預覽，不可沿用舊授權')
 s=copy.deepcopy(scene)
 for op in operations:
  if not isinstance(op,dict) or set(op)-{'action','ids','delta','degrees','texture_id'}:raise ValueError('批次含未知欄位；不執行程式碼或檔案操作')
  ids=op.get('ids',[])
  if not ids or not set(ids)<=set(scope):raise ValueError('批次超出使用者選取範圍')
  chosen=mutable(s,ids);action=op.get('action')
  if action=='move':
   delta=point(op.get('delta',[]))
   for o in chosen:o['position']=[o['position'][j]+delta[j] for j in range(3)]
  elif action=='rotate':
   angle=number(op.get('degrees'),'角度',-3600,3600)
   for o in chosen:o['rotation']=(o.get('rotation',0)+angle)%360
  elif action=='delete':s['objects']=[o for o in s['objects'] if o['id'] not in ids]
  elif action=='texture':s,_=replace_material(s,ids,str(op.get('texture_id','')))
  else:raise ValueError('批次只允許move/rotate/delete/texture')
 e.validate(s,placement=False);return s,dict(token=fingerprint,difference=difference(scene,s),applied=apply)

def reviews(scene,ids,verdict=None,note=''):
 if len(ids)!=1:raise ValueError('一次記錄一個物件的可用性')
 row=info(scene,ids[0]);root=app()/'AssetReviews';root.mkdir(exist_ok=True);p=root/(hashlib.sha256(row['asset_id'].encode()).hexdigest()+'.json')
 if verdict is not None:
  if verdict not in ['unknown','usable','problem']:raise ValueError('審查狀態需unknown/usable/problem')
  e.save_json(p,dict(asset_id=row['asset_id'],asset_sha256=row['asset_sha256'],verdict=verdict,note=str(note)[:2000],native_game_verified=False))
 record=json.loads(p.read_bytes()) if p.exists() else dict(verdict='unknown');record['source_changed']=record.get('asset_sha256') not in [None,row['asset_sha256']];return record

def terrain_mesh(config):
 w=config['width'];d=config['depth'];n=config['segments'];heights=config['heights'];thick=config['thickness'];vs=[]
 for j in range(n+1):
  for i in range(n+1):vs.append([-w/2+w*i/n,heights[j*(n+1)+i],-d/2+d*j/n])
 count=len(vs);vs.extend([[v[0],-thick,v[2]] for v in vs]);faces=[]
 for j in range(n):
  for i in range(n):
   a=j*(n+1)+i;b=a+1;c=a+n+1;faces.extend([(a,c,c+1),(a,c+1,b),(a+count,b+count,c+1+count),(a+count,c+1+count,c+count)])
 ring=list(range(n+1))+[j*(n+1)+n for j in range(1,n+1)]+[n*(n+1)+i for i in range(n-1,-1,-1)]+[j*(n+1) for j in range(n-1,0,-1)]
 for a,b in zip(ring,ring[1:]+ring[:1]):faces.extend([(a,b,b+count),(a,b+count,a+count)])
 return vs,faces

def terrain(scene,width=200,depth=200,segments=12,thickness=20,tid='',anchor=None):
 w=number(width,'地形寬度',10,2000);d=number(depth,'地形長度',10,2000);n=number(segments,'格數',2,32)
 if n!=int(n):raise ValueError('格數需整數')
 n=int(n);thickness=number(thickness,'地形厚度',1,500);config=dict(kind='height_grid',width=w,depth=d,segments=n,thickness=thickness,heights=[0]*((n+1)**2),texture_id=tid);vs,faces=terrain_mesh(config);s=copy.deepcopy(scene);o=generated(s,'HeightGrid',vs,faces,tid,'<ground/>',config)
 config['base_center']=list(o['position']);lib.register_scene_assets(s);a=copy.deepcopy(lib.asset(o['asset_id']));a['authoring']=config;install_asset(s,o,a)
 anchor=point(anchor or [0,0,0]);o['position']=[o['position'][i]+anchor[i] for i in range(3)];e.validate(s,placement=False);return s,[o['id']]

def sculpt(scene,ids,center,radius=40,amount=5,mode='raise',pin_edges=True,protect_buildings=True):
 mutable(scene,ids)
 if len(ids)!=1:raise ValueError('一次塑形一塊本版高度網格')
 o,a=asset_of(scene,ids[0]);cfg=copy.deepcopy(a.get('authoring',{}))
 if cfg.get('kind')!='height_grid':raise ValueError('只塑形本版高度網格；不猜測原生模型拓樸')
 if mode not in ['raise','lower','smooth']:raise ValueError('筆刷模式為raise/lower/smooth')
 center=point(center);radius=number(radius,'筆刷半徑',1,1000);amount=number(amount,'筆刷強度',0,100);scale=[o['size'][i]/a['size'][i] if abs(a['size'][i])>1e-6 else 1 for i in range(3)];oldcenter=cfg['base_center'];rotation=math.radians(o.get('rotation',0));p=lib.rotate([center[i]-o['position'][i] for i in range(3)],-rotation);p=[p[i]/scale[i]+oldcenter[i] for i in range(3)];n=cfg['segments'];old=list(cfg['heights']);new=list(old);changed=0;protected=0
 for j in range(n+1):
  for i in range(n+1):
   if pin_edges and (i in [0,n] or j in [0,n]):continue
   index=j*(n+1)+i;x=-cfg['width']/2+cfg['width']*i/n;z=-cfg['depth']/2+cfg['depth']*j/n;distance=math.hypot(x-p[0],z-p[2])
   if distance>radius:continue
   world=lib.rotate([(x-oldcenter[0])*scale[0],0,(z-oldcenter[2])*scale[2]],rotation);wx=o['position'][0]+world[0];wz=o['position'][2]+world[2]
   if protect_buildings and any(other['id'] not in [o['id'],'floor'] and other['prefab'] not in ['spawn','reference'] and bounds(other)[0][0]-2<=wx<=bounds(other)[1][0]+2 and bounds(other)[0][2]-2<=wz<=bounds(other)[1][2]+2 for other in scene['objects']):protected+=1;continue
   weight=(1-distance/radius)**2
   if mode=='smooth':
    neighbors=[old[y*(n+1)+x] for y,x in [(j-1,i),(j+1,i),(j,i-1),(j,i+1)] if 0<=y<=n and 0<=x<=n];value=old[index]+(sum(neighbors)/len(neighbors)-old[index])*min(1,amount/10)*weight
   else:value=old[index]+amount*weight*(1 if mode=='raise' else -1)
   new[index]=max(-cfg['thickness']+.5,value);changed+=new[index]!=old[index]
 if not changed:raise ValueError('筆刷未改變任何頂點；可能在網格外、固定邊緣或受保護建築下方')
 cfg['heights']=new;s=copy.deepcopy(scene);original=next(x for x in s['objects'] if x['id']==o['id']);vs,faces=terrain_mesh(cfg);temporary=generated(s,'HeightGrid',vs,faces,cfg.get('texture_id',''),'<ground/>',cfg);lib.register_scene_assets(s);na=copy.deepcopy(lib.asset(temporary['asset_id']));newcenter=list(temporary['position']);cfg['base_center']=newcenter;na['authoring']=cfg;s['map_assets'][na['id']]=blob(na)
 shift=lib.rotate([(newcenter[i]-oldcenter[i])*scale[i] for i in range(3)],rotation);original['position']=[o['position'][i]+shift[i] for i in range(3)];original['size']=[na['size'][i]*scale[i] for i in range(3)];original['asset_id']=na['id'];s['objects'].remove(temporary);e.validate(s,placement=False);return s,ids,dict(changed_vertices=changed,protected_vertices=protected,pinned_edges=pin_edges,other_objects_unchanged=True)

def lightmap_contrast(scene,ids,strength=1.0):
 mutable(scene,ids);strength=number(strength,'暗部對比',.1,4);s=copy.deepcopy(scene);count=0
 from PIL import Image
 for o in s['objects']:
  if o['id'] not in ids or o['prefab']!='native':continue
  a=copy.deepcopy(lib.asset(o['asset_id']));changed=False
  for p in a['parts']:
   lm=p.get('baked_lightmap')
   if not lm:continue
   old=lm['texture_id'];im=lib.image(old).copy();r,g,b,alpha=im.split();table=[round(max(0,min(255,255-(255-v)*strength))) for v in range(256)];im=Image.merge('RGBA',(r.point(table),g.point(table),b.point(table),alpha));buf=io.BytesIO();im.save(buf,format='PNG');tid='ULM'+hashlib.sha256(buf.getvalue()).hexdigest()[:20];info=copy.deepcopy(lib.texture_info(old));info.update(id=tid,png=base64.b64encode(buf.getvalue()).decode());s.setdefault('map_textures',{})[tid]=info;lm['texture_id']=tid;changed=True;count+=1
  if changed:install_asset(s,o,a)
 if not count:raise ValueError('選取沒有可辨識的baked_lightmap；不假造原生烘焙圖')
 e.validate(s,placement=False);return s,ids,dict(changed_lightmaps=count,uv1_and_geometry_unchanged=True,white255_unchanged=True,requires_native_export_roundtrip=True)

def execute(r,scene,bake):
 tool=r['tool'];p=r.get('parameters',{});ids=r.get('ids',[]);after=None;new=ids
 indices=p.get('part_indices','')
 if isinstance(indices,str):
  try:indices=[int(x.strip()) for x in indices.split(',') if x.strip()]
  except ValueError:raise ValueError('分件索引請用逗號分隔整數')
 if tool=='terrain':after,new=terrain(scene,p.get('width',200),p.get('depth',200),p.get('segments',12),p.get('thickness',20),str(p.get('texture_id','')),(r.get('points') or [[0,0,0]])[0]);report=dict(kind='closed_height_grid')
 elif tool=='sculpt':after,new,report=sculpt(scene,ids,(r.get('points') or [[0,0,0]])[0],p.get('radius',40),p.get('amount',5),p.get('mode','raise'),p.get('pin_edges',True),p.get('protect_buildings',True))
 elif tool=='lightmap':after,new,report=lightmap_contrast(scene,ids,p.get('strength',1))
 elif tool=='asset-info':report=info(scene,ids[0]) if ids else dict(error='先選一件原生物件')
 elif tool=='static-animation-copy':after,new=static_animation_copy(scene,ids,p.get('confirmation',''));report=dict(explicit_static_conversion=True,original_source_blob_retained=True,native_animation_no_longer_claimed=True)
 elif tool=='extract':after,new=extract(scene,ids,indices);report=dict(static_subset=True,original_blob_preserved=True)
 elif tool=='material':after,new=replace_material(scene,ids,str(p.get('texture_id','')),indices or None);report=dict(uv_and_native_flags_unchanged=True)
 elif tool=='collision':after,new=collision(scene,ids,[p.get('width',20),p.get('height',20),p.get('depth',20)],[p.get('offset_x',0),p.get('offset_y',0),p.get('offset_z',0)],p.get('disable_original',True),str(p.get('shape','box')),p.get('rotation',0));report=dict(visual_geometry_unchanged=True,independent_character_proxy=True,bullet_behavior_not_changed=True)
 elif tool=='ribbon':after,new=ribbon(scene,r.get('points',[]),p.get('width',40),p.get('thickness',2),str(p.get('texture_id','')),p.get('water',False),p.get('uv_scale',30));report=dict(connected_closed_mesh=True,original_route_not_changed=True)
 elif tool=='material-usage':report=material_usage(scene,str(p.get('texture_id','')))
 elif tool in ['arc-array','array']:
  candidate,added,report=array_plan(scene,ids,p,tool=='arc-array',(r.get('points') or [[0,0,0]])[0] if tool=='arc-array' else None)
  if report['applied']:after=candidate;new=added
 elif tool=='ribbon-update':after,new=ribbon_update(scene,ids,r.get('points',[]),p.get('width',40),p.get('thickness',2),str(p.get('texture_id','')),p.get('water',False),p.get('uv_scale',30));report=dict(updated_ids=new,original_source_blob_retained=True)
 elif tool in ['merge-preview','merge']:
  source_ids=[x.strip() for x in str(p.get('source_ids','')).split(',') if x.strip()] or None
  candidate,added,report=merge_preview(scene,p['other_path'],source_ids,[p.get('dx',0),p.get('dy',0),p.get('dz',0)],p.get('token'),tool=='merge')
  if tool=='merge':after=candidate;new=added
 elif tool in ['batch-preview','batch-apply']:
  operations=json.loads(p.get('operations','[]'));candidate,report=batch(scene,ids,operations,p.get('token'),tool=='batch-apply')
  if tool=='batch-apply':after=candidate;new=[o['id'] for o in after['objects'] if o['id'] in ids]
 elif tool=='review':report=reviews(scene,ids,str(p.get('verdict','unknown')),p.get('note',''))
 elif tool=='review-read':report=reviews(scene,ids)
 else:raise ValueError('未知原生工作台操作')
 result=dict(report=report,disclaimer=DISCLAIMER)
 if after is not None:result.update(bake(after,Path(r['work'])/'workshop-runtime'));result['changed_ids']=new
 return result
