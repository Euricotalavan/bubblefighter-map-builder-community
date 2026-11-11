"""Map-only offline compiler for a self-contained bfmap; no installation action."""
from pathlib import Path
import argparse,json,hashlib,sys
import engine as e,per_exit_walls
per_exit_walls.attach(e)

def main():
 p=argparse.ArgumentParser(description=__doc__)
 p.add_argument('--scene',required=True);p.add_argument('--output',required=True)
 p.add_argument('--map-id',type=int,default=201);p.add_argument('--key',default='rel_BFEditor_0201')
 a=p.parse_args();source=Path(a.scene);out=Path(a.output)
 scene=json.loads(source.read_bytes())
 result=e.export_scene(scene,out,a.map_id,a.key)
 print(json.dumps(dict(source_sha256=hashlib.sha256(source.read_bytes()).hexdigest(),output=str(out.resolve()),map_id=a.map_id,key=a.key,stats=result['stats'],game_installed=False,server_compatibility_verified=False),ensure_ascii=True))
 return 0
if __name__=='__main__':sys.exit(main())
