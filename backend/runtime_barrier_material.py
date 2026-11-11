"""Preserve material UV animation and original names for the narrow native-wall opt-in.
Not a geometry/skeleton animation exemption; start_barriers.authored_boundary remains mandatory.
"""
import base64,copy,hashlib,io,re,struct
from pathlib import PurePosixPath

def emit_native_material(part,key,extra_files,definitions,native_material,lib,wb):
 mat=copy.deepcopy(part['material']);name=wb.display(mat['name_hex']);filename=wb.display(mat['texture_hex'])
 if not re.fullmatch(r'[A-Za-z0-9_.~\-]+',name) or not re.fullmatch(r'[A-Za-z0-9_.\-]+',filename):raise ValueError('原生重生牆材質／貼圖名稱不安全')
 if mat.get('texture_field')!=0:raise ValueError('原生重生牆單槽材質編號必須為0')
 info=lib.texture_info(part['texture_id']);blob=info.get('native_dds_base64','')
 if len(blob)>44_000_000:raise ValueError('原生重生牆貼圖過大')
 raw=base64.b64decode(blob,validate=True)
 if len(raw)<128 or len(raw)>32_000_000 or raw[:4]!=b'DDS ':raise ValueError('缺少已綁定的原生DDS')
 digest=hashlib.sha256(raw).hexdigest()
 if digest!=info.get('native_dds_sha256') or digest!=info.get('source_sha256'):raise ValueError('原生重生牆DDS雜湊與來源不符')
 h,w=struct.unpack_from('<II',raw,12)
 if [w,h]!=list(map(int,info['size'])):raise ValueError('原生重生牆DDS尺寸不符')
 stem=PurePosixPath(filename).stem;dds=stem+'.dds'
 for path in ('Maps/'+key+'/'+dds,'Dds/Maps/'+key+'/'+dds):
  if path in extra_files and extra_files[path]!=raw:raise ValueError('原生重生牆同名貼圖衝突')
  extra_files[path]=raw
 # Keep original .tga/.png references, plus original DDS mip payload at the local DDS alias.
 image=lib.image(part['texture_id']);buf=io.BytesIO();ext=PurePosixPath(filename).suffix.lower()
 image.save(buf,format='TGA' if ext=='.tga' else 'PNG' if ext=='.png' else 'DDS')
 payload=buf.getvalue();path='Maps/'+key+'/'+filename
 if path in extra_files and extra_files[path]!=payload:raise ValueError('原生重生牆貼圖別名衝突')
 extra_files[path]=payload
 declaration=native_material(name,part['material_values'],filename)
 # Native walls share material declarations; deduplicate only byte-identical declarations.
 seen=getattr(emit_native_material,'_unused',None)
 if declaration not in definitions:
  marker=name.encode('ascii')
  # Export-scoped deduplication: conflict checks use the existing generated declarations only.
  for existing in definitions:
   if marker in existing and existing!=declaration:raise ValueError('原生重生牆材質名稱衝突')
  definitions.append(declaration)
 return name,0,mat
