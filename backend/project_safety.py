"""Bounded recovery and verified atomic saves. Never mutate the protected Alpha16."""
from pathlib import Path
import os,sys,json,hashlib,time,uuid,copy
import engine as e
SCHEMA='BFMapBuilder.Recovery.v1'
def app():
 return Path(os.environ['BFMB_HOME']).resolve()
def root():
 p=Path(os.environ.get('BF_SAFETY_STORE',str(app()/'Recovery'))).resolve()
 if not p.is_relative_to(app()):raise ValueError('恢復目錄必須在候選內')
 p.mkdir(parents=True,exist_ok=True);return p
def safe_target(path):
 p=Path(path).resolve(); base=(app()/'Projects').resolve()
 if base==p or not p.is_relative_to(base):raise ValueError("Save only in this edition's Projects directory")
 if p.suffix.lower()!='.json':raise ValueError('工程需使用.json副檔名')
 return p
def payload(scene):
 e.validate(scene,placement=False)
 b=json.dumps(scene,ensure_ascii=False,separators=(',',':'),allow_nan=False).encode()
 if len(b)>128*1024*1024:raise ValueError('單份工程超過128MiB安全上限')
 return b
def load_project(path):
 p=Path(path)
 if not p.is_file() or p.stat().st_size>128*1024*1024:raise ValueError('來源工程不存在或超過128MiB')
 with p.open('rb') as f:raw=f.read(128*1024*1024+1)
 if len(raw)>128*1024*1024:raise ValueError('來源工程超過128MiB')
 scene=json.loads(raw);e.validate(scene,placement=False);return scene,raw

def manifest():
 p=root()/'index.json'
 if not p.exists():return {'schema':SCHEMA,'records':[]}
 j=json.loads(p.read_bytes())
 if j.get('schema')!=SCHEMA or not isinstance(j.get('records'),list):raise ValueError('恢復索引損壞，拒絕清理任何檔案')
 return j
def record_path(row):
 name=row.get('file','')
 if not isinstance(name,str) or Path(name).name!=name or not name.startswith('recovery-') or not name.endswith('.bfmap.json'):raise ValueError('恢復索引路徑無效')
 p=(root()/name).resolve()
 if p.parent!=root():raise ValueError('恢復路徑越界')
 return p
def record_bytes(row):
 b=record_path(row).read_bytes()
 if hashlib.sha256(b).hexdigest()!=row.get('sha256'):raise ValueError('恢復副本雜湊不符，不套用／刪除')
 return b
def snapshot(scene,document='unsaved'):
 b=payload(scene);digest=hashlib.sha256(b).hexdigest();key=hashlib.sha256(str(document).encode()).hexdigest()[:16];j=manifest()
 for row in j['records']:
  if row['document']==key and row['sha256']==digest:record_bytes(row);return dict(record=row,deduplicated=True)
 name='recovery-'+str(time.time_ns())+'-'+digest[:12]+'.bfmap.json';p=root()/name
 temp=p.with_suffix('.pending');temp.write_bytes(b);os.replace(temp,p)
 row=dict(file=name,document=key,title=scene.get('title',''),sha256=digest,bytes=len(b),created=time.time(),owned_by=SCHEMA)
 rows=sorted(j['records']+[row],key=lambda r:r['created'],reverse=True);keep=[];counts={};total=0;removed=[]
 for r in rows:
  if counts.get(r['document'],0)<3 and len(keep)<12 and total+r['bytes']<=256*1024*1024:
   keep.append(r);counts[r['document']]=counts.get(r['document'],0)+1;total+=r['bytes']
  else:removed.append(r)
 # Publish authoritative manifest before removing only proven owned stale records.
 e.save_json(root()/'index.json',dict(schema=SCHEMA,records=keep))
 for r in removed:
  if r.get('owned_by')==SCHEMA:
   record_bytes(r);record_path(r).unlink()
 return dict(record=row,deduplicated=False,kept=len(keep),bounded_bytes=total)
def save(scene,path,fail_before_replace=False):
 p=safe_target(path);b=payload(scene);previous=None
 if p.is_file():
  if p.stat().st_size>128*1024*1024:raise ValueError('既有工程過大，拒絕覆蓋')
  previous=p.read_bytes()
  try:snapshot(json.loads(previous),'before-save:'+str(p))
  except (ValueError,KeyError,TypeError):raise ValueError('既有檔案不是有效工程，拒絕覆蓋，請另存')
 p.parent.mkdir(parents=True,exist_ok=True);tmp=p.with_name(p.name+'.pending-'+uuid.uuid4().hex)
 try:
  with tmp.open('xb') as f:f.write(b);f.flush();os.fsync(f.fileno())
  if tmp.read_bytes()!=b or json.loads(b)!=scene:raise ValueError('寫入驗證失敗')
  if fail_before_replace:raise OSError('injected-before-atomic-replace')
  os.replace(tmp,p)
 finally:
  if tmp.exists():tmp.unlink()
 if p.read_bytes()!=b:raise OSError('回讀不一致')
 return dict(path=str(p),sha256=hashlib.sha256(b).hexdigest(),bytes=len(b),atomic=True,previous_preserved=previous is not None)
def dependencies(scene):
 import native_library as lib
 lib.register_scene_assets(scene);missing=[];assets=set();textures=set()
 for o in scene.get('objects',[]):
  if o.get('texture_id'):textures.add(o['texture_id'])
  if o.get('prefab')=='native':
   aid=o.get('asset_id');assets.add(aid)
   try:
    asset=lib.asset(aid);textures.update(p['texture_id'] for p in asset['parts'] if p.get('texture_id'));textures.update(p['baked_lightmap']['texture_id'] for p in asset['parts'] if p.get('baked_lightmap',{}).get('texture_id'))
   except (KeyError,ValueError,OSError,StopIteration):missing.append(dict(kind='model',id=aid,object=o.get('id')))
 for tid in sorted(textures):
  try:lib.image(tid)
  except (KeyError,ValueError,OSError,StopIteration):missing.append(dict(kind='texture',id=tid))
 return dict(models=len(assets),textures=len(textures),missing=missing,complete=not missing,gameplay_verified=False)
def execute(r,scene,bake):
 action=r['action']
 if action=='safety-save':return save(scene,r['target'])
 if action=='safety-snapshot':return snapshot(scene,r.get('document','unsaved'))
 if action=='safety-list':return dict(records=manifest()['records'],limit_per_document=3,limit_total=12,limit_bytes=256*1024*1024)
 if action=='safety-recover':
  row=next((x for x in manifest()['records'] if x['file']==r.get('file')),None)
  if row is None:raise ValueError('只能開啟已登錄恢復副本')
  s=json.loads(record_bytes(row));e.validate(s,placement=False);out=bake(s,Path(r['work'])/'recovered-runtime');out['recovered_from']=row['file'];return out
 if action=='safety-dependencies':return dependencies(scene)
 raise ValueError('未知工程安全操作')
