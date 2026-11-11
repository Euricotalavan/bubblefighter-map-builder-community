"""Editable closed solids, NOT claimed to be exact native mesh replicas."""
import math
KINDS=('bench_wall','step_wall','l_wall','u_wall','curved_wall','curved_ramp','cylinder','arch_wall')
LABELS={'bench_wall':'凳型／座背牆','step_wall':'高低階差牆','l_wall':'L型轉角牆','u_wall':'U型掩體','curved_wall':'弧形牆','curved_ramp':'凹弧上坡','cylinder':'圓柱掩體','arch_wall':'拱門牆'}
SIZES={'bench_wall':[64,23,22],'step_wall':[60,23,30],'l_wall':[60,20,50],'u_wall':[70,20,50],'curved_wall':[70,18,70],'curved_ramp':[60,15,80],'cylinder':[30,25,30],'arch_wall':[90,55,12]}
GROUPS={'平台／箱型':['platform','box','cylinder'],'特殊牆／凳型':['wall','bench_wall','step_wall','l_wall','u_wall'],'弧形牆／拱門':['curved_wall','arch_wall'],'坡道／階差':['ramp','stairs','curved_ramp'],'出生／參照':['spawn:red','spawn:blue','reference']}
CURVES=('curved_wall','curved_ramp','cylinder','arch_wall')
def segments(o):return o.get('steps',16)
def thickness(o):return o.get('thickness',min(o['size'][0],o['size'][2])*.12)
def cross(a,b):return [a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]]
def prism(poly,axis,extent):
 # All supplied cross sections are convex. Separate closed wedges avoid
 # concave-fan triangulation and preserve outward collision faces on both sides.
 others=[i for i in range(3) if i!=axis];vs=[]
 for t in [-extent/2,extent/2]:
  for a,b in poly:
   v=[0.,0.,0.];v[axis]=t;v[others[0]]=a;v[others[1]]=b;vs.append(v)
 n=len(poly);faces=[]
 for k in range(1,n-1):faces.extend([(0,k,k+1),(n,n+k,n+k+1)])
 for k in range(n):q=(k+1)%n;faces.extend([(k,q,n+q),(k,n+q,n+k)])
 center=[sum(v[i] for v in vs)/len(vs) for i in range(3)];fixed=[]
 for f in faces:
  a,b,c=[vs[i] for i in f];normal=cross([b[i]-a[i] for i in range(3)],[c[i]-a[i] for i in range(3)]);fc=[(a[i]+b[i]+c[i])/3-center[i] for i in range(3)]
  fixed.append(f if sum(normal[i]*fc[i] for i in range(3))>0 else (f[0],f[2],f[1]))
 return vs,fixed
def build(o,cube):
 w,h,d=o['size'];kind=o['prefab'];parts=[];p=o['position']
 def box(label,local,size):
  vs,fs=cube(local,size);parts.append((label,vs,fs))
 def solid(label,poly,axis,extent,offset=(0,0,0)):
  vs,fs=prism(poly,axis,extent);parts.append((label,[[v[i]+offset[i] for i in range(3)] for v in vs],fs))
 t=thickness(o)
 if kind=='bench_wall':
  box('seat',[0,-h*.05,0],[w,h*.16,d]);box('back',[0,h*.25,d*.42],[w,h*.5,d*.16])
  for x in [-.38,.38]:
   for z in [-.3,.3]:box('leg'+str(len(parts)),[x*w,-h*.315,z*d],[w*.08,h*.37,d*.12])
 elif kind=='step_wall':
  box('low',[0,-h*.275,-d*.175],[w,h*.45,d*.65]);box('high',[0,0,d*.325],[w,h,d*.35])
 elif kind in ('l_wall','u_wall'):
  box('back',[0,0,(d-t)/2],[w,h,t]);box('left',[-(w-t)/2,0,-t/2],[t,h,d-t])
  if kind=='u_wall':box('right',[(w-t)/2,0,-t/2],[t,h,d-t])
 elif kind=='curved_wall':
  arc=math.radians(o.get('arc',90));n=segments(o);rx=w/(1-math.cos(arc));rz=d;cx=rx*(1+math.cos(arc))/2
  angles=sorted(set([arc*i/n for i in range(n+1)]+[math.pi/2]))
  for i,(a,b) in enumerate(zip(angles,angles[1:])):
   poly=[(rx*math.cos(a)-cx,rz*math.sin(a)-d/2),(rx*math.cos(b)-cx,rz*math.sin(b)-d/2),((rx-t)*math.cos(b)-cx,(rz-t)*math.sin(b)-d/2),((rx-t)*math.cos(a)-cx,(rz-t)*math.sin(a)-d/2)]
   solid('arc'+str(i),poly,1,h)
 elif kind=='curved_ramp':
  n=segments(o)
  for i in range(n):
   z0=-d/2+d*i/n;z1=-d/2+d*(i+1)/n;h0=h*(1-math.cos(math.pi*.5*i/n));h1=h*(1-math.cos(math.pi*.5*(i+1)/n));poly=[(-h/2,z0),(-h/2,z1),(h1-h/2,z1)]
   if i:poly.append((h0-h/2,z0))
   solid('slope'+str(i),poly,0,w)
 elif kind=='cylinder':
  n=max(8,4*math.ceil(segments(o)/4));poly=[(w/2*math.cos(2*math.pi*i/n),d/2*math.sin(2*math.pi*i/n)) for i in range(n)];solid('column',poly,1,h)
 elif kind=='arch_wall':
  n=2*math.ceil(segments(o)/2)
  for i in range(n):
   a=math.pi*i/n;b=math.pi*(i+1)/n
   poly=[(w/2*math.cos(a),h*math.sin(a)-h/2),(w/2*math.cos(b),h*math.sin(b)-h/2),((w/2-t)*math.cos(b),(h-t)*math.sin(b)-h/2),((w/2-t)*math.cos(a),(h-t)*math.sin(a)-h/2)]
   solid('arch'+str(i),poly,2,d)
 return [(o['id']+'_'+name,[[v[i]+p[i] for i in range(3)] for v in vs],fs) for name,vs,fs in parts]
def validate(o):
 kind=o['prefab'];w,h,d=o['size']
 if kind in CURVES and (type(segments(o)) is not int or not 6<=segments(o)<=48):raise ValueError('曲面細分須為6～48整數')
 if kind in ('l_wall','u_wall','curved_wall','arch_wall'):
  t=thickness(o);limit=min(w/2,h) if kind=='arch_wall' else min(w/2,d)
  if type(t) not in (int,float) or not math.isfinite(t) or not 0<t<limit:raise ValueError('牆厚須大於0，且小於構件的有效半徑／短邊')
 if kind=='curved_wall' and (type(o.get('arc',90)) not in (int,float) or not math.isfinite(o.get('arc',90)) or not 90<=o.get('arc',90)<=180):raise ValueError('弧形牆角度須為90～180度')
