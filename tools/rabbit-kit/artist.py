"""Blender-only route. Inspect arbitrary shaders first, then add editable modifiers to a copy."""

from pathlib import Path
import hashlib
from html import escape
import json
import sys
import tomllib

import bpy
import numpy as np

PROTECTED = {
    "cap",
    "gate",
    "cover",
    "contact",
    "limit",
    "volume",
    "floor",
    "base",
    "ramp",
    "border",
    "attach",
    "ground",
    "wall",
    "block",
    "sky",
}


def guard(o):
    tag = str(o.get("bf_role", ""))
    tags = {str(m.material.get("collision", "")) for m in o.material_slots if m.material}
    tags.add(tag)
    tags.discard("")
    prefix = o.name.split("__", 1)[0].lower() if "__" in o.name else ""
    if (
        o.get("bf_skip")
        or o.get("bucket") == "08"
        or o.name.startswith(("door_", "spawn_", "skip__"))
        or str(o.get("id", "")).startswith(("door_", "spawn_"))
        or prefix in PROTECTED
        or tags - {"art", "decor", "unmarked"}
    ):
        return "保护：地图功能或混合碰撞"
    if o.library or o.override_library or o.data.library:
        return "保护：库链接或覆写"
    if (
        o.data.shape_keys
        or o.animation_data
        or o.data.animation_data
        or o.rigid_body
        or o.rigid_body_constraint
    ):
        return "保护：动画、形态键或物理"
    if any(
        m.type
        in {"ARMATURE", "CLOTH", "FLUID", "SOFT_BODY", "NODES", "PARTICLE_SYSTEM", "DYNAMIC_PAINT"}
        for m in o.modifiers
    ):
        return "保护：骨骼、节点或模拟"
    return ""


def measure(o, graph, deep):
    ob = o.evaluated_get(graph)
    me = ob.data
    if not me or not hasattr(me, "polygons"):
        return dict(n=0, area=0, stamp="", uv=0)
    # Every evaluated n-gon has n-2 loop triangles. Do not allocate a Python tuple per face.
    n = len(me.loops) - 2 * len(me.polygons)
    data = dict(n=n, area=0, stamp="", uv=len(me.uv_layers))
    if deep:
        digest = hashlib.sha256(np.array(ob.matrix_world).tobytes())
        for col, key, count, typ in (
            (me.vertices, "co", 3, np.float32),
            (me.loops, "vertex_index", 1, np.int32),
            (me.polygons, "loop_start", 1, np.int32),
            (me.polygons, "material_index", 1, np.int32),
        ):
            array = np.empty(len(col) * count, dtype=typ)
            col.foreach_get(key, array)
            digest.update(array)
        area = np.empty(len(me.polygons), dtype=np.float32)
        me.polygons.foreach_get("area", area)
        data["area"] = float(area.sum(dtype=np.float64))
        for layer in me.uv_layers:
            u = np.empty(len(layer.data) * 2, dtype=np.float32)
            layer.data.foreach_get("uv", u)
            digest.update(u)
        data["stamp"] = digest.hexdigest()
    return data


def summary(o, graph, deep):
    record = measure(o, graph, deep)
    base = len(o.data.loops) - 2 * len(o.data.polygons)
    why = guard(o) or ("面数太少" if record["n"] < 12 else "")
    record.update(
        name=o.name,
        base=base,
        lock=why,
        slots=len(o.material_slots),
        mods=[
            str(m.name)
            + " / "
            + m.type
            + ("（仅渲染）" if not m.show_viewport and m.show_render else "")
            for m in o.modifiers
        ],
        hidden=bool(o.hide_render or o.hide_viewport),
        hint="已标装饰"
        if o.get("bf_role") in ("art", "decor") or o.name.startswith(("art__", "decor__"))
        else "手动确认是装饰再调",
    )
    return record


def config(objs, src, sha):
    lines = [
        "# 将此文件留在原目录。用记事本修改保存，再拖给 02-preview.cmd。",
        "# 只改 keep_ratio：1.0 不改，0.5 尝试保留一半。先挑一两个占比高的纯装饰。",
        "# 没有标注不等于没有碰撞。绝不要调整玩家会接触的物体。",
        "schema = 1",
        "source = " + json.dumps(src.name, ensure_ascii=False),
        'sha256 = "' + sha + '"',
        "change = [",
    ]
    for r in objs:
        if r["lock"]:
            continue
        name = json.dumps(r["name"], ensure_ascii=False)
        lines.append("    { name = " + name + ", keep_ratio = 1.0 },  # " + str(r["n"]) + " 三角面")
    lines += ["]", ""]
    return "\n".join(lines)


def picks(source, sha, path, records):
    data = tomllib.loads(path.read_text("utf-8-sig"))
    if (
        set(data) != {"source", "sha256", "change", "schema"}
        or data["schema"] != 1
        or data["sha256"] != sha
        or source.name != data["source"]
    ):
        raise ValueError("原始 .blend 或配置版本变了，请重新体检")
    source_map = {r["name"]: r for r in records}
    result = {}
    seen = set()
    for change in data["change"]:
        if not isinstance(change, dict) or set(change) != {"name", "keep_ratio"}:
            raise ValueError("调参项只允许 name、keep_ratio")
        key = change["name"]
        v = change["keep_ratio"]
        if key in seen or key not in source_map:
            raise ValueError(str(key) + " 名称重复或不存在")
        seen.add(key)
        if type(v) not in (int, float) or not 0.01 <= v <= 1:
            raise ValueError(key + " keep_ratio 范围为 0.01 ~ 1")
        if v == 1:
            continue
        if source_map[key]["lock"]:
            raise ValueError(key + " " + source_map[key]["lock"])
        result[key] = v
    if not result:
        raise ValueError(
            "还没有调整任何物体。请把 tune.toml 中某个装饰的 keep_ratio 从 1.0 改为如 0.6。"
        )
    return result


def preview(records, selected, graph, target, scene):
    added = {}
    for key, v in selected.items():
        o = scene.objects[key]
        m = o.modifiers.new(name="Rabbit · 可调减面", type="DECIMATE")
        m.decimate_type = "COLLAPSE"
        m.ratio = v
        m.use_collapse_triangulate = True
        added[key] = m
    bpy.context.view_layer.update()
    count = 0
    for row in records:
        key = row["name"]
        if key not in selected:
            continue
        o = scene.objects[key]
        now = measure(o, graph, True)
        row["ratio"] = selected[key]
        reason = ""
        if not 4 <= now["n"] < row["n"]:
            reason = "未有效减面"
        elif now["uv"] != row["uv"]:
            reason = "UV 层数变化"
        elif not row["area"] > 0 or not 0.95 <= now["area"] / row["area"] <= 1.05:
            reason = "表面积变化超过 5%"
        if reason:
            o.modifiers.remove(added[key])
            row["result"] = "退回原物体：" + reason
        else:
            count += 1
            row["result"] = "已加减面修改器"
    bpy.context.view_layer.update()
    for row in records:
        current = measure(scene.objects[row["name"]], graph, True)
        if row.get("result") != "已加减面修改器" and current["stamp"] != row["stamp"]:
            raise ValueError(
                row["name"] + " 被其他物体的修改间接影响，停止保存；请单独调整依赖关系"
            )
        row["after"] = current["n"]
    if count:
        bpy.context.preferences.filepaths.save_version = 0
        result = bpy.ops.wm.save_as_mainfile(
            filepath=str(target), compress=True, copy=True, check_existing=True, relative_remap=True
        )
        if "FINISHED" not in result or not target.is_file():
            raise ValueError("Blender 副本没有写入")
    return count


def report(dest, source, sha, records, ignored, draft, count):
    total = sum(r["n"] for r in records)
    end = sum(r.get("after", r["n"]) for r in records)
    info = dict(
        source=source.name,
        source_sha256=sha,
        before=total,
        after=end,
        meshes=len(records),
        preview=draft,
        modified=count,
        not_measured=ignored,
        objects=records,
        game_tested=False,
    )
    (dest / "scan.json").write_text(
        json.dumps(info, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf8"
    )
    caption = (
        "原文件没动。打开 preview.blend，选中物体，在扳手面板修改或移除减面修改器。"
        if count
        else (
            "没有合适的修改，未生成副本。请看处理列。"
            if draft
            else "先看最上面几项。在同目录的 tune.toml 搜索物体名，确认是装饰再把 keep_ratio 从 1.0 改成 0.6。存好后把 tune.toml 拖给 02-preview.cmd。"
        )
    )
    rows = []
    for row in records:
        name = escape(row["name"])
        mods = escape(" · ".join(row["mods"])) or "无"
        reason = escape(row.get("result") or row["lock"] or row["hint"])
        share = row["n"] / max(total, 1) * 100
        back = row.get("after", row["n"])
        rows.append(f"""<tr><td><b>{name}</b><small>{mods}</small></td><td>{row["base"]:,}</td>
           <td>{row["n"]:,}</td><td>{back:,}</td><td>{share:.1f}%<meter min="0" max="100" value="{share}"></meter></td>
           <td>{row["slots"]}</td><td>{reason}</td></tr>""")
    kind = "可调副本" if draft else "模型体检"
    html = f"""<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
    <title>Rabbit Kit · {kind}</title><style>
    *{{box-sizing:border-box}}body{{background:#f6f5ef;color:#12383c;font:16px/1.6 system-ui,"Microsoft YaHei",sans-serif;margin:0}}
    main{{max-width:1200px;margin:auto;padding:34px 4vw}}header{{color:#086858;letter-spacing:2px;font-weight:700}}h1{{overflow-wrap:anywhere;margin:6px 0}}
    section{{background:#12383c;color:white;border-radius:14px;padding:18px;font-size:18px}}strong{{font-size:clamp(22px,4.4vw,40px);display:block}}
    aside{{margin:16px 0;background:#dcefe2;color:#16563c;border-radius:10px;padding:13px}}p,small{{color:#536c70}}small,meter{{display:block}}small{{max-width:320px;white-space:normal;overflow-wrap:anywhere}}
    article{{overflow:auto;max-height:65vh;border-radius:12px}}table{{background:white;width:100%;font-size:14px;white-space:nowrap;border-collapse:collapse;font-variant-numeric:tabular-nums}}
    td,th{{padding:12px;text-align:right;border-bottom:1px solid #e0e9e6}}thead th{{position:sticky;top:0;background:#e1ebe7}}
    td:first-child,th:first-child,td:last-child{{text-align:left}}b{{user-select:all}}meter{{width:100%;height:9px}}input{{width:min(100%,350px);border:1px solid #b8c9c3;padding:10px;margin:6px 0 14px;border-radius:8px;font:inherit}}
    </style><main><header>RABBIT KIT　/　{kind}</header><h1>{escape(source.name)}</h1>
    <section>{len(records):,} 个网格 · 当前场景三角面 <strong>{total:,} → {end:,}</strong>减少 {total - end:,} 面 · 另存的修改器 {count} 个</section>
    <aside>{caption}</aside><p>按修改器求值后的数量排序。原网格很小、求值后很大时，先检查细分或阵列。材质槽数不是实际绘制次数。</p>
    <input type=search id="q" placeholder="搜物体名或修改器" aria-label="筛选">
    <article><table><thead><tr><th>名称 / 修改器</th><th>原网格</th><th>求值后</th><th>试调后</th><th>原占比</th><th>材质槽</th><th>处理</th></tr></thead><tbody>{"".join(rows)}</tbody></table></article>
    <p>统计当前帧的场景 Mesh（含隐藏对象）；不展开额外实例、非网格或按渲染等级求值。不等于游戏同时绘制的面数或帧率。另有 {len(ignored)} 个非网格或实例来源未计入，详见 scan.json。带碰撞的混合物体请走分件导出流程。</p></main>
    <script>const q=document.querySelector('#q');q.oninput=()=>{{for(const r of document.querySelectorAll("tbody tr"))r.hidden=!r.textContent.toLowerCase().includes(q.value.toLowerCase().trim())}}</script></html>"""
    (dest / "report.html").write_text(html, encoding="utf8")
    print("RABBIT_SCAN", total, "->", end, "meshes", len(records), "modified", count)


def analyze(dest, mode, path):
    dest = Path(dest)
    if not bpy.app.background or not bpy.data.filepath or not dest.is_dir() or any(dest.iterdir()):
        raise ValueError("必须由 rabbit.py 调用并写入空目录")
    source = Path(bpy.data.filepath).resolve()
    with source.open("rb") as f:
        sha = hashlib.file_digest(f, "sha256").hexdigest()
    scene = bpy.context.scene
    graph = bpy.context.evaluated_depsgraph_get()
    draft = mode == "preview"
    metas = [summary(o, graph, draft) for o in scene.objects if o.type == "MESH"]
    if not metas:
        raise ValueError("当前场景没有可测量的 Mesh 物体")
    metas.sort(key=lambda r: -r["n"])
    ignored = [
        o.name
        for o in scene.objects
        if o.type in ("FONT", "SURFACE", "CURVE", "META", "VOLUME") or o.is_instancer
    ]
    count = 0
    if draft:
        items = picks(source, sha, Path(path), metas)
        count = preview(metas, items, graph, dest / "preview.blend", scene)
    else:
        (dest / "tune.toml").write_text(config(metas, source, sha), encoding="utf8")
    report(dest, source, sha, metas, ignored, draft, count)


if __name__ == "__main__":
    analyze(*sys.argv[sys.argv.index("--") + 1 :])
