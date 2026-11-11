"""Design-bound hollow/multilevel Forest construction. Pure Python geometry.

Each floor, wall, roof and support is independently closed. Empty interiors are
never reconstructed from min/max heights. Editor cutaway is metadata only.
"""
import math,json,copy,sys,collections
from pathlib import Path
HOME=Path(getattr(sys,'_MEIPASS',Path(__file__).resolve().parent))
_DATA=None
def data():
 global _DATA
 if _DATA is None:_DATA=json.loads((HOME/'assets/forest_kit_spatial_catalog.json').read_text('utf-8'))
 return _DATA
def ids():return {x['id'] for x in data()['recipes']}
def is_recipe(ident):return ident in ids()
def num(key,label,value,lo,hi,step=1):return dict(key=key,label=label,type='number',default=value,min=lo,max=hi,step=step)
def flag(key,label,value=True):return dict(key=key,label=label,type='boolean',default=value)
CAVES={'hollow_tunnel_straight','tunnel_corner','tunnel_s_curve','tunnel_t_junction','tunnel_y_junction','tunnel_cross_chamber','tunnel_lightwell','side_mouth_embankment','staggered_tunnel_portal','tunnel_deadend_alcove','covered_underpass_crossing','canopy_fork_crossing','oculus_fighting_well','covered_switchback','roofed_ramp','subterranean_balcony_window','broken_crypt','terrace_ruin_gallery','ruin_l_court'}
PATHS={'tunnel_corner','tunnel_s_curve','side_mouth_embankment','covered_switchback','dogleg_earth_ramp','s_earth_ramp','roofed_ramp','two_stage_ramp','flank_ramp_cut'}
NAMES={'cave':'洞廊／藏線','layer':'多層／交會','ramp':'坡路／回返','bank':'堤岸／斷面','ruin':'石廊／天井'}
def specifications():
 result=[]
 for row in data()['recipes']:
  ident=row['id'];w,d=360,360
  if ident=='hollow_tunnel_straight':w,d=160,360
  if ident in ('tunnel_s_curve','covered_switchback'):w,d=500,480
  if ident in ('triple_level_hub','scissor_ramp_interchange'):w,d=420,420
  if ident=='four_corner_transition':w,d=280,320
  fields=[num('width','淨寬／主空間寬度',w,80,1200,10),num('depth','長度／主空間深度',d,100,1600,10)]
  if ident=='four_corner_transition':
   for field in fields:field['min']=40
  family=NAMES['cave'] if ident.startswith('tunnel') or ident in ('hollow_tunnel_straight','side_mouth_embankment','staggered_tunnel_portal') else NAMES['layer']
  if ident in CAVES:
   stone=ident in ('oculus_fighting_well','subterranean_balcony_window','broken_crypt','terrace_ruin_gallery','ruin_l_court')
   fields += [num('clearance','洞內淨高（底面至屋底）',56 if stone else 88,32,180,2),num('roof_thickness','真屋頂厚度',8 if stone else 76,6,120,2),num('wall_thickness','厚壁／門檻厚度',16,8,64,2),num('floor_thickness','真地板厚度',12,4,32),flag('floor_enabled','本件提供洞底',True),flag('roof_enabled','本件提供頂蓋（關閉由其他地形提供）',True),flag('grass_roof','草土頂面（關閉為石面）',not stone)]
  if ident in PATHS or ident=='hollow_tunnel_straight':
   if ident in CAVES:fields += [num('floor_rise','起口至末口地板升高',72 if ident in ('covered_switchback','roofed_ramp') else 0,-160,240,2),num('ceiling_rise','起口至末口屋底升高',72 if ident in ('covered_switchback','roofed_ramp') else 0,-160,240,2)]
   else:fields += [num('height','總升高',72,12,220,2),num('thickness','坡板／地形厚度',16,6,40)]
   if ident not in ('hollow_tunnel_straight','roofed_ramp'):fields.append(num('passage_width','真正可走坡／廊寬度',120,60,240,10))
  if ident in ('tunnel_t_junction','tunnel_y_junction','tunnel_cross_chamber','canopy_fork_crossing','bank_top_split'):
   fields.append(num('passage_width','分支淨寬',120,60,260,10))
  if ident in ('tunnel_lightwell','oculus_fighting_well','broken_crypt'):
   fields += [num('opening_width','真開孔寬度',100,48,280,4),num('opening_depth','真開孔深度',110,48,280,4),num('guard_height','洞口護唇高度',14,8,28,2)]
  if ident=='subterranean_balcony_window':fields += [num('window_width','厚側射窗寬度',100,48,240,4),num('sill_height','窗下實體護檻',14,8,24,2),num('window_height','真側射開口高度',28,20,64,2)]
  if ident=='triple_level_hub':
   fields += [num('mid_height','中層相對高程',164,48,360,2),num('top_height','高層相對高程',236,100,600,2),num('mid_roof_thickness','中層頂蓋真厚度',76,6,120,2),num('top_roof_thickness','高層頂蓋真厚度',8,6,120,2),num('top_width','高石廊寬度（非蓋滿全院）',180,80,600,10),num('top_depth','高石廊長度',260,100,800,10),num('wall_thickness','下室厚壁',16,8,48,2),num('floor_thickness','低層地板厚度',12,4,32),flag('floor_enabled','本件提供低層地板'),flag('middle_floor_enabled','本件提供中層／下室屋蓋'),flag('upper_floor_enabled','本件提供高層石廊'),flag('lower_open_ns','低層南北開口',True),flag('lower_open_ew','低層東西開口',False),flag('middle_ports_ns','中層南北接點',False),flag('middle_ports_ew','中層東西接點',True),flag('high_ports_ns','高廊南北接點',True),flag('high_ports_ew','高廊東西接點',False)]
  if ident=='scissor_ramp_interchange':fields += [num('mid_height','中層返回高程',72,40,180,2),num('top_height','高層出口高程',144,100,360,2),num('passage_width','雙坡淨寬',100,60,180,10),num('thickness','薄石坡板厚度',8,6,16)]
  if ident in ('split_level_courtyard','bank_top_split','open_cut_trench','crenellated_root_screen','crescent_bank','ridge_saddle','ruin_portal_thick','root_shelf_overhang'):
   family=NAMES['bank'];fields += [num('height','高臺／厚岸頂高',96 if ident=='root_shelf_overhang' else 64,24,180,2),num('thickness','腳裙／地板厚度',12,6,40)]
  if ident in ('open_cut_trench','ridge_saddle'):fields.append(num('passage_width','低槽／鞍口淨寬',130,60,260,10))
  if ident=='crenellated_root_screen':fields.append(num('gap_width','兩個真穿缺口寬度',70,48,140,2))
  if ident=='crescent_bank':fields.append(num('bank_width','曲岸真厚度',64,32,130,2))
  if ident=='root_shelf_overhang':fields += [num('back_rib_depth','單岸背肋厚度',64,24,160,4),num('roof_thickness','外挑真覆根厚度',40,12,100,2)]
  if ident=='ruin_portal_thick':fields += [num('passage_width','門下淨寬',130,60,260,10),num('lintel_thickness','完整門楣厚度',16,8,48,2)]
  if ident in ('ruin_l_court','terrace_ruin_gallery'):fields += [num('gallery_height','廊臺地板高程',56,32,160,2),num('gallery_width','廊臺總幅（接點另扣側柱淨寬）',100,64,180,4)]
  if ident in ('ruin_l_court','terrace_ruin_gallery'):
   for field in fields:
    if field['key']=='wall_thickness':field['label']='真承重柱寬度'
  if ident=='four_corner_transition':
   family=NAMES['ramp'];fields += [num('height_nw','左起角高程',0,-240,360,2),num('height_ne','右起角高程',12,-240,360,2),num('height_sw','左末角高程',32,-240,360,2),num('height_se','右末角高程',24,-240,360,2),num('thickness','真厚度／土蓋厚度',16,6,120,2),flag('foundation_fill','填實到最低角（上蓋請關閉）',False),flag('grass_roof','草面（關閉為石面）',True)]
  if ident in ('dogleg_earth_ramp','s_earth_ramp','two_stage_ramp','flank_ramp_cut','roofed_ramp','covered_switchback'):family=NAMES['ramp']
  if ident.startswith('ruin') or ident in ('broken_crypt','terrace_ruin_gallery','oculus_fighting_well'):family=NAMES['ruin']
  defaults={f['key']:f['default'] for f in fields}
  for field in fields:
   if field['key'] in ('middle_ports_ns','middle_ports_ew','high_ports_ns','high_ports_ew'):field['effect']='connections'
  result.append(dict(id=ident,label=row['label'],description=row['description'],mechanism=row['mechanism'],family=family,category=family,defaults=defaults,parameters=fields,ports=[],tags=[*row['use_cases'],*['P'+str({'I':1,'II':2,'III':3}[v]) for v in row['use_cases']],row['need'],family,'藏層' if ident in CAVES else '真剖面'],use_cases=row['use_cases'],level_count=3 if ident=='triple_level_hub' else 2,roof_profile='真厚土蓋或薄石廊，底／壁／上蓋分開closed objects',section_notes='具體淨空以生成tri probes為準；不是原生角色膠囊或實機驗收。',scale_notes='原生單位；20u只作壓力檢視。改尺寸重生成，不硬拉UV。',source='Three frozen designs + CaveTemple/Ruin literal support evidence; self-contained authored geometry',misuse='關閉floor/roof是由外部構件供應的組搭選項，須量整個組合的支持／淨空。'))
 return result
def validate_params(ident,p):
 w,d=p['width'],p['depth'];pw=p.get('passage_width',min(w,d)*.4)
 if 'passage_width' in p and pw>min(w,d)*.62:raise ValueError('通路過寬而轉角／側翼消失；請加大主空間或縮窄通路')
 if 'wall_thickness' in p and p['wall_thickness']>min(w,d)*.2:raise ValueError('厚壁不能吃掉洞內空間')
 if 'clearance' in p:
  if p['clearance']+p.get('ceiling_rise',0)-p.get('floor_rise',0)<32:raise ValueError('末端真淨高少於32；請一起調整屋底升高或降低地板升高')
  if abs(p.get('floor_rise',0))/d>.5:raise ValueError('暗坡過陡；請增加長度或降低升高（設計護欄非引擎硬限制）')
 if ident=='triple_level_hub':
  if p['mid_height']-p['mid_roof_thickness']<32 or p['top_height']-p['top_roof_thickness']-p['mid_height']<32:raise ValueError('三層兩段淨空均須至少32；不能以頂板填掉中／下層')
  if p['top_width']>w or p['top_depth']>d:raise ValueError('高廊幅面不能超過主室；請另接高路')
  if not p['lower_open_ns'] and not p['lower_open_ew']:raise ValueError('低室至少保留南北或東西一組真入口')
 if ident=='scissor_ramp_interchange':
  if p['top_height']/2-p['thickness']<32 or p['top_height']<=p['mid_height']+32:raise ValueError('剪叉兩坡中心必須不同Y且留真淨空；請提高高層')
 if ident in ('tunnel_lightwell','oculus_fighting_well','broken_crypt') and (p['opening_width']>w*.62 or p['opening_depth']>d*.62):raise ValueError('開孔過大，屋頂無完整邊框；請加大房室')
 if ident=='subterranean_balcony_window' and (p['sill_height']+p['window_height']>p['clearance']-8 or p['window_width']>d*.65):raise ValueError('射窗須保留門楣與兩側厚壁')
 if ident=='root_shelf_overhang' and (p['back_rib_depth']>d*.45 or p['height']-p['roof_thickness']<32):raise ValueError('單岸挑台須保留前下方真空間及背肋')
 if ident=='crescent_bank' and p['bank_width']>min(w,d)*.32:raise ValueError('月牙岸過厚，內灣消失')
 if ident=='crenellated_root_screen' and p['gap_width']*2>w*.65:raise ValueError('缺口太寬，兩根趾沒有厚度')
 if ident=='ruin_portal_thick' and p['passage_width']>w*.65:raise ValueError('門下淨寬須保留兩側厚柱腳')
 if ident in ('ruin_l_court','terrace_ruin_gallery') and (p['gallery_height']-p['floor_thickness']<32 or p['wall_thickness']>p['gallery_width']*.3):raise ValueError('廊下須留至少32真淨高，柱寬亦須保留中間通行空間')
 if ident=='terrace_ruin_gallery' and d<160:raise ValueError('三下穿廊段深度至少160；短件請使用厚門座')

def area(poly):return sum(a[0]*b[1]-b[0]*a[1] for a,b in zip(poly,poly[1:]+poly[:1]))/2
def cr(a,b):return a[0]*b[1]-a[1]*b[0]
def add(a,b):return [a[0]+b[0],a[1]+b[1]]
def mul(a,t):return [a[0]*t,a[1]*t]
def diff(a,b):return [a[0]-b[0],a[1]-b[1]]
def rect(x0,z0,x1,z1):return [[x0,z0],[x1,z0],[x1,z1],[x0,z1]]
def tidy(poly):
 out=[]
 for p in poly:
  q=[round(p[0],7),round(p[1],7)]
  if not out or math.dist(q,out[-1])>1e-6:out.append(q)
 if len(out)>1 and math.dist(out[0],out[-1])<1e-6:out.pop()
 changed=True
 while changed and len(out)>3:
  changed=False
  for i in range(len(out)):
   if abs(cr(diff(out[i],out[i-1]),diff(out[(i+1)%len(out)],out[i])))<1e-7:out.pop(i);changed=True;break
 if area(out)<0:out.reverse()
 return out
def contains(poly,p):
 inside=False;x,z=p
 for a,b in zip(poly,poly[1:]+poly[:1]):
  if (a[1]>z)!=(b[1]>z) and x<(b[0]-a[0])*(z-a[1])/(b[1]-a[1])+a[0]:inside=not inside
 return inside
def union(polys):
 """Exact segment arrangement for small connected analytic floor plans."""
 polys=[tidy(p) for p in polys];segments=[(a,b) for p in polys for a,b in zip(p,p[1:]+p[:1])];edges={}
 for a,b in segments:
  v=diff(b,a);l2=v[0]**2+v[1]**2;cuts=[0.,1.]
  for c,d in segments:
   u=diff(d,c);den=cr(v,u);ca=diff(c,a)
   if abs(den)>1e-9:
    t=cr(ca,u)/den;s=cr(ca,v)/den
    if -1e-8<=t<=1+1e-8 and -1e-8<=s<=1+1e-8:cuts.append(max(0,min(1,t)))
   elif abs(cr(ca,v))<1e-7:
    for q in (c,d):
     t=sum(qi*vi for qi,vi in zip(diff(q,a),v))/l2
     if 0<t<1:cuts.append(t)
  cuts=sorted(set(round(t,10) for t in cuts));L=math.sqrt(l2);left=[-v[1]/L*1e-4,v[0]/L*1e-4]
  for t0,t1 in zip(cuts,cuts[1:]):
   if (t1-t0)*L<1e-5:continue
   q0=add(a,mul(v,t0));q1=add(a,mul(v,t1));mid=add(a,mul(v,(t0+t1)/2));il=any(contains(p,add(mid,left)) for p in polys);ir=any(contains(p,add(mid,mul(left,-1))) for p in polys)
   if il==ir:continue
   q0,q1=(q0,q1) if il else (q1,q0);key=(tuple(round(x,6) for x in q0),tuple(round(x,6) for x in q1));edges[key]=key
 if not edges:raise ValueError('空間平面輪廓為空')
 start=min(a for a,b in edges);out=[start];cur=start
 while True:
  choices=[b for a,b in edges if a==cur]
  if not choices:
   nearest=min((a for a,b in edges),key=lambda a:math.dist(a,cur))
   if math.dist(nearest,cur)>1e-4:raise ValueError('分岔輪廓未閉合')
   cur=nearest;out[-1]=cur;choices=[b for a,b in edges if a==cur]
  nxt=choices[0];del edges[(cur,nxt)]
  if nxt==start:break
  out.append(nxt);cur=nxt
  if len(out)>1000:raise ValueError('平面輪廓超出安全限制')
 if edges:raise ValueError('構件需要單一連通外輪廓，不能留下分離浮片')
 return tidy([list(q) for q in out])
def triangulate(poly):
 poly=tidy(poly);indices=list(range(len(poly)));faces=[]
 def inside(a,b,c,p):return min(cr(diff(b,a),diff(p,a)),cr(diff(c,b),diff(p,b)),cr(diff(a,c),diff(p,c)))>=-1e-7
 while len(indices)>3:
  for j,b in enumerate(indices):
   a=indices[j-1];c=indices[(j+1)%len(indices)]
   if cr(diff(poly[b],poly[a]),diff(poly[c],poly[b]))<=1e-8:continue
   if any(inside(poly[a],poly[b],poly[c],poly[k]) for k in indices if k not in (a,b,c)):continue
   faces.append((a,b,c));indices.pop(j);break
  else:raise ValueError('輪廓不能安全三角化；請增加轉彎展開空間')
 faces.append(tuple(indices));return poly,faces
def tag(m,o,role,layer,cut=False):
 o['forest_part_role']=role;o['forest_kit']['part_role']=role;o['forest_kit']['layer']=layer
 if cut:m.cutaway.append(o['id'])
 return o
def level(m,ident,label,lo,hi=None):
 hi=lo if hi is None else hi;m.levels.append(dict(id=ident,label=label,local_y=lo,world_y=m.foot[1]+lo,local_range=[lo,hi],world_range=[m.foot[1]+lo,m.foot[1]+hi]))
def port(m,label,p,dr,width,layer='lower',kind='walk',external=False):
 m.port(label,p,dr,width);m.ports[-1].update(layer=layer,kind=kind,requires_external_support=external)
def probe(m,label,p,floor,ceiling=None,layer='lower'):
 m.probes.append(dict(id=label,local_xz=p,floor_y=floor,ceiling_y=ceiling,layer=layer))
def controls_in_mesh(points,faces,controls):
 points=[list(p) for p in points];faces=list(faces);boundary=list(range(len(points)))
 for q in controls:
  q=[round(v,7) for v in q]
  if any(math.dist(q,p)<1e-6 for p in points):continue
  edge=None
  for face in faces:
   for a,b in zip(face,(*face[1:],face[0])):
    v=diff(points[b],points[a]);L=math.hypot(*v);u=sum(x*y for x,y in zip(diff(q,points[a]),v))/(L*L)
    if 1e-8<u<1-1e-8 and abs(cr(v,diff(q,points[a])))/L<1e-6:edge=tuple(sorted((a,b)));break
   if edge:break
  index=len(points)
  if edge:
   new=[]
   for face in faces:
    if all(v in face for v in edge):
     for j,a in enumerate(face):
      b=face[(j+1)%3];c=face[(j+2)%3]
      if tuple(sorted((a,b)))==edge:new.extend([(a,index,c),(index,b,c)]);break
    else:new.append(face)
   for bi,a in enumerate(boundary):
    b=boundary[(bi+1)%len(boundary)]
    if tuple(sorted((a,b)))==edge:boundary.insert(bi+1,index);break
   points.append(q);faces=new;continue
  for j,face in enumerate(faces):
   a,b,c=[points[i] for i in face]
   if min(cr(diff(b,a),diff(q,a)),cr(diff(c,b),diff(q,b)),cr(diff(a,c),diff(q,c)))>1e-7:
    points.append(q);aa,bb,cc=face;faces[j:j+1]=[(aa,bb,index),(bb,cc,index),(cc,aa,index)];break
 return points,faces,boundary
def slab(m,label,poly,top,bottom,top_tag='grass',role='lower_floor',layer='lower',cut=False,controls=None):
 poly,cap=triangulate(poly);boundary=list(range(len(poly)))
 if controls:poly,cap,boundary=controls_in_mesh(poly,cap,controls)
 tf=top if callable(top) else lambda x,z:top;bf=bottom if callable(bottom) else lambda x,z:bottom;n=len(poly);depth=max(tf(*q)-bf(*q) for q in poly)
 if depth<.1:raise ValueError('原生構件需要真厚度')
 bands=max(1,math.ceil(depth/80));vs=[]
 for r in range(bands+1):
  for x,z in poly:vs.append([x,bf(x,z)+(tf(x,z)-bf(x,z))*r/bands,z])
 fs=[];tags=[];contexts=[]
 for a,b,c in cap:fs.extend([(a,c,b),(bands*n+a,bands*n+b,bands*n+c)]);tags.extend(['cliff' if top_tag in ('grass','dirt','bark') else top_tag,top_tag]);contexts.extend([{},{}])
 arc=[0.]
 for a,b in zip(boundary,boundary[1:]+boundary[:1]):arc.append(arc[-1]+math.dist(poly[a],poly[b]))
 for r in range(bands):
  for i,ia in enumerate(boundary):
   ib=boundary[(i+1)%len(boundary)];a=r*n+ia;b=r*n+ib;c=(r+1)*n+ib;d=(r+1)*n+ia
   for face in ((a,b,c),(a,c,d)):
    fs.append(face);tags.append('bark' if top_tag=='bark' else 'stone' if top_tag=='stone' else 'cliff');uv=[]
    for k in face:
     idx=k%n;u=arc[i] if idx==ia else arc[i+1];uv.append([u,(vs[(r+1)*n+idx][1]-vs[k][1])/100])
    contexts.append(dict(side_uv=uv))
 volume=sum(vs[a][0]*(vs[b][1]*vs[c][2]-vs[b][2]*vs[c][1])+vs[a][1]*(vs[b][2]*vs[c][0]-vs[b][0]*vs[c][2])+vs[a][2]*(vs[b][0]*vs[c][1]-vs[b][1]*vs[c][0]) for a,b,c in fs)/6
 if volume<0:fs=[tuple(reversed(f)) for f in fs]
 return tag(m,m.solid(label,vs,fs,tags,contexts),role,layer,cut)
def box(m,label,x0,z0,x1,z1,bottom,top,material='stone',role='inner_wall',layer='lower',cut=False):return slab(m,label,rect(x0,z0,x1,z1),top,bottom,material,role,layer,cut)
def segment_rect(a,b,width):
 v=diff(b,a);L=math.hypot(*v);n=[-v[1]/L*width/2,v[0]/L*width/2];return tidy([add(a,n),add(b,n),add(b,mul(n,-1)),add(a,mul(n,-1))])
def path_plan(points,width):
 polys=[segment_rect(a,b,width) for a,b in zip(points,points[1:])]
 for x,z in points[1:-1]:polys.append([[x+math.cos(i*math.pi/4)*width*.65,z+math.sin(i*math.pi/4)*width*.65] for i in range(8)])
 return union(polys)
def along(points,x,z):
 best=(1e30,0);run=0;total=sum(math.dist(a,b) for a,b in zip(points,points[1:]))
 for a,b in zip(points,points[1:]):
  v=diff(b,a);L=math.hypot(*v);u=max(0,min(1,sum(q*t for q,t in zip(diff([x,z],a),v))/(L*L)));dist=math.dist([x,z],add(a,mul(v,u)))
  if dist<best[0]:best=(dist,(run+u*L)/total)
  run+=L
 return best[1]
def offset(poly,t):
 result=[]
 for i,p in enumerate(poly):
  a=diff(p,poly[i-1]);b=diff(poly[(i+1)%len(poly)],p);la=math.hypot(*a);lb=math.hypot(*b);na=[a[1]/la,-a[0]/la];nb=[b[1]/lb,-b[0]/lb];bis=add(na,nb);den=1+sum(x*y for x,y in zip(na,nb));q=add(p,mul(bis,t/max(.2,den)));result.append(q)
 return tidy(result)
def mouth(p,dr,width,label):return dict(p=p,dr=dr,width=width,label=label)
def end_mouths(points,width):
 a,b=points[0],points[1];c,d=points[-2],points[-1];v=diff(a,b);L=math.hypot(*v);u=diff(d,c);M=math.hypot(*u)
 return [mouth(a,[v[0]/L,v[1]/L],width,'entry'),mouth(d,[u[0]/M,u[1]/M],width,'exit')]
def edge_open(a,b,mouths):
 for q in mouths:
  if all(abs(sum(x*y for x,y in zip(diff(p,q['p']),q['dr'])))<1e-4 and abs(cr(diff(p,q['p']),q['dr']))<=q['width']/2+1e-4 for p in (a,b)):return True
 return False
def hollow(m,label,poly,mouths,p,ff=None,cf=None,roof_poly=None):
 ff=ff or (lambda x,z:0);cf=cf or (lambda x,z:p['clearance']);f=p['floor_thickness'];t=p['wall_thickness'];rt=p['roof_thickness'];upper='grass' if p.get('grass_roof',True) else 'stone'
 control=p.get('_control_points',[q['p'] for q in mouths])
 if p.get('floor_enabled',True):slab(m,label+'_floor',poly,ff,lambda x,z:ff(x,z)-f,'stone','lower_floor','lower',controls=control)
 for i,(a,b) in enumerate(zip(poly,poly[1:]+poly[:1])):
  v=diff(b,a);L=math.hypot(*v);cuts=[0.,1.]
  # A room side can contain a narrow door: split the side at both jambs,
  # instead of mistakenly closing the full boundary because only part opens.
  for q in mouths:
   if all(abs(sum(x*y for x,y in zip(diff(pt,q['p']),q['dr'])))<1e-4 for pt in (a,b)):
    tangent=[-q['dr'][1],q['dr'][0]]
    for sign in (-1,1):
     endpoint=add(q['p'],mul(tangent,sign*q['width']/2));u=sum(x*y for x,y in zip(diff(endpoint,a),v))/(L*L)
     if 1e-7<u<1-1e-7:cuts.append(u)
  cuts=sorted(set(round(u,10) for u in cuts));n=[v[1]/L*t,-v[0]/L*t]
  for j,(u0,u1) in enumerate(zip(cuts,cuts[1:])):
   aa=add(a,mul(v,u0));bb=add(a,mul(v,u1))
   if edge_open(aa,bb,mouths) or math.dist(aa,bb)<1e-5:continue
   wall=tidy([aa,bb,add(bb,n),add(aa,n)]);slab(m,label+'_wall'+str(i)+'_'+str(j),wall,cf,ff,'cliff','inner_wall','lower')
 if p.get('roof_enabled',True):slab(m,label+'_roof',roof_poly or offset(poly,t),lambda x,z:cf(x,z)+rt,cf,upper,'roof','upper',True,control)
 for q in mouths:
  x,z=q['p'];port(m,label+'_'+q['label'],[x,ff(x,z),z],[q['dr'][0],0,q['dr'][1]],q['width'],'lower',external=not p.get('floor_enabled',True))
 return ff,cf
def ribbon(m,label,points,width,thickness,material='grass',role='lower_floor',layer='lower',cut=False):
 samples=[]
 for a,b in zip(points,points[1:]):
  length=math.hypot(b[0]-a[0],b[2]-a[2]);n=max(1,math.ceil(length/24-1e-10))
  for j in range(n):samples.append([a[k]+(b[k]-a[k])*j/n for k in range(3)])
 samples.append(list(points[-1]));vs=[]
 for i,p in enumerate(samples):
  a=samples[max(0,i-1)];b=samples[min(len(samples)-1,i+1)];dx,dz=b[0]-a[0],b[2]-a[2];L=math.hypot(dx,dz);n=[-dz/L,dx/L];vs.extend([[p[0]+s*n[0]*width/2,p[1],p[2]+s*n[1]*width/2] for s in (-1,1)])
 count=len(vs);vertices=vs+[[p[0],p[1]-thickness,p[2]] for p in vs];top=[]
 for i in range(len(samples)-1):a=2*i;top.extend([(a,a+1,a+3),(a,a+3,a+2)])
 fs=top+[(a+count,c+count,b+count) for a,b,c in top];ec=collections.Counter(tuple(sorted((a,b))) for f in top for a,b in zip(f,(*f[1:],f[0])))
 for f in top:
  for a,b in zip(f,(*f[1:],f[0])):
   if ec[tuple(sorted((a,b)))]==1:fs.extend([(a,a+count,b+count),(a,b+count,b)])
 # Geometric XZ strip orientation is fixed; normalize all faces by signed volume.
 volume=sum(vertices[a][0]*(vertices[b][1]*vertices[c][2]-vertices[b][2]*vertices[c][1])+vertices[a][1]*(vertices[b][2]*vertices[c][0]-vertices[b][0]*vertices[c][2])+vertices[a][2]*(vertices[b][0]*vertices[c][1]-vertices[b][1]*vertices[c][0]) for a,b,c in fs)
 if volume<0:fs=[tuple(reversed(f)) for f in fs]
 tags=[material if i<len(top) else 'cliff' if material in ('grass','dirt') else material for i in range(len(fs))]
 return tag(m,m.solid(label,vertices,fs,tags),role,layer,cut)
def roof_frame(m,label,w,d,ow,od,ceiling,thickness,material='grass',guard=0):
 for i,(x0,z0,x1,z1) in enumerate([(-w/2,-d/2,w/2,-od/2),(-w/2,od/2,w/2,d/2),(-w/2,-od/2,-ow/2,od/2),(ow/2,-od/2,w/2,od/2)]):box(m,label+str(i),x0,z0,x1,z1,ceiling,ceiling+thickness,material,'roof','upper',True)
 if guard:
  H=ceiling+thickness
  for i,(x0,z0,x1,z1) in enumerate([(-ow/2-8,-od/2-8,ow/2+8,-od/2),(-ow/2-8,od/2,ow/2+8,od/2+8),(-ow/2-8,-od/2,-ow/2,od/2),(ow/2,-od/2,ow/2+8,od/2)]):box(m,label+'_guard'+str(i),x0,z0,x1,z1,H,H+guard,'stone','upper_guard','upper',True)

def build(m,ident,p):
 m.world_uv=True
 w,d=p['width'],p['depth'];pw=p.get('passage_width',min(w,d)*.38);f=p.get('floor_thickness',p.get('thickness',12));H=p.get('height',64)
 m.spatial_warnings=[]
 if ident=='four_corner_transition':
  vals=[p[k] for k in ('height_nw','height_ne','height_sw','height_se')]
  def height(x,z):u=(x+w/2)/w;v=(z+d/2)/d;return (vals[0]*(1-u)+vals[1]*u)*(1-v)+(vals[2]*(1-u)+vals[3]*u)*v
  nx=max(2,math.ceil(w/30));nz=max(2,math.ceil(d/30));vertices=[]
  for j in range(nz+1):
   for i in range(nx+1):x=-w/2+w*i/nx;z=-d/2+d*j/nz;vertices.append([x,height(x,z),z])
  n=len(vertices);vertices += [[q[0],min(vals)-f if p['foundation_fill'] else q[1]-f,q[2]] for q in vertices];top=[]
  for j in range(nz):
   for i in range(nx):a=j*(nx+1)+i;top.extend([(a,a+nx+1,a+nx+2),(a,a+nx+2,a+1)])
  fs=top+[(a+n,c+n,b+n) for a,b,c in top];ec=collections.Counter(tuple(sorted((a,b))) for face in top for a,b in zip(face,(*face[1:],face[0])))
  for face in top:
   for a,b in zip(face,(*face[1:],face[0])):
    if ec[tuple(sorted((a,b)))]==1:fs.extend([(a,a+n,b+n),(a,b+n,b)])
  tag(m,m.solid(ident,vertices,fs,['grass' if p['grass_roof'] else 'stone']*len(top)+['cliff']*(len(fs)-len(top))),'upper_surface','surface',True);level(m,'surface','四角地形',min(vals),max(vals))
  for label,q,dr in [('north',[0,-d/2],[0,0,-1]),('south',[0,d/2],[0,0,1]),('west',[-w/2,0],[-1,0,0]),('east',[w/2,0],[1,0,0])]:port(m,label,[q[0],height(*q),q[1]],dr,w if label in ('north','south') else d,'surface')
  probe(m,'surface_centre',[0,0],height(0,0),layer='surface');return
 if ident=='triple_level_hub':
  mid,high=p['mid_height'],p['top_height'];rt,tt=p['mid_roof_thickness'],p['top_roof_thickness'];t=p['wall_thickness'];poly=rect(-w/2,-d/2,w/2,d/2)
  q=dict(clearance=mid-rt,roof_thickness=rt,wall_thickness=t,floor_thickness=f,floor_enabled=p['floor_enabled'],roof_enabled=p['middle_floor_enabled'],grass_roof=rt>16)
  mouths=[]
  if p['lower_open_ns']:mouths += [mouth([0,-d/2],[0,-1],min(140,w*.45),'low_north'),mouth([0,d/2],[0,1],min(140,w*.45),'low_south')]
  if p['lower_open_ew']:mouths += [mouth([-w/2,0],[-1,0],min(140,d*.45),'low_west'),mouth([w/2,0],[1,0],min(140,d*.45),'low_east')]
  hollow(m,ident,poly,mouths,q)
  for o in m.scene['objects']:
   if o.get('forest_group_id')==m.group and o.get('forest_part_role')=='roof':o['forest_kit']['layer']='middle'
  if p['upper_floor_enabled']:
   tw,td=p['top_width'],p['top_depth'];box(m,'high_gallery',-tw/2,-td/2,tw/2,td/2,high-tt,high,'stone','upper_surface','high',True)
   for sx in (-1,1):
    for sz in (-1,1):box(m,'gallery_pier'+str(sx)+str(sz),sx*(tw/2-14)-10,sz*(td/2-14)-10,sx*(tw/2-14)+10,sz*(td/2-14)+10,mid,high-tt,'stone','pillar','middle')
  level(m,'lower','低室',0);level(m,'middle','公共院層',mid);level(m,'high','局部高石廊',high)
  if p['middle_ports_ew']:
   for sx in (-1,1):port(m,'middle_ew_'+str(sx),[sx*(w/2+t),mid,0],[sx,0,0],d,'middle',external=not p['middle_floor_enabled'])
  if p['middle_ports_ns']:
   for sz in (-1,1):port(m,'middle_ns_'+str(sz),[0,mid,sz*(d/2+t)],[0,0,sz],w,'middle',external=not p['middle_floor_enabled'])
  if p['high_ports_ns']:
   for sz in (-1,1):port(m,'high_ns_'+str(sz),[0,high,sz*p['top_depth']/2],[0,0,sz],p['top_width'],'high',external=not p['upper_floor_enabled'])
  if p['high_ports_ew']:
   for sx in (-1,1):port(m,'high_ew_'+str(sx),[sx*p['top_width']/2,high,0],[sx,0,0],p['top_depth'],'high',external=not p['upper_floor_enabled'])
  probe(m,'low_window',[0,0],0,mid-rt);probe(m,'middle_window',[0,0],mid,high-tt,'middle');probe(m,'high_window',[0,0],high,layer='high');return
 if ident=='subterranean_balcony_window':
  C,R,T=p['clearance'],p['roof_thickness'],p['wall_thickness'];ww,sh,wh=p['window_width'],p['sill_height'],p['window_height'];poly=rect(-w/2,-d/2,w/2,d/2)
  if p['floor_enabled']:box(m,'window_room_floor',-w/2,-d/2,w/2,d/2,-f,0,'stone','lower_floor')
  box(m,'back_wall',-w/2-T,-d/2,-w/2,d/2,0,C,'cliff');
  # Entry/exit stay fully open on north/south; side window has true jambs/lintel.
  for label,z0,z1 in [('jamb_n',-d/2,-ww/2),('jamb_s',ww/2,d/2)]:box(m,label,w/2,z0,w/2+T,z1,0,C,'stone')
  box(m,'window_sill',w/2,-ww/2,w/2+T,ww/2,0,sh,'stone');box(m,'window_lintel',w/2,-ww/2,w/2+T,ww/2,sh+wh,C,'stone')
  box(m,'inside_recess',w/2-48,-ww/2,w/2,ww/2,0,8,'stone','lower_ledge')
  if p['roof_enabled']:box(m,'room_roof',-w/2-T,-d/2,w/2+T,d/2,C,C+R,'grass' if p['grass_roof'] else 'stone','roof','upper',True)
  level(m,'lower','下室站位',0);level(m,'upper','上地坪',C+R)
  for sz in (-1,1):port(m,'room_'+str(sz),[0,0,sz*d/2],[0,0,sz],w,'lower',external=not p['floor_enabled'])
  port(m,'side_sight',[w/2+T/2,sh+wh/2,0],[1,0,0],ww,'lower','sight');port(m,'upper_walk',[0,C+R,d/2],[0,0,1],w,'upper',external=not p['roof_enabled']);probe(m,'room_air',[-w*.2,0],0,C);return
 # Remaining recipes are dispatched below by genuinely different plans/sections.
 return build_other(m,ident,p,w,d,pw,f,H)

def build_other(m,ident,p,w,d,pw,f,H):
 landforms={'bank_top_split','split_level_courtyard','dogleg_earth_ramp','s_earth_ramp','scissor_ramp_interchange','flank_ramp_cut','two_stage_ramp','open_cut_trench','crenellated_root_screen','crescent_bank','ridge_saddle','root_shelf_overhang'}
 if ident in landforms:
  import forest_kit_landforms
  return forest_kit_landforms.build(m,ident,p,w,d,pw,f,H)
 if ident in ('hollow_tunnel_straight','tunnel_corner','tunnel_s_curve','side_mouth_embankment','covered_switchback','roofed_ramp'):
  if ident in ('hollow_tunnel_straight','roofed_ramp'):points=[[0,-d/2],[0,d/2]];cw=w
  elif ident=='tunnel_corner':points=[[-w/2,0],[0,0],[0,d/2]];cw=pw
  elif ident=='tunnel_s_curve':points=[[-w*.30,-d/2],[-w*.30,-d*.2],[w*.30,d*.2],[w*.30,d/2]];cw=pw
  elif ident=='side_mouth_embankment':points=[[-w/2,-d*.2],[0,-d*.2],[0,d/2]];cw=pw
  else:points=[[-w*.32,-d*.32],[w*.32,-d*.32],[w*.32,d*.32],[-w*.32,d*.32]];cw=pw
  poly=path_plan(points,cw);mouths=end_mouths(points,cw)
  if ident=='covered_switchback':mouths.append(mouth([points[1][0]+cw/2,0],[1,0],cw,'middle_return'))
  rise=p.get('floor_rise',0);crise=p.get('ceiling_rise',0);C=p['clearance'];R=p['roof_thickness']
  def progress(x,z):
   u=along(points,x,z)
   if ident=='covered_switchback':
    lens=[math.dist(a,b) for a,b in zip(points,points[1:])];a=lens[0]/sum(lens);b=sum(lens[:2])/sum(lens)
    return .5*u/a if u<a else .5 if u<=b else .5+.5*(u-b)/(1-b)
   return u
  ff=lambda x,z:rise*progress(x,z);cf=lambda x,z:C+crise*progress(x,z)
  pp=dict(p);control=[]
  for a,b in zip(points,points[1:]):
   steps=max(1,math.ceil(math.dist(a,b)/24))
   for j in range(steps):control.append([a[k]+(b[k]-a[k])*j/steps for k in range(2)])
  control.append(points[-1]);pp['_control_points']=control;hollow(m,ident,poly,mouths,pp,ff,cf)
  if ident=='side_mouth_embankment':box(m,'outer_embankment',cw/2+p['wall_thickness'],-d*.35,w/2+p['wall_thickness'],d/2,-f,C+R,'grass','bank_body','upper',True)
  level(m,'lower','洞底行進層',min(0,rise),max(0,rise));level(m,'upper','覆土上路',min(C+R,C+crise+R),max(C+R,C+crise+R))
  for q in mouths:
   x,z=add(q['p'],mul(q['dr'],p['wall_thickness']));port(m,'roof_'+q['label'],[x,cf(x,z)+R,z],[q['dr'][0],0,q['dr'][1]],cw+2*p['wall_thickness'],'upper',external=not p['roof_enabled'])
  centre=points[len(points)//2];probe(m,'inside_path',centre,ff(*centre),cf(*centre));return
 if ident in ('tunnel_t_junction','tunnel_y_junction','tunnel_cross_chamber','tunnel_deadend_alcove','staggered_tunnel_portal'):
  C,R=p['clearance'],p['roof_thickness'];cw=p.get('passage_width',min(w,d)*.38)
  if ident=='tunnel_y_junction':ends=[[-w/2,-d*.38],[w/2,-d*.38],[0,d/2]];polys=[rect(-cw*.55,-cw*.55,cw*.55,cw*.55)]+[segment_rect([0,0],q,cw) for q in ends];mouths=[mouth(q,[q[0]/math.hypot(*q),q[1]/math.hypot(*q)],cw,'branch'+str(i)) for i,q in enumerate(ends)]
  elif ident in ('tunnel_t_junction','tunnel_cross_chamber'):
   ends=[[-w/2,0],[w/2,0],[0,d/2]]+([[0,-d/2]] if ident=='tunnel_cross_chamber' else []);polys=[rect(-cw*.7,-cw*.7,cw*.7,cw*.7)]+[segment_rect([0,0],q,cw) for q in ends];mouths=[mouth(q,[q[0]/math.hypot(*q),q[1]/math.hypot(*q)],cw,'branch'+str(i)) for i,q in enumerate(ends)]
  elif ident=='tunnel_deadend_alcove':polys=[rect(-cw/2,-d/2,cw/2,d/2),rect(0,-d*.2,w/2,d*.2)];mouths=[mouth([0,-d/2],[0,-1],cw,'only_return')]
  else:polys=[rect(-w/2,-d/2,w/2,d/2)];mouths=[mouth([-w*.25,-d/2],[0,-1],cw,'staggered_entry'),mouth([w*.25,d/2],[0,1],cw,'staggered_exit')]
  poly=union(polys);hollow(m,ident,poly,mouths,p)
  if ident=='staggered_tunnel_portal':box(m,'blind_baffle',-w*.12,-d*.1,w*.12,d*.1,0,C,'stone','inner_baffle')
  elif ident=='tunnel_y_junction':slab(m,'watershed_root',[[cw*.17*math.cos(i*math.pi/6),-cw*.22+cw*.17*math.sin(i*math.pi/6)] for i in range(12)],C*.42,-2,'bark','inner_baffle')
  elif ident=='tunnel_cross_chamber':box(m,'offset_pier',cw*.22,cw*.05,cw*.52,cw*.35,0,C,'stone','pillar')
  level(m,'lower','岔道／藏室',0);level(m,'upper','連續頂蓋',C+R);q=[-w*.3,0] if ident=='staggered_tunnel_portal' else [0,cw*.4];probe(m,'inside_chamber',q,0,C);return
 if ident in ('covered_underpass_crossing','canopy_fork_crossing'):
  C,R,T=p['clearance'],p['roof_thickness'],p['wall_thickness'];cw=p.get('passage_width',min(w,d)*.38);poly=rect(-cw/2,-d/2,cw/2,d/2);q=dict(p);q['roof_enabled']=False;hollow(m,ident,poly,[mouth([0,-d/2],[0,-1],cw,'under_north'),mouth([0,d/2],[0,1],cw,'under_south')],q)
  roofpolys=[rect(-w/2,-cw/2,w/2,cw/2)]
  if ident=='canopy_fork_crossing':roofpolys.append(rect(-cw/2,0,cw/2,d/2))
  if p['roof_enabled']:
   slab(m,'orthogonal_upper_road',union(roofpolys),C+R,C,'grass' if p['grass_roof'] else 'stone','upper_surface','upper',True)
   for sx in (-1,1):
    for sz in (-1,1):box(m,'outer_support'+str(sx)+str(sz),sx*(w/2-18)-10,sz*(cw/2-12)-8,sx*(w/2-18)+10,sz*(cw/2-12)+8,0,C,'stone','pillar')
  level(m,'lower','下穿路',0);level(m,'upper','正交／分岔上路',C+R)
  for sx in (-1,1):port(m,'upper_'+str(sx),[sx*w/2,C+R,0],[sx,0,0],cw,'upper',external=not p['roof_enabled'])
  if ident=='canopy_fork_crossing':port(m,'upper_south',[0,C+R,d/2],[0,0,1],cw,'upper',external=not p['roof_enabled'])
  probe(m,'crossing_void',[0,0],0,C);probe(m,'crossing_upper',[0,0],C+R,layer='upper');return
 if ident in ('tunnel_lightwell','oculus_fighting_well','broken_crypt'):
  C,R=p['clearance'],p['roof_thickness'];ow,od=p['opening_width'],p['opening_depth'];cw=min(w,d)*.35
  if ident=='broken_crypt':
   poly=union([rect(-w/2,-d/2,-w*.08,d/2),rect(w*.08,-d*.35,w/2,d*.35),rect(-w*.12,-d*.15,w*.12,d*.15)]);mouths=[mouth([-w*.28,-d/2],[0,-1],min(cw,w*.35),'left_room_entry'),mouth([w/2,d*.1],[1,0],min(cw,d*.45),'right_room_exit')]
  else:
   polys=[rect(-w/2,-d/2,w/2,d/2)]
   mouths=[mouth([0,-d/2],[0,-1],cw,'low_north'),mouth([0,d/2],[0,1],cw,'low_south')]
   if ident=='oculus_fighting_well':polys.append(rect(w*.4,-cw/2,w*.7,cw/2));mouths.append(mouth([w*.7,0],[1,0],cw,'side_escape'))
   poly=union(polys)
  q=dict(p);q['roof_enabled']=False;hollow(m,ident,poly,mouths,q)
  if p['roof_enabled']:
   if ident=='broken_crypt':
    # Three genuinely separated roof masses leave a missing central stripe.
    material='grass' if p['grass_roof'] else 'stone'
    box(m,'west_broken_roof',-w/2,-d/2,-ow/2,d/2,C,C+R,material,'roof','upper',True)
    box(m,'east_broken_roof',ow/2,-d*.35,w/2,d*.35,C,C+R,material,'roof','upper',True)
    box(m,'north_fragment',-ow/2,-d/2,ow/2,-od/2,C,C+R,material,'roof','upper',True)
    for i,(x0,z0,x1,z1) in enumerate([(-ow/2-8,-d*.3,-ow/2,d*.3),(ow/2,-d*.3,ow/2+8,d*.3),(-ow/2,-od/2-8,ow/2,-od/2)]):box(m,'broken_guard'+str(i),x0,z0,x1,z1,C+R,C+R+p['guard_height'],'stone','upper_guard','upper',True)
   else:
    roof_frame(m,'lightwell_frame',w,d,ow,od,C,R,'grass' if p['grass_roof'] else 'stone',p['guard_height'])
    if ident=='oculus_fighting_well':box(m,'escape_roof',w/2,-cw/2,w*.7,cw/2,C,C+R,'stone','roof','upper',True)
  if ident=='oculus_fighting_well':box(m,'low_fighting_ledge',-w/2,-od*.3,-w*.30,od*.3,0,12,'stone','lower_ledge')
  level(m,'lower','天井下室',0);level(m,'upper','破頂／天井上緣',C+R)
  port(m,'upper_west',[-w/2,C+R,0],[-1,0,0],d,'upper',external=not p['roof_enabled']);port(m,'upper_east',[w/2,C+R,0],[1,0,0],d*.7 if ident=='broken_crypt' else d,'upper',external=not p['roof_enabled'])
  port(m,'upward_sight',[0,20,0],[0,1,0],min(ow,od),'lower','sight');port(m,'downward_sight',[0,C+R+p['guard_height']+8,-od/2-10],[0,-1,.3],ow,'upper','sight');probe(m,'open_sky_hole',[0,0],0,None);probe(m,'covered_corner',[-w*.4,-d*.3],0,C);return
 if ident=='ruin_portal_thick':
  lintel=p['lintel_thickness'];cw=p['passage_width'];slab(m,'portal_foot_skirt',rect(-w/2-8,-d/2-8,w/2+8,d/2+8),0,-f,'stone','lower_floor')
  for sx in (-1,1):
   x0,x1=(-w/2,-cw/2) if sx<0 else (cw/2,w/2);box(m,'thick_jamb'+str(sx),x0,-d/2,x1,d/2,0,H,'stone','inner_wall')
   box(m,'jamb_plinth'+str(sx),x0-5,-d/2-5,x1+5,d/2+5,0,7,'stone','bank_body')
  box(m,'solid_lintel',-w/2,-d/2,w/2,d/2,H,H+lintel,'stone','roof','upper',True);level(m,'lower','厚門下通路',0);level(m,'upper','厚門上臺',H+lintel)
  for sz in (-1,1):port(m,'door_'+str(sz),[0,0,sz*(d/2+8)],[0,0,sz],cw,'lower')
  port(m,'top_walk',[0,H+lintel,d/2],[0,0,1],w,'upper');probe(m,'door_air',[0,0],0,H);return
 if ident in ('ruin_l_court','terrace_ruin_gallery'):
  g=p['gallery_height'];gw=p['gallery_width'];C,R=p['clearance'],p['roof_thickness'];material='grass' if p['grass_roof'] else 'stone';column=p['wall_thickness']
  if p['floor_enabled']:box(m,'court_or_gallery_lower',-w/2,-d/2,w/2,d/2,-f,0,'stone','lower_floor')
  if ident=='ruin_l_court':
   points=[[-w*.35,d*.3],[-w*.35,-d*.3],[w*.35,-d*.3]];plan=path_plan(points,gw);slab(m,'L_walk_gallery',plan,g,g-f,'stone','upper_surface','middle',True)
   if p['roof_enabled']:slab(m,'L_gallery_canopy',offset(plan,8),g+C+R,g+C,material,'roof','upper',True)
   posts=[]
   for z in (-d*.3,0,d*.3):
    for sx in (-1,1):posts.append([-w*.35+sx*(gw/2-column/2),z])
   for x in (0,w*.35):
    for sz in (-1,1):posts.append([x,-d*.3+sz*(gw/2-column/2)])
   for i,(x,z) in enumerate(posts):box(m,'L_gallery_column'+str(i),x-column/2,z-column/2,x+column/2,z+column/2,0,g+C if p['roof_enabled'] else g-f,'stone','pillar')
   for i,q in enumerate(end_mouths(points,gw)):port(m,'gallery_'+str(i),[q['p'][0],g,q['p'][1]],[q['dr'][0],0,q['dr'][1]],gw-2*column,'middle')
  else:
   box(m,'linear_gallery',-gw/2,-d/2,gw/2,d/2,g-f,g,'stone','upper_surface','middle',True)
   if p['roof_enabled']:box(m,'colonnade_roof',-gw/2-8,-d/2,gw/2+8,d/2,g+C,g+C+R,material,'roof','upper',True)
   for sx in (-1,1):
    for i,z in enumerate([-d/2+column,-d/6,d/6,d/2-column]):box(m,'column'+str(sx)+str(i),sx*(gw/2-column/2)-column/2,z-column/2,sx*(gw/2-column/2)+column/2,z+column/2,0,g+C if p['roof_enabled'] else g-f,'stone','pillar')
   for z in (-d/3,0,d/3):
    for sx in (-1,1):port(m,'under_'+str(z)+'_'+str(sx),[sx*w/2,0,z],[sx,0,0],d/3-24,'lower',external=not p['floor_enabled'])
   for sz in (-1,1):port(m,'gallery_'+str(sz),[0,g,sz*d/2],[0,0,sz],gw-2*column,'middle')
  level(m,'lower','開放低庭／三下穿',0);level(m,'middle','可走檐廊',g);level(m,'upper','真檐蓋',g+C+R);probe(m,'gallery_under',[-w*.35,0] if ident=='ruin_l_court' else [-w*.1,0],0,g-f);return
 raise ValueError('尚未實作的空間構件：'+ident)
