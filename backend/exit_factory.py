"""Default alpha14 wall factory: four independent native-derived pieces per exit."""
import copy,math,json,gzip,base64,hashlib,uuid
from pathlib import Path
def dot(a,b):return sum(x*y for x,y in zip(a,b))

def cross(a,b):return [a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]]

def selected_wall(part,centre):
 world=[[v[j]+centre[j] for j in range(3)] for v in part['vertices']];clusters={}
 for face in part['faces']:
  a,b,c=[world[i] for i in face];n=cross([b[j]-a[j] for j in range(3)],[c[j]-a[j] for j in range(3)]);area=math.sqrt(dot(n,n))
  if area<1e-9:continue
  n=[v/area for v in n]
  if abs(n[1])>.01:continue
  key=tuple(round(x,3) for x in n)+ (round(dot(n,a),2),)
  group=clusters.setdefault(key,dict(faces=[],area=0,normal=n));group['faces'].append(face);group['area']+=area
 group=max(clusters.values(),key=lambda g:g['area']);n=group['normal'];t=[n[2],0,-n[0]]
 indices=sorted({i for f in group['faces'] for i in f});u=[dot(world[i],t) for i in indices]
 return world,group['faces'],t,min(u),max(u)

def fit_visible(template,box,axis,base_y,source_y):
 part=copy.deepcopy(template['asset']['parts'][0]);a=template['asset'];centre=[sum(a['original_bounds'][k][j] for k in [0,1])/2 for j in range(3)]
 world,faces,t,u0,u1=selected_wall(part,centre);tangent=2 if axis==0 else 0;width=box['size'][tangent];normal=[1.,0,0] if axis==0 else [0,0,1.]
 ids=sorted({i for f in faces for i in f});mapping={i:j for j,i in enumerate(ids)};vertices=[];uv=[]
 for i in ids:
  v=list(box['position']);v[axis]=box['position'][axis];v[tangent]=box['position'][tangent]+((dot(world[i],t)-u0)/(u1-u0)-.5)*width;v[1]=base_y+world[i][1]-source_y
  vertices.append(v);uv.append(part['uv'][i])
 fs=[]
 for face in faces:
  f=[mapping[i] for i in face];aa,bb,cc=[vertices[i] for i in f];n=cross([bb[j]-aa[j] for j in range(3)],[cc[j]-aa[j] for j in range(3)])
  if dot(n,normal)<0:f=[f[0],f[2],f[1]]
  fs.append(f)
 n=len(vertices);vs2=copy.deepcopy(vertices);uv2=copy.deepcopy(uv)
 part.update(vertices=vertices+vs2,faces=fs+[[f[0]+n,f[2]+n,f[1]+n] for f in fs],uv=uv+uv2,normals=[normal]*n+[[-v for v in normal]]*n)
 return part

def hidden_cap(template,box,axis,base_y,body_height):
 part=copy.deepcopy(template['asset']['parts'][0]);lo=base_y+body_height;hi=box['position'][1]+box['size'][1]/2
 assert hi>lo
 size=list(box['size']);size[1]=hi-lo;centre=list(box['position']);centre[1]=(lo+hi)/2
 verts=[];faces=[];uv=[];normals=[]
 for k,sign in [(0,-1),(0,1),(1,-1),(1,1),(2,-1),(2,1)]:
  axes=[a for a in range(3) if a!=k];v=[]
  for u,w in [(-1,-1),(1,-1),(1,1),(-1,1)]:
   q=list(centre);q[k]+=sign*size[k]/2;q[axes[0]]+=u*size[axes[0]]/2;q[axes[1]]+=w*size[axes[1]]/2;v.append(q)
  cr=cross([v[1][a]-v[0][a] for a in range(3)],[v[2][a]-v[0][a] for a in range(3)])
  if cr[k]*sign<0:v.reverse()
  n=[0.,0.,0.];n[k]=float(sign);start=len(verts);verts.extend(v);normals.extend([n]*4);uv.extend([[0,0],[1,0],[1,1],[0,1]]);faces.extend([[start,start+1,start+2],[start,start+2,start+3]])
 part.update(vertices=verts,faces=faces,uv=uv,normals=normals)
 return part


def create_exit(scene,team='red',anchor=None,width=80,height=42,axis=0):
 import engine as e,per_exit_walls as gates,native_features as nf,map_presentation as mp
 if team not in ('red','blue') or axis not in (0,2) or not 10<=width<=1000 or not 34<=height<=200:raise ValueError('出口寬10～1000、高34～200，法線方向限X/Z')
 axis=int(axis)
 if any(o.get('runtime_role')=='native_team_start_boundary' for o in scene['objects']):raise ValueError('舊整圈重生牆不可與新型混用；請先保留備份並換成逐出口四件')
 s=copy.deepcopy(scene);s.setdefault('native_feature_schema',1);s.setdefault('native_features',[]);s.setdefault('map_assets',{});s.setdefault('map_textures',{})
 bundle=json.loads(gzip.decompress((e.ASSETS/'native_exit_source.json.gz').read_bytes()));imports=bundle['imports'];s['map_textures'].update(bundle['textures'])
 anchor=list(anchor or [0,0,0]);token=uuid.uuid4().hex[:12];gid='NF_G14_'+token;ids=[]
 box=dict(position=[anchor[0],anchor[1]+height/2,anchor[2]],size=[width,height,8] if axis==2 else [8,height,width])
 for component,native_name in enumerate(['ani_teamready00','ani_teamready01','ani_teamready07','ani_teamready05']):
  ident='gate_'+token+'_'+str(component);payload={}
  for layer in ['track','track_ani']:
   refs=[imports[layer+'/'+n]['asset'] for n in ['ani_teamready00','ani_teamready01','ani_teamready07']];source_y=min(a['original_bounds'][0][1] for a in refs);body_height=max(a['original_bounds'][1][1] for a in refs)-source_y
   t=imports[layer+'/'+native_name];part=hidden_cap(t,box,axis,anchor[1],body_height) if component==3 else fit_visible(t,box,axis,anchor[1],source_y)
   payload[layer]=dict(part=part,record=copy.deepcopy(t['record']),record_sha256=hashlib.sha256(json.dumps(t['record'],sort_keys=True).encode()).hexdigest())
  vs=payload['track']['part']['vertices'];lo=[min(v[k] for v in vs) for k in range(3)];hi=[max(v[k] for v in vs) for k in range(3)];centre=[(a+b)/2 for a,b in zip(lo,hi)];size=[max(.001,b-a) for a,b in zip(lo,hi)]
  for item in payload.values():item['part']['vertices']=[[v[k]-centre[k] for k in range(3)] for v in item['part']['vertices']]
  a=copy.deepcopy(imports['track/'+native_name]['asset']);a.pop('id',None);a.update(size=size,parts=[copy.deepcopy(payload['track']['part'])],source_center_offset=[0,0,0],label='逐出口原生四件｜'+('不可視上封' if component==3 else '可視'+str(component+1)),family='基本物件')
  if component==3:a['parts'][0]['material']['state_words'][0]=1
  a['per_exit']=dict(schema=gates.SCHEMA,group=gid,output_name='ani_teamready_'+token+'_'+str(component),invisible=component==3,layers=payload,native_source_layers=bundle['source_layers'],hidden_draw_policy='alpha0-native-srcalpha-invsrcalpha-v18' if component==3 else None)
  aid='U'+hashlib.sha256(json.dumps(a,sort_keys=True).encode()).hexdigest()[:20];a['id']=aid;s['map_assets'][aid]=base64.b64encode(gzip.compress(json.dumps(a,ensure_ascii=False,separators=(',',':')).encode(),mtime=0)).decode()
  s['objects'].append(dict(id=ident,prefab='native',asset_id=aid,position=centre,size=size,rotation=0,runtime_role=gates.ROLE,runtime_team=team,gate_group=gid));ids.append(ident)
 group=dict(id=gid,team=team,level='custom',bindings=ids,normal_axis=axis,centre=box['position'],width=width,thickness=8,base_y=anchor[1],top_y=anchor[1]+height,native_visible_height=body_height)
 f=dict(id=gid,kind='start_barrier',enabled=True,label='逐出口重生牆（3可視＋1不可視）',source_profile=gates.SCHEMA,position=box['position'],rotation=0,scale=1,team=team,bindings=ids,base_transforms={o['id']:{k:o[k] for k in ['position','size','rotation']} for o in s['objects'] if o['id'] in ids},profile=group,runtime_verified=False)
 s['native_features'].append(f);cfg=s.setdefault('start_barrier_profile',dict(schema=gates.SCHEMA,groups=[],source_map='rel_Village01_Byway',source_layers=bundle['source_layers'],material_policy='native-runtime-v1',native_game_tested=False));cfg['groups'].append(group);cfg['components']=len(cfg['groups'])*4
 photo=s.get('metadata',{}).get('map_presentation',{}).get('photo')
 if photo:photo['geometry_sha256']=mp.geometry_signature(s)
 gates.validate(s);return s,gid
