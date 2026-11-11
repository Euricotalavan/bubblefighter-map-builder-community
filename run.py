"""Run with: python run.py PATH_TO_GODOT_4_5 [Godot options]."""
from pathlib import Path
import os,subprocess,sys
root=Path(__file__).resolve().parent
home=Path(os.environ.get("BFMB_HOME",Path.home()/"BFMapBuilderCommunity")).resolve()
if str(home)==home.anchor or home==Path.home().resolve() or home.is_relative_to(root):sys.exit("Select a dedicated external data directory")
(home/"Projects").mkdir(parents=True,exist_ok=True)
if len(sys.argv)<2:sys.exit(__doc__)
env=dict(os.environ,BFMB_HOME=str(home),BFMB_PYTHON=sys.executable,PYTHONDONTWRITEBYTECODE="1")
for k in ("BFMAP_QA_DIR","BF_OBJECT_LIBRARY","BF_SAFETY_STORE","BF_COMPONENTS_STORE"):env.pop(k,None)
lib=os.environ.get("BFMB_LIBRARY","").strip()
if lib and not (Path(lib)/"catalogue.sqlite").is_file():sys.exit("BFMB_LIBRARY must contain catalogue.sqlite (a compatible local Map Builder library, not the game folder).")
env["BF_OBJECT_LIBRARY"]=str(Path(lib).resolve() if lib else home/"ObjectLibrary")
assets=os.environ.get("BFMB_NATIVE_ASSETS","").strip()
if assets:
 a=Path(assets).resolve()
 if not (a/"native_exit_source.json.gz").is_file() or not (a/"native/library.json").is_file() or a==home or a.is_relative_to(home) or home.is_relative_to(a):sys.exit("Use a separate compatible Map Builder source-assets directory; do not point to a game directory")
 env["BFMB_NATIVE_ASSETS"]=str(a)
else:env.pop("BFMB_NATIVE_ASSETS",None)
sys.exit(subprocess.call([sys.argv[1],"--path",str(root/"project"),*sys.argv[2:]],env=env))
