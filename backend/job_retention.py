"""Only sealed, hash-matching generated jobs are eligible for bounded pruning."""
from pathlib import Path
import os,json,time,re,hashlib,shutil
from project_safety import app
SCHEMA='BFMapBuilder.GeneratedJob.v1'
def sha(p):
 h=hashlib.sha256()
 with p.open('rb') as f:
  for block in iter(lambda:f.read(1024*1024),b''):h.update(block)
 return h.hexdigest()
def regular_tree(p):
 files=[]
 for root,ds,fs in os.walk(p,followlinks=False):
  for n in ds+fs:
   q=Path(root)/n
   if q.lstat().st_file_attributes&0x400:raise ValueError('工作包含連結，拒絕清理')
  files.extend(Path(root)/n for n in fs)
  if len(files)>15000:raise ValueError('工作太大，保留而不清理')
 return files
def job_root(path):
 p=Path(path).resolve()
 if not p.is_relative_to(app()) or p.name!='Jobs':raise ValueError('工作清理只允許本版Jobs目錄')
 return p
def seal(r):
 p=Path(r['work']).resolve()
 if p.parent.name!='Jobs' or not p.is_relative_to(app()) or not re.fullmatch(r'[0-9_\-]+',p.name):return
 if r['action'] in ['legacy','legacy-smoke','ortho-home','install','rollback']:return
 files=regular_tree(p);records=[]
 for f in files:
  if f.name=='.generated-job.json':continue
  records.append(dict(path=f.relative_to(p).as_posix(),sha256=sha(f),bytes=f.stat().st_size))
 manifest=dict(schema=SCHEMA,created=time.time(),action=r['action'],files=records)
 tmp=p/'.generated-job.next';tmp.write_text(json.dumps(manifest),'utf-8');os.replace(tmp,p/'.generated-job.json')
def clean(path,pins,keep=3,min_age=5):
 p=job_root(path)
 if not isinstance(pins,list) or len(pins)>200000:raise ValueError('快取引用清單過大')
 pins=[Path(x).resolve() for x in pins if isinstance(x,str)];jobs=sorted([x for x in p.iterdir() if x.is_dir()],key=lambda x:x.stat().st_mtime,reverse=True) if p.exists() else [];removed=[];kept=[];size=0
 for i,job in enumerate(jobs):
  if job.lstat().st_file_attributes&0x400 or job.resolve().parent!=p:kept.append(dict(job=job.name,reason="linked_directory_protected"));continue
  if i<keep or time.time()-job.stat().st_mtime<min_age or any(x.is_relative_to(job.resolve()) for x in pins):kept.append(dict(job=job.name,reason='recent_or_pinned'));continue
  m=job/'.generated-job.json'
  if not m.is_file():kept.append(dict(job=job.name,reason='no_owned_manifest'));continue
  try:
   j=json.loads(m.read_bytes())
   if j.get('schema')!=SCHEMA:raise ValueError('schema')
   files=regular_tree(job);expected={x['path']:x for x in j['files']};actual={x.relative_to(job).as_posix():x for x in files if x.name!='.generated-job.json'}
   if set(expected)!=set(actual) or any(sha(actual[n])!=r['sha256'] for n,r in expected.items()):raise ValueError('files_changed')
   for f in files:size+=f.stat().st_size;f.unlink()
   for root,ds,fs in os.walk(job,topdown=False):Path(root).rmdir()
   removed.append(job.name)
  except (OSError,ValueError,KeyError):kept.append(dict(job=job.name,reason='ownership_or_hash_not_proven'))
 return dict(removed=removed,kept=kept,removed_logical_bytes=size,active_resources_preserved=True)
def storage():
 a=app();rows=[]
 for name in ['Source','Runtime','Projects','Recovery','UserComponents','Data','Exports','Deliveries']:
  p=a/name;total=0;count=0
  if p.is_dir():
   for root,ds,fs in os.walk(p,followlinks=False):
    ds[:]=[d for d in ds if not ((Path(root)/d).lstat().st_file_attributes&0x400)]
    for f in fs:
     try:total+=(Path(root)/f).stat().st_size;count+=1
     except OSError:pass
  rows.append(dict(name=name,logical_bytes=total,files=count))
 return dict(rows=rows,physical_free_bytes=shutil.disk_usage(a).free,shared_library='ObjectLibrary is read-only shared with Alpha16,not duplicated or counted as candidate physical bytes',logical_is_not_physical=True)
def thumbnails(path):
 p=Path(path).resolve()
 if not p.is_relative_to(app()) or p.name!='Thumbnails':raise ValueError('只能清本版Thumbnails快取')
 n=0;b=0
 if p.is_dir():
  for f in p.iterdir():
   if f.is_file() and re.fullmatch(r'[0-9a-f]{64}\.png',f.name) and f.resolve().parent==p and f.read_bytes()[:8]==b'\x89PNG\r\n\x1a\n':b+=f.stat().st_size;f.unlink();n+=1
 return dict(removed_files=n,removed_logical_bytes=b,source_library_unchanged=True)
def execute(r):
 if r['action']=='storage-report':return storage()
 if r['action']=='storage-clean-jobs':return clean(r['jobs_root'],r.get('pins',[]))
 if r['action']=='storage-clear-thumbnails':return thumbnails(r['cache_root'])
 raise ValueError('未知空間操作')
