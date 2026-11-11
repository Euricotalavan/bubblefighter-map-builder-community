"""Orthographic authoring viewport: fitted camera, per-pixel depth and crease edges.
Pure Python/Pillow, no extra GPU driver, game hook or geometry/export changes.
"""
import math,time
from functools import lru_cache
from array import array
from PIL import Image, ImageDraw
import engine as e
import native_library as lib
import fast_raster

COLORS={'platform':'#819478','box':'#e4b66d','wall':'#be9c80','ramp':'#65bbc8','stairs':'#bda2da','reference':'#efa9cc','native':'#e0ded9'}
COLORS.update({k:('#65bbc8' if k=='curved_ramp' else '#be9c80') for k in e.adv.KINDS})
BG=(26,37,49)
def _uncached_geometries(o):
 if o['prefab']!='reference':return e.geometries(o)
 angle=math.radians(o.get('rotation',0));c,s=math.cos(angle),math.sin(angle);x,y,z=o['position'];result=[]
 for part in e.reference_asset()['parts']:
  vs=[(x+vx*c+vz*s,y+vy,z-vx*s+vz*c) for vx,vy,vz in part['vertices']]
  result.append((part['name'],vs,part['faces']))
 return result

@lru_cache(maxsize=512)
def _geometry_cache(key):
 ident,kind,pos,size,rotation,steps,asset_id,thickness,arc,bounds_only=key
 return _uncached_geometries(dict(id=ident,prefab=kind,position=pos,size=size,rotation=rotation,steps=steps,asset_id=asset_id,thickness=thickness,arc=arc,bounds_only=bounds_only))

def geometry_key(o):return (o['id'],o['prefab'],tuple(o['position']),tuple(o['size']),o.get('rotation',0),o.get('steps',16 if o['prefab'] in e.adv.CURVES else 4),o.get('asset_id'),e.adv.thickness(o),o.get('arc',90),bool(o.get('bounds_only')))
def geometries(o):return _geometry_cache(geometry_key(o))

@lru_cache(maxsize=512)
def _prepared(key):
 parts={key[0]+'_'+p['name']:p for p in lib.asset(key[6])['parts']} if key[1]=='native' else {};result=[]
 for partname,vertices,faces in _geometry_cache(key):
  normals=[unit(e.cross(e.sub(vertices[f[1]],vertices[f[0]]),e.sub(vertices[f[2]],vertices[f[0]]))) for f in faces]
  uv=[ [parts[partname]['uv'][i] for i in f] if partname in parts else e.face_uv(vertices,f) for f in faces]
  result.append((partname,vertices,faces,normals,uv))
 return result
def unit(v):
 n=math.sqrt(v[0]*v[0]+v[1]*v[1]+v[2]*v[2]);return [v[0]/n,v[1]/n,v[2]/n] if n else [0,0,0]
@lru_cache(maxsize=1024)
def _object_bounds(key):
 points=[v for _,vs,_ in _geometry_cache(key) for v in vs]
 if not points:return None
 return tuple(min(v[i] for v in points) for i in range(3)),tuple(max(v[i] for v in points) for i in range(3))

def bounds(objects):
 boxes=[box for o in objects if (box:=_object_bounds(geometry_key(o))) is not None]
 boxes += [(o['position'],o['position']) for o in objects if o['prefab']=='spawn']
 if not boxes:boxes=[(o['position'],o['position']) for o in objects]
 if not boxes:return [-1,-1,-1],[1,1,1]
 return [min(a[i] for a,b in boxes) for i in range(3)],[max(b[i] for a,b in boxes) for i in range(3)]

@lru_cache(maxsize=1024)
def _packed_mesh(key,name):
 for label,vertices,faces,normals,uvs in _prepared(key):
  if label==name:return fast_raster.Mesh(vertices,faces,normals,uvs)
 raise KeyError(name)

def camera(scene,width,height,yaw=-.75,elevation=.65,zoom=1,mode='content',selected=None,pan=(0,0),hidden_ids=(),world_offset=(0,0,0)):
 objects=[o for o in scene['objects'] if o['id'] not in hidden_ids]
 if mode=='selected':focus=[o for o in objects if o['id']==selected]
 elif mode=='all':focus=objects
 else:focus=[o for o in objects if o['id']!='floor' and o['prefab']!='spawn' and not o.get('template_background')]
 lo,hi=bounds(focus or objects);origin=[(lo[i]+hi[i])/2+world_offset[i] for i in range(3)]
 ca,sa=math.cos(yaw),math.sin(yaw);ce,se=math.cos(elevation),math.sin(elevation)
 right=[ca,0,-sa];up=[-sa*se,ce,-ca*se];toward=[sa*ce,se,ca*ce]
 corners=[[lo[0] if i&1 else hi[0],lo[1] if i&2 else hi[1],lo[2] if i&4 else hi[2]] for i in range(8)]
 us=[e.dot(e.sub(p,origin),right) for p in corners];vs=[e.dot(e.sub(p,origin),up) for p in corners]
 scale=min(max(1,width-72)/max(20,max(us)-min(us)),max(1,height-80)/max(20,max(vs)-min(vs)))*zoom
 return dict(origin=origin,right=right,up=up,toward=toward,scale=scale,width=width,height=height,pan=pan)
def project(p,cam):
 origin=cam['origin'];x=p[0]-origin[0];y=p[1]-origin[1];z=p[2]-origin[2];s=cam['scale'];r=cam['right'];u=cam['up'];t=cam['toward']
 return cam['width']/2+(x*r[0]+y*r[1]+z*r[2])*s+cam['pan'][0],cam['height']/2-(x*u[0]+y*u[1]+z*u[2])*s+cam['pan'][1],x*t[0]+y*t[1]+z*t[2]

def render(scene,width,height,*,yaw=-.75,elevation=.65,zoom=1,mode='content',selected=None,pan=(0,0),show_floor=True,hidden_ids=(),world_offset=(0,0,0),projection='orthographic',eye=None,show_axes=True):
 if projection=='perspective':
  import perspective
  return perspective.render(scene,width,height,yaw=yaw,elevation=elevation,zoom=zoom,mode=mode,selected=selected,pan=pan,show_floor=show_floor,hidden_ids=hidden_ids,world_offset=world_offset,eye=eye,show_axes=show_axes)
 lib.register_scene_assets(scene)
 started=time.perf_counter()
 hidden_ids=frozenset(hidden_ids);width=max(32,int(width));height=max(32,int(height));cam=camera(scene,width,height,yaw,elevation,zoom,mode,selected,pan,hidden_ids,world_offset)
 pixels=bytearray(bytes(BG)*(width*height));depth=array('f',[float('-inf')])*(width*height);owners=array('H',[0])*(width*height);ids=[''];edges=[];triangles=0
 native=fast_raster.Raster(pixels,depth,owners,width,height) if fast_raster.AVAILABLE else None
 def triangle(ps,color,owner,uv=None,texture=None,brightness=1):
  nonlocal triangles
  if native is not None:
   triangles+=native.triangle(ps,color,owner,uv,texture,brightness);return
  a,b,c=ps;den=(b[1]-c[1])*(a[0]-c[0])+(c[0]-b[0])*(a[1]-c[1])
  if abs(den)<1e-8:return
  triangles+=1
  y0=max(0,math.ceil(min(p[1] for p in ps)-.5));y1=min(height-1,math.floor(max(p[1] for p in ps)-.5))
  du=(b[1]-c[1])/den;dv=(c[1]-a[1])/den;dz=du*(a[2]-c[2])+dv*(b[2]-c[2]);rgb=bytes(color)
  for y in range(y0,y1+1):
   py=y+.5;hits=[]
   for p,q in [(a,b),(b,c),(c,a)]:
    if min(p[1],q[1])<=py<max(p[1],q[1]):hits.append(p[0]+(py-p[1])*(q[0]-p[0])/(q[1]-p[1]))
   if len(hits)<2:continue
   x0=max(0,math.ceil(min(hits)-.5));x1=min(width-1,math.floor(max(hits)-.5))
   if x0>x1:continue
   u=((b[1]-c[1])*(x0+.5-c[0])+(c[0]-b[0])*(py-c[1]))/den
   v=((c[1]-a[1])*(x0+.5-c[0])+(a[0]-c[0])*(py-c[1]))/den
   z=u*a[2]+v*b[2]+(1-u-v)*c[2];index=y*width+x0
   for x in range(x0,x1+1):
    if z>depth[index]:
     sample=rgb;visible=True
     if texture is not None:
      tw,th,data=texture;tu=u*uv[0][0]+v*uv[1][0]+(1-u-v)*uv[2][0];tv=u*uv[0][1]+v*uv[1][1]+(1-u-v)*uv[2][1];at=(int((tv%1)*th)*tw+int((tu%1)*tw))*4
      visible=data[at+3]>=128
      if visible:sample=bytes(min(255,round(data[at+k]*brightness)) for k in range(3))
     if visible:depth[index]=z;owners[index]=owner;pixels[index*3:index*3+3]=sample
    index+=1;z+=dz;u+=du;v+=dv
 def line(a,b,color,bias=1.1,thickness=1):
  bias=max(bias,.9/max(.0001,cam['scale']))
  dx=b[0]-a[0];dy=b[1]-a[1];steps=max(1,math.ceil(max(abs(dx),abs(dy))))
  # Clip very long offscreen lines before stepping.
  low,high=0.,1.
  for p,d,minv,maxv in [(a[0],dx,-2,width+1),(a[1],dy,-2,height+1)]:
   if abs(d)<1e-10:
    if not minv<=p<=maxv:return
   else:
    t0,t1=sorted(((minv-p)/d,(maxv-p)/d));low=max(low,t0);high=min(high,t1)
  if low>high:return
  rgb=bytes(color)
  for j in range(max(0,math.floor(low*steps)),min(steps,math.ceil(high*steps))+1):
   t=j/steps;x=round(a[0]+dx*t);y=round(a[1]+dy*t);z=a[2]+(b[2]-a[2])*t
   for oy in range(thickness):
    for ox in range(thickness):
     xx=x+ox;yy=y+oy
     if 0<=xx<width and 0<=yy<height:
      i=yy*width+xx
      if z>=depth[i]-bias:pixels[i*3:i*3+3]=rgb
 light=unit([-.4,.85,-.55])
 if native and fast_raster.BATCH_AVAILABLE:native.set_camera(cam,light)
 for o in scene['objects']:
  if o['id'] in hidden_ids or o['prefab']=='spawn' or (o['id']=='floor' and not show_floor) or (o.get('template_background') and o['id']!=selected):continue
  ids.append(o['id']);owner=len(ids)-1;hexcol=COLORS[o['prefab']];base=[int(hexcol[i:i+2],16) for i in (1,3,5)]
  if o['id']=='floor':base=[78,92,79]
  nativeparts={o['id']+'_'+p['name']:p for p in lib.asset(o['asset_id'])['parts']} if o['prefab']=='native' else {}
  for partname,vertices,faces,face_normals,face_uvs in _prepared(geometry_key(o)):
   part=nativeparts.get(partname)
   if o.get('from_river_template') and part and 'ignoreRender' in e.wb.display(part['material'].get('property_hex','')):continue
   tid=part['texture_id'] if part else o.get('texture_id');texture=lib.sampler(tid) if tid else None
   if o['prefab']=='reference':
    color=next(p['color'] for p in e.reference_asset()['parts'] if p['name']==partname);base=[int(color[i:i+2],16) for i in (1,3,5)]
   if part and native and fast_raster.BATCH_AVAILABLE:
    triangles+=native.mesh(_packed_mesh(geometry_key(o),partname),base,owner,texture);continue
   projected=[project(p,cam) for p in vertices];adj={}
   for face,n,uvs in zip(faces,face_normals,face_uvs):
    front=e.dot(n,cam['toward'])>1e-7
    # Native meshes may have open/double-sided authoring surfaces; preview both sides.
    # Original triangle winding and WB collision flags are never rewritten for this.
    if part and not front:n=[-v for v in n];front=True
    if o['prefab'] not in ('native','reference'):
     for x,y in zip(face,(*face[1:],face[0])):adj.setdefault(tuple(sorted((x,y))),[]).append((n,front))
    if front:
     brightness=.5+.5*max(0,e.dot(n,light));color=[max(0,min(255,round(v*brightness))) for v in base]
     triangle([projected[i] for i in face],color,owner,uvs,texture,brightness)
   for (x,y),normals in adj.items():
    if o['prefab'] in ('reference','native'):continue
    if any(f for n,f in normals) and (len(normals)==1 or e.dot(normals[0][0],normals[-1][0])<.995):
     edges.append((projected[x],projected[y],(255,218,112) if o['id']==selected else (35,48,60),2 if o['id']==selected else 1))
 # Grid and crease edges are depth tested, not drawn through foreground objects.
 floor=next(o for o in scene['objects'] if o['id']=='floor')
 if show_floor and floor['id'] not in hidden_ids and not floor.get('bounds_only'):
  x,y,z=floor['position'];w,h,d=floor['size'];step=max(50,math.ceil(max(w,d)/18/50)*50);top=y+h/2
  for xx in range(math.ceil((x-w/2)/step)*step,math.floor((x+w/2)/step)*step+1,step):line(project([xx,top,z-d/2],cam),project([xx,top,z+d/2],cam),(107,124,107),.4)
  for zz in range(math.ceil((z-d/2)/step)*step,math.floor((z+d/2)/step)*step+1,step):line(project([x-w/2,top,zz],cam),project([x+w/2,top,zz],cam),(107,124,107),.4)
 for a,b,col,thick in edges:line(a,b,col,1.1,thick)
 im=Image.frombytes('RGB',(width,height),bytes(pixels));draw=ImageDraw.Draw(im)
 for o in scene['objects']:
  if o['prefab']!='reference' or o['id'] in hidden_ids:continue
  x,y,z=o['position'];top=project([x,y+o['size'][1]/2,z],cam);bottom=project([x,y-o['size'][1]/2,z],cam)
  if 0<=top[0]<width and 0<=top[1]<height:
   draw.text((top[0]+8,top[1]-15),'Lavi H%.2f [EDITOR]'%o['size'][1],fill='#ffe0ef')
   if o['id']==selected:
    xx=top[0]-12;draw.line((xx,top[1],xx,bottom[1]),fill='#ffcfe6',width=1);draw.line((xx-3,top[1],xx+3,top[1]),fill='#ffcfe6');draw.line((xx-3,bottom[1],xx+3,bottom[1]),fill='#ffcfe6')
 for o in scene['objects']:
  if o['prefab']!='spawn' or o['id'] in hidden_ids:continue
  x,y,z=project(o['position'],cam);xx,yy=round(x),round(y)
  if 5<=xx<width-5 and 5<=yy<height-5 and z>=depth[yy*width+xx]-1:
   col='#ff777a' if o['team']=='red' else '#69baff';draw.line((xx,yy,xx,yy-13),fill=col,width=2);draw.ellipse((xx-4,yy-18,xx+4,yy-10),fill=col,outline='white')
 # Screen-space orientation widget.
 cx,cy=39,height-37
 for axis,p,col in [('X',[1,0,0],'#ff9898'),('Y',[0,1,0],'#a8f2a8'),('Z',[0,0,1],'#8dc6ff')]:
  ex=cx+e.dot(p,cam['right'])*23;ey=cy-e.dot(p,cam['up'])*23;draw.line((cx,cy,ex,ey),fill=col,width=2);draw.text((ex+2,ey-5),axis,fill=col)
 return im,dict(hidden_ids=tuple(sorted(hidden_ids)),camera=cam,depth=depth,owners=owners,ids=ids,triangles=triangles,render_ms=(time.perf_counter()-started)*1000,renderer='native CPU' if native else 'Python fallback')
