"""Apply object/exit controls before optional simplification. Coordinates here are Blender XYZ."""

import hashlib
import io
import math
import numpy as np
from PIL import Image
import settings as st
from settings import need, obj, vector, number, flag


def load_mesh(root, name):
    p = st.local(root, name, (".npy",), 240_001_024)
    with p.open("rb") as stream:
        need(np.lib.format.read_magic(stream) == (1, 0), name + " 需要 NPY 1.0")
        shape, fortran, dtype = np.lib.format.read_array_header_1_0(stream, max_header_size=512)
        need(
            len(shape) == 3
            and shape[1:] == (3, 5)
            and 1 <= shape[0] <= 4_000_000
            and not fortran
            and dtype.str == "<f4"
            and p.stat().st_size == stream.tell() + 60 * shape[0],
            name + " 需要 (N, 3, 5) float32 三角面，拒绝对象类型",
        )
        tris = np.fromfile(stream, dtype="<f4", count=15 * shape[0]).reshape(shape)
    need(np.isfinite(tris).all() and np.abs(tris).max() <= 1000000, name + " 不是有限坐标")
    return tris


def box(center, dimensions):
    unit = np.array(
        [
            [-1, -1, -1],
            [1, -1, -1],
            [1, 1, -1],
            [-1, 1, -1],
            [-1, -1, 1],
            [1, -1, 1],
            [1, 1, 1],
            [-1, 1, 1],
        ],
        dtype=float,
    )
    v = unit * np.asarray(dimensions) / 2 + np.array(center)
    q = np.array(
        [[3, 2, 1, 0], [4, 5, 6, 7], [0, 1, 5, 4], [1, 2, 6, 5], [2, 3, 7, 6], [3, 0, 4, 7]]
    )
    j = np.array([[0, 1, 2], [0, 2, 3]])
    t = v[q[:, j]].reshape(-1, 3, 3)
    uv = np.tile(np.array([[0, 0], [1, 0], [1, 1], [0, 1]])[j], (6, 1, 1))
    return np.concatenate([t, uv], axis=2).astype("<f4")


def extra_exits(cfg, rows, colors):
    for gate in cfg["new_exit"]:
        obj(gate, "group origin axis width thickness heights", at="new_exit")
        key = st.text(gate["group"], "new_exit.group")
        need(st.GROUP.fullmatch(key) and gate["axis"] in ("X", "Y"), key + " 门名或朝向错误")
        axis = gate["axis"]
        x, y, z = vector(gate["origin"], key + ".origin")
        width = number(gate["width"], key + ".width", 1, 1600)
        thickness = number(gate["thickness"], key + ".thickness", 0.1, width / 2 - 0.001)
        heights = vector(gate["heights"], key + ".heights", 4, 0.1, 1000)
        for i, h in enumerate(heights):
            uid = key + "_" + str(i)
            need(uid not in rows, uid + " 门名重复")
            thick = thickness * (2 if i == 3 else 1)
            size = (thick, width, h) if axis == "X" else (width, thick, h)
            tint = (193, 72, 63, 255) if key.startswith("door_red_") else (52, 119, 160, 255)
            if i == 3:
                tint = (0, 0, 0, 0)
            elif i != 1:
                tint = (242, 191, 88, 255)
            keytex = "auto_" + bytes(tint).hex()
            colors[keytex] = tint
            tri = box([x, y, z + h * 0.5], size)
            z += h
            rows[uid] = dict(
                name=uid,
                parts=[dict(role="gate" if i != 3 else "cap", texture=keytex, tri=tri, glow=False)],
                ratio=1.0,
                mode="strict",
                source=True,
            )


def extent(parts):
    lows = [p["tri"][:, :, :3].min(axis=(0, 1)).astype(float) for p in parts]
    highs = [p["tri"][:, :, :3].max(axis=(0, 1)).astype(float) for p in parts]
    return np.min(lows, 0), np.max(highs, 0)


def transform(parts, offset, scale, center, yaw=0):
    scale = np.asarray(scale)
    offset = np.asarray(offset)
    if np.all(scale == 1) and not yaw and not np.any(offset):
        return
    r = math.radians(yaw)
    c, s = math.cos(r), math.sin(r)
    mat = np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]])
    for part in parts:
        pos = part["tri"][:, :, :3]
        pos[:] = ((pos - center) * scale) @ mat.T + center + offset


def adjust_exits(cfg, rows):
    known = {k.rsplit("_", 1)[0] for k in rows if st.GATE.fullmatch(k)}
    controls = {}
    for entry in cfg["exit"]:
        obj(entry, "group move_xyz width_scale height_scale thickness_scale", at="exit")
        key = entry["group"]
        need(key in known and key not in controls, "出口名找不到或重复：" + str(key))
        controls[key] = entry
    for base in sorted(known):
        cells = [base + "_" + str(i) for i in range(4)]
        need(
            all(k in rows and len(rows[k]["parts"]) == 1 for k in cells),
            base + " 必须有三件可见和一件不可见",
        )
        parts = [rows[k]["parts"][0] for k in cells]
        need(
            [p["role"] for p in parts] == ["gate", "gate", "gate", "cap"],
            base + " 的分件用途不正确",
        )
        lo, hi = extent(parts)
        size = hi - lo
        if base not in controls:
            continue
        g = controls[base]
        offset = vector(g["move_xyz"], base + ".move_xyz")
        factors = [
            number(g[k + "_scale"], base + "." + k, 0.005, 100)
            for k in ("thickness", "width", "height")
        ]
        if size[0] > size[1]:
            factors[0], factors[1] = factors[1], factors[0]
        center = (lo + hi) / 2
        center[2] = lo[2]
        transform(parts, offset, factors, center)
    return len(known)


def read_objects(root, cfg, export):
    objects = st.read_json(root, "objects.json")
    need(1 <= len(objects) <= 5000, "物体数应为 1~5000")
    tune = cfg["optimize"]
    rows = {}
    total = 0
    colors = {}
    skipped = []
    for uid, ob in objects.items():
        need(
            st.UID.fullmatch(uid)
            and uid != "floor"
            and not uid.startswith(("spawn_", "rb_internal_")),
            uid + " ID 无效",
        )
        obj(ob, "name enabled keep_ratio move_xyz scale_xyz rotate_z parts", "mode", at=uid)
        if not flag(ob["enabled"], uid + ".enabled"):
            skipped.append(uid)
            continue
        name = st.text(ob["name"], uid + ".name")
        ratio = ob["keep_ratio"]
        mode = ob.get("mode", tune["mode"])
        if ratio == -1:
            ratio = tune["keep_ratio"]
        number(ratio, uid + ".keep_ratio", 0.01, 1)
        need(mode in st.MODES, uid + ".mode 错误")
        move = vector(ob["move_xyz"], uid + ".move_xyz")
        scale = vector(ob["scale_xyz"], uid + ".scale_xyz", 3, 0.0001, 10000)
        yaw = number(ob["rotate_z"], uid + ".rotate_z", -360, 360)
        gate = st.GATE.fullmatch(uid)
        need(
            isinstance(ob["parts"], list) and 1 <= len(ob["parts"]) <= 8192, uid + " 必须有网格分件"
        )
        if gate:
            need(
                move == [0, 0, 0] and scale == [1, 1, 1] and yaw == 0,
                "重生墙请在 map.toml 整组调整：" + uid,
            )
        parts = []
        for spec in ob["parts"]:
            obj(spec, "mesh role texture glow uv_scale uv_offset", at=uid + ".parts")
            role = spec["role"]
            need(
                role in st.ROLES and bool(gate) == (role in ("gate", "cap")),
                uid + " 未知用途或重生墙分件不匹配",
            )
            if export and role == "unmarked" and not tune["allow_unmarked"]:
                raise ValueError(
                    uid
                    + " 未分类。请在 objects.json 指定 role；确认都是纯装饰才用 allow_unmarked。"
                )
            tri = load_mesh(root, spec["mesh"])
            total += len(tri)
            need(total <= 4_000_000, "本次处理超过 400 万三角面")
            uv = vector(spec["uv_scale"], uid + ".uv_scale", 2, -10000, 10000)
            offset = vector(spec["uv_offset"], uid + ".uv_offset", 2)
            need(all(abs(a) > 0.000001 for a in uv), uid + " 的 UV 倍率不能为 0")
            if uv != [1, 1] or offset != [0, 0]:
                tri[:, :, 3:] = tri[:, :, 3:] * np.array(uv) + offset
            parts.append(
                dict(
                    role=role,
                    texture=st.text(spec["texture"], uid + ".texture"),
                    glow=flag(spec["glow"], uid + ".glow"),
                    tri=tri,
                )
            )
        need(
            not any(p["role"] == "sky" for p in parts) or all(p["role"] == "sky" for p in parts),
            uid + " 天空与地面需要分成两个物体",
        )
        if not gate:
            low, high = extent(parts)
            transform(parts, move, scale, (low + high) / 2, yaw)
        rows[uid] = dict(name=name, parts=parts, ratio=ratio, mode=mode)
    need(rows, "没有启用的物体")
    extra_exits(cfg, rows, colors)
    count = adjust_exits(cfg, rows)
    protected = hashlib.sha256()
    for uid, row in rows.items():
        transform(row["parts"], cfg["move_xyz"], [cfg["scale"]] * 3, np.zeros(3))
        for p in row["parts"]:
            tri = p["tri"]
            need(
                np.isfinite(tri).all() and np.abs(tri[:, :, :3]).max() <= 99000,
                uid + " 超出坐标范围",
            )
            if p["role"] not in ("art", "unmarked"):
                protected.update((uid + ":" + p["role"] + "\0").encode())
                protected.update(tri.tobytes())
    sp = []
    for v in cfg["spawn"]:
        x, y, z = np.array(v["xyz"], float) * cfg["scale"] + cfg["move_xyz"]
        sp.append((v["team"], [float(x), float(z), float(y)], v["yaw"]))
    return rows, colors, sp, count, skipped, protected.hexdigest()


def images(root, rows, colors, tune):
    manifest = st.read_json(root, "textures.json")
    usages = {}
    for o in rows.values():
        for p in o["parts"]:
            usages.setdefault(p["texture"], set()).add(p["role"])
    stats = {}
    paints = {}
    lookup = {}
    for tex, roles in usages.items():
        guard = not roles <= ({"art", "unmarked"} if tune["allow_unmarked"] else {"art"})
        if tex in colors:
            im = Image.new("RGBA", (4, 4) if "cap" in roles else (8, 8), colors[tex])
            name = tex
            limit = 0
        else:
            need(tex in manifest, "缺少贴图设置：" + tex)
            t = obj(manifest[tex], "name file long_edge", at="textures." + tex)
            limit = st.edge(t["long_edge"], tex + ".long_edge", True)
            name = st.text(t["name"], tex + ".name")
            with Image.open(
                st.local(
                    root,
                    t["file"],
                    (".png", ".jpg", ".jpeg", ".tga", ".bmp", ".webp", ".dds"),
                    134217728,
                )
            ) as src:
                need(
                    max(src.size) <= 8192 and src.width * src.height <= 33554432,
                    tex + " 图片过大，请先缩小",
                )
                im = src.convert("RGBA")
        if "cap" in roles:
            need(im.getchannel("A").getextrema() == (0, 0), "隐形墙贴图必须全透明")
        if "gate" in roles:
            need(im.getchannel("A").getextrema()[1] > 0, "可见墙不能全透明")
        original = list(im.size)
        if limit == -1:
            limit = 0 if guard else tune["texture_edge"]
        if not tune["enabled"] or roles & {"cap", "gate"}:
            limit = 0
        if limit and max(im.size) > limit:
            im.thumbnail((limit, limit), Image.Resampling.LANCZOS)
        buf = io.BytesIO()
        im.save(buf, format="PNG")
        raw = buf.getvalue()
        key = "img_" + hashlib.sha256(raw).hexdigest()[:18]
        lookup[tex] = key
        paints.setdefault(key, dict(size=list(im.size), name=name, png=raw))
        if roles & {"gate", "cap"}:
            buf = io.BytesIO()
            im.save(buf, format="DDS")
            paints[key]["dds"] = buf.getvalue()
        stats[tex] = dict(
            before=original, after=list(im.size), name=name, shared=sorted(roles), id=key
        )
    for row in rows.values():
        for p in row["parts"]:
            p["texture"] = lookup[p["texture"]]
    return paints, stats
