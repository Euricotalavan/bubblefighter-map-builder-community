"""Rabbit Kit: Blender model profiler, tunable reduction and offline map compiler."""

import argparse
from collections import Counter
from datetime import datetime
import hashlib
import os
from pathlib import Path
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parent
sys.path[:0] = [str(ROOT), str(ROOT / "core")]
if sys.version_info[:2] == (3, 11):
    sys.path.insert(0, str(ROOT / "vendor"))
VERSION = "1.0.0"


def blender_path(args):
    supplied = args.blender or os.environ.get("BLENDER_EXE")
    if supplied:
        path = Path(supplied).expanduser().resolve(strict=True)
        if path.is_file() and path.name.lower() in ("blender.exe", "blender"):
            return path
        raise ValueError("请提供 blender.exe 路径")
    default = (
        Path(os.environ.get("ProgramFiles", "C:/Program Files"))
        / "Blender Foundation/Blender 4.3/blender.exe"
    )
    if default.is_file():
        return default
    raise ValueError("未发现 Blender 4.3。请用 --blender 指定 blender.exe，或设置 BLENDER_EXE。")


def background(args, script, options, source=None):
    cmd = [str(blender_path(args)), "--background", "--factory-startup", "--disable-autoexec"]
    if source is not None:
        cmd.append(str(source))
    cmd += ["--python-exit-code", "7", "--python", str(ROOT / script), "--", *map(str, options)]
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", PYTHONIOENCODING="utf-8", PYTHONUTF8="1")
    p = subprocess.run(cmd, cwd=ROOT, env=env)
    if p.returncode:
        raise ValueError("Blender 步骤失败，退出码 " + str(p.returncode))


def arguments():
    parser = argparse.ArgumentParser(
        description="Rabbit Kit · 先分析，再调参数。离线，不写客户端。"
    )
    parser.add_argument("--version", action="version", version="Rabbit Kit " + VERSION)
    subs = parser.add_subparsers(required=True, dest="verb")
    for name, desc in [
        ("scan", "直接体检任意 .blend 的网格，不要求贴图、标记或出生点"),
        ("preview", "按 tune.toml 只给选中的静态装饰添加可继续调整的减面修改器"),
    ]:
        p = subs.add_parser(name, help=desc)
        p.add_argument(
            "source", type=Path, help=".blend 文件" if name == "scan" else "体检生成的 tune.toml"
        )
        p.add_argument("--out", type=Path, help="全新输出目录")
        p.add_argument("--blender", type=Path)
        if name == "preview":
            p.add_argument("--blend", type=Path, help="单独指定体检时使用的原始 .blend")
    x = subs.add_parser(
        "extract", help="把 .blend 拆成可修改的工程目录。需要 Blender，不安装插件。"
    )
    x.add_argument("source", type=Path)
    x.add_argument("--out", type=Path)
    x.add_argument("--id", type=int, default=900)
    x.add_argument("--title", default="")
    x.add_argument("--blender", type=Path)
    for name, desc in [
        ("analyze", "列出面数、贴图占用与重点物件"),
        ("optimize", "输出简化模型 OBJ/MTL、贴图和对比报告"),
        ("export", "输出 .x / .wb / .dds 等原生资源"),
    ]:
        p = subs.add_parser(name, help=desc)
        p.add_argument("source", type=Path, help="工程目录或 map.toml")
        p.add_argument("--out", type=Path, help="新目录；已存在的目录不会被覆盖")
        if name != "analyze":
            p.add_argument(
                "--original", action="store_true", help="关闭减面与缩图，只保留手工位置修改"
            )
            p.add_argument("--mode", choices=("strict", "balanced", "light"))
            p.add_argument("--keep-ratio", type=float, help="目标保留比例 0.01~1")
            p.add_argument("--max-error", type=float)
            p.add_argument("--uv-weight", type=float)
            p.add_argument("--texture-edge", type=int)
            p.add_argument(
                "--allow-unmarked",
                action="store_true",
                default=None,
                help="确认未标注的网格都是装饰",
            )
        p.add_argument("--triangle-budget", type=int)
        p.add_argument("--size-budget-mb", type=float)
        if name == "optimize":
            p.add_argument(
                "--save-blend", action="store_true", help="另存静态 low.blend；仅此选项需要 Blender"
            )
            p.add_argument("--blender", type=Path)
        if name == "export":
            p.add_argument("--project", action="store_true", help="另存 .bfmap.json")
            p.add_argument("--packer", type=Path, help="自备、已校验的封包器")
    return parser.parse_args()


def summarize(rows, cfg, initial, verb, paints=None):
    import numpy as np
    import reduce_mesh
    from settings import need

    counters = Counter()
    states = Counter()
    objects = []
    new = hashlib.sha256()
    seen = 0
    before = 0
    after = 0
    tune = cfg["optimize"]
    for uid, row in rows.items():
        audit = []
        ready = 0
        for p in row["parts"]:
            raw = p["tri"]
            r = p["role"]
            measured = 0.0
            why = "keep"
            n = len(raw)
            counters[r] += n
            need(not np.any(reduce_mesh.area(raw) < 1e-6), uid + " 有退化三角面，请先清理重合顶点")
            can = r == "art" or r == "unmarked" and tune["allow_unmarked"]
            if not can:
                why = "unmarked" if r == "unmarked" else "protected"
            elif n < tune["min_triangles"]:
                why = "small"
            else:
                ready += n
                if tune["enabled"] and verb != "analyze" and row["ratio"] < 1:
                    # Retry a gentler reduction rather than accepting collapsed geometry.
                    for gain in (1, 0.55, 0.25):
                        dst, measured, why = reduce_mesh.shrink(
                            raw,
                            1 - (1 - row["ratio"]) * gain,
                            tune["max_error"] * gain,
                            tune["uv_weight"],
                            row["mode"],
                            (paints or {}).get(p["texture"]),
                        )
                        if why in ("reduced", "partial"):
                            p["tri"] = dst
                            if gain < 1:
                                why = "gentle"
                            break
                        if not why.startswith("fallback:"):
                            break
            if r not in ("art", "unmarked"):
                new.update((uid + ":" + r + "\0").encode())
                new.update(p["tri"].tobytes())
            stats = dict(
                role=r,
                before=n,
                after=len(p["tri"]),
                reason=why,
                error=round(measured, 7),
                texture=p["texture"],
            )
            before += n
            after += len(p["tri"])
            seen += int(r not in ("art", "unmarked")) * n
            states[why] += 1
            audit.append(stats)
        objects.append(
            dict(
                id=uid,
                name=row["name"],
                before=sum(v["before"] for v in audit),
                after=sum(v["after"] for v in audit),
                eligible=ready,
                parts=audit,
                ratio=row["ratio"],
                mode=row["mode"],
            )
        )
    need(new.hexdigest() == initial, "受保护几何发生变化，已中止")
    return dict(
        before=before,
        after=after,
        saved=before - after,
        percent=round(100 * (before - after) / before, 2),
        protected=seen,
        protected_sha256=initial,
        protected_unchanged=True,
        by_role=dict(counters),
        results=dict(states),
        objects=sorted(objects, key=lambda v: -v["before"]),
    )


def native(rows, paints, spawns, cfg, args, report, root, dst):
    from types import SimpleNamespace
    import numpy as np
    import bridge_scene
    import emit
    import fast_export
    import settings as st

    fast_export.install()
    emit.gw.attach(emit.e)
    need = st.need
    teams = Counter(a for a, p, y in spawns)
    need(
        all(1 <= teams[t] <= 8 for t in ("red", "blue")),
        "正式导出：每队需要 1~8 个出生点。只减面请用 optimize。",
    )
    need(
        report["mesh"]["after"] <= 750000,
        "正式导出的上限是 75 万三角面，请先简化；只检查可用 analyze。",
    )
    groups = {}
    effective = []
    for uid, row in rows.items():
        sets = {}
        roles = []
        for part in row["parts"]:
            role = part["role"]
            roles.append(role)
            actual = {"unmarked": "art", "ramp": "floor"}.get(role, role)
            key = (actual, part["texture"], part["glow"] and actual == "art")
            sets.setdefault(key, []).append(part["tri"].astype(np.float64))
        groups[uid] = dict(
            title=row["name"], desc="", sets=sets, sky="sky" in roles, ramp="ramp" in roles
        )
        effective.append(dict(id=uid, roles=roles))
    card = st.local(root, cfg["card"]) if cfg["card"] else None
    options = SimpleNamespace(
        project=args.project or cfg["write_project"],
        id=cfg["id"],
        title=cfg["title"],
        card=card,
        packer=args.packer.resolve(strict=True) if args.packer else None,
        bounds=cfg["bounds_xy"],
        effective=dict(
            settings=cfg, objects=effective, surfaces=st.read_json(root, "surfaces.json")
        ),
    )
    report.update(
        mode="standalone",
        spawns=dict(teams),
        mesh_objects=len(groups),
        triangle_count=report["mesh"]["after"],
    )
    s = bridge_scene.build(groups, paints, spawns, report, options)
    emit.export(s, dst, options, report)


def process(args, root, dst):
    import settings as st
    import geometry
    import inspection
    from workspace import write_json

    cfg = st.read(root, args)
    if args.verb == "analyze":
        cfg["optimize"]["enabled"] = False
    st.surfaces(root)
    rows, colors, spawns, ng, skipped, signature = geometry.read_objects(
        root, cfg, args.verb == "export"
    )
    paints, images = geometry.images(root, rows, colors, cfg["optimize"])
    stats = summarize(rows, cfg, signature, args.verb, paints)
    for paint in paints.values():
        paint.pop("_pixels", None)
    report = dict(
        tool="Rabbit Kit",
        version=VERSION,
        action=args.verb,
        id=cfg["id"],
        title=cfg["title"],
        mesh=stats,
        textures=images,
        spawns=dict(Counter(t for t, p, y in spawns)),
        exit_groups=ng,
        settings=cfg,
        skipped=skipped,
        game_tested=False,
        installed=False,
        packed=False,
    )
    dst.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".rabbit-", dir=dst.parent) as tmp:
        folder = Path(tmp) / "ready"
        if args.verb == "export":
            native(rows, paints, spawns, cfg, args, report, root, folder)
        else:
            folder.mkdir()
            if args.verb == "optimize":
                inspection.obj_model(folder, rows, paints)
                if args.save_blend:
                    data = Path(tmp) / "snapshot"
                    inspection.snapshot(data, rows, spawns, cfg["title"])
                    background(args, "save_static.py", [data, folder, folder / "low.blend"])
                    st.need(
                        (folder / "low.blend").is_file()
                        and (folder / "low.blend").stat().st_size > 100,
                        "静态模型未能写入",
                    )
        inspection.finish(folder, report)
        write_json(folder / "report.json", report)
        names = sorted(f for f in folder.rglob("*") if f.is_file() and f.name != "SHA256SUMS.txt")
        with (folder / "SHA256SUMS.txt").open("w", encoding="utf8", newline="\n") as sums:
            for p in names:
                with p.open("rb") as stream:
                    digest = hashlib.file_digest(stream, "sha256").hexdigest()
                sums.write(digest + "  " + p.relative_to(folder).as_posix() + "\n")
        st.need(not os.path.lexists(dst), "输出目录刚被占用，请改用新名称")
        folder.rename(dst)
    print(
        f"三角面 {stats['before']:,} → {stats['after']:,}（减少 {stats['percent']}%）；保护 {stats['protected']:,} 面。"
    )
    print("未标注", stats["by_role"].get("unmarked", 0), "面。报告：", dst / "report.html")
    for line in report["warnings"]:
        print("提示：", line)


def main():
    if sys.flags.optimize:
        raise RuntimeError("请不要使用 python -O")
    args = arguments()
    source = args.source.expanduser().resolve(strict=True)
    if args.verb in ("extract", "scan"):
        if not source.is_file() or source.suffix.lower() != ".blend":
            raise ValueError("请指定 .blend 文件")
        parent = source.parent
    elif args.verb == "preview":
        import tomllib

        if source.suffix.lower() != ".toml" or source.stat().st_size > 32_000_000:
            raise ValueError("请提供 tune.toml")
        key = tomllib.loads(source.read_text("utf-8-sig"))["source"]
        if (
            not isinstance(key, str)
            or Path(key).name != key
            or Path(key).suffix.lower() != ".blend"
            or ":" in key
        ):
            raise ValueError("配置里的 source 必须是原 .blend 文件名")
        parent = source.parent
        original = (args.blend or (parent.parent / key)).resolve(strict=True)
        if original.suffix.lower() != ".blend" or not original.is_file():
            raise ValueError("请用 --blend 指定原 .blend")
    else:
        parent = source if source.is_dir() else source.parent
        if not source.is_dir() and source.name != "map.toml":
            raise ValueError("请提供工程目录或 map.toml")
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    dst = (args.out or (parent / ("Rabbit-" + args.verb + "-" + stamp))).absolute()
    if os.path.lexists(dst):
        raise FileExistsError("不会覆盖原有内容，请改用新目录：" + str(dst))
    if args.verb in ("scan", "preview"):
        dst.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix=".rabbit-", dir=dst.parent) as tmp:
            # The temp and final directories must be siblings for relative Blender paths.
            folder = Path(tmp)
            scene = source if args.verb == "scan" else original
            background(args, "artist.py", [folder, args.verb, source], scene)
            if not (folder / "report.html").is_file():
                raise ValueError("体检未生成报告")
            if os.path.lexists(dst):
                raise FileExistsError(dst)
            folder.rename(dst)
        print("报告：", dst / "report.html")
        if (dst / "tune.toml").is_file():
            print("手动调参：", dst / "tune.toml")
        if (dst / "preview.blend").is_file():
            print("副本：", dst / "preview.blend")
        elif args.verb == "preview":
            print("本次所有试调均退回，请在报告核对原因。没有写入副本。")
    elif args.verb == "extract":
        background(
            args,
            "publish_mesh.py",
            ["--extract", "--id", args.id, "--title", args.title, "--out", dst],
            source,
        )
        if not (dst / "map.toml").is_file():
            raise ValueError("提取失败，没有生成配置")
        print("工程：", dst)
    else:
        process(args, parent, dst)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        sys.exit(130)
    except Exception as ex:
        print("Rabbit Kit | " + str(ex), file=sys.stderr)
        if os.environ.get("RABBIT_DEBUG") == "1":
            raise
        sys.exit(2)
