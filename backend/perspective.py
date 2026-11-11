"""Preview-only pinhole camera and clipped, perspective-correct software rendering.
No geometry, collision, game files or project coordinates are changed.
"""
import math,time
from array import array
from PIL import Image,ImageDraw
import viewport as v
import engine as e
import native_library as lib
import fast_raster

def camera(scene,width,height,yaw=-.75,elevation=.62,mode='content',selected=None,hidden_ids=(),eye=None,world_offset=(0,0,0),fov=65,**unused):
 base=v.camera(scene,width,height,yaw,elevation,1,mode,selected,hidden_ids=hidden_ids)
 tan=math.tan(math.radians(fov)/2);aspect=width/max(1,height);target=base['origin'];t=base['toward']
 objects=[o for o in scene['objects'] if o['id'] not in hidden_ids]
 focus=[o for o in objects if o['id']==selected] if mode=='selected' else objects if mode=='all' else [o for o in objects if o['id']!='floor' and o['prefab']!='spawn' and not o.get('template_background')]
 lo,hi=v.bounds(focus or objects);distance=100.
 for i in range(8):
  p=[hi[k] if i&(1<<k) else lo[k] for k in range(3)];d=e.sub(p,target);z=e.dot(d,t)
  distance=max(distance,z+abs(e.dot(d,base['right']))/(tan*aspect),z+abs(e.dot(d,base['up']))/tan)
 distance=distance*1.15+2
 eye=list(eye) if eye is not None else [target[i]+t[i]*distance for i in range(3)]
 eye=[eye[i]+world_offset[i] for i in range(3)]
 return dict(base,origin=eye,eye=eye,target=target,projection='perspective',focal=height/(2*tan),near=2.,fit_distance=distance,pan=(0,0),fov=fov)

def camera_point(p,cam):
 d=e.sub(p,cam['eye']);return [e.dot(d,cam['right']),e.dot(d,cam['up']),-e.dot(d,cam['toward'])]

def project(p,cam):
 x,y,z=camera_point(p,cam)
 if z<cam['near']:return None
 return cam['width']/2+x*cam['focal']/z,cam['height']/2-y*cam['focal']/z,1/z

def clip(vertices,cam):
 """Camera-space xyzuv polygon, clipped before division (including side planes)."""
 f=cam['focal'];sx=cam['width']/2/f;sy=cam['height']/2/f
 for plane in (lambda p:p[2]-cam['near'],lambda p:p[0]+sx*p[2],lambda p:sx*p[2]-p[0],lambda p:p[1]+sy*p[2],lambda p:sy*p[2]-p[1]):
  if not vertices:return []
  out=[];previous=vertices[-1];a=plane(previous)
  for current in vertices:
   b=plane(current)
   if (a>=0)!=(b>=0):
    t=a/(a-b);out.append([x+(y-x)*t for x,y in zip(previous,current)])
   if b>=0:out.append(current)
   previous=current;a=b
  vertices=out
 return vertices

def python_triangle(ps,uvs,rgb,owner,texture,brightness,pixels,depth,owners,w,h):
 a,b,c=ps;den=(b[1]-c[1])*(a[0]-c[0])+(c[0]-b[0])*(a[1]-c[1])
 if abs(den)<1e-8:return 0
 x0=max(0,math.ceil(min(p[0] for p in ps)-.5));x1=min(w-1,math.floor(max(p[0] for p in ps)-.5));y0=max(0,math.ceil(min(p[1] for p in ps)-.5));y1=min(h-1,math.floor(max(p[1] for p in ps)-.5))
 for y in range(y0,y1+1):
  for x in range(x0,x1+1):
   u=((b[1]-c[1])*(x+.5-c[0])+(c[0]-b[0])*(y+.5-c[1]))/den;vv=((c[1]-a[1])*(x+.5-c[0])+(a[0]-c[0])*(y+.5-c[1]))/den;q=1-u-vv
   if min(u,vv,q)<-1e-8:continue
   inv=u*a[2]+vv*b[2]+q*c[2];idx=y*w+x
   if inv<=depth[idx]:continue
   color=rgb
   if texture:
    tw,th,data=texture;tu=(u*a[2]*uvs[0][0]+vv*b[2]*uvs[1][0]+q*c[2]*uvs[2][0])/inv;tv=(u*a[2]*uvs[0][1]+vv*b[2]*uvs[1][1]+q*c[2]*uvs[2][1])/inv;at=(min(th-1,int(tv%1*th))*tw+min(tw-1,int(tu%1*tw)))*4
    if data[at+3]<128:continue
    color=[min(255,round(data[at+k]*brightness)) for k in range(3)]
   pixels[idx*3:idx*3+3]=bytes(color);depth[idx]=inv;owners[idx]=owner
 return 1

def render(scene,width,height,*,yaw=-.75,elevation=.62,zoom=1,mode='content',selected=None,pan=(0,0),show_floor=True,hidden_ids=(),world_offset=(0,0,0),eye=None,show_axes=True,**unused):
 start=time.perf_counter();lib.register_scene_assets(scene);width=max(32,int(width));height=max(32,int(height));hidden_ids=frozenset(hidden_ids)
 cam=camera(scene,width,height,yaw,elevation,mode,selected,hidden_ids,eye,world_offset)
 pixels=bytearray(bytes(v.BG)*(width*height));depth=array('f',[float('-inf')])*(width*height);owners=array('H',[0])*(width*height);ids=[''];triangles=0;light=v.unit([-.4,.85,-.55])
 native=fast_raster.Raster(pixels,depth,owners,width,height) if fast_raster.PERSPECTIVE_AVAILABLE else None
 if native:native.set_camera(cam,light)
 for o in scene['objects']:
  if o['id'] in hidden_ids or o['prefab']=='spawn' or (o['id']=='floor' and not show_floor) or (o.get('template_background') and o['id']!=selected):continue
  ids.append(o['id']);owner=len(ids)-1;hexcol=v.COLORS[o['prefab']];base=[int(hexcol[i:i+2],16) for i in (1,3,5)]
  if o['id']=='floor':base=[78,92,79]
  parts={o['id']+'_'+p['name']:p for p in lib.asset(o['asset_id'])['parts']} if o['prefab']=='native' else {}
  for name,vertices,faces,normals,uvs in v._prepared(v.geometry_key(o)):
   part=parts.get(name)
   if o.get('from_river_template') and part and 'ignoreRender' in e.wb.display(part['material'].get('property_hex','')):continue
   tid=part['texture_id'] if part else o.get('texture_id');texture=lib.sampler(tid) if tid else None;double=bool(part)
   if o['prefab']=='reference':
    col=next(p['color'] for p in e.reference_asset()['parts'] if p['name']==name);base=[int(col[i:i+2],16) for i in (1,3,5)]
   if native:
    triangles+=native.mesh(v._packed_mesh(v.geometry_key(o),name),base,owner,texture,double_sided=double);continue
   points=[camera_point(p,cam) for p in vertices]
   for face,n,uv in zip(faces,normals,uvs):
    front=e.dot(n,e.sub(cam['eye'],vertices[face[0]]))>1e-7
    if not front:
     if not double:continue
     n=[-k for k in n]
    brightness=.5+.5*max(0,e.dot(n,light));rgb=[min(255,round(b*brightness)) for b in base];poly=clip([points[i]+list(pair) for i,pair in zip(face,uv)],cam)
    for j in range(1,len(poly)-1):
     tri=[poly[0],poly[j],poly[j+1]];ps=[(width/2+p[0]*cam['focal']/p[2],height/2-p[1]*cam['focal']/p[2],1/p[2]) for p in tri]
     triangles+=python_triangle(ps,[p[3:] for p in tri],rgb,owner,texture,brightness,pixels,depth,owners,width,height)
 im=Image.frombytes('RGB',(width,height),bytes(pixels));draw=ImageDraw.Draw(im)
 for o in scene['objects']:
  if o['id'] in hidden_ids or o['prefab']!='spawn':continue
  p=project(o['position'],cam)
  if p:
   xx,yy,z=round(p[0]),round(p[1]),p[2]
   if 5<=xx<width-5 and 5<=yy<height-5 and z>=depth[yy*width+xx]-1e-6:
    col='#ff777a' if o['team']=='red' else '#69baff';draw.line((xx,yy,xx,yy-13),fill=col,width=2);draw.ellipse((xx-4,yy-18,xx+4,yy-10),fill=col,outline='white')
 if show_axes:
  cx,cy=39,height-37
  for axis,p,col in [('X',[1,0,0],'#ff9898'),('Y',[0,1,0],'#a8f2a8'),('Z',[0,0,1],'#8dc6ff')]:
   ex=cx+e.dot(p,cam['right'])*23;ey=cy-e.dot(p,cam['up'])*23;draw.line((cx,cy,ex,ey),fill=col,width=2);draw.text((ex+2,ey-5),axis,fill=col)
 return im,dict(hidden_ids=tuple(sorted(hidden_ids)),camera=cam,depth=depth,owners=owners,ids=ids,triangles=triangles,render_ms=(time.perf_counter()-start)*1000,renderer='native CPU perspective' if native else 'Python perspective fallback')
