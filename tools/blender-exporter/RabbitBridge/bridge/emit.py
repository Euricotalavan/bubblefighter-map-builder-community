"""Publish only fresh offline directories; verify every emitted layer before exposing the result."""

import base64
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

import engine as e
import native_features as nf
import native_library as lib
import per_exit_walls as gw
import wb_codec as wb
from PIL import Image

BINS = ("Maps", "Dds", "Images", "Mapbound")
PACKER_SHA = "c8162a613ce10d3e99e908835640e0796f6241e1ae3d4dfb96f1daac0d7d7762"


def sha(p):
    with p.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def show(root, payload):
    root.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
        encoding="utf8",
        newline="\n",
    )


def files(base, ns):
    return {
        a.relative_to(base).as_posix(): sha(a)
        for a in sorted((base / ns).rglob("*"))
        if a.is_file()
    }


def safe(s):
    if (
        s.get("schemaVersion") != 1
        or not isinstance(s.get("objects"), list)
        or not 3 <= len(s["objects"]) <= 5000
    ):
        raise ValueError("只支持本工具生成的自含工程与兼容的双队工程")
    if s.get("metadata", {}).get("native_spawn_water_fix", {}).get("water_bindings") or s.get(
        "metadata", {}
    ).get("native_spawn_water_fix", {}).get("spawn_auras"):
        raise ValueError("不包含外部水面或光圈模板")
    if any(
        x.get("kind") not in ("minimap", "start_barrier")
        or (x.get("kind") == "start_barrier" and x.get("source_profile") != gw.SCHEMA)
        for x in s.get("native_features", [])
    ):
        raise ValueError("不支持其他模板和旧的整圈重生墙")
    for t, v in s["map_textures"].items():
        if not re.fullmatch(r"[A-Za-z0-9_]{1,55}", t) or t != v.get("id") or not v.get("png"):
            raise ValueError("只支持合法的内嵌贴图 ID")
        if "native_dds_base64" in v and hashlib.sha256(
            base64.b64decode(v["native_dds_base64"], validate=True)
        ).hexdigest() != v.get("native_dds_sha256"):
            raise ValueError("DDS 数据损坏")
    lib.asset.cache_clear()
    lib.image.cache_clear()
    lib.register_scene_assets(s)
    for o in s["objects"]:
        if o.get("id") == "floor" and o.get("prefab") == "platform" and o.get("bounds_only"):
            continue
        if o.get("prefab") == "spawn":
            continue
        if (
            o.get("prefab") != "native"
            or o.get("asset_id") not in s["map_assets"]
            or o.get("runtime_role") not in (gw.ROLE, None)
        ):
            raise ValueError("需要自含 Blender 网格，不能引用外部库或旧控制器")
        a = lib.asset(o["asset_id"])
        if o.get("runtime_role"):
            meta = a["per_exit"]
            if not re.fullmatch(r"[A-Za-z0-9_]{1,62}", meta["output_name"]):
                raise ValueError("出口名不合法")
            for layer in ("track", "track_ani"):
                p = meta["layers"][layer]["part"]
                if p != a["parts"][0] or not p.get("texture_id") in s["map_textures"]:
                    raise ValueError("重生墙的两层模型不一致")
        for p in a["parts"]:
            if (
                not re.fullmatch(r"[A-Za-z_0-9]{1,55}", p["name"])
                or p.get("texture_id") not in s["map_textures"]
            ):
                raise ValueError(o["id"] + "：分件名称或贴图编号无效")
            if (
                p.get("baked_lightmap")
                and p["baked_lightmap"]["texture_id"] not in s["map_textures"]
            ):
                raise ValueError("缺少烘焙图")
            if not (len(p["vertices"]) == len(p["normals"]) == len(p["uv"])):
                raise ValueError(o["id"] + "：UV 或法线缺失")
    gw.validate(s)
    e.validate(s)


def pack(tool, root, num, work):
    if not tool.is_file() or sha(tool) != PACKER_SHA:
        raise ValueError("封包器不是已验证版本；请省略 --packer 只导出原生资源")

    def run(*cmd):
        p = subprocess.run(
            [str(tool), *map(str, cmd), "--quiet"],
            shell=False,
            cwd=work,
            capture_output=True,
            timeout=300,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        if p.returncode:
            raise ValueError(str(cmd[0]) + " 失败，退出码 " + str(p.returncode))
        info = json.loads(p.stdout)
        if info.get("exit_code") != 0:
            raise ValueError(str(cmd[0]) + " 失败")
        return info["results"]

    out = root / "Packed"
    receipt = {}
    for ns in BINS:
        name = "%s_%05d.pkn" % (ns, num)
        target = out / name
        raw = files(root, ns)
        res = run(
            "pack",
            "--from-dir",
            root / ns,
            "--namespace",
            ns,
            "--name",
            name,
            "--workspace",
            work / "workspace" / ns,
            "--output",
            out,
            "--mode",
            3,
        )[0]
        if not raw or res["entries"] != len(raw) or res["conflicts"]:
            raise ValueError("封包条目数量不符：" + ns)
        run("verify", target)
        run("extract", target, "--output", work / "unpacked", "--no-manifest")
        if files(work / "unpacked" / target.stem, ns) != raw:
            raise ValueError("解回比对失败：" + ns)
        receipt[name] = dict(sha256=sha(target), entries=len(raw), identical=True)
    show(root / "pack-check.json", receipt)
    return receipt


def verify(root, key, s, report):
    nf.validate_output(root, key, s)
    reg = {}
    for row in (root / "MapBound-section.ini").read_text("utf8").splitlines():
        if "=" in row:
            k, v = row.split("=", 1)
            reg[k] = v
    if (root / "Mapbound" / (key + ".raw")).stat().st_size != int(reg["IMAGE_WIDTH"]) * int(
        reg["IMAGE_HEIGHT"]
    ):
        raise ValueError("MapBound 不匹配")
    folder = root / "Maps" / key
    marked = {
        gw.decode(s, o)["per_exit"]["output_name"]: gw.decode(s, o)["per_exit"]["invisible"]
        for o in gw.members(s)
    }
    counts = {}
    spawns = set()
    for layer in ("track.wb", "track_ani.wb", "Skydome.WB"):
        records = wb.decode((folder / layer).read_bytes())["records"]
        counts[layer] = sum(r["kind"] == 0 for r in records)
        found = set()
        for r in records:
            name = wb.display(r["name_hex"])
            if r["kind"] != 0:
                if name.startswith("#spawn_T"):
                    spawns.add(name)
                continue
            if name in marked:
                if "<startingBoundary/>" not in wb.display(r["surface_property_hex"]):
                    raise ValueError("出口缺少开战标记")
                m = r["materials"][0]
                if ("ignoreRender" in wb.display(m["property_hex"])) != marked[name]:
                    raise ValueError("出口可见性不一致")
                if marked[name]:
                    with Image.open(folder / wb.display(m["texture_hex"])) as pic:
                        if pic.convert("RGBA").getchannel("A").getextrema() != (0, 0):
                            raise ValueError("透明碰撞墙存在可见像素")
                found.add(name)
            for m in r["materials"]:
                for field in ("texture_hex", "lightmap_hex"):
                    if not m.get(field):
                        continue
                    f = wb.display(m[field])
                    if (
                        not re.fullmatch(r"[A-Za-z0-9_]+\.dds", f, re.I)
                        or not (folder / f).is_file()
                    ):
                        raise ValueError("贴图绑定缺失：" + str(f))
        if layer.startswith("track") and set(marked) != found:
            raise ValueError("出口两层不齐")
    if spawns != {f"#spawn_T{j}{i}" for j in (1, 2) for i in range(1, 9)}:
        raise ValueError("出生点写入不完整")
    digests = {}
    for ns in BINS:
        entries = files(root, ns)
        if not entries or any(key not in n for n in entries):
            raise ValueError("资源键不一致")
        digests.update(entries)
    for path, dig in digests.items():
        if (
            path.startswith("Maps/")
            and path.lower().endswith(".dds")
            and digests.get("Dds/" + path) != dig
        ):
            raise ValueError("DDS 双份不同")
        if path.lower().endswith(".png"):
            with Image.open(root / path) as im:
                im.verify()
    show(root / "native-sha256.json", digests)
    report.update(
        native_files=len(digests),
        mesh_records=counts,
        spawn_slots=len(spawns),
        gates=gw.validate(s) or dict(groups=0, components=0, visible=0, invisible=0),
        x_wb_checked=True,
        dds_checked=True,
    )


def keep_tactical(root, key, manifest):
    """Only accept the four authored tactical images from the same native release."""
    path = Path(manifest).resolve(strict=True)
    if path.name != "pack-check.json" or path.parent.name != "07-QA":
        raise ValueError("请选择原交接包的 07-QA/pack-check.json，不要选择游戏目录")
    doc = json.loads(path.read_bytes())
    saved = {k: v for part in doc["packs"].values() for k, v in part["entry_digests"].items()}
    raw = {k: v for ns in BINS for k, v in files(root, ns).items()}
    expected = {
        "Images/Maps/" + key + "/" + n + ".png"
        for n in ("miniMap", "bigMap", "miniMapSingle", "bigMapSingle")
    }
    if (
        set(raw) != set(saved)
        or not expected <= set(saved)
        or any(raw[k] != saved[k] for k in set(raw) - expected)
    ):
        raise ValueError("图号或其他原生文件已改变。请清空手绘图清单，重新生成战术图")
    base = path.parent.parent / "03-NativeClient"
    for k in sorted(expected):
        p = base / k
        if not p.resolve().is_relative_to(base.resolve()) or p.stat().st_size > 8_000_000:
            raise ValueError("战术图路径或大小异常")
        data = p.read_bytes()
        if hashlib.sha256(data).hexdigest() != saved[k]:
            raise ValueError("战术图摘要不匹配：" + k)
        with Image.open(p) as im, Image.open(root / k) as generated:
            if im.format != "PNG" or im.size != generated.size:
                raise ValueError("战术图格式或尺寸不匹配")
            im.verify()
        (root / k).write_bytes(data)
    return 4


def export(s, dst, a, report):
    if sys.flags.optimize:
        raise RuntimeError("禁止在关闭断言的模式下编译")
    if os.path.lexists(dst):
        raise FileExistsError("请指定全新输出目录")
    if a.packer and (not Path(a.packer).is_file() or sha(Path(a.packer)) != PACKER_SHA):
        raise ValueError("请使用匹配的封包器，或留空只导出原生资源")
    gw.attach(e)
    safe(s)
    key = "rel_BFEditor_%04d" % a.id
    dst.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".rb-", dir=dst.parent) as temp:
        job = Path(temp)
        root = job / "build"
        result = e.export_scene(s, root, a.id, key)
        (root / "MapBound-section.ini").write_text(
            result["boundary_section"].replace("\r", ""), encoding="utf8", newline="\n"
        )
        report.update(
            title=s["title"],
            id=a.id,
            key=key,
            version="1.0.0",
            installed=False,
            server_tested=False,
            game_tested=False,
            packed=False,
            objects=len(s["objects"]),
            textures=len(s["map_textures"]),
        )
        if json.loads((root / "project.bfmap.json").read_bytes()) != s:
            raise ValueError("工程回读不一致")
        report["custom_tactical_images"] = keep_tactical(root, key, a.artwork) if a.artwork else 0
        verify(root, key, s, report)
        if a.packer:
            report["pack_count"] = len(pack(Path(a.packer).resolve(), root, a.id, job))
            report["packed"] = True
        show(root / "report.json", report)
        show(
            root / "registration.json",
            dict(
                id=a.id,
                key=key,
                title=s["title"],
                bounds_section="MapBound-section.ini",
                target_slot_checked=False,
                global_tables_updated=False,
                notes="仅供离线测试；目标服先检查编号与资源键，再按其规则登记。",
            ),
        )
        sums = (
            "\n".join(
                sha(f) + "  " + f.relative_to(root).as_posix()
                for f in sorted(root.rglob("*"))
                if f.is_file()
            )
            + "\n"
        )
        (root / "SHA256SUMS.txt").write_text(sums, encoding="utf-8", newline="\n")
        if os.path.lexists(dst):
            raise FileExistsError("目标目录已被占用")
        root.rename(dst)
