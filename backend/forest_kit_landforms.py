"""Distinct, design-driven earth/terrace/ramp spatial mechanisms.

Owned by this module: twelve landform recipes. Every emitted body is a real
closed native mesh. Thin ramp slabs never fill an underpassing playable level.
"""
import math,collections

RECIPES={'bank_top_split','split_level_courtyard','dogleg_earth_ramp','s_earth_ramp',
 'scissor_ramp_interchange','flank_ramp_cut','two_stage_ramp','open_cut_trench',
 'crenellated_root_screen','crescent_bank','ridge_saddle','root_shelf_overhang'}

def _n(a,b):
 v=[b[0]-a[0],b[1]-a[1]];L=math.hypot(*v);return [v[0]/L,v[1]/L]

def _closed_top(m,label,vertices,top,bottom,top_tag='grass',role='bank_body',layer='lower',cut=False):
 """Close an explicit, already upward top triangulation; side bands keep UV scale."""
 import forest_kit_spatial as S
 original=[list(v) for v in vertices];n=len(original)
 bf=bottom if callable(bottom) else lambda x,y,z:bottom
 vertices=original+[[p[0],bf(*p),p[2]] for p in original]
 fs=list(top)+[(a+n,c+n,b+n) for a,b,c in top]
 tags=[top_tag]*len(top)+['cliff']*len(top);contexts=[{} for _ in fs]
 edges=collections.Counter(tuple(sorted((a,b))) for face in top for a,b in zip(face,(*face[1:],face[0])))
 boundary=[(a,b) for face in top for a,b in zip(face,(*face[1:],face[0])) if edges[tuple(sorted((a,b)))]==1]
 depth=max(p[1]-bf(*p) for p in original);bands=max(1,math.ceil(depth/80-1e-10));vertical={}
 def point(i,r):
  if r==0:return i+n
  if r==bands:return i
  key=(i,r)
  if key not in vertical:
   p=original[i];lo=bf(*p);vertical[key]=len(vertices);vertices.append([p[0],lo+(p[1]-lo)*r/bands,p[2]])
  return vertical[key]
 for a,b in boundary:
  length=math.hypot(original[b][0]-original[a][0],original[b][2]-original[a][2])
  # Arc origin is local per closed edge strip, not per triangle. Adjacent faces
  # share endpoint UV, and vertical bands never stretch a cliff atlas indefinitely.
  for r in range(bands):
   ua,ub,la,lb=point(a,r+1),point(b,r+1),point(a,r),point(b,r)
   for face in ((ua,la,lb),(ua,lb,ub)):
    fs.append(face);tags.append('cliff');uv=[]
    for k in face:
     is_b=k in (ub,lb);upper=vertices[ub if is_b else ua][1];uv.append([length if is_b else 0,(upper-vertices[k][1])/100])
    contexts.append(dict(side_uv=uv))
 return S.tag(m,m.solid(label,vertices,fs,tags,contexts),role,layer,cut)

def _grid(m,label,x0,z0,x1,z1,height,bottom,spacing=20,role='bank_body',layer='lower',cut=False):
 nx=max(2,math.ceil((x1-x0)/spacing));nz=max(2,math.ceil((z1-z0)/spacing));vertices=[]
 for j in range(nz+1):
  z=z0+(z1-z0)*j/nz
  for i in range(nx+1):
   x=x0+(x1-x0)*i/nx;vertices.append([x,height(x,z),z])
 faces=[]
 for j in range(nz):
  for i in range(nx):a=j*(nx+1)+i;faces.extend([(a,a+nx+1,a+nx+2),(a,a+nx+2,a+1)])
 return _closed_top(m,label,vertices,faces,bottom,role=role,layer=layer,cut=cut)

def _path_height(points,rise):
 import forest_kit_spatial as S
 lengths=[math.dist(a,b) for a,b in zip(points,points[1:])];total=sum(lengths);run=0;result=[]
 for i,q in enumerate(points):
  if i:run+=lengths[i-1]
  result.append([q[0],rise*run/total,q[1]])
 return result

def _end_ports(m,points,width,low_layer='lower',high_layer='upper'):
 import forest_kit_spatial as S
 a,b=points[0],points[1];c,d=points[-2],points[-1];v=_n([b[0],b[2]],[a[0],a[2]]);u=_n([c[0],c[2]],[d[0],d[2]])
 S.port(m,'low_entry',a,[v[0],0,v[1]],width,low_layer);S.port(m,'high_exit',d,[u[0],0,u[1]],width,high_layer)

def build(m,ident,p,w,d,pw,f,H):
 import forest_kit_spatial as S
 if ident not in RECIPES:raise ValueError('Unknown landform recipe '+str(ident))
 if ident=='root_shelf_overhang':
  rib=p['back_rib_depth'];rt=p['roof_thickness'];front=-d/2+rib
  # Only the BACK rib is full earth. The front has an independently supported
  # walk floor, a real roof underside and no min/max body filling its air.
  S.box(m,'front_low_floor',-w/2,front,w/2,d/2,-f,0,'stone','lower_floor','lower')
  S.box(m,'one_sided_root_back',-w/2,-d/2,w/2,front,-f,H-rt,'bark','bank_body','back')
  poly=[[-w/2,-d/2],[w/2,-d/2],[w/2,d*.32],[w*.38,d/2],[-w*.38,d/2],[-w/2,d*.32]]
  S.slab(m,'overhanging_root_shelf',poly,H,H-rt,'grass','roof','upper',True)
  S.level(m,'lower','前空凹窩／側向低路',0);S.level(m,'upper','單岸外挑根路',H);S.level(m,'back','單岸承重背肋',0,H-rt)
  z=(front+d/2)*.5
  for sx in (-1,1):S.port(m,'lower_'+str(sx),[sx*w/2,0,z],[sx,0,0],d-rib,'lower')
  for sz in (-1,1):S.port(m,'shelf_'+str(sz),[0,H,sz*d/2],[0,0,sz],w*.7,'upper')
  S.probe(m,'front_air',[0,z],0,H-rt);S.probe(m,'root_top',[0,z],H,layer='upper');return
 if ident=='open_cut_trench':
  S.box(m,'dry_channel_floor',-pw/2,-d/2,pw/2,d/2,-f,0,'dirt','lower_floor','lower')
  for sign in (-1,1):
   x0,x1=(-w/2,-pw/2) if sign<0 else (pw/2,w/2)
   S.box(m,'thick_bank_'+str(sign),x0,-d/2,x1,d/2,-f,H,'grass','bank_body','upper')
   for sz in (-1,1):S.port(m,'bank_'+str(sign)+'_'+str(sz),[(x0+x1)/2,H,sz*d/2],[0,0,sz],x1-x0,'upper')
  S.level(m,'lower','開頂乾溝',0);S.level(m,'upper','雙岸可走肩',H)
  for sz in (-1,1):S.port(m,'trench_'+str(sz),[0,0,sz*d/2],[0,0,sz],pw,'lower')
  S.probe(m,'open_channel',[0,0],0);return
 if ident=='ridge_saddle':
  run=w/2-pw/2
  def height(x,z):u=max(0,min(1,(abs(x)-pw/2)/run));return H*u*(1-.18*math.sin(math.pi*z/d)**2)
  _grid(m,'two_lobed_open_saddle',-w/2,-d/2,w/2,d/2,height,-f)
  S.level(m,'lower','低鞍口',0);S.level(m,'upper','兩側根脊',H)
  for sz in (-1,1):S.port(m,'saddle_'+str(sz),[0,0,sz*d/2],[0,0,sz],pw,'lower')
  for sx in (-1,1):S.port(m,'ridge_'+str(sx),[sx*w/2,H,0],[sx,0,0],d*.5,'upper')
  S.probe(m,'saddle_gap',[0,0],0);return
 if ident=='crenellated_root_screen':
  gap=p['gap_width'];S.box(m,'standing_ground',-w/2,-d/2,w/2,d/2,-f,0,'grass','lower_floor','lower')
  intervals=[(-w/2,-w*.25-gap/2,-d*.3,d*.18,H*.8),(-w*.25+gap/2,w*.25-gap/2,-d*.12,d*.34,H),(w*.25+gap/2,w/2,-d*.34,d*.12,H*.65)]
  for i,(a,b,z0,z1,h) in enumerate(intervals):
   poly=[[a,z0+12],[a+min(18,(b-a)*.2),z0],[b,z0+8],[b,z1-8],[b-min(16,(b-a)*.2),z1],[a,z1-12]]
   S.slab(m,'root_buttress_'+str(i),poly,h,-f,'grass','bank_body','crown')
  S.level(m,'lower','前後站位與穿缺',0);S.level(m,'crown','不同高根冠',H*.65,H)
  for sx in (-1,1):
   x=sx*w*.25
   for sz in (-1,1):S.port(m,'gap_'+str(sx)+'_'+str(sz),[x,0,sz*d/2],[0,0,sz],gap,'lower')
   S.port(m,'sight_gap_'+str(sx),[x,20,0],[0,0,1],gap,'lower','sight');S.probe(m,'gap_'+str(sx),[x,0],0)
  return
 if ident=='crescent_bank':
  bw=p['bank_width'];n=32;profile=[(0,0),(.12,6),(.32,H-8),(.5,H),(.68,H-8),(.88,6),(1,0)];vertices=[]
  for j in range(n+1):
   a=math.radians(-165+150*j/n)
   for u,y in profile:vertices.append([(w/2-bw*u)*math.cos(a),y,(d/2-bw*u)*math.sin(a)])
  cols=len(profile);faces=[]
  for j in range(n):
   for i in range(cols-1):
    a=j*cols+i
    for face in [(a,a+cols,a+cols+1),(a,a+cols+1,a+1)]:
     x,y,z=[vertices[k] for k in face];ny=(y[2]-x[2])*(z[0]-x[0])-(y[0]-x[0])*(z[2]-x[2]);faces.append(face if ny>0 else tuple(reversed(face)))
  S.box(m,'inside_bay_floor',-w/2,-d/2,w/2,d/2,-f,0,'dirt','lower_floor','lower')
  _closed_top(m,'crescent_thick_root',vertices,faces,-f,role='bank_body',layer='upper')
  S.level(m,'lower','凹灣地面',0);S.level(m,'upper','曲岸背路',H)
  for i,a in enumerate([-165,-15]):
   a=math.radians(a);x=(w/2-bw*.5)*math.cos(a);z=(d/2-bw*.5)*math.sin(a);direction=[-math.sin(a),0,math.cos(a)]
   if i==0:direction=[-v for v in direction]
   S.port(m,'curved_crown_'+str(i),[x,H,z],direction,bw*.4,'upper')
  S.port(m,'inner_bay',[0,0,d/2],[0,0,1],w*.6,'lower');S.probe(m,'bay',[0,d*.15],0);return
 if ident=='bank_top_split':
  lines=[([0,-d/2],[0,0]),([0,0],[-w*.4,d*.4]),([0,0],[w*.4,d*.4])];shoulder=max(10,w/2-pw/2)
  def height(x,z):
   dist=1e30
   for a,b in lines:
    dx,dz=b[0]-a[0],b[1]-a[1];t=max(0,min(1,((x-a[0])*dx+(z-a[1])*dz)/(dx*dx+dz*dz)));dist=min(dist,math.hypot(x-a[0]-t*dx,z-a[1]-t*dz))
   return H*max(0,min(1,1-max(0,dist-pw/2)/shoulder))
  _grid(m,'terrain_y_split_and_side_return',-w/2,-d/2,w/2,d/2,height,-f)
  S.level(m,'lower','側院低口',0);S.level(m,'upper','堤頂分流',H)
  S.port(m,'upper_stem',[0,H,-d/2],[0,0,-1],pw,'upper')
  for sx in (-1,1):
   v=_n([0,0],[sx*w*.4,d*.4]);S.port(m,'upper_fork_'+str(sx),[sx*w*.4,H,d*.4],[v[0],0,v[1]],pw,'upper')
  low=[-w/2,-d*.3];S.port(m,'low_side_return',[low[0],height(*low),low[1]],[-1,0,0],d*.25,'lower');S.probe(m,'fork_centre',[0,0],H,layer='upper');return
 if ident=='split_level_courtyard':
  seam=-d*.25
  S.box(m,'wide_lower_court',-w/2,seam,w*.12,d/2,-f,0,'dirt','lower_floor','lower')
  S.box(m,'offset_high_court',w*.12,seam,w/2,d/2,-f,H,'grass','bank_body','upper')
  def h(x,z):return H*max(0,min(1,(x+w*.3)/(w*.6)))
  _grid(m,'north_return_with_flat_landings',-w/2,-d/2,w/2,seam,h,lambda x,y,z:y-f,role='transition_floor',layer='return')
  S.level(m,'lower','偏心低院',0);S.level(m,'upper','偏心高院',H);S.level(m,'return','北側回返',0,H)
  S.port(m,'lower_west',[-w/2,0,d*.1],[-1,0,0],d*.6,'lower');S.port(m,'upper_east',[w/2,H,d*.1],[1,0,0],d*.6,'upper')
  S.port(m,'return_low',[-w/2,0,-d*.375],[-1,0,0],d*.25,'lower');S.port(m,'return_high',[w/2,H,-d*.375],[1,0,0],d*.25,'upper')
  S.probe(m,'low_court',[-w*.2,d*.1],0);S.probe(m,'high_court',[w*.3,d*.1],H,layer='upper');return
 if ident=='dogleg_earth_ramp':
  turnx=w*.2;turnz=-d/2+pw/2;mid=H/2
  a=[-w/2,0,turnz];b=[turnx-pw/2,mid,turnz];c=[turnx,mid,turnz+pw/2];e=[turnx,H,d/2]
  S.ribbon(m,'first_earth_grade',[a,b],pw,f,'grass','transition_floor','lower')
  S.box(m,'real_flat_turn_landing',turnx-pw/2,turnz-pw/2,turnx+pw/2,turnz+pw/2,mid-f,mid,'grass','middle_floor','middle')
  S.ribbon(m,'second_earth_grade',[c,e],pw,f,'grass','transition_floor','upper')
  S.level(m,'lower','起坡',0);S.level(m,'middle','真正平轉臺',mid);S.level(m,'upper','上坡出口',H)
  S.port(m,'low_entry',a,[-1,0,0],pw,'lower');S.port(m,'high_exit',e,[0,0,1],pw,'upper');S.port(m,'middle_return',[turnx+pw/2,mid,turnz],[1,0,0],pw,'middle');S.probe(m,'flat_turn',[turnx,turnz],mid,layer='middle');return
 if ident=='s_earth_ramp':
  points=[[-w*.32,-d/2],[-w*.32,-d*.2],[w*.32,d*.2],[w*.32,d/2]];path=_path_height(points,H)
  S.ribbon(m,'continuous_s_return',path,pw,f,'grass','transition_floor','ramp');S.level(m,'lower','S坡起口',0);S.level(m,'upper','S坡末口',H);S.level(m,'ramp','連續S形坡面',0,H);_end_ports(m,path,pw);S.probe(m,'s_ramp_mid',[0,0],H*.5,layer='ramp');return
 if ident=='two_stage_ramp':
  z0=-d*.14;z1=d*.14;mid=H/2
  S.ribbon(m,'lower_grade',[[0,0,-d/2],[0,mid,z0]],pw,f,'grass','transition_floor','lower')
  S.box(m,'wide_middle_rest',-w/2,z0,w/2,z1,mid-f,mid,'grass','middle_floor','middle')
  S.ribbon(m,'upper_grade',[[0,mid,z1],[0,H,d/2]],pw,f,'grass','transition_floor','upper')
  S.level(m,'lower','第一坡腳',0);S.level(m,'middle','展開休息臺',mid);S.level(m,'upper','第二坡頂',H)
  S.port(m,'low_entry',[0,0,-d/2],[0,0,-1],pw,'lower');S.port(m,'high_exit',[0,H,d/2],[0,0,1],pw,'upper');S.port(m,'middle_return',[w/2,mid,0],[1,0,0],z1-z0,'middle');S.probe(m,'middle_rest',[0,0],mid,layer='middle');return
 if ident=='flank_ramp_cut':
  # The solid left bank does not extend across the ramp's plan. Its right side
  # and the space below the high part of the THIN ramp remain genuine voids.
  S.box(m,'low_front_floor',-pw/2,-d/2,w/2,d/2,-f,0,'dirt','lower_floor','lower')
  S.box(m,'solid_back_bank',-w/2,-d/2,-pw/2,d/2,-f,H+20,'grass','bank_body','back')
  S.ribbon(m,'cut_bank_edge_ramp',[[0,0,-d/2],[0,H,d/2]],pw,f,'grass','upper_surface','ramp',True)
  S.level(m,'lower','外空低路',0);S.level(m,'ramp','岸側切坡',0,H);S.level(m,'upper','岸頂口',H);S.level(m,'back','實背脊',H+20)
  S.port(m,'low_entry',[0,0,-d/2],[0,0,-1],pw,'lower');S.port(m,'ramp_top',[0,H,d/2],[0,0,1],pw,'upper');S.port(m,'open_low_side',[w/2,0,d*.3],[1,0,0],d*.4,'lower');S.port(m,'bank_back',[-w/2,H+20,0],[-1,0,0],d*.6,'back')
  S.probe(m,'under_high_ramp',[0,d*.32],0,H*.82-f,'lower');return
 if ident=='scissor_ramp_interchange':
  mid,top=p['mid_height'],p['top_height'];ax=w*.4;az=d*.4;t=f
  # Trim the two spans to the middle landing's near edge. Both paths retain a
  # centre vertex so the true crossing heights stay mid/2 and(mid+top)/2.
  zjoin=az-pw/2;fraction=pw/(4*az);xa=ax*(1-2*fraction);xb=-xa
  a=[[-ax,0,-az],[0,mid/2,0],[xa,mid,zjoin]]
  b=[[xb,mid,zjoin],[0,(mid+top)/2,0],[ax,top,-az]]
  S.ribbon(m,'lower_to_middle_diagonal',a,pw,t,'stone','transition_floor','lower')
  S.ribbon(m,'middle_to_high_reverse_diagonal',b,pw,t,'stone','upper_surface','high',True)
  S.box(m,'middle_return_landing',-ax-pw/2,zjoin,ax+pw/2,az+pw/2,mid-t,mid,'stone','middle_floor','middle',True)
  S.level(m,'lower','低口',0);S.level(m,'middle','剪叉返回臺',mid);S.level(m,'high','高口',top)
  va=_n([a[1][0],a[1][2]],[a[0][0],a[0][2]]);vb=_n([b[-2][0],b[-2][2]],[b[-1][0],b[-1][2]])
  S.port(m,'low_diagonal',a[0],[va[0],0,va[1]],pw,'lower');S.port(m,'high_diagonal',b[-1],[vb[0],0,vb[1]],pw,'high');S.port(m,'middle_return',[0,mid,az+pw/2],[0,0,1],ax*2+pw,'middle')
  S.probe(m,'scissor_lower_cross',[0,0],mid/2,(mid+top)/2-t,'lower');S.probe(m,'scissor_upper_cross',[0,0],(mid+top)/2,layer='high');return
 raise ValueError('Unimplemented landform '+ident)
