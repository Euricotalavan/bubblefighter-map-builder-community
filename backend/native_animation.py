"""Read-only X animation sets. WB UV-channel semantics stay explicitly raw."""
from pathlib import Path
import json,hashlib,math
from x_native import Document,identity
from project_safety import app
from asset_workshop import asset_of
SOURCES=['https://learn.microsoft.com/en-us/windows/win32/direct3d9/animation','https://learn.microsoft.com/en-us/windows/win32/direct3d9/animationkey']
def parse(raw):
 if len(raw)>32_000_000:raise ValueError('動畫檢視單檔限制32MB')
 d=Document(raw);tx=d.tx;blocks=[];kinds={'AnimationSet','Animation','AnimationKey','AnimTicksPerSecond'}
 for i,(typ,value) in enumerate(tx):
  if typ!=1 or value not in kinds or (i and (tx[i-1][0]==31 or tx[i-1]==(1,'template'))):continue
  b=i+1;name=None
  if b<len(tx) and tx[b][0] in [1,2]:name=tx[b][1];b+=1
  if b<len(tx) and tx[b][0]==10:blocks.append(dict(kind=value,name=name,start=i,brace=b,end=d.pairs[b]))
 ticks=None;sets=[]
 for b in blocks:
  if b['kind']=='AnimTicksPerSecond':
   values,_=d.prefix(b)
   if len(values)!=1 or values[0]<=0:raise ValueError('來源TicksPerSecond無效')
   ticks=values[0]
 for aset in [b for b in blocks if b['kind']=='AnimationSet']:
  tracks=[]
  for animation in [b for b in blocks if b['kind']=='Animation' and aset['brace']<b['start']<b['end']<aset['end']]:
   targets=[]
   for i in range(animation['brace']+1,animation['end']-2):
    if tx[i][0]==10 and tx[i+1][0] in [1,2] and tx[i+2][0]==11:targets.append(tx[i+1][1])
   channels=[]
   for key in [b for b in blocks if b['kind']=='AnimationKey' and animation['brace']<b['start']<b['end']<animation['end']]:
    values,_=d.prefix(key)
    if len(values)<2:raise ValueError('動畫Key標頭不完整')
    kind,count=int(values[0]),int(values[1]);pos=2;keys=[]
    if not 0<=count<=100000:raise ValueError('動畫關鍵幀過多')
    for _ in range(count):
     if pos+2>len(values):raise ValueError('動畫Key截斷')
     time,n=values[pos:pos+2];pos+=2;n=int(n);v=values[pos:pos+n];pos+=n
     if len(v)!=n or not all(math.isfinite(x) for x in [time,*v]):raise ValueError('動畫數值無效')
     keys.append(dict(time=time,value=v))
    if pos!=len(values) or any(b['time']<a['time'] for a,b in zip(keys,keys[1:])):raise ValueError('動畫Key長度或時間次序無效')
    expected={0:4,1:3,2:3,3:16,4:16}.get(kind)
    channels.append(dict(kind=kind,keys=keys,supported_shape=expected is not None and all(len(k['value'])==expected for k in keys),matrix_type4_is_native_extension=kind==4))
   tracks.append(dict(targets=targets,channels=channels,binding_unambiguous=len(targets)==1))
  sets.append(dict(name=aset['name'] or 'Unnamed',tracks=tracks,duration_ticks=max([k['time'] for t in tracks for c in t['channels'] for k in c['keys']] or [0])))
 frames={};frame_counts={}
 for f in [b for b in d.blocks if b['kind']=='Frame' and b['name']]:
  nested=[g for g in d.blocks if g['kind']=='Frame' and f['brace']<g['start']<g['end']<f['end']]
  matrices=[m for m in d.blocks if m['kind']=='FrameTransformMatrix' and f['brace']<m['start']<m['end']<f['end'] and not any(g['brace']<m['start']<g['end'] for g in nested)]
  values=d.prefix(matrices[0])[0] if matrices else sum(identity(),[])
  if len(values)!=16 or not all(math.isfinite(v) for v in values):raise ValueError('Frame預設矩陣不是16個有限數')
  frame_counts[f['name']]=frame_counts.get(f['name'],0)+1;frames[f['name']]=values
 return dict(sets=sets,frames=frames,ambiguous_frames=[n for n,c in frame_counts.items() if c>1],quaternion_order='w,x,y,z',quaternion_reference='https://github.com/assimp/assimp/blob/b3c7df74198c8c165a0a8c24088a8fe2a8528afc/code/AssetLib/X/XFileParser.cpp#L749-L760',pose_parity_with_710_verified=False,skinned_mesh_unsupported=any(typ==1 and value=='SkinWeights' for typ,value in tx),ticks_per_second=ticks,source_sha256=hashlib.sha256(raw).hexdigest(),format_sources=SOURCES,interpolation='editor linear/Slerp;not native-runtime proof')
def execute(r,scene):
 ids=r.get('ids',[])
 if len(ids)!=1:raise ValueError('選一件原生模型以追溯來源')
 o,a=asset_of(scene,ids[0]);source=a.get('source',{});path=str(r.get('source_x','')).strip()
 if path:
  p=Path(path)
  if not p.is_file() or p.stat().st_size>32_000_000:raise ValueError('動畫來源不存在或超過32MB')
  with p.open('rb') as f:raw=f.read(32_000_001)
 else:
  from full_catalogue import root
  from map_objects import MapLibrary
  configured=json.loads((root()/'source.json').read_bytes())['root'];reader=MapLibrary(configured,app()/'Data/AnimationSourceCache');entry=next((x for x in reader.index['files'] if x['path']==source.get('entry') and x['package']==source.get('package')),None)
  if entry is None:raise ValueError('來源X不在目前只讀客戶端；可手動選正確來源X')
  raw=reader.read(entry)
 from native_material_animation import decode as decode_material
 decoded=[]
 for part in a['parts']:
  material=part.get('material',{}).get('animation')
  if material:
   try:decoded.append(dict(part=part['name'],decoded=decode_material(material)))
   except ValueError as ex:decoded.append(dict(part=part['name'],error=str(ex)))
 parsed=parse(raw);parsed['decoded_material_curves']=decoded;matches=source.get('x_sha256')==parsed['source_sha256'];parsed.update(source_matches_asset=matches,frame_chain=source.get('default_frames',[]),default_matrix=source.get('default_matrix',identity()),original_bounds=a.get('original_bounds',[[0,0,0],[0,0,0]]),material_channels=[dict(part=p['name'],raw=p.get('material',{}).get('animation',{})) for p in a['parts']],uv_warning='已由710歷史程式碼追到六通道：透明度、U/V位移、U/V縮放、旋轉。Key0為Hermite、Key1為保持。UV矩陣固定常數已由授權8-byte唯讀確認；可做來源程式碼對應的數學預覽，非遊戲逐幀/逐bit驗證。',binding_ready=matches and bool(source.get('default_frames')) and not any(n in parsed['ambiguous_frames'] or n not in parsed['frames'] for n in source.get('default_frames',[])) and not parsed.get('skinned_mesh_unsupported',False) and not a.get('animation_preview_disabled'),asset_animation_limit=a.get('animation_preview_disabled'))
 return parsed
