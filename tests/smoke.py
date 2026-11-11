"""Reproduce the asset-free checks in a temporary profile: python tests/smoke.py GODOT"""
from pathlib import Path
import os,sys,tempfile,subprocess
if len(sys.argv)!=2:raise SystemExit(__doc__)
root=Path(__file__).resolve().parents[1];exe=Path(sys.argv[1]).resolve()
for name in ['roundtrip','under_card','one_only','wrong_lock','preselected_follow','control']:
 with tempfile.TemporaryDirectory(prefix='MapBuilder smoke ') as home:
  t=Path(home);env=dict(os.environ,BFMB_HOME=str(t/'editor'),APPDATA=str(t/'app'),LOCALAPPDATA=str(t/'local'),BF_T4_VARIANT=name)
  env.pop('BFMB_LIBRARY',None);env.pop('BFMB_NATIVE_ASSETS',None)
  if os.name!='nt':env.update(XDG_DATA_HOME=str(t/'xdg-data'),XDG_CONFIG_HOME=str(t/'xdg-config'),XDG_CACHE_HOME=str(t/'xdg-cache'))
  log=t/'run.log';probe='clean_roundtrip.gd' if name=='roundtrip' else 'group_drag.gd'
  cmd=[sys.executable,'-B',str(root/'run.py'),str(exe),'--headless','--verbose','--log-file',str(log),'--resolution','1366x768','--script',str(root/'tests'/probe),'--','--sandbox']
  p=subprocess.run(cmd,cwd=t,env=env,capture_output=True,timeout=60)
  s=log.read_text('utf8',errors='replace') if log.is_file() else ''
  explicit=['BETA_CLEAN'] if name=='roundtrip' else ['SOLO_RESULT' if name=='one_only' else 'QA_RESULT']
  trouble=[line for line in s.splitlines() if 'SCRIPT ERROR' in line or line.startswith('ERROR:')]
  if p.returncode or trouble or not all(m in s for m in explicit):
   print('FAIL',name,p.returncode,'errors',len(trouble));print(ascii([v for v in s.splitlines() if 'Leaked instance' in v or 'Resource still in use' in v or v in trouble][:25]));raise SystemExit(1)
  print('PASS',name,flush=True)
