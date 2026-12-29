"""Build a small offline exporter from the adjacent community backend, not from a game.
No edits are made in backend/. Pin and test the source revision when publishing a release.
"""

import ast
import json
from pathlib import Path

from x_header import header

BACKEND = Path(__file__).resolve().parents[2] / "backend"


def source(name):
    return (BACKEND / (name + ".py")).read_text("utf-8-sig")


def cut(text, start, end, replacement=""):
    begin = text.index(start)
    return text[:begin] + replacement + text[text.index(end, begin) :]


def patch(text, a, b):
    if text.count(a) != 1:
        raise ValueError(
            "Community compiler changed; inspect this boundary before releasing: " + a[:55]
        )
    return text.replace(a, b, 1)


def engine():
    # Keep community format checks. Exclude installation, package editing, client discovery,
    # example scenes and unrelated prefab / legacy library operations entirely.
    s = source("engine")
    s = cut(s, "def table_cells(", "_CORE_EXPORT_SCENE=")
    s = cut(
        s,
        "HOME=Path(",
        "def exportable_scene(",
        """ASSETS=Path(__file__).resolve().parent/'assets'
VERSION='1.0.0'
KINDS=('platform','spawn','native')
""",
    )
    s = cut(s, "def default_scene(", "def sub(")
    s = cut(s, "  if o['prefab']=='reference' and", "  if type(o.get('rotation'")
    s = cut(
        s,
        "  from forest_kit import validate_components",
        " if scene.get('schemaVersion'",
        "  raise ValueError('不包含外部库')\n",
    )
    s = cut(
        s,
        "  for short,vs,fs in geometries(o):",
        " def point(label,",
        """  if o['prefab']!='spawn' and not (o.get('bounds_only') and o['id']=='floor'):
   raise ValueError('Only self-contained Blender objects are supported')
""",
    )
    s = patch(
        s,
        "Local-only authoring/export/install for the user-verified standalone 710 profile.",
        "Embedded Blender map export. No installation operations.",
    )
    s = patch(s, "hashlib,subprocess,sys", "hashlib,sys")
    # Only embedded meshes, spawn anchors and a bounds handle reach this layer.
    # The per-exit compiler validates live walls independently, before static writing.
    s = patch(s, "import advanced_prefabs as adv\n", "")
    s = cut(
        s,
        "def cube(p,s):",
        "def outward(",
        """def geometries(o):
 if o.get('bounds_only') and o['id']=='floor':return []
 if o['prefab']=='native':return lib.geometries(o)
 if o['prefab']=='spawn':return []
 raise ValueError('不支持旧积木，请在 Blender 转为网格')
""",
    )
    s = patch(s, "  if o['prefab'] in adv.KINDS:adv.validate(o)\n", "")
    s = patch(
        s,
        " from start_barriers import validate_scene as validate_start_barriers\n validate_start_barriers(scene,lib.asset)",
        """ if scene.get('start_barrier_profile') or any(o.get('runtime_role') for o in scene['objects']):
  raise ValueError('重生墙必须经过逐出口检查，不能混入静态层')""",
    )
    s = patch(
        s,
        "   from start_barriers import authored_boundary\n   start_boundary=authored_boundary(o,asset)",
        "   start_boundary=False",
    )
    s = patch(
        s,
        ",f'Maps/{key}/Skydome.x':(ASSETS/'Skydome.x').read_bytes(),f'Maps/{key}/Skydome.WB':(ASSETS/'Skydome.WB').read_bytes()",
        "",
    )
    s = patch(
        s,
        " if sky_records:",
        " if not sky_records:raise ValueError('缺少天空网格')\n if sky_records:",
    )
    s = patch(
        s, "['msjh.ttc','msyh.ttc','arial.ttf']", "['msjh.ttc','msyh.ttc','simhei.ttf','arial.ttf']"
    )
    s = patch(
        s,
        "  buf=io.BytesIO();image.save(buf,format='DDS');payload=buf.getvalue()",
        """  if f'Maps/{key}/{filename}' in extra_files:return unique,0
  buf=io.BytesIO();image.save(buf,format='DDS');payload=buf.getvalue()""",
    )
    # Buffer large layers. Concatenating a growing immutable byte string per part was quadratic.
    s = patch(s, "prefix_length=len(x);", "chunks=[];")
    s = patch(s, "x+=chunk;", "chunks.append(chunk);")
    s = patch(
        s,
        "x=x[:prefix_length]+b''.join(definitions)+x[prefix_length:]",
        "x=b''.join([x,*definitions,*chunks])",
    )
    # The following supported derivative only receives exported static batches after
    # per_exit_walls strips its controlled groups. Reject legacy runtime layers.
    s = cut(
        s,
        "    if start_boundary and scene.get('start_barrier_profile',{}).get('material_policy')",
        "    else:\n     material='BFNO_",
        """    if start_boundary:raise ValueError('不支持旧版整圈墙')
    if part.get('texture_id'):material,index=textured(mat,part['material_values'],part['texture_id'],label)
""",
    )
    s = cut(
        s,
        "    if start_boundary and scene.get('start_barrier_profile',{}).get('render_layer')",
        "    if o.get('template_background'):",
    )
    s = patch(
        s, "elif not visual_only_boundary:chunks.append(chunk);", "else:chunks.append(chunk);"
    )
    return s


def library():
    s = source("native_library")
    s = cut(s, "ROOT=Path(", "_context=threading.local()")
    s = cut(s, "@lru_cache(maxsize=1)", "@lru_cache(maxsize=512)")
    s = cut(
        s,
        " if not any(r['id']==aid",
        "def asset(aid):",
        " raise ValueError('缺少内嵌模型 '+str(aid))\n",
    )
    s = cut(
        s,
        " return dynamic if dynamic is not None",
        "@lru_cache(maxsize=8)",
        """ if dynamic is None:raise ValueError('只接受自含贴图 '+str(tid))
 return dynamic
""",
    )
    s = cut(
        s, "  rel=Path(file)", " im=Image.open(source)", "  raise ValueError('不接受外部文件')\n"
    )
    return s[: s.index("def object_for(")]


def features():
    s = source("native_features")
    s = cut(s, "def home():", "def floor_bounds(")
    s = cut(s, "def ident():", "def _signature(")
    s = cut(
        s,
        "def migrate(scene):",
        "def synchronize(s):",
        """def migrate(scene):
 if scene.get('native_feature_schema')!=SCHEMA:raise ValueError('只接受桥接器工程')
 if any(f['kind'] not in ('minimap','start_barrier') for f in scene.get('native_features',[])):
  raise ValueError('不包含音频、水面动画或外部模板')
 return copy.deepcopy(scene)
def add(*args,**kw):raise ValueError('请在 Blender 中设置功能物件')
""",
    )
    s = patch(
        s,
        "known=home()/'KNOWN-BAKED-SCENES.json';approved=json.loads(known.read_bytes()).get('scene_signatures',[]) if known.is_file() else []",
        "approved=[]",
    )
    s = patch(s, "kind not in KINDS", "kind not in ('minimap','start_barrier')")
    s = cut(s, "  if kind=='sound_emitter':", "  if kind=='minimap':")
    s = cut(s, "def clear_lightmaps", "def export(scene")
    s = patch(s, "verify_sources();", "")
    s = patch(
        s,
        "source_manifest=json.loads((home()/'SOURCE-MANIFEST.json').read_bytes())",
        "source_manifest={'scope':'Embedded meshes only'}",
    )
    s = s.replace("water_user_failure_open=True,", "")
    return s


def build(folder):
    def write(n, s):
        ast.parse(s)
        (folder / (n + ".py")).write_text(s.rstrip() + "\n", encoding="utf8", newline="\n")

    for n in ("native_minimap", "x_native"):
        write(n, source(n))
    write("wb_codec", source("wb_codec").split("def test_samples():")[0])
    write("engine", engine())
    write("native_library", library())
    write("native_features", features())
    write("map_presentation", cut(source("map_presentation"), "def capture(", "def export("))
    s = source("native_environment_pipeline").replace(
        "import native_barrier_pipeline as barrier_fix", ""
    )
    s = patch(
        s,
        "barrier_fix.export_postprocess(scene,original(scene,out,map_id,key))",
        "original(scene,out,map_id,key)",
    )
    s = patch(s, "r=barrier_fix.export_postprocess(scene,r);", "")
    write("native_environment_pipeline", s.replace("FONT='C:/Windows/Fonts/msjh.ttc'\n", ""))
    s = source("native_effects_pipeline")
    write(
        "native_effects_pipeline",
        """from pathlib import Path
import struct
import engine as e, wb_codec as wb, x_native
def numbers(doc,b):return doc.prefix(b)[0]
"""
        + s[s.index("def insert_declarations") : s.index("def wrap(previous)")]
        + """def wrap(previous):
 def export(scene,out,map_id,key):
  result=previous(scene,out,map_id,key)
  ensure_animation_layer(out,result)
  return result
 return export
""",
    )
    s = source("per_exit_walls").replace("201逐出口原生四件測試組", "逐出口四件组")
    s = cut(
        s,
        "        from exit_factory import create_exit",
        "    def synchronize(scene):",
        "        raise ValueError('请在 Blender 中建立出口')\n",
    )
    write("per_exit_walls", s)
    assets = folder / "assets"
    assets.mkdir(exist_ok=True)
    profile = {
        "header_float_bits": 1203982336,
        "image_sizes": {
            "bigMap.png": [492, 216],
            "bigMapSingle.png": [492, 216],
            "miniMap.png": [512, 512],
            "miniMapSingle.png": [512, 512],
            "mapName.png": [158, 18],
        },
    }
    (assets / "profile.json").write_text(
        json.dumps(profile, indent=2) + "\n", encoding="ascii", newline="\n"
    )
    (assets / "x-template-prefix.bin").write_bytes(header())
