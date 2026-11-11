"""Read-only source packs -> named, individually embedded project objects."""
from pathlib import Path
import json,gzip,base64,hashlib,subprocess,copy,math,io,os,re,threading
from PIL import Image
import engine as e,wb_codec as wb
from x_native import Document
def digest(data):return hashlib.sha256(data).hexdigest()
def seed():
 file=e.ASSETS/'map-object-index.json.gz'
 return json.loads(gzip.decompress(file.read_bytes())) if file.is_file() else dict(names={},files=[],textures=[])

def read_cli():
 path=os.environ.get('BFMB_PACK_READER','').strip()
 if path and not Path(path).is_absolute():raise ValueError('BFMB_PACK_READER 必須是自備可信工具的完整路徑。')
 cli=Path(path) if path else e.CLI
 if not cli.is_file():raise ValueError('社群版未附讀包工具；請自備相容的 PKNPacker.Cli 並設定 BFMB_PACK_READER，或從建圖教學連接離線物件庫。')
 return cli
def b64(data):return base64.b64encode(data).decode('ascii')
class MapLibrary:
 def __init__(self,root,cache):
  from online_maps import source_root,cached_index
  self.root=source_root(root);self.cache=Path(cache);self.cache.mkdir(parents=True,exist_ok=True);self.index=seed();self.doc_key=None;self.doc=None;self.commands=[]
  self._layer_cache={};self._wb_cache={};self._texture_cache={}
  self.index=cached_index(self)
 def command(self,args):
  p=subprocess.run(list(map(str,args)),capture_output=True,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0));self.commands.append(dict(command=list(map(str,args)),exit=p.returncode,stdout=p.stdout.decode('utf-8','replace'),stderr=p.stderr.decode('utf-8','replace')))
  if p.returncode:raise ValueError('讀取素材失敗：'+p.stderr.decode('utf-8','replace')[-400:]+p.stdout.decode('utf-8','replace')[-400:])
  return p.stdout
 def refresh_index(self):
  cli=read_cli();maps=[];textures=[];warnings=[]
  for pack in sorted((self.root/'Packs').glob('*.pkn')):
   if not pack.name.lower().startswith(('maps','ddsmaps')):continue
   try:listed=json.loads(self.command([cli,'list',pack,'--quiet']))
   except Exception as error:warnings.append(dict(package=pack.name,error=str(error)));continue
   for row in listed['results'][0]['entries']:
    path=row['path'].replace('\\','/');item=dict(path=path,package=pack.name,size=row['size'])
    if path.lower().endswith(('.dds','.tga','.png','.jpg','.bmp')):textures.append(item)
    elif path.lower().startswith('maps/'):maps.append(item)
  if not any(r['path'].lower().endswith('.wb') for r in maps):raise ValueError('這個來源沒有可讀取的地圖WB資源包')
  self.index=dict(self.index,files=maps,textures=textures,source_warnings=warnings);return self.index
 def entries(self,key):return [r for r in self.index['files'] if r['path'].split('/')[1:2]==[key]]
 def layers(self,key):
  rows=self.entries(key);result=[]
  for r in rows:
   if not r['path'].lower().endswith('.wb'):continue
   versions=[v for v in rows if v['path'].lower()==r['path'].lower()]
   xs=[v for v in rows if v['path'].lower()==r['path'][:-3].lower()+'.x']
   xp=next((v for v in xs if v['package']==r['package']),None) or (sorted(xs,key=lambda v:v['package'])[-1] if xs else None)
   base=Path(r['path']).stem;name=base+(' ['+r['package']+']' if len(versions)>1 else '')
   result.append(dict(name=name,base_name=base,wb=r,x=xp,version_count=len(versions),x_resolution='same-package' if xp and xp['package']==r['package'] else 'listed-source-package'))
  return sorted(result,key=lambda r:(r['base_name'].lower()!='track',r['base_name'].lower(),r['wb']['package']))
 def layer_payload(self,key,layer):
  pair=(key,layer)
  if pair not in self._layer_cache:
   info=next(r for r in self.layers(key) if r['name']==layer)
   if not info['x']:raise ValueError('此圖層沒有對應X模型')
   wr=self.read(info['wb']);xr=self.read(info['x']);docid=digest(xr)
   self._layer_cache[pair]=(wr,xr,docid,Document(xr),wb.decode(wr))
   if len(self._layer_cache)>3:self._layer_cache.pop(next(iter(self._layer_cache)))
  return self._layer_cache[pair]
 def read(self,entry):
  if entry['size']>64_000_000:raise ValueError('來源單檔超過64MB上限')
  pack=self.root/'Packs'/entry['package']
  if Path(entry['package']).name!=entry['package'] or not pack.is_file():raise ValueError('來源資源包不存在')
  st=pack.stat();key=digest((str(self.root)+entry['package']+str(st.st_mtime_ns)+str(st.st_size)+entry['path']).encode());out=self.cache/(key+Path(entry['path']).suffix)
  if not out.exists():
   tmp=self.cache/(key+'.pending');self.command([read_cli(),'extract',pack,'--entry',entry['path'],'--target',tmp,'--quiet']);tmp.replace(out)
  raw=out.read_bytes()
  # Cache is disposable; imported assets are stored inside the project, not here.
  files=sorted([p for p in self.cache.iterdir() if p.is_file() and not p.name.startswith('index-')],key=lambda p:p.stat().st_mtime);total=sum(p.stat().st_size for p in files)
  for p in files:
   if total<=96_000_000:break
   if p!=out and p.resolve().is_relative_to(self.cache.resolve()):total-=p.stat().st_size;p.unlink()
  return raw
 def list_objects(self,key,layer):
  info=next(r for r in self.layers(key) if r['name']==layer)
  pair=(key,layer)
  if pair not in self._wb_cache:self._wb_cache[pair]=wb.decode(self.read(info['wb']))
  doc=self._wb_cache[pair];rows=[]
  seen={}
  for rec in doc['records']:
   if rec['kind']!=0:continue # control markers are not drawable meshes
   props=[wb.display(m.get('property_hex','')) for m in rec['materials']];name=wb.display(rec['name_hex']);seen[name]=seen.get(name,0)+1;display=name if seen[name]==1 else name+' [同名#'+str(seen[name])+']';rows.append(dict(name=display,source_name=name,materials=len(rec['materials']),flags=sorted(set(re.findall(r'<([A-Za-z][A-Za-z0-9]*)',' '.join(props)))-{'property'}),has_model=bool(info['x'])))
  records=[r for r in doc['records'] if r['kind']==0]
  for row,rec in zip(rows,records):
   row['material_properties']=[wb.display(m.get('property_hex','')) for m in rec['materials']]
   row['surface_hex']=rec.get('surface_property_hex','')
  return rows
 def texture(self,ref,key):
  if ref in ('No Texture',''):return None,None
  if (ref,key) in self._texture_cache:return self._texture_cache[(ref,key)]
  normalized=ref.replace('\\','/').strip('/').lower();name=normalized.rsplit('/',1)[-1];stem=Path(name).stem.lower()
  aliases=[r for r in self.index['textures'] if Path(r['path']).stem.lower()==stem]
  terms={re.sub(r'\d+$','',p.lower()) for p in key.removeprefix('rel_').split('_') if len(p)>2}
  ranked=[];ignored=0
  for row in aliases:
   path=row['path'].replace('\\','/').strip('/').lower();directory=path.rsplit('/',1)[0];refdir=normalized.rsplit('/',1)[0] if '/' in normalized else ''
   local=('/'+key.lower()+'/') in ('/'+path+'/')
   explicit=bool(refdir) and (directory==refdir or directory.endswith('/'+refdir) or directory.removeprefix('dds/')==refdir.removeprefix('dds/'))
   # Installed editor maps are separate asset namespaces, not fallback native
   # dependencies. They may only resolve their own or an explicit qualified ref.
   if '/rel_bfeditor_' in '/'+path and not (local or explicit):ignored+=1;continue
   scope=0 if explicit else 1 if local else 2 if '/texture/common/' in '/'+path else 3 if '/texture/level/' in '/'+path else 4 if any('/'+t+'/' in '/'+directory+'/' for t in terms) else 5
   # DdsMapsTexture is the client's native texture store; PNG/TGA names in WB
   # legitimately address its DDS equivalent. Do not compare compressed files
   # bytewise against authoring-image aliases or unrelated map namespaces.
   native_dds=path.endswith('.dds') and (path.startswith('dds/') or row['package'].lower().startswith('ddsmaps'))
   ranked.append(((scope,0 if native_dds else 1),path,row))
  if not ranked:raise ValueError('缺少原生貼圖：'+ref+'（來源命名空間內找不到；不以其他自製圖或占位圖冒充）')
  ranked.sort(key=lambda v:(v[0],v[1],v[2]['package']));rank=ranked[0][0];best=[v[2] for v in ranked if v[0]==rank];picked=best[0];raw=self.read(picked)
  def pixels(blob):
   image=Image.open(io.BytesIO(blob))
   if image.width*image.height>16_777_216:raise ValueError('原生貼圖尺寸過大')
   return image.size,image.convert('RGBA').tobytes()
  signature=pixels(raw)
  if any(pixels(self.read(row))!=signature for row in best[1:]):raise ValueError('同一原生來源層級仍有不同貼圖，拒絕猜測：'+name+'；'+', '.join(r['package']+':'+r['path'] for r in best))
  im=Image.open(io.BytesIO(raw))
  if im.width*im.height>16_777_216:raise ValueError('原生貼圖尺寸過大')
  im=im.convert('RGBA');buf=io.BytesIO();im.save(buf,format='PNG');png=buf.getvalue();tid='Q'+digest(png)[:20]
  info=dict(id=tid,name=ref.replace('\\','/').rsplit('/',1)[-1],png=b64(png),size=list(im.size),source=picked,source_ref=ref,source_sha256=digest(raw),family='地圖物件',resolution=dict(schema='qualified-native-namespace-v1',priority=list(rank),equal_priority_aliases=len(best),excluded_other_editor_maps=ignored,rgba_sha256=digest(signature[1])))
  if raw[:4]==b'DDS ':info.update(native_dds_base64=b64(raw),native_dds_sha256=digest(raw))
  result=(tid,info);self._texture_cache[(ref,key)]=result;return result
 def import_object(self,key,layer,name,allow_missing_textures=False):
  info=next(r for r in self.layers(key) if r['name']==layer)
  if not info['x']:raise ValueError('此圖層只有WB控制資料，沒有對應X模型')
  wr,xr,docid,document,decoded=self.layer_payload(key,layer)
  self.doc=document;self.doc_key=docid
  if '[同名#' in name:raise ValueError('同名來源無法唯一對應模型；保留列表，不猜測匯入')
  matching=[r for r in decoded['records'] if r['kind']==0 and wb.display(r['name_hex'])==name]
  if len(matching)>1:raise ValueError('來源存在多個同名物件，無法唯一對應模型')
  rec=matching[0] if matching else None
  if rec is None:raise ValueError('來源WB沒有此物件')
  geo=self.doc.read(name)
  if not hasattr(self.doc,'animation_targets'):
   from native_animation import parse as parse_animation
   has_sets=any(t==1 and v=='AnimationSet' and not (i and (self.doc.tx[i-1][0]==31 or self.doc.tx[i-1]==(1,'template'))) for i,(t,v) in enumerate(self.doc.tx))
   animation_sets=parse_animation(xr)['sets'] if has_sets else []
   self.doc.animation_targets={n for aset in animation_sets for track in aset['tracks'] for n in track['targets']}
  frame_targeted=any(n in self.doc.animation_targets for n in geo['frames'])
  vs=geo['vertices'];lo=[min(v[i] for v in vs) for i in range(3)];hi=[max(v[i] for v in vs) for i in range(3)];mid=[(lo[i]+hi[i])/2 for i in range(3)];parts=[];textures={};unresolved=[]
  for slot in sorted(set(geo['material_slots'])):
   matname=geo['material_names'][slot] if slot<len(geo['material_names']) else None;mat=next((m for m in rec['materials'] if wb.display(m.get('name_hex',''))==matname),None)
   if mat is None and slot in rec['material_indices']:mat=rec['materials'][rec['material_indices'].index(slot)]
   if mat is None and len(rec['materials'])==1:mat=rec['materials'][0]
   if mat is None and not rec['materials']:mat=dict(texture_hex=wb.text('No Texture'))
   if mat is None:raise ValueError('材質別名無法對應WB，拒絕猜測碰撞旗標')
   mat=copy.deepcopy(mat);reference=wb.display(mat['texture_hex'])
   try:tid,tinfo=self.texture(reference,key)
   except Exception as error:
    if not allow_missing_textures:raise
    im=Image.new('RGBA',(32,32))
    for y in range(32):
     for x in range(32):im.putpixel((x,y),(230,35,200,255) if (x//8+y//8)%2 else (35,35,35,255))
    buf=io.BytesIO();im.save(buf,format='PNG');png=buf.getvalue();tid='Q'+digest(png)[:20]
    tinfo=dict(id=tid,name='UNRESOLVED_TEXTURE_CHECKER',png=b64(png),size=[32,32],family='讀取器占位貼圖')
    unresolved.append(dict(reference=reference,error=str(error),placeholder_texture=tid,material_slot=slot))
   if tinfo:textures[tid]=tinfo
   if 'has_lightmap' in mat:mat['has_lightmap']=0;mat.pop('lightmap_hex',None)
   values=geo['material_values'][slot] if slot<len(geo['material_values']) else [1,1,1,1,0,0,0,0,0,0,0];vout=[];uvout=[];nout=[];faces=[]
   for fi,poly in enumerate(geo['polygons']):
    if geo['material_slots'][fi]!=slot:continue
    for k in range(1,len(poly)-1):
     positions=[0,k+1,k] if geo['flip_winding'] else [0,k,k+1];indices=[poly[q] for q in positions];tri=[vs[q] for q in indices];normal=e.cross(e.sub(tri[1],tri[0]),e.sub(tri[2],tri[0]));length=math.sqrt(e.dot(normal,normal))
     if length<1e-9:continue
     start=len(vout);vout.extend([[v[i]-mid[i] for i in range(3)] for v in tri]);uvout.extend([geo['uv'][q] for q in indices]);faces.append([start,start+1,start+2]);normals=geo['normals'];np=geo['normal_polygons']
     nout.extend([normals[np[fi][q]] for q in positions] if normals and np else [[n/length for n in normal]]*3)
   if faces:parts.append(dict(name='p'+str(slot),vertices=vout,faces=faces,uv=uvout,normals=nout,material=mat,material_values=values,texture_id=tid))
  if not parts:raise ValueError('此物件沒有可匯入的有效三角面')
  rawcenter=struct_unpack_center(rec['center_bits']);flags=' '.join(wb.display(m.get('property_hex','')) for m in rec['materials']);category='decoration' if layer.lower().startswith('sky') or 'ignoreCollision' in flags else 'map_object'
  asset=dict(family='地圖物件',category=category,label=key+' / '+layer+' / '+name,size=[hi[i]-lo[i] for i in range(3)],original_bounds=[lo,hi],source_center_offset=[rawcenter[i]-mid[i] for i in range(3)],surface_property_hex=rec['surface_property_hex'],parts=parts,source=dict(map=key,mesh=name,entry=info['x']['path'],package=info['x']['package'],x_sha256=docid,wb_sha256=digest(wr),default_frames=geo['frames'],default_matrix=geo['matrix'],frame_animation_targeted=frame_targeted),unresolved_textures=unresolved,source_note='原生網格／UV／旗標；靜態預設姿勢。遊戲內碰撞待確認。')
  from native_labels import apply_asset_labels
  apply_asset_labels(asset,key)
  payload=json.dumps(asset,ensure_ascii=False,separators=(',',':'),allow_nan=False).encode();aid='U'+digest(payload)[:20];asset['id']=aid;blob=gzip.compress(json.dumps(asset,ensure_ascii=False,separators=(',',':'),allow_nan=False).encode(),mtime=0)
  return dict(aid=aid,asset=b64(blob),textures=textures,summary=dict(name=name,size=asset['size'],source=asset['source'],parts=len(parts)),unresolved_textures=unresolved)
def struct_unpack_center(bits):
 import struct
 return struct.unpack('<3f',struct.pack('<3I',*bits))
