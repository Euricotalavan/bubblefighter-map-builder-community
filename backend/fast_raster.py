"""Optional renderer-only native acceleration with an automatic Python fallback."""
from pathlib import Path
import ctypes as c,sys,os
from functools import lru_cache
ROOT=Path(getattr(sys,'_MEIPASS',Path(__file__).resolve().parent))
_dll=None;error=''
try:
 if os.environ.get('BFMAP_PYTHON_RASTER')=='1':raise OSError('forced Python fallback')
 _dll=c.CDLL(str(ROOT/'bin/preview_raster.dll'))
 _dll.raster_version.restype=c.c_int
 if _dll.raster_version() not in (1,2,3):raise OSError('unsupported renderer ABI')
 _dll.raster_triangle.argtypes=[c.c_void_p,c.c_void_p,c.c_void_p,c.c_int,c.c_int,c.c_void_p,c.c_void_p,c.c_uint16,c.c_void_p,c.c_void_p,c.c_int,c.c_int,c.c_double]
 _dll.raster_triangle.restype=c.c_int
except (OSError,AttributeError) as ex:_dll=None;error=str(ex)
BATCH_AVAILABLE=_dll is not None and _dll.raster_version()>=2
if BATCH_AVAILABLE:
 _dll.raster_mesh.argtypes=[c.c_void_p,c.c_void_p,c.c_void_p,c.c_int,c.c_int,c.c_void_p,c.c_int,c.c_void_p,c.c_int,c.c_void_p,c.c_void_p,c.c_void_p,c.c_uint16,c.c_void_p,c.c_void_p,c.c_int,c.c_int]
 _dll.raster_mesh.restype=c.c_int
AVAILABLE=_dll is not None
PERSPECTIVE_AVAILABLE=AVAILABLE and _dll.raster_version()>=3
if PERSPECTIVE_AVAILABLE:
 _dll.raster_mesh_perspective.argtypes=_dll.raster_mesh.argtypes+[c.c_int]
 _dll.raster_mesh_perspective.restype=c.c_int

class Mesh:
 def __init__(self,vertices,faces,normals,uvs):
  self.nv=len(vertices);self.nf=len(faces)
  if len(normals)!=self.nf or len(uvs)!=self.nf or any(len(v)!=3 for v in vertices) or any(len(n)!=3 for n in normals) or any(len(uv)!=3 or any(len(pair)!=2 for pair in uv) for uv in uvs):raise ValueError('preview mesh attribute lengths')
  if self.nv>1000000 or self.nf>1000000 or any(len(f)!=3 or min(f)<0 or max(f)>=self.nv for f in faces):raise ValueError('preview mesh bounds')
  self.vertices=(c.c_double*(self.nv*3))(*(x for v in vertices for x in v))
  self.faces=(c.c_uint32*(self.nf*3))(*(x for f in faces for x in f))
  self.normals=(c.c_double*(self.nf*3))(*(x for n in normals for x in n))
  self.uvs=(c.c_double*(self.nf*6))(*(x for face in uvs for uv in face for x in uv))

class Raster:
 def __init__(self,pixels,depth,owners,width,height):
  self.buffers=[(c.c_uint8*len(pixels)).from_buffer(pixels),(c.c_float*len(depth)).from_buffer(depth),(c.c_uint16*len(owners)).from_buffer(owners)]
  self.width=width;self.height=height;self.texture_cache={}
 def set_camera(self,camera,light):
  self.perspective=camera.get('projection')=='perspective'
  self.camera=(c.c_double*20)(*camera['origin'],*camera['right'],*camera['up'],*camera['toward'],camera['scale'],*camera['pan'],*light,camera.get('focal',0),camera.get('near',0))
 def mesh(self,mesh,rgb,owner,texture,double_sided=True):
  buf=None;tw=th=0
  if texture:
   tw,th,data=texture;key=id(data)
   if key not in self.texture_cache:
    if len(self.texture_cache)>=4:self.texture_cache.pop(next(iter(self.texture_cache)))
    self.texture_cache[key]=(data,c.c_char_p(data))
   buf=self.texture_cache[key][1]
  color=(c.c_uint8*3)(*rgb)
  args=(*self.buffers,self.width,self.height,mesh.vertices,mesh.nv,mesh.faces,mesh.nf,mesh.normals,mesh.uvs,color,owner,self.camera,buf,tw,th)
  count=_dll.raster_mesh_perspective(*args,int(double_sided)) if self.perspective else _dll.raster_mesh(*args)
  if count<0:raise MemoryError('native preview batch buffer/indices invalid')
  return count
 def triangle(self,ps,rgb,owner,uv,texture,brightness):
  p=(c.c_double*9)(*(x for v in ps for x in v));color=(c.c_uint8*3)(*rgb);coords=(c.c_double*6)(*(x for v in uv for x in v)) if texture else None
  buf=None;tw=th=0
  if texture:
   tw,th,data=texture;key=id(data)
   if key not in self.texture_cache:
    if len(self.texture_cache)>=4:self.texture_cache.pop(next(iter(self.texture_cache)))
    self.texture_cache[key]=(data,c.c_char_p(data))
   buf=self.texture_cache[key][1]
  return _dll.raster_triangle(*self.buffers,self.width,self.height,p,color,owner,coords,buf,tw,th,brightness)
