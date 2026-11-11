"""Parametric Forest components; standard-library + existing native runtime only.

All generated geometry, bitmap payloads and recipes travel inside the scene.
Dimensions regenerate mesh/UVs, never stretch a saved model. No game writes.
"""
from pathlib import Path
from functools import lru_cache
import sys,json,copy,math,hashlib,gzip,base64,uuid,collections
import engine as e,native_library as lib,wb_codec as wb
import forest_kit_spatial as spatial
VERSION='1.0.0'
HOME=Path(getattr(sys,'_MEIPASS',Path(__file__).resolve().parent))
DATA=HOME/'assets/forest_kit_native.json'

@lru_cache(maxsize=1)
def library():return json.loads(DATA.read_text('utf-8'))
def smooth(t):t=max(0.,min(1.,t));return t*t*(3-2*t)
def mix(a,b,t):return a+(b-a)*t
def sub(a,b):return [a[k]-b[k] for k in range(3)]
def cross(a,b):return [a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]]
def dot(a,b):return sum(x*y for x,y in zip(a,b))
def normal(a,b,c):
 n=cross(sub(b,a),sub(c,a));l=math.sqrt(dot(n,n));return [x/l for x in n] if l else [0,1,0]
def rot(p,degrees):return lib.rotate(p,math.radians(degrees))
def blob(a):return base64.b64encode(gzip.compress(json.dumps(a,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode(),mtime=0)).decode()
def authored_material():
 # Native WB is not just a render flag. Preserve a full known static material
 # schema, then explicitly author its colour/collision/animation values.
 m=copy.deepcopy(library()['props']['stump_round']['asset']['parts'][0]['material'])
 m.update(name_hex=wb.text('ForestKit'),property_hex=wb.text('<property><ground/><cover/></property>'),color_bits=[1065353216]*6+[0]*3,has_lightmap=0,animation=dict(scale_bits=1065353216,channels=[dict(count=0) for _ in range(6)]))
 m.pop('lightmap_hex',None);return m

def closure(vs,fs):
 edges=collections.Counter();directions=collections.Counter();volume=0.
 for f in fs:
  a,b,c=[vs[j] for j in f]
  if dot(cross(sub(b,a),sub(c,a)),cross(sub(b,a),sub(c,a)))<1e-12:raise ValueError('森林構件含退化三角面')
  volume+=dot(a,cross(b,c))/6
  for x,y in zip(f,(*f[1:],f[0])):
   x=tuple(round(k,6) for k in vs[x]);y=tuple(round(k,6) for k in vs[y]);edges[tuple(sorted((x,y)))]+=1;directions[(x,y)]+=1
 if volume<=1e-5 or any(n!=2 or directions[(a,b)]!=directions[(b,a)] for (a,b),n in edges.items()):raise ValueError('森林構件不是向外封閉實體')
 return dict(triangles=len(fs),volume=round(volume,6),manifold_edges=len(edges))

def close_top(vs,fs,bottom):
 fs=[tuple(f) if normal(*[vs[k] for k in f])[1]>0 else tuple(reversed(f)) for f in fs];n=len(vs)
 vertices=[list(v) for v in vs]+[[v[0],bottom(v) if callable(bottom) else bottom,v[2]] for v in vs]
 faces=fs+[(a+n,c+n,b+n) for a,b,c in fs];edges=collections.Counter(tuple(sorted((a,b))) for f in fs for a,b in zip(f,(*f[1:],f[0])))
 for f in fs:
  for a,b in zip(f,(*f[1:],f[0])):
   if edges[tuple(sorted((a,b)))]==1:faces.extend([(a,a+n,b+n),(a,b+n,b)])
 closure(vertices,faces);return vertices,faces,len(fs)

def parameter(key,label,default,lo,hi,step=1,kind='number'):
 return dict(key=key,label=label,type=kind,default=default,min=lo,max=hi,step=step)
BASE=[parameter('width','寬度',220,40,900,10),parameter('depth','深度／長度',160,40,1000,10),parameter('height','高度／高岸',48,8,180,2),parameter('thickness','地板／橋板厚度',12,4,40,1),parameter('seed','造型種子',7,0,99999,1,'integer')]
SPECS=[
 ('grass_tile','草地厚地板','地面／道路',dict(width=320,depth=260,height=12),'連續草面、封閉厚底與完整端面；可當平台基底。'),
 ('dirt_tile','土庭厚地板','地面／道路',dict(width=300,depth=240,height=12),'土庭向草肩過渡，不把整張atlas當地板。'),
 ('road_straight','草土直路／坡肩','地面／道路',dict(width=280,depth=320,road_width=130,height=12),'中間土路、兩側草肩，物理面連續。'),
 ('road_corner','草土轉角','地面／道路',dict(width=300,depth=300,road_width=120,height=12),'四分之一圓轉彎，土路與厚草肩一體。'),
 ('road_t_junction','草土三岔庭','地面／道路',dict(width=340,depth=280,road_width=120,height=12),'三向展開而非薄牆拼路線。'),
 ('grass_bank','草帽岩側厚坡','地形／側翼',dict(width=260,depth=150,height=55),'草冠、裸岩側、嵌地坡腳與實體封端。'),
 ('root_ridge','偏心根脊／院間側翼','地形／側翼',dict(width=300,depth=130,height=60),'不對稱根趾和草冠，隔開前後庭而非細牆。'),
 ('cliff_corner','厚岩轉角坡','地形／側翼',dict(width=220,depth=220,height=70),'兩段互接的厚岩岸，轉角有完整體積。'),
 ('cliff_endcap','岩岸收尾／根趾','地形／側翼',dict(width=150,depth=120,height=50),'圓鈍收頭有坡腳，不露開口截面。'),
 ('ruined_foundation','錯層斷基／L形殘台','廢墟／院緣',dict(width=240,depth=180,height=64),'寬腳裙、低台與偏心高翼；支撐殘柱有因果。'),
 ('bridge_span','木橋跨段／雙側支承','橋樑／轉層',dict(width=190,depth=360,height=72,thickness=8),'9u逐板、橋底同UV、側欄與腳墩；保留橋下。'),
 ('bridge_landing','木橋展開平台','橋樑／轉層',dict(width=220,depth=220,height=72,thickness=8),'獨立逐板平台及實體腳墩，端口標出頂高。'),
 ('bridge_ramp','上橋坡／上下端平台','橋樑／轉層',dict(width=190,depth=300,height=72,thickness=8),'薄厚封閉坡板、上端支承，坡度隨尺寸重新生成。'),
 ('sunken_court','下沉庭／四返回坡','高差／回返',dict(width=760,depth=620,height=56,ramp_width=110),'低院、明確高岸與四條寬坡同一閉合地形。'),
 ('return_slope','草土回返坡','高差／回返',dict(width=180,depth=280,height=56),'厚實可走斜坡、兩端封閉，非台階假坡。'),
 ('forest_tree_group','原生林木組','原生／道具組',dict(width=240,depth=180,height=48),'原生樹保留網格／UV／旗標，三樹疏組。'),
 ('natural_cover_group','原生矮障礙／地標組','原生／道具組',dict(width=200,depth=140,height=48),'原生樹樁與矮石；碰撞／ignoreBullet依來源保留，不一概視為擋彈掩體。'),
 ('ruin_prop_group','原生殘柱組','原生／道具組',dict(width=180,depth=120,height=48),'原生破柱與矮石；碰撞依來源，放在斷基或平院，不保證擋彈。')]

def catalog():
 presets=[]
 for ident,label,family,defaults,description in SPECS:
  fields=copy.deepcopy(BASE);defaults={**{p['key']:p['default'] for p in BASE},**defaults}
  hidden=set()
  if ident in ('grass_tile','dirt_tile') or ident.startswith('road_'):hidden={'height','seed'}
  elif ident.endswith('_group'):hidden={'height','thickness'}
  elif ident in ('grass_bank','root_ridge','cliff_corner','cliff_endcap'):hidden={'thickness'}
  elif ident=='ruined_foundation':hidden={'seed','thickness'}
  elif ident.startswith('bridge_') or ident in ('sunken_court','return_slope','ruined_foundation'):hidden={'seed'}
  fields=[f for f in fields if f['key'] not in hidden]
  defaults={k:v for k,v in defaults.items() if k not in hidden}
  if ident.endswith('_group'):
   for f in fields:
    if f['key'] in ('width','depth'):f['label']='散佈'+('寬度' if f['key']=='width' else '深度')+'（道具不縮放）'
  if ident.startswith('road_'):fields.append(parameter('road_width','土路寬度',defaults.get('road_width',120),40,400,10));defaults.setdefault('road_width',120)
  if ident=='sunken_court':fields.append(parameter('ramp_width','返回坡寬度',110,60,220,10));defaults['ramp_width']=110
  if ident.startswith('bridge_'):
   for f in fields:
    if f['key']=='thickness':f['max']=16
    if f['key']=='height':f['min']=40
   fields.extend([dict(key='rails',label='低側欄',type='boolean',default=ident!='bridge_landing'),dict(key='supports',label='實體腳墩',type='boolean',default=True)])
   defaults.update(rails=ident!='bridge_landing',supports=True)
  for p in fields:p['default']=defaults[p['key']]
  presets.append(dict(id=ident,label=label,family=family,category=family,description=description,defaults=defaults,parameters=fields,ports=['west','east','north','south'],scale_notes='原生遊戲單位；角色20u僅為工作比例，不聲稱原生膠囊。尺寸變更重新生成，不硬拉UV。',source='Authored closed Forest geometry + explicitly selected embedded native Forest bitmap/prop payloads',misuse='不要以一般XYZ縮放代替參數更新；相接面按端口頂高接邊，避免兩塊同高面重疊。'))
 presets.extend(spatial.specifications())
 families=list(dict.fromkeys(p['family'] for p in presets))
 return dict(version=VERSION,supported=True,presets=presets,families=families,categories=families,notes=['所有構件隨工程自含，可整組更新／撤銷。','不修改出生牆v2、遊戲規則或安裝ID。','原生材質是作者明確選用的bitmap；不宣稱原版client同名材質解析唯一。'])

def clean_params(preset,params):
 spec=next((p for p in catalog()['presets'] if p['id']==preset),None)
 if spec is None:raise ValueError('未知森林積木 '+str(preset))
 out=copy.deepcopy(spec['defaults'])
 if not isinstance(params,dict):raise ValueError('森林參數必須是物件')
 allowed={p['key']:p for p in spec['parameters']}
 for k,v in params.items():
  if k not in allowed:raise ValueError('未知森林參數 '+k)
  field=allowed[k]
  if field['type']=='boolean':
   if type(v) is not bool:raise ValueError(k+'須為布林值')
  elif type(v) not in (int,float) or not math.isfinite(v) or not field['min']<=v<=field['max'] or (field['type']=='integer' and int(v)!=v):raise ValueError(k+'超出允許範圍')
  out[k]=int(v) if field['type']=='integer' else v
 if out.get('road_width',0)>min(out['width'],out['depth'])*.85:raise ValueError('土路須保留草肩；請加大構件或縮窄土路')
 if preset in ('bridge_ramp','return_slope') and out['height']/out['depth']>.5:raise ValueError('坡度超過1:2；請增加長度或降低高度')
 if preset.startswith('bridge_') and out['height']<=out['thickness']+4:raise ValueError('橋頂高度須高於橋板厚度加4；避免負高度腳墩')
 if preset.startswith('bridge_') and out.get('supports') and out['width']<100:raise ValueError('有腳墩的木橋寬度至少100，避免雙墩重疊／橋下淨空消失；窄橋請關閉腳墩另做支承')
 if preset=='bridge_span' and out.get('supports') and out['depth']<80:raise ValueError('有前後兩列腳墩的橋跨長度至少80，避免短跨雙列墩相交；短跨請關閉腳墩或另接獨立平台')
 if preset=='sunken_court' and out['height']/(out['width']*.23)>.5:raise ValueError('下沉庭返回坡太陡；請加大庭寬或降低高岸')
 if spatial.is_recipe(preset):spatial.validate_params(preset,out)
 return out

def surface(tag,tri,n,context):
 palette=library()['palette'];uv=[]
 if tag=='rim' and n[1]>.45:tag='grass'
 aliases={'grass':'grass_top','dirt':'dirt_top','shoulder':'road_shoulder','cliff':'cliff_bare','rim':'grass_rim','bark':'bark','stone':'stone_floor','wood':'wood_deck'};key=aliases[tag]
 if tag=='wood' and context.get('deck_uv'):uv=[[.19+.62*u,.035+.24*v] for u,v in context['deck_uv']]
 elif tag in ('cliff','rim','bark') and context.get('side_uv'):
  lo,hi=(.015,.145) if tag=='rim' else (.14,.84) if tag=='cliff' else (.06,.94)
  uv=[[s/(110 if tag=='bark' else 140),lo+(hi-lo)*max(0,min(1,v))] for s,v in context['side_uv']]
 elif tag=='shoulder':uv=[[s/160,.02+.40*max(0,min(1,t))] for s,t in context['road_uv']]
 elif abs(n[1])>.45:uv=[[p[0]/(130 if tag=='stone' else 180),-p[2]/(130 if tag=='stone' else 180)] for p in tri]
 else:
  axis=0 if abs(n[2])>=abs(n[0]) else 2
  uv=[[p[axis]/(120 if tag=='wood' else 130),-p[1]/(16 if tag=='wood' else 100)] for p in tri]
 return palette[key]['texture_id'],uv

class Maker:
 def __init__(self,scene,group,foot,rotation):
  self.scene=scene;self.group=group;self.foot=foot;self.rotation=rotation;self.ids=[];self.ports=[];self.cutaway=[];self.levels=[];self.probes=[];self.world_uv=False
  scene.setdefault('map_assets',{});scene.setdefault('map_textures',{}).update(copy.deepcopy(library()['textures']))
 def port(self,label,p,direction,width):
  q=rot(p,self.rotation);v=rot(direction,self.rotation);self.ports.append(dict(id=label,label=label,position=[q[k]+self.foot[k] for k in range(3)],direction=v,width=width,local_position=p,kind='walk',hint='與同頂高端口接邊；勿把地板重疊'))
 def solid(self,label,vs,fs,tags,contexts=None):
  check=closure(vs,fs);lo=[min(v[k] for v in vs) for k in range(3)];hi=[max(v[k] for v in vs) for k in range(3)];center=[(lo[k]+hi[k])/2 for k in range(3)];parts={}
  for j,f in enumerate(fs):
   tri=[vs[k] for k in f];n=normal(*tri);tag=tags[j] if isinstance(tags,list) else tags
   if not isinstance(tags,list) and n[1]<.45:tag='cliff' if tag in ('grass','dirt') else tag
   textri=tri;texnormal=n
   if self.world_uv and tag in ('grass','dirt','stone') and abs(n[1])>.45:
    textri=[[self.foot[k]+q[k] for k in range(3)] for q in [rot(v,self.rotation) for v in tri]];texnormal=rot(n,self.rotation)
   tid,uv=surface(tag,textri,texnormal,contexts[j] if contexts else {});key=tag+'_'+tid
   p=parts.setdefault(key,dict(name=key,vertices=[],faces=[],uv=[],normals=[],texture_id=tid,material=authored_material(),material_values=[1,1,1,1,0,0,0,0,0,0,0]))
   start=len(p['vertices']);p['vertices'].extend([[round(v[k]-center[k],7) for k in range(3)] for v in tri]);p['faces'].append([start,start+1,start+2]);p['normals'].extend([n]*3);p['uv'].extend(uv)
  a=dict(label=label,family='森林積木',category='terrain',size=[max(.001,hi[k]-lo[k]) for k in range(3)],source_center_offset=[0,0,0],surface_property_hex='',source=dict(authoring='ForestKit '+VERSION,mesh=label,portable=True),unresolved_textures=[],parts=list(parts.values()),closed_primitives=[dict(id=label,part_ranges={k:[0,len(p['faces'])] for k,p in parts.items()},closed_check=check)])
  aid='U'+hashlib.sha256(json.dumps(a,sort_keys=True).encode()).hexdigest()[:20];a['id']=aid;self.scene['map_assets'][aid]=blob(a);q=rot(center,self.rotation);ident=self.group+'_p'+str(len(self.ids)).zfill(2)
  o=dict(id=ident,prefab='native',asset_id=aid,position=[self.foot[k]+q[k] for k in range(3)],size=list(a['size']),rotation=self.rotation,forest_group_id=self.group,forest_kit=dict(group_id=self.group,local_center=center,recipe_geometry=True),design_role='forest_component')
  self.scene['objects'].append(o);self.ids.append(ident);return o
 def box(self,label,center,size,tag='stone'):
  vs,fs=e.cube(center,size);return self.solid(label,vs,fs,tag)
 def grid(self,label,w,d,height,paint=None,thickness=12,spacing=20):
  nx=max(2,math.ceil(w/spacing));nz=max(2,math.ceil(d/spacing));vs=[[(-w/2+w*i/nx),height(-w/2+w*i/nx,-d/2+d*j/nz),(-d/2+d*j/nz)] for j in range(nz+1) for i in range(nx+1)];fs=[]
  for j in range(nz):
   for i in range(nx):a=j*(nx+1)+i;b=a+1;c=a+nx+1;fs.extend([(a,c,c+1),(a,c+1,b)])
  vertices,faces,ntop=close_top(vs,fs,-thickness);tags=[];contexts=[];top=max(v[1] for v in vertices)
  for fi,f in enumerate(faces):
   tri=[vertices[k] for k in f];cx=sum(v[0] for v in tri)/3;cz=sum(v[2] for v in tri)/3
   if fi<ntop:
    if paint:
     rows=[paint(p[0],p[2]) for p in tri];edges=[q[0] for q in rows]
     if min(edges)<18 and max(edges)>-18:tags.append('shoulder');contexts.append(dict(road_uv=[[q[1],(18-q[0])/36] for q in rows]));continue
     tags.append('dirt' if sum(edges)<0 else 'grass')
    else:tags.append('grass')
    contexts.append({})
   else:
    tags.append('cliff');axis=0 if abs(normal(*tri)[2])>=abs(normal(*tri)[0]) else 2;contexts.append(dict(side_uv=[[p[axis],(top-p[1])/max(1,top+thickness)] for p in tri]))
  return self.solid(label,vertices,faces,tags,contexts)
 def bank(self,label,w,d,h,seed=7,root=False,endcap=False):
  n=24;vs=[]
  for ring in range(4):
   for i in range(n):
    a=2*math.pi*i/n;lob=1+.08*math.sin(3*a+seed)+.04*math.cos(5*a-seed)
    if root:lob+=.12*math.cos(2*a+.6)
    fac=([1.13,1.02,.73,.38] if root else [1.12,1.03,.84,.58])[ring];x=w/2*fac*lob*math.cos(a);z=d/2*fac*lob*math.sin(a)
    y=[-3,6,h*.68+math.sin(3*a+seed)*h*.06,h+math.sin(2*a+seed)*h*.06][ring];vs.append([x,y,z])
  bottom=len(vs);vs.append([0,-6,0]);top=len(vs);vs.append([w*.045,h+2,-d*.02]);fs=[];tags=[]
  for r in range(3):
   for i in range(n):j=(i+1)%n;fs.extend([(r*n+i,(r+1)*n+i,(r+1)*n+j),(r*n+i,(r+1)*n+j,r*n+j)]);tags.extend(['grass' if r==0 else ('bark' if root else 'cliff') if r==1 else 'rim']*2)
  for i in range(n):j=(i+1)%n;fs.extend([(bottom,i,j),(top,3*n+j,3*n+i)]);tags.extend(['cliff','grass'])
  if sum(dot(vs[a],cross(vs[b],vs[c]))/6 for a,b,c in fs)<0:fs=[tuple(reversed(f)) for f in fs]
  arc=[0.]
  for i in range(n):arc.append(arc[-1]+math.hypot(vs[(i+1)%n][0]-vs[i][0],vs[(i+1)%n][2]-vs[i][2]))
  contexts=[]
  for fi,f in enumerate(fs):
   ids=[j%n for j in f if j<4*n];seam=bool(ids) and max(ids)-min(ids)>n/2;uv=[]
   if all(j<4*n for j in f):
    for j in f:
     k=j%n;u=arc[k]+(arc[-1] if seam and k<n/2 else 0);v=(vs[3*n+k][1]-vs[j][1])/max(1,vs[3*n+k][1]-vs[2*n+k][1]) if tags[fi]=='rim' else (h+5-vs[j][1])/(h+11);uv.append([u,v])
   contexts.append(dict(side_uv=uv) if uv else {})
  return self.solid(label,vs,fs,tags,contexts)
 def deck(self,label,w,d,low,high,thickness):
  # UI float arithmetic can turn396 into396.00000000000006: never create
  # an almost-zero final board when that is an exact tile multiple.
  xs=[-w/2+80*i for i in range(max(1,math.ceil(w/80-1e-10)))]+[w/2];zs=[-d/2+9*j for j in range(max(1,math.ceil(d/9-1e-10)))]+[d/2];nx=len(xs)-1;nz=len(zs)-1;vs=[]
  for z in zs:
   for x in xs:vs.append([x,mix(low,high,(z+d/2)/d),z])
  fs=[]
  for j in range(nz):
   for i in range(nx):a=j*(nx+1)+i;fs.extend([(a,a+nx+1,a+nx+2),(a,a+nx+2,a+1)])
  vertices,faces,ntop=close_top(vs,fs,lambda p:p[1]-thickness);contexts=[]
  for fi,f in enumerate(faces):
   if fi<2*ntop:
    cell=(fi%ntop)//2;row,col=divmod(cell,nx);contexts.append(dict(deck_uv=[[(vertices[j][0]-xs[col])/80,(vertices[j][2]-zs[row])/9] for j in f]))
   else:contexts.append({})
  return self.solid(label,vertices,faces,'wood',contexts)
 def prop(self,semantic,x,z,heading=0):
  data=library()['props'][semantic];a=copy.deepcopy(data['asset']);aid=a['id'];self.scene['map_assets'][aid]=blob(a)
  q=rot([x,0,z],self.rotation);world=[self.foot[k]+q[k] for k in range(3)];angle=heading+self.rotation;feet=[rot(v,angle) for v in data['support_vertices']]
  py=world[1]-min(v[1] for v in feet)-.5;ident=self.group+'_p'+str(len(self.ids)).zfill(2)
  o=dict(id=ident,prefab='native',asset_id=aid,position=[world[0],py,world[2]],size=list(a['size']),rotation=angle,forest_group_id=self.group,forest_kit=dict(group_id=self.group,local_center=[x,py-self.foot[1],z],native_prop=semantic,native_source_exact=True,relative_rotation=heading),design_role='forest_native_prop')
  self.scene['objects'].append(o);self.ids.append(ident)

def build(m,preset,p):
 if spatial.is_recipe(preset):return spatial.build(m,preset,p)
 w,d=p['width'],p['depth'];h=p.get('height',48);t=p.get('thickness',12);seed=p.get('seed',7)
 if preset in ('grass_tile','dirt_tile','road_straight','road_corner','road_t_junction'):
  paint=None
  if preset=='dirt_tile':paint=lambda x,z:(max(abs(x)-w*.36,abs(z)-d*.36),x)
  elif preset=='road_straight':paint=lambda x,z:(abs(x)-p['road_width']/2,z+d/2)
  elif preset=='road_corner':
   r=min(w,d)*.58;paint=lambda x,z:(abs(math.hypot(x+w/2,z+d/2)-r)-p['road_width']/2,math.atan2(z+d/2,x+w/2)*r)
  elif preset=='road_t_junction':paint=lambda x,z:(min(abs(z)-p['road_width']/2,max(abs(x)-p['road_width']/2,-z)),x+z)
  m.grid(preset,w,d,lambda x,z:0,paint,t)
 elif preset in ('grass_bank','root_ridge','cliff_endcap'):m.bank(preset,w,d,h,seed,preset=='root_ridge',preset=='cliff_endcap')
 elif preset=='cliff_corner':
  m.bank('corner_north',w,d*.42,h,seed)
  # Second thick rounded limb creates an L section, not a bent thin panel.
  original=m.foot;m.foot=[original[k]+rot([-w*.3,0,d*.25],m.rotation)[k] for k in range(3)];m.bank('corner_side',w*.42,d*.7,h*.8,seed+3);m.foot=original
 elif preset=='ruined_foundation':
  m.box('foundation_skirt',[0,4,0],[w,8,d]);m.box('low_course',[w*.06,h*.3+5,-d*.1],[w*.82,h*.6,d*.6]);m.box('broken_wing',[-w*.28,h*.5+5,d*.12],[w*.3,h,d*.72])
 elif preset.startswith('bridge_'):
  low=0 if preset=='bridge_ramp' else h;m.deck('deck',w,d,low,h,t)
  if p['supports']:
   zs=[d/2-18] if preset=='bridge_ramp' else [-d/2+20,d/2-20] if preset=='bridge_span' else [0]
   for i,z in enumerate(zs):
    for sign in (-1,1):m.box('pier_'+str(i)+'_'+str(sign),[sign*(w/2-16),(h-t)/2,z],[24,h-t,32])
  if p['rails']:
   run=max(20,d-48);center_y=(low+h)/2+8
   for sign in (-1,1):
    # A sloped rail is its own closed ribbon; local x offset leaves a wide passage.
    original=m.foot;m.foot=[original[k]+rot([sign*(w/2-5),0,0],m.rotation)[k] for k in range(3)];m.deck('rail_'+str(sign),8,run,mix(low,h,24/d)+15,mix(low,h,1-24/d)+15,15);m.foot=original
  passage=w-18 if p['rails'] else w
  m.port('north_foot' if preset=='bridge_ramp' else 'north_deck',[0,low,-d/2],[0,0,-1],passage);m.port('south_top',[0,h,d/2],[0,0,1],passage)
 elif preset=='return_slope':m.grid(preset,w,d,lambda x,z:h*(z/d+.5),lambda x,z:(abs(x)-w*.3,z+d/2),t)
 elif preset=='sunken_court':
  rampw=p['ramp_width'];ramps=[]
  for sx in (-1,1):
   for sz in (-1,1):ramps.append(([sx*w*.42,sz*d*.22],[sx*w*.19,sz*d*.16]))
  def height(x,z):
   q=max(abs(x)/(w*.29),abs(z)/(d*.25));base=h*smooth((q-.78)/.27)
   for a,b in ramps:
    dx,dz=b[0]-a[0],b[1]-a[1];u=max(0,min(1,((x-a[0])*dx+(z-a[1])*dz)/(dx*dx+dz*dz)));dist=math.hypot(x-a[0]-u*dx,z-a[1]-u*dz);weight=1-smooth((dist-rampw*.45)/12);base=mix(base,h*(1-u),weight)
   return base
  m.grid(preset,w,d,height,lambda x,z:(max(abs(x)-w*.35,abs(z)-d*.35),x),t,16)
  m.port('low_court',[0,0,0],[0,0,1],w*.45)
  for i,(a,b) in enumerate(ramps):m.port('return_'+str(i)+'_top',[a[0],h,a[1]],[0,0,1],rampw);m.port('return_'+str(i)+'_foot',[b[0],0,b[1]],[0,0,-1],rampw)
 elif preset=='forest_tree_group':
  for semantic,x,z,heading in [('tree_medium',-w*.28,-d*.2,seed),('tree_small',w*.27,-d*.1,seed+70),('tree_medium',0,d*.28,seed+140)]:m.prop(semantic,x,z,heading)
 elif preset=='natural_cover_group':
  for semantic,x,z,heading in [('stump_round',-w*.28,0,0),('rock_low',w*.22,-d*.18,seed),('rock_mid',w*.15,d*.25,seed+80)]:m.prop(semantic,x,z,heading)
 elif preset=='ruin_prop_group':
  for semantic,x,z,heading in [('ruin_column_broken',-w*.25,0,seed),('ruin_low_stone',w*.26,d*.15,seed+90)]:m.prop(semantic,x,z,heading)
 if preset.startswith('road_'):
  if preset=='road_corner':
   radius=min(w,d)*.58;m.port('north_turn',[-w/2+radius,0,-d/2],[0,0,-1],p['road_width']);m.port('west_turn',[-w/2,0,-d/2+radius],[-1,0,0],p['road_width'])
  elif preset=='road_straight':m.port('north',[0,0,-d/2],[0,0,-1],p['road_width']);m.port('south',[0,0,d/2],[0,0,1],p['road_width'])
  else:
   for label,point,dr in [('west',[-w/2,0,0],[-1,0,0]),('east',[w/2,0,0],[1,0,0]),('south',[0,0,d/2],[0,0,1])]:m.port(label,point,dr,p['road_width'])
 elif not preset.startswith('bridge_'):
  for label,point,direction,width in [('west',[-w/2,0,0],[-1,0,0],d),('east',[w/2,0,0],[1,0,0],d),('north',[0,0,-d/2],[0,0,-1],w),('south',[0,0,d/2],[0,0,1],w)]:
   if preset in ('return_slope',):point[1]=h if label=='south' else 0 if label=='north' else h/2
   elif preset=='sunken_court':point[1]=h
   m.port(label,point,direction,width)
  if preset in ('grass_bank','root_ridge','cliff_corner','cliff_endcap','ruined_foundation') or preset.endswith('_group'):
   for port in m.ports:port.update(kind='anchor',hint='腳點／外包對齊參照；不是可行走接路口')

def groups(scene):return scene.get('metadata',{}).get('forest_components',{}).get('groups',{})
def frame(scene,record):
 for ident in record['object_ids']:
  o=next((o for o in scene['objects'] if o['id']==ident),None)
  if o and isinstance(o.get('forest_kit'),dict) and 'local_center' in o['forest_kit']:
   local=o['forest_kit']['local_center'];angle=o.get('rotation',0)-o['forest_kit'].get('relative_rotation',0);q=rot(local,angle);return [o['position'][k]-q[k] for k in range(3)],angle
 return list(record['foot']),record['rotation']

def create(scene,preset,params=None,anchor=None,rotation=0,group_id=None):
 if not isinstance(scene,dict):raise ValueError('須先開啟地圖工程')
 p=clean_params(preset,params or {});foot=[anchor.get(k,0) for k in ('x','y','z')] if isinstance(anchor,dict) else list(anchor or [0,0,0])
 if len(foot)!=3 or any(type(v) not in (int,float) or not math.isfinite(v) or abs(v)>50000 for v in foot):raise ValueError('積木腳點須為有限XYZ')
 if type(rotation) not in (int,float) or not math.isfinite(rotation):raise ValueError('積木旋轉角無效')
 gid=group_id or 'FK'+uuid.uuid4().hex[:12]
 if not isinstance(gid,str) or not gid.startswith('FK') or len(gid)>24 or not gid.replace('_','').isalnum():raise ValueError('森林群組ID格式不正確')
 if gid in groups(scene):raise ValueError('群組已存在，請使用更新')
 s=copy.deepcopy(scene);m=Maker(s,gid,foot,float(rotation));build(m,preset,p)
 if preset=='sunken_court':
  # The original heightfield is unchanged. Its old nominal ramp endpoints
  # can differ <1u from sampled triangles: snap only the editor connection Y.
  lib.register_scene_assets(s);geoms=[g for o in s['objects'] if o['id'] in m.ids for g in e.geometries(o)]
  for connection in m.ports:
   if connection['kind']!='walk':continue
   x,y,z=connection['position'];actual=e.surface_y(geoms,x,z,y+2)
   if actual is not None and abs(actual-y)<2:connection['position'][1]=actual
 record=dict(group_id=gid,preset=preset,recipe=preset,version=VERSION,params=p,anchor=dict(zip(('x','y','z'),foot)),foot=foot,rotation=float(rotation),object_ids=m.ids,ports=m.ports,warnings=['離線構件不是710實機移動／跳躍驗收。'],regenerated=True)
 if spatial.is_recipe(preset):
  for q in m.probes:
   point=rot([q['local_xz'][0],0,q['local_xz'][1]],rotation);q.update(world_xz=[point[0]+foot[0],point[2]+foot[2]],world_floor_y=q['floor_y']+foot[1],world_ceiling_y=None if q['ceiling_y'] is None else q['ceiling_y']+foot[1])
  record.update(cutaway_object_ids=m.cutaway,levels=m.levels,section_probes=m.probes,world_uv_baked=True,uv_frame=dict(foot=foot,rotation=float(rotation)),mechanism=next(x['mechanism'] for x in spatial.specifications() if x['id']==preset))
  if not p.get('roof_enabled',True) or not p.get('floor_enabled',True):record['warnings'].append('本件部分支持由外部構件供應；請在完整組合量真支持／淨空。')
 record['generated_object_signature']=group_signature(s,gid)
 meta=s.setdefault('metadata',{});meta.setdefault('forest_components',dict(version=VERSION,groups={}))['groups'][gid]=copy.deepcopy(record);meta['forest_kit']=copy.deepcopy(meta['forest_components']);validate_components(s);return s,record

def group_signature(scene,group_id):
 rows=[]
 for obj in scene['objects']:
  if obj.get('forest_group_id')!=group_id:continue
  o=copy.deepcopy(obj)
  for key in ('position','size'):o[key]=[round(float(v),9) for v in o[key]]
  o['rotation']=round(float(o.get('rotation',0)),9);rows.append(o)
 assets={o['asset_id']:scene.get('map_assets',{}).get(o['asset_id']) for o in rows if o.get('prefab')=='native'}
 return hashlib.sha256(json.dumps([rows,assets],sort_keys=True,ensure_ascii=False,separators=(',',':')).encode()).hexdigest()

def update(scene,group_id,params=None,anchor=None,rotation=None,preset=None):
 old=groups(scene).get(group_id)
 if old is None:raise ValueError('找不到森林群組')
 current=group_signature(scene,group_id);expected=old.get('generated_object_signature')
 if expected is None:
  rebuilt,_=_update_unchecked(scene,group_id);expected=group_signature(rebuilt,group_id)
 if current!=expected:raise ValueError('這組包含逐件精修／幾何覆寫；參數重建會抹掉手工修改，已阻擋。請保存為組件，或用「新增森林整組」另建參數副本；原組保持不動。')
 return _update_unchecked(scene,group_id,params,anchor,rotation,preset)

def _update_unchecked(scene,group_id,params=None,anchor=None,rotation=None,preset=None):
 old=groups(scene).get(group_id)
 if old is None:raise ValueError('找不到森林群組')
 foot,angle=frame(scene,old);anchor=foot if anchor is None else anchor;rotation=angle if rotation is None else rotation;preset=preset or old['preset'];merged={**(old['params'] if preset==old['preset'] else {}),**(params or {})}
 s=copy.deepcopy(scene);s['objects']=[o for o in s['objects'] if o.get('forest_group_id')!=group_id]
 for k in ('forest_components','forest_kit'):s.setdefault('metadata',{}).get(k,{}).get('groups',{}).pop(group_id,None)
 s,record=create(s,preset,merged,anchor,rotation,group_id);used={o.get('asset_id') for o in s['objects']}
 for aid in list(s.get('map_assets',{})):
  if aid not in used:
   a=json.loads(gzip.decompress(base64.b64decode(s['map_assets'][aid])))
   if a.get('source',{}).get('authoring','').startswith('ForestKit'):del s['map_assets'][aid]
 return s,record

def validate_components(scene):
 rows=groups(scene);objects={o['id']:o for o in scene.get('objects',[])}
 for o in objects.values():
  gid=o.get('forest_group_id')
  if gid and (gid not in rows or o['id'] not in rows[gid]['object_ids']):raise ValueError('森林子件遺失群組recipe；請整組復原 '+str(gid))
 for gid,record in rows.items():
  clean_params(record['preset'],record['params'])
  for ident in record['object_ids']:
   o=objects.get(ident)
   if o is None or o.get('forest_group_id')!=gid:raise ValueError('森林群組子件不完整；請整組刪除或更新 '+gid)
   if o.get('runtime_team'):raise ValueError('森林積木不得綁定出生牆')
   a=json.loads(gzip.decompress(base64.b64decode(scene['map_assets'][o['asset_id']])))
   if any(abs(x-y)>1e-6 for x,y in zip(o['size'],a['size'])):raise ValueError('森林積木須用參數重建尺寸，不能硬拉縮放')
   if a.get('source',{}).get('authoring','').startswith('ForestKit'):
    for part in a['parts']:
     mat=part.get('material',{})
     if len(mat.get('color_bits',[]))!=9 or len(mat.get('state_words',[]))!=8 or len(mat.get('animation',{}).get('channels',[]))!=6:raise ValueError('舊候選積木缺少完整原生材質；請用森林面板更新整組後再匯出')
 protect_spawn_pockets(scene)
 return dict(groups=len(rows),objects=sum(len(r['object_ids']) for r in rows.values()),portable=True)

def protect_spawn_pockets(scene):
 """Conservative complete shell footprint protection, not spawn-point-only."""
 walls=[]
 for o in scene.get('objects',[]):
  if o.get('runtime_role')!='native_team_start_boundary':continue
  a=json.loads(gzip.decompress(base64.b64decode(scene['map_assets'][o['asset_id']])))
  if a.get('source',{}).get('mesh') not in ('ani_teamready03','ani_teamready05'):continue
  vertices=[]
  for p in a['parts']:
   for v in p['vertices']:
    q=rot([v[k]*o['size'][k]/a['size'][k] for k in range(3)],o.get('rotation',0));vertices.append([q[k]+o['position'][k] for k in range(3)])
  lo=[min(v[k] for v in vertices) for k in range(3)];hi=[max(v[k] for v in vertices) for k in range(3)];walls.append((o.get('runtime_team'),lo,hi,lo[1]+2))
 if not walls:return
 for o in scene.get('objects',[]):
  if not o.get('forest_group_id'):continue
  a=json.loads(gzip.decompress(base64.b64decode(scene['map_assets'][o['asset_id']])))
  vertices=[]
  for p in a['parts']:
   for v in p['vertices']:
    q=rot(v,o.get('rotation',0));vertices.append([q[k]+o['position'][k] for k in range(3)])
  lo=[min(v[k] for v in vertices) for k in range(3)];hi=[max(v[k] for v in vertices) for k in range(3)]
  for team,wl,wh,floor in walls:
   if hi[0]>wl[0]+.01 and lo[0]<wh[0]-.01 and hi[2]>wl[2]+.01 and lo[2]<wh[2]-.01 and hi[1]>floor+.02:
    raise ValueError('森林構件侵入'+str(team)+'出生牆完整192×244平地保護區；請移遠／縮小，不能只避開出生點。平基底頂面不高於原地板才可穿過。')

def demo(seed=17):
 s=e.default_scene();s.update(title='森林積木示範｜可逐組改參數',objects=[dict(id='floor',prefab='platform',position=[0,-40,0],size=[1800,12,1600],rotation=0,bounds_only=True)],map_assets={},map_textures={},metadata=dict(forest_demo=dict(seed=seed,no_existing_map_modified=True)))
 for team,x in [('red',-650),('blue',650)]:
  for i,(dx,dz) in enumerate([(-20,-20),(20,-20),(-20,20),(20,20)]):s['objects'].append(dict(id='spawn_'+team+str(i),prefab='spawn',team=team,position=[x+dx,20,dz],size=[1,1,1],rotation=90 if team=='red' else -90))
 # Six floor pieces leave an exact650×500 courtyard opening. No full-size
 # hidden base can fill the low court. Its rim is flush with the surrounding0.
 recipes=[('road_corner',dict(width=800,depth=840),[-400,0,-280],0),('grass_tile',dict(width=800,depth=840),[400,0,-280],0),('grass_tile',dict(width=800,depth=60),[-400,0,670],0),('grass_tile',dict(width=800,depth=60),[400,0,670],0),('grass_tile',dict(width=255,depth=500),[-672.5,0,390],0),('dirt_tile',dict(width=695,depth=500),[452.5,0,390],0),('root_ridge',dict(width=310,depth=140,height=65),[-160,0,50],20),('grass_bank',dict(width=220,depth=140,height=48),[-200,0,-280],0),('bridge_span',dict(width=180,depth=300,height=72),[240,0,0],0),('bridge_landing',dict(width=210,depth=180,height=72),[240,0,240],0),('bridge_ramp',dict(width=180,depth=300,height=72),[240,0,-300],0),('sunken_court',dict(width=650,depth=500,height=48),[-220,-48,390],0),('ruined_foundation',dict(width=190,depth=140,height=45),[540,0,-360],0),('forest_tree_group',dict(width=220,depth=160),[-600,0,430],0),('natural_cover_group',dict(width=150,depth=100),[500,0,390],0)]
 catalog_by_id={x['id']:x for x in catalog()['presets']}
 for i,(recipe,params,foot,angle) in enumerate(recipes):
  if 'seed' in catalog_by_id[recipe]['defaults']:params['seed']=int(seed)+i
  s,_=create(s,recipe,params,foot,angle,'FKdemo'+str(i).zfill(2))
 return s

def execute(request,scene,bake,make_definition):
 action=request['action']
 if action=='forest-catalog':return catalog()
 if action=='forest-demo':s=demo(int(request.get('seed',17)));record=dict(demo=True,seed=int(request.get('seed',17)),group_ids=list(groups(s)),warnings=['獨立示範工程；不覆寫現有地圖或安裝ID。'])
 elif action=='forest-create':s,record=create(scene,request.get('preset',request.get('recipe')),request.get('params',{}),request.get('anchor',request.get('foot')),request.get('rotation',0),request.get('group_id'))
 elif action=='forest-update':s,record=update(scene,request['group_id'],request.get('params',{}),request.get('anchor',request.get('foot')),request.get('rotation'),request.get('preset',request.get('recipe')))
 else:raise ValueError('未知森林操作 '+action)
 result=bake(s,Path(request['work'])/'runtime');result['forest_kit']=record;return result
