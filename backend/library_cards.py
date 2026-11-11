"""Bounded actual-mesh thumbnails for static native and basic/curated entries."""
from pathlib import Path
import json,gzip,math,hashlib,time,copy
from array import array
from io import BytesIO
from PIL import Image,ImageColor
import full_catalogue as fc,fast_raster as raster
SCHEMA='native-card-v2-source-bound'
MAX_CACHE=32*1024*1024

def render_asset(asset,load_texture,target):
 parts=[p for p in asset['parts'] if 'ignoreRender' not in bytes.fromhex(p.get('material',{}).get('property_hex','')).decode('utf-8','replace') and p.get('faces')]
 if not parts:return 'native_invisible'
 if sum(len(p['faces']) for p in parts)>24000:return 'heavy'
 if not raster.BATCH_AVAILABLE:return 'renderer_unavailable'
 points=[v for p in parts for v in p['vertices']];lo=[min(v[i] for v in points) for i in range(3)];hi=[max(v[i] for v in points) for i in range(3)];origin=[(lo[i]+hi[i])/2 for i in range(3)]
 yaw=.65;elev=.4;ca,sa=math.cos(yaw),math.sin(yaw);ce,se=math.cos(elev),math.sin(elev);right=[ca,0,-sa];up=[-sa*se,ce,-ca*se];toward=[sa*ce,se,ca*ce]
 dot=lambda v,w:sum(a*b for a,b in zip(v,w));project=lambda v,w:dot([v[i]-origin[i] for i in range(3)],w);xs=[project(v,right) for v in points];ys=[project(v,up) for v in points]
 width,height=144,108;scale=min((width-16)/max(.00001,max(xs)-min(xs)),(height-16)/max(.00001,max(ys)-min(ys)));pixels=bytearray(bytes([24,34,46])*(width*height));depth=array('f',[float('-inf')])*(width*height);owners=array('H',[0])*(width*height)
 render=raster.Raster(pixels,depth,owners,width,height);render.set_camera(dict(origin=origin,right=right,up=up,toward=toward,scale=scale,pan=(0,0)),[-.4,.85,-.55]);samplers={}
 for p in parts:
  vertices=p['vertices'];faces=p['faces'];uv=p.get('uv',[[0,0]]*len(vertices));normals=[];faceuv=[]
  for f in faces:
   a,b,c=[vertices[i] for i in f];u=[b[i]-a[i] for i in range(3)];v=[c[i]-a[i] for i in range(3)];n=[u[1]*v[2]-u[2]*v[1],u[2]*v[0]-u[0]*v[2],u[0]*v[1]-u[1]*v[0]];length=math.sqrt(dot(n,n));normals.append([x/max(length,1e-20) for x in n]);faceuv.append([uv[i] for i in f])
  tid=p.get('texture_id');sampler=None
  if tid:
   if tid not in samplers:
    image=load_texture(tid)
    if image is None:return 'missing_texture'
    image=image.convert('RGBA');image.thumbnail((256,256));samplers[tid]=(image.width,image.height,image.tobytes())
   sampler=samplers[tid]
  values=p.get('material_values',[.88,.88,.88]);color=[max(0,min(255,round(float(v)*255))) for v in values[:3]]
  render.mesh(raster.Mesh(vertices,faces,normals,faceuv),color,1,sampler)
 if not any(owners):return 'no_visible_pixels'
 temp=target.with_suffix('.pending');Image.frombytes('RGB',(width,height),bytes(pixels)).save(temp,format='PNG');temp.replace(target);return 'ready'

def template_asset(item):
 import engine as e,native_library as lib
 kind=item.get('kind','');aid=item.get('asset_id')
 if aid:
  if aid not in {x['id'] for x in lib.manifest()['assets']}:return None
  return copy.deepcopy(lib.asset(aid))
 if kind in ['spawn','reference']:return None
 if kind not in e.KINDS:raise ValueError('未知基本縮圖類型')
 size=item.get('size',e.prefab_size(kind))
 if len(size)!=3 or any(type(v) not in [int,float] or not math.isfinite(v) or not 0<v<=100000 for v in size):raise ValueError('縮圖尺寸無效')
 o=dict(id='thumbnail',prefab=kind,size=size,position=[0,0,0],rotation=0)
 if kind=='stairs':o['steps']=4
 parts=[];rgb=ImageColor.getrgb(str(item.get('color','#e1e1e1')))
 for name,vs,faces in e.geometries(o):
  vertices=[];uv=[];out=[]
  for face in faces:
   start=len(vertices);vertices.extend(vs[i] for i in face);uv.extend(e.face_uv(vs,face));out.append([start,start+1,start+2])
  parts.append(dict(name=name,vertices=vertices,faces=out,uv=uv,material={},material_values=[v/255 for v in rgb[:3]],texture_id=None))
 return dict(parts=parts)

def execute(request):
 ids=request.get('asset_ids',[]);items=request.get('template_items',{})
 if not isinstance(ids,list) or len(ids)>12 or any(not isinstance(x,str) for x in ids) or not isinstance(items,dict) or len(items)>12:raise ValueError('縮圖批次最多12個ID')
 cache=Path(request.get('shared_data',request['work']))/'Thumbnails';cache.mkdir(parents=True,exist_ok=True);con=fc.connection();cards=[]
 for aid in dict.fromkeys(ids):
  try:
   item=items.get(aid)
   if item is not None:
    if not aid.startswith('template:') or not isinstance(item,dict):raise ValueError('縮圖模板輸入無效')
    token=hashlib.sha256((SCHEMA+json.dumps(item,sort_keys=True)).encode()).hexdigest();target=cache/(token+'.png')
    if target.is_file():target.touch();cards.append(dict(asset_id=aid,state='ready',path=str(target),cache_hit=True));continue
    asset=template_asset(item)
    if asset is None:cards.append(dict(asset_id=aid,state='requires_group_preview'));continue
    import native_library as lib
    state=render_asset(asset,lambda tid:lib.image(tid).copy(),target)
   else:
    row=con.execute('SELECT * FROM entries WHERE id=?',(aid,)).fetchone()
    if row is None:cards.append(dict(asset_id=aid,state='unknown'));continue
    if not row['available']:cards.append(dict(asset_id=aid,state='needs_source'));continue
    token=hashlib.sha256((SCHEMA+row['fingerprint']+row['textures_json']).encode()).hexdigest();target=cache/(token+'.png')
    if target.is_file():target.touch();cards.append(dict(asset_id=aid,state='ready',path=str(target),cache_hit=True));continue
    asset=json.loads(gzip.decompress(fc.read_file(row['model_file'])));textures=json.loads(row['textures_json'])
    def load(tid):
     if tid not in textures:return None
     info=json.loads(gzip.decompress(fc.read_file(textures[tid])))
     return Image.open(BytesIO(fc.read_file(info['_png_file']))) if '_png_file' in info else None
    state=render_asset(asset,load,target)
   card=dict(asset_id=aid,state=state,cache_hit=False)
   if state=='ready':card['path']=str(target)
   cards.append(card)
  except (ValueError,OSError,KeyError,IndexError,StopIteration) as error:cards.append(dict(asset_id=aid,state='error',error=str(error)[:160]))
 con.close();files=sorted(cache.glob('*.png'),key=lambda p:p.stat().st_mtime);total=sum(p.stat().st_size for p in files);keep={Path(x['path']) for x in cards if 'path' in x}
 for p in files:
  if total<=MAX_CACHE:break
  if p in keep:continue
  total-=p.stat().st_size;p.unlink()
 return dict(cards=cards,request_token=request.get('request_token',0),cache_bytes=total,cache_limit_bytes=MAX_CACHE,source_written=False,game_written=False,scene_unchanged=True)
