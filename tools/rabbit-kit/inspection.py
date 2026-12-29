"""Create reports without network access. Nothing in a model name is interpreted as HTML."""

from html import escape
import math
import numpy as np
from workspace import write_json

HIDDEN = {"cap", "contact", "limit", "volume"}


def obj_model(folder, rows, paints):
    """A visible, textured, Z-up preview. Invisible collision meshes stay in the project."""
    textures = folder / "textures"
    textures.mkdir()
    with (folder / "model.mtl").open("w", encoding="utf8", newline="\n") as f:
        for key, im in paints.items():
            (textures / (key + ".png")).write_bytes(im["png"])
            f.write(f"newmtl {key}\nKd 1 1 1\nillum 1\nmap_Kd textures/{key}.png\n\n")
    start = 1
    with (folder / "model.obj").open("w", encoding="ascii", newline="\n") as f:
        f.write("# Rabbit Kit · visible mesh only · Z up\nmtllib model.mtl\n".replace("·", "-"))
        for uid, obj in rows.items():
            first = True
            for part in obj["parts"]:
                if part["role"] in HIDDEN:
                    continue
                if first:
                    f.write("o " + uid + "\n")
                    first = False
                vertices, indices = np.unique(
                    part["tri"].reshape(-1, 5), axis=0, return_inverse=True
                )
                np.savetxt(f, vertices[:, :3], fmt="v %.9g %.9g %.9g")
                np.savetxt(f, vertices[:, 3:], fmt="vt %.9g %.9g")
                f.write("usemtl " + part["texture"] + "\ns off\n")
                faces = np.repeat(indices.reshape(-1, 3) + start, 2, axis=1)
                np.savetxt(f, faces, fmt="f %d/%d %d/%d %d/%d")
                start += len(vertices)


def snapshot(folder, rows, spawns, title):
    folder.mkdir()
    n = 0
    objects = {}
    for uid, obj in rows.items():
        data = []
        for part in obj["parts"]:
            mesh = "t%06d.npy" % n
            np.save(folder / mesh, part["tri"], allow_pickle=False)
            data.append(dict(mesh=mesh, **{k: part[k] for k in ("texture", "glow", "role")}))
            n += 1
        objects[uid] = dict(parts=data, name=obj["name"])
    write_json(folder / "snapshot.json", dict(title=title, objects=objects, spawn=spawns))


def size(x):
    return f"{x / 1048576:,.2f} MiB"


def finish(folder, report):
    mesh = report["mesh"]
    cfg = report["settings"]["optimize"]
    section = {}
    breakdown = {}
    largest = []
    issues = []
    for f in folder.rglob("*"):
        if not f.is_file():
            continue
        base = f.relative_to(folder).parts[0]
        section[base] = section.get(base, 0) + f.stat().st_size
        if base in ("Maps", "Dds", "Images", "Mapbound"):
            suffix = f.suffix.lower()
            category = {".x": "模型 X", ".wb": "场景 WB", ".dds": "贴图 DDS"}.get(
                suffix, "小地图及其他"
            )
            if suffix == ".dds" and base == "Dds":
                category = "贴图 DDS 镜像"
            length = f.stat().st_size
            breakdown[category] = breakdown.get(category, 0) + length
            largest.append((length, f.relative_to(folder).as_posix()))
    native = report["action"] == "export"
    names = (
        ("Maps", "Dds", "Images", "Mapbound") if native else ("model.obj", "model.mtl", "textures")
    )
    total = sum(section.get(name, 0) for name in names)
    measure = sum(math.prod(image["before"]) * 4 for image in report["textures"].values())
    measured = {img["id"]: math.prod(img["after"]) * 4 for img in report["textures"].values()}
    actual = sum(measured.values())
    size_note = ""
    if native:
        report["native_size_breakdown"] = breakdown
        report["largest_native_files"] = sorted(largest, reverse=True)[:10]
        if sum(breakdown.values()) != total:
            raise ValueError("输出体积分类不一致")
        parts = " · ".join(
            f"{k} {size(v)}" for k, v in sorted(breakdown.items(), key=lambda p: -p[1])
        )
        heavy = sorted(largest, reverse=True)[0]
        image_bytes = breakdown.get("贴图 DDS", 0) + breakdown.get("贴图 DDS 镜像", 0)
        tip = (
            "贴图占一半以上，先看最大的几张图。"
            if image_bytes > total / 2
            else "先看重模型的三角面数和材质分件。"
        )
        size_note = f"<h2>导出后什么最占空间？</h2><p>{parts}</p><p>{tip} 最大文件：{escape(heavy[1])}（{size(heavy[0])}）。</p><p>总量是四个目录在打包前的磁盘字节。DDS 的两份路径都计入，不代表要加载两次。不要手动删除镜像。</p>"
    if cfg["size_budget_mb"] and total > cfg["size_budget_mb"] * 1048576:
        issues.append("资源体积超过预算。先看最大的贴图；不要只追求更低的面数。")
    if cfg["triangle_budget"] and mesh["after"] > cfg["triangle_budget"]:
        issues.append("三角面超过预算。优先调整下表中靠前的大型装饰。")
    if mesh["by_role"].get("unmarked", 0) and not cfg["allow_unmarked"]:
        issues.append(
            "未分类网格默认保留。确认是装饰后，在 objects.json 将对应分件 role 改成 art。"
        )
    if report["action"] != "analyze" and cfg["enabled"] and mesh["saved"] == 0:
        issues.append("本次没有减少三角面。检查未分类分件、起算门槛、接缝保护和误差限制。")
    report.update(
        model_bytes=total,
        bytes_by_file_group=section,
        rgba_before=measure,
        rgba_after=actual,
        warnings=issues,
    )
    rows = []
    for o in mesh["objects"]:
        label = escape(o["name"])
        role = ", ".join(sorted({v["role"] for v in o["parts"]}))
        reasons = sorted({v["reason"] for v in o["parts"]})
        why = ", ".join(label_for(v) for v in reasons)
        kind = "work" if o["before"] > o["after"] else "keep"
        if "unmarked" in reasons:
            kind += " unknown"
        if any(s.startswith("fallback") or s == "partial" for s in reasons):
            kind += " fall"
        rows.append(
            f'<tr data-kind="{kind}"><td><b>{label}</b><code>{escape(o["id"])}</code><small>{escape(role)}</small></td>'
            f"<td>{o['before']:,}</td><td>{o['after']:,}</td><td>{o['before'] - o['after']:,}</td><td>{len(o['parts'])}</td><td>{escape(why)}</td></tr>"
        )
    tex = []
    for key, x in sorted(report["textures"].items(), key=lambda kv: -math.prod(kv[1]["before"])):
        wh = lambda a: str(a[0]) + " × " + str(a[1])
        tex.append(
            "<tr><td>"
            + escape(x["name"])
            + "<code>"
            + escape(key)
            + "</code></td><td>"
            + wh(x["before"])
            + "</td><td>"
            + wh(x["after"])
            + "</td><td>"
            + size(math.prod(x["after"]) * 4)
            + "</td></tr>"
        )
    cards = [
        ("输入三角面", f"{mesh['before']:,}"),
        ("处理后三角面", f"{mesh['after']:,}"),
        ("减少", f"{mesh['percent']:.1f}%"),
        ("原生四目录" if native else "OBJ 与贴图", size(total) if total else "尚未导出"),
    ]
    top = "".join("<div><small>" + k + "</small><strong>" + v + "</strong></div>" for k, v in cards)
    title = escape(report["title"])
    label = {"analyze": "模型体检", "optimize": "减面对比", "export": "地图导出"}[report["action"]]
    warnings = "".join('<p class="warn">' + escape(i) + "</p>" for i in issues)
    html = (
        STYLE
        + f"""<main><div class="eyebrow">RABBIT KIT &nbsp; / &nbsp; {label} &nbsp; · &nbsp; #{report["id"]}</div>
    <h1>{title}</h1><section>{top}</section>
    <p class="ok">本轮减面未改动被保护的 {mesh["protected"]:,} 个三角面。此校验比较手动变换之后、减面前后的顶点和 UV。</p>
    {warnings}
    {size_note}
    <p>按输入三角面从多到少排序。配置：{escape(cfg["mode"])} · 目标保留 {cfg["keep_ratio"] * 100:g}% · 误差参数 {cfg["max_error"]:g}。目标不是保证值。分件数不是实机绘制调用数。</p>
    <h2>先看最重的物体</h2>
    <p>在 <b>objects.json</b> 搜索物体 ID，改 <b>keep_ratio</b>：1 不减、0.6 尝试保留六成、-1 跟随全局。未分类先核对，碰撞面不参与自动减面。</p>
    <div class="controls"><input id="q" type="search" placeholder="搜名称、ID 或角色" aria-label="搜索物体"><select id="f" aria-label="筛选"><option value="">全部物体</option><option value="work">实际减少</option><option value="keep">未减少</option><option value="fall">有回退</option><option value="unknown">未分类</option></select><small id="count"></small></div>
    <article><table><thead><tr><th>物体 / ID</th><th>原始</th><th>现在</th><th>减少</th><th>分件</th><th>处理</th></tr></thead><tbody id="rows">{"".join(rows)}</tbody></table></article>
    <h2>再看贴图 · {size(measure)} → {size(actual)}</h2><p>按解码后 RGBA8 单层估算，不是显存实测，也不是 ZIP 大小。可在 <b>textures.json</b> 针对一张图设置 <b>long_edge</b>。贴图共享时请同时检查其他引用。</p>
    <article><table><thead><tr><th>贴图 / ID</th><th>原始</th><th>现在</th><th>估算</th></tr></thead><tbody>{"".join(tex)}</tbody></table></article>
    <p>只做离线测量。请用同一台机器、同一机位比较游戏帧时间，再判断卡顿是否缓解。另存的静态模型仅用于检查，不要覆盖源文件。</p></main>"""
    )
    (folder / "report.html").write_text(html + SCRIPT, encoding="utf8")


def label_for(k):
    return {
        "reduced": "已简化",
        "gentle": "降级后简化",
        "keep": "原样",
        "protected": "保护",
        "limit": "受误差或接缝限制",
        "unmarked": "未标注",
        "small": "低于门槛",
        "fallback:area": "面积变化，回退",
        "fallback:bounds": "轮廓变化，回退",
        "partial": "局部回退",
        "fallback:palette": "色块边界，回退",
        "fallback:duplicate": "重合面，回退",
        "fallback:indices": "索引保护，回退",
        "fallback:error": "误差超限，回退",
        "fallback:uv": "UV 退化，回退",
    }.get(k, k)


STYLE = """<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Rabbit Kit · 模型报告</title>
<style>
*{box-sizing:border-box}body{margin:0;background:#f6f5ef;color:#112f33;font:16px/1.55 system-ui,"Microsoft YaHei",sans-serif}main{max-width:1150px;margin:auto;padding:44px 4% 72px}.eyebrow{font-weight:700;letter-spacing:.1em;color:#096859}h1{font-size:clamp(28px,6vw,48px);line-height:1.15;margin:12px 0 26px}h2{margin:38px 0 4px;font-size:22px}
section{display:grid;grid-template-columns:repeat(4,1fr);gap:12px}section div{background:#12383c;color:#fff;padding:18px;border-radius:12px}strong{font-size:clamp(18px,3.4vw,30px);display:block;font-variant-numeric:tabular-nums}section div:nth-child(3){background:#126956}section small{color:#b4e3d3}
p{color:#526669}.ok,.warn{padding:12px 16px;background:#dcefe2;color:#195642;border-radius:8px}.warn{background:#ffedcd;color:#83440b}
article{overflow:auto;max-height:565px;border:1px solid #d6ded9;border-radius:12px;background:white}table{border-collapse:collapse;width:100%;font-size:14px;font-variant-numeric:tabular-nums}td,th{padding:12px;text-align:right;white-space:nowrap}td:first-child,th:first-child{text-align:left}td:last-child{font-size:13px;color:#4c6565}th{position:sticky;top:0;background:#e1ebe7;color:#193f40;z-index:1}td{border-bottom:1px solid #e6ece9}tr:hover{background:#f5faf7}code{display:block;color:#496766;font-size:12px;user-select:all}.controls{display:flex;gap:8px;align-items:center;flex-wrap:wrap;margin:15px 0}input,select{border-radius:8px;background:#fff;min-width:0;padding:9px 10px;border:1px solid #b8c9c3;font:inherit}input{flex:1;min-width:142px}small{color:#547477}@media(max-width:710px){section{grid-template-columns:1fr 1fr;gap:7px}section div{padding:12px}main{padding-top:26px}td,th{padding:10px}}
</style>"""
SCRIPT = """<script>
const q=document.querySelector('#q'),f=document.querySelector('#f'),rows=Array.from(document.querySelectorAll('#rows>tr'));
function refresh(){let n=0;for(const r of rows){r.hidden=!(r.textContent.toLowerCase().includes(q.value.trim().toLowerCase())&&r.dataset.kind.includes(f.value));if(!r.hidden)n++}
document.querySelector('#count').textContent=n+' / '+rows.length}
q.addEventListener('input',refresh);f.addEventListener('change',refresh);refresh();
</script></html>"""
