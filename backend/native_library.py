"""Small curated static native library; coordinates/UVs remain native 1:1."""
from pathlib import Path
import sys,json,gzip,math,copy,base64,threading,io,collections
from functools import lru_cache
from PIL import Image
import os
ROOT=Path(os.environ.get('BFMB_NATIVE_ASSETS',Path(__file__).resolve().parent/'assets'))/'native'
_context=threading.local()
def checked_texture_id(tid):
 if not isinstance(tid,str) or not tid or len(tid)>160 or tid!=tid.rstrip(' .') or tid in ('.','..') or any(ord(c)<32 or c in '/\\:*?"<>|' for c in tid) or tid.split('.')[0].upper() in {'CON','NUL','PRN','AUX',*(f'COM{i}' for i in range(1,10)),*(f'LPT{i}' for i in range(1,10))}:raise ValueError('不安全的貼圖識別碼')
 return tid
def register_scene_assets(scene):
 for tid,info in scene.get('map_textures',{}).items():
  checked_texture_id(tid)
  if not isinstance(info,dict) or not isinstance(info.get('png'),str):raise ValueError('工程貼圖需內嵌 PNG，不可指向電腦檔案')
 _context.assets=scene.get('map_assets',{});_context.textures=scene.get('map_textures',{})
def decode_blob(value,limit):
 raw=base64.b64decode(value,validate=True)
 if len(raw)>limit:raise ValueError('內嵌素材過大')
 return raw
@lru_cache(maxsize=1)
def manifest():return json.loads((ROOT/'library.json').read_text('utf-8'))
@lru_cache(maxsize=512)
def _asset_bound(aid,dynamic):
 if dynamic is not None:
  raw=decode_blob(dynamic,32_000_000)
  with gzip.GzipFile(fileobj=io.BytesIO(raw)) as f:data=f.read(64_000_001)
  if len(data)>64_000_000:raise ValueError('內嵌網格解壓過大')
  result=json.loads(data)
  if result.get('id')!=aid:raise ValueError('內嵌網格ID不一致')
  return result
 if not any(r['id']==aid for r in manifest()['assets']):raise ValueError('未知原生物件 '+str(aid))
 return json.loads(gzip.decompress((ROOT/(aid+'.json.gz')).read_bytes()))
def asset(aid):return _asset_bound(aid,getattr(_context,'assets',{}).get(aid))
asset.cache_clear=_asset_bound.cache_clear
asset.cache_info=_asset_bound.cache_info

def texture_info(tid):
 checked_texture_id(tid)
 dynamic=getattr(_context,'textures',{}).get(tid)
 return dynamic if dynamic is not None else next(r for r in manifest()['textures'] if r['id']==tid)
@lru_cache(maxsize=8)
def _image_bound(tid,png,file):
 if png is not None:source=io.BytesIO(decode_blob(png,32_000_000))
 else:
  rel=Path(file)
  if rel.is_absolute() or not (ROOT/rel).resolve().is_relative_to(ROOT.resolve()):raise ValueError("非法素材來源路徑")
  source=ROOT/rel
 im=Image.open(source)
 if im.width*im.height>16_777_216:raise ValueError('內嵌貼圖尺寸過大')
 im=im.convert('RGBA');im.load();return im
def image(tid):
 info=texture_info(tid);return _image_bound(tid,info.get('png'),info.get('file'))
image.cache_clear=_image_bound.cache_clear
image.cache_info=_image_bound.cache_info
_samples=collections.OrderedDict();_sample_bytes=0;_sample_lock=threading.RLock()
def sampler(tid):
 global _sample_bytes
 info=texture_info(tid);key=(tid,info.get('png'),info.get('file'))
 with _sample_lock:
  if key in _samples:_samples.move_to_end(key);return _samples[key]
 im=image(tid);value=(im.width,im.height,im.tobytes())
 with _sample_lock:
  old=_samples.pop(key,None)
  if old:_sample_bytes-=len(old[2])
  while _samples and _sample_bytes+len(value[2])>96_000_000:_,gone=_samples.popitem(last=False);_sample_bytes-=len(gone[2])
  _samples[key]=value;_sample_bytes+=len(value[2])
 return value
def rotate(v,angle):
 c,s=math.cos(angle),math.sin(angle);return [v[0]*c+v[2]*s,v[1],-v[0]*s+v[2]*c]
def parts(o):
 p=o['position'];angle=math.radians(o.get('rotation',0));result=[];scale=scale_factors(o)
 for part in asset(o['asset_id'])['parts']:
  vs=[[p[i]+q for i,q in enumerate(rotate([v[k]*scale[k] for k in range(3)],angle))] for v in part['vertices']]
  normals=[]
  for n in part['normals']:
   v=[n[k]/scale[k] for k in range(3)];length=math.sqrt(sum(x*x for x in v));normals.append(rotate([x/length for x in v] if length else v,angle))
  result.append((part,vs,normals))
 return result
def scale_factors(o):
 source=asset(o['asset_id'])['size'];result=[]
 for a,b in zip(o['size'],source):
  if b<=1e-6:
   if abs(a-b)>1e-6:raise ValueError('原生零厚度平面不能用縮放增加厚度，請另放實體積木')
   result.append(1.)
  elif a<=0 or not math.isfinite(a):raise ValueError('物件尺寸必須大於0')
  else:result.append(a/b)
 return result
def geometries(o):return [(o['id']+'_'+part['name'],vs,part['faces']) for part,vs,ns in parts(o)]
def object_for(aid,ident,x,z,top):
 a=asset(aid);size=a['size'];return dict(id=ident,prefab='native',asset_id=aid,position=[x,top+size[1]/2,z],size=list(size),rotation=0)
def appearance(tid):
 # A texture swatch never changes collision/ground/bullet flags.
 for item in manifest()['assets']:
  for part in asset(item['id'])['parts']:
   if part['texture_id']==tid:return copy.deepcopy(part['material']),part['material_values']
 return None,[1,1,1,1,0,0,0,0,0,0,0]
