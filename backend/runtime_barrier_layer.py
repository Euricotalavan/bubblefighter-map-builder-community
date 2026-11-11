"""Narrow authored startingBoundary render layer, paired with the existing collision track.
Static collision and render model are separate resources in the native Byway map.
No X AnimationSet is needed: native teamready Frame names have no animation references.
"""
from pathlib import Path
import copy,json,sys

def emit(label,vertices,normals,part,center,record,asset,block,floats,binary_mesh,wb):
 root=Path(getattr(sys,'_MEIPASS',Path(__file__).resolve().parent))/'assets'
 source=json.loads((root/'native-team-boundary-ani.json').read_text('utf-8'))
 if asset.get('source',{}).get('map')!='rel_Village01_Byway' or label not in source['materials']:
  raise ValueError('Unsupported native starting-boundary render source')
 rec=copy.deepcopy(record);material=copy.deepcopy(source['materials'][label])
 if material['texture_hex']!=part['material']['texture_hex']:raise ValueError('Native render/collision texture mismatch')
 # Preserve actual animated-layer WB colors/state/UV animation; only apply the
 # explicitly authored material property (including twoSided) from this project.
 material['property_hex']=part['material']['property_hex'];rec['materials']=[material]
 matrix=[1.,0.,0.,0.,0.,1.,0.,0.,0.,0.,1.,0.,*center,1.]
 local=[[v[i]-center[i] for i in range(3)] for v in vertices]
 mesh=binary_mesh(label,local,part['faces'],wb.display(part['material']['name_hex']),part['uv'],normals)
 return block('Frame',block('FrameTransformMatrix',floats(matrix))+mesh,'Frame_'+label),rec
