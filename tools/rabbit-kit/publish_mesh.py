"""Step 1: Blender background extractor, no add-on registration or native compilation."""

import argparse
import collections
import io
import json
import os
import re
import sys
from pathlib import Path

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parent
sys.path[:0] = [str(ROOT / "core"), str(ROOT / "vendor"), str(ROOT)]
import bpy
import mesh_codec as codec
from workspace import write_project
import numpy as np
from PIL import Image

ROLES = set(codec.PROPS) | {"ramp", "unmarked"}
TAGS = {"ground": "floor", "wall": "border", "decor": "art", "block": "volume"}


def role_of(o, mat):
    prefix = o.name.split("__", 1)[0].lower() if "__" in o.name else ""
    raw = (
        o.get("bf_role")
        or (mat.get("collision") if mat else None)
        or (prefix if prefix in ROLES or prefix in TAGS else "")
        or "unmarked"
    )
    role = TAGS.get(raw, raw)
    if role not in ROLES:
        raise ValueError(o.name + " 未知碰撞类别 " + str(raw))
    return role


def get_id(o):
    name = str(o.get("id") or o.name)
    if (
        not re.fullmatch(r"[A-Za-z_][A-Za-z_0-9]{0,45}", name)
        or name == "floor"
        or name.startswith(("spawn_", "rb_internal_"))
    ):
        if o.get("id"):
            raise ValueError(o.name + "：自定义 id 只用英文字母、数字、下划线，且不可用保留名称")
        return "rb_" + codec.sha(name.encode())[:14]
    return name


def flat(mat):
    color = mat.diffuse_color if mat else (0.45, 0.45, 0.45, 1.0)
    if mat and mat.use_nodes:
        node = next((n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
        if node:
            if node.inputs["Base Color"].is_linked:
                raise ValueError(mat.name + "：先把程序材质烘焙成颜色图")
            color = node.inputs["Base Color"].default_value
    return tuple(
        round(255 * (12.92 * v if v <= 0.0031308 else 1.055 * v ** (1 / 2.4) - 0.055))
        for v in (max(0.0, min(float(c), 1.0)) for c in color[:3])
    ) + (255,)


def open_image(im):
    if im.is_dirty:
        raise ValueError(im.name + "：请先保存或打包图像的修改")
    if im.source != "FILE":
        raise ValueError(im.name + "：不支持序列、UDIM 或程序图，请先烘焙")
    if im.packed_file:
        raw = bytes(im.packed_file.data)
    else:
        fn = Path(bpy.path.abspath(im.filepath, library=im.library))
        if not fn.is_file():
            raise ValueError("找不到贴图 " + im.name + "，请在 Blender 中打包资源")
        if fn.stat().st_size > 134217728:
            raise ValueError(im.name + "：文件太大")
        raw = fn.read_bytes()
    if len(raw) > 134217728:
        raise ValueError(im.name + "：贴图文件过大")
    with Image.open(io.BytesIO(raw)) as src:
        if (
            max(src.size) > 8192
            or src.width * src.height > 33554432
            or src.format not in ("PNG", "JPEG", "TGA", "BMP", "DDS", "WEBP")
        ):
            raise ValueError(im.name + "：仅支持单张颜色图，长边上限8192，总像素不超过 33554432")
        return src.convert("RGBA")


def paint(mat, role, paints, cache):
    mk = (mat.as_pointer() if mat else 0, role if role in ("gate", "cap") else "static")
    if mk in cache:
        return cache[mk]
    images = []
    if mat and mat.use_nodes:
        nodes = mat.node_tree.nodes
        samplers = [n for n in nodes if n.type == "TEX_IMAGE"]
        if samplers and any(n.image is None for n in samplers):
            raise ValueError(mat.name + "：图像节点缺文件")
        images = list(dict.fromkeys(n.image for n in samplers if n.image))
        if len(images) > 1:
            raise ValueError(mat.name + "：只支持每个材质一张颜色图，请先烘焙")
    if role == "cap":
        img = Image.new("RGBA", (4, 4), (0, 0, 0, 0))
    elif images:
        img = open_image(images[0])
    else:
        img = Image.new("RGBA", (8, 8), flat(mat))
    raw = io.BytesIO()
    img.save(raw, "PNG")
    data = raw.getvalue()
    key = "img_" + codec.sha(data)[:18]
    if key not in paints:
        paints[key] = dict(
            png=data,
            size=list(img.size),
            name=(images[0].name if images else (mat.name if mat else "纯色"))[:80],
        )
    if role in ("gate", "cap"):
        if role == "gate" and img.getchannel("A").getextrema()[1] == 0:
            raise ValueError("可见重生墙不能全透明")
    cache[mk] = key, bool(images)
    return cache[mk]


def extract(sc):
    bpy.context.view_layer.update()
    graph = bpy.context.evaluated_depsgraph_get()
    controls = []
    skip = []
    groups = {}
    paints = {}
    sp = []
    cache = {}
    tally = 0
    seen = set()
    defaults = []
    family = "rb"
    for o in sc.objects:
        if o.get("bf_skip") or o.name.startswith("skip__"):
            skip.append(o.name)
            continue
        if o.type == "EMPTY":
            if o.instance_type == "COLLECTION":
                raise ValueError(o.name + "：请先将集合实例转为真实物体")
            if o.name.startswith("spawn_") or o.get("team"):
                team = o.get("team") or o.name.split("_")[1].split(".")[0]
                if team not in ("red", "blue"):
                    raise ValueError(o.name + "：出生点 team 只能是 red 或 blue")
                ob = o.evaluated_get(graph)
                x, y, z = ob.matrix_world.translation
                sp.append(
                    (
                        team,
                        [float(x), float(z), float(y)],
                        float(o.get("game_yaw", 90 if team == "red" else -90)),
                    )
                )
            else:
                controls.append(o.name)
            continue
        if o.type in ("CAMERA", "LIGHT", "ARMATURE", "SPEAKER", "LIGHT_PROBE", "LATTICE"):
            continue
        if o.type != "MESH":
            raise ValueError(o.name + "：请先转换成网格或标记为不导出")
        uid = get_id(o)
        if uid in seen:
            raise ValueError("物件 id 重复：" + uid + "，复制后请修改 id")
        seen.add(uid)
        ob = o.evaluated_get(graph)
        me = ob.to_mesh(preserve_all_data_layers=True, depsgraph=graph)
        if not me:
            raise ValueError(o.name + "：无法求值")
        try:
            me.calc_loop_triangles()
            tally += len(me.loop_triangles)
            if not me.loop_triangles:
                raise ValueError(o.name + "：没有三角面")
            if tally > 4000000:
                raise ValueError("单次提取上限 400 万三角面，请分区或先降低细分修改器级别")
            co = np.empty(len(me.vertices) * 3, dtype=np.float32)
            me.vertices.foreach_get("co", co)
            co = co.reshape(-1, 3).astype(np.float64)
            m = np.array(ob.matrix_world)
            det = np.linalg.det(m[:3, :3])
            if abs(det) < 1e-10:
                raise ValueError(o.name + "：缩放为 0")
            co = np.round(co @ m[:3, :3].T + m[:3, 3], 4)
            co[np.abs(co) < 0.0001] = 0.0
            if not np.isfinite(co).all() or np.max(abs(co)) > 99000:
                raise ValueError(o.name + "：坐标无效或过大")
            uv = None
            if me.uv_layers:
                channel = next((q for q in me.uv_layers if q.active_render), me.uv_layers.active)
                uv = np.empty(len(me.loops) * 2, dtype=np.float32)
                channel.data.foreach_get("uv", uv)
                uv = uv.reshape(-1, 2)
            # Pull indices in bulk: Python lists of tuples can cost more than the whole model.
            count = len(me.loop_triangles)
            mats = np.empty(count, dtype=np.int32)
            me.loop_triangles.foreach_get("material_index", mats)
            idx = np.empty(3 * count, dtype=np.int32)
            me.loop_triangles.foreach_get("vertices", idx)
            loop = np.empty(3 * count, dtype=np.int32)
            me.loop_triangles.foreach_get("loops", loop)
            idx = idx.reshape(-1, 3)
            loop = loop.reshape(-1, 3)
            if det < 0:
                idx = idx[:, [0, 2, 1]]
                loop = loop[:, [0, 2, 1]]
            # A stable order keeps the first encounter of each material unchanged.
            order = np.argsort(mats, kind="stable")
            locs = np.split(order, np.flatnonzero(np.diff(mats[order])) + 1)
            for rows in sorted(locs, key=lambda ids: ids[0]):
                mi = int(mats[rows[0]])
                mat = ob.material_slots[mi].material if mi < len(ob.material_slots) else None
                role = role_of(o, mat)
                if role == "unmarked":
                    defaults.append(o.name)
                tex, pattern = paint(mat, role, paints, cache)
                if uv is None and pattern:
                    raise ValueError(o.name + "：有贴图但没有 UV")
                tri = np.empty((len(rows), 3, 5), dtype="<f4")
                for start in range(0, len(rows), 65536):
                    sel = rows[start : start + 65536]
                    t = co[idx[sel]]
                    buf = tri[start : start + len(sel)]
                    buf[:, :, :3] = t
                    buf[:, :, 3:] = (
                        uv[loop[sel]] if uv is not None else [[0.0, 0.0], [1.0, 0.0], [0.0, 1.0]]
                    )
                    if not np.isfinite(buf).all():
                        raise ValueError(o.name + "：UV 无效")
                    area = np.linalg.norm(np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]), axis=1)
                    if np.any(area < 1e-6):
                        raise ValueError(o.name + "：存在零面积三角面，请合并重合顶点")
                cat = str(o.get("bucket", ""))
                key = uid
                back = cat == "08" if cat else role == "sky"
                if cat == "08" and role not in ("sky", "art", "unmarked"):
                    raise ValueError(o.name + "：天空层不能有碰撞")
                if back and role in ("art", "unmarked"):
                    role = "sky"
                g = groups.setdefault(
                    key,
                    dict(
                        title=str(o.get("标题") or o.name)[:100],
                        sky=back,
                        sets={},
                        desc=str(o.get("用途") or ""),
                        ramp=o.name.startswith("ramp__") or o.get("bf_role") == "ramp",
                    ),
                )
                if g["sky"] != back:
                    raise ValueError(key + "：天空和场景须拆为独立物件")
                tag = (
                    role,
                    tex,
                    bool(mat and mat.get("illumination", 0) >= 0.35 and role == "art"),
                )
                g["sets"].setdefault(tag, []).append(tri)
        finally:
            ob.to_mesh_clear()
    counts = collections.Counter(s[0] for s in sp)
    if not groups:
        raise ValueError("没有标注的网格")
    report = dict(
        family=family,
        mesh_objects=len(seen),
        triangle_count=tally,
        spawns=dict(counts),
        skipped=skip,
        default_art=sorted(set(defaults)),
        other_empties=controls,
    )
    print(
        "READ:",
        json.dumps({k: report[k] for k in ("family", "mesh_objects", "triangle_count", "spawns")}),
        flush=True,
    )
    return groups, paints, sp, report


def main():
    if not bpy.app.background:
        raise ValueError("请用 rabbit.py extract 提取，无需安装 Blender 插件")
    a = argparse.ArgumentParser()
    a.add_argument("--extract", action="store_true", required=True)
    a.add_argument("--out", required=True, type=Path)
    a.add_argument("--id", default=900, type=int)
    a.add_argument("--title", default="")
    args = a.parse_args(sys.argv[sys.argv.index("--") + 1 :])
    if not bpy.data.filepath or not 1 <= args.id <= 9999:
        raise ValueError("需要已保存的 .blend 与 1～9999 的编号")
    if os.path.lexists(args.out):
        raise FileExistsError("拒绝覆盖现有工程")
    sc = bpy.context.scene
    src = Path(bpy.data.filepath)
    groups, paints, sp, report = extract(sc)
    title = args.title.strip() or sc.get("bf_title") or src.stem
    write_project(args.out.absolute(), args.id, title, groups, paints, sp, report, src)
    print("RABBIT_EXTRACTED", args.out, flush=True)


if __name__ == "__main__":
    try:
        main()
    except Exception as ex:
        print("RABBIT_ERROR", str(ex), file=sys.stderr, flush=True)
        raise
