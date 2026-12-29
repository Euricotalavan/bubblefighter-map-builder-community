"""Write an editable, portable project (Blender Z up). No native compiler or add-on needed."""

import collections
import hashlib
import json
import os
import tempfile
from pathlib import Path

import numpy as np

import mesh_codec as codec


def pretty(o):
    return json.dumps(o, ensure_ascii=False, allow_nan=False)


def write_json(p, data):
    p.write_text(
        json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
        encoding="utf-8",
        newline="\n",
    )


def write_project(dest, number, title, groups, paints, spawns, report, src):
    if os.path.lexists(dest):
        raise FileExistsError("拒绝覆盖已有文件：" + dest.name)
    dest.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=dest.parent, prefix=".extract-") as temp:
        base = Path(temp) / "project"
        (base / "textures").mkdir(parents=True)
        (base / "geometry").mkdir()
        images = {}
        for key, image in paints.items():
            location = "textures/" + key + ".png"
            (base / location).write_bytes(image["png"])
            images[key] = {"name": image["name"], "file": location, "long_edge": -1}
        items = {}
        exits = set()
        n = 0
        by_role = collections.Counter()
        for uid, group in groups.items():
            parts = []
            item = dict(
                name=group["title"],
                enabled=True,
                keep_ratio=-1,
                move_xyz=[0, 0, 0],
                scale_xyz=[1, 1, 1],
                rotate_z=0,
                parts=parts,
            )
            for (role, tex, glow), rows in group["sets"].items():
                arr = (rows[0] if len(rows) == 1 else np.concatenate(rows)).astype(
                    "<f4", copy=False
                )
                path = "geometry/%06d.npy" % n
                n += 1
                np.save(base / path, arr, allow_pickle=False)
                if role in ("gate", "cap"):
                    exits.add(uid.rsplit("_", 1)[0])
                if role == "floor" and group.get("ramp"):
                    role = "ramp"
                parts.append(
                    dict(
                        mesh=path,
                        role=role,
                        texture=tex,
                        glow=glow,
                        uv_scale=[1, 1],
                        uv_offset=[0, 0],
                    )
                )
                by_role[role] += len(arr)
            items[uid] = item
        settings = [
            "# Rabbit Kit | UTF-8 | 所有 XYZ 坐标都按 Blender：Z 向上。先复制一份再调。",
            "schema = 1",
            "id = " + str(number),
            "title = " + pretty(str(title)[:40]),
            "write_project = false  # 是否另存 Map Builder 兼容工程",
            'card = ""  # 可选：工程目录下的选图照片，例如 textures/cover.png',
            "bounds_xy = []  # 自动；或 [最小X, 最小Y, 最大X, 最大Y]，使用最终世界坐标",
            "scale = 1.0  # 全图统一倍率，包括出生点和门",
            "move_xyz = [0, 0, 0]  # 缩放后平移",
            "",
            "[optimize]",
            "enabled = true",
            'mode = "balanced"  # strict 原始 UV；balanced 识别纯色色格；light 额外放宽三角形形状要求',
            "keep_ratio = 0.65  # 希望保留的三角面比例；1.0 不减面",
            "max_error = 0.20  # 模型单位的简化误差参数，不是实测最大位移",
            "min_triangles = 128  # 每个材质分件的起算门槛",
            "uv_weight = 0.25  # 纹理坐标权重",
            "texture_edge = 0  # 仅装饰贴图长边上限，0 不缩图；先单独试减面",
            "allow_unmarked = false  # 没有碰撞分类的分件默认保留，确认是装饰再改 true",
            "triangle_budget = 0  # 0 不设警戒值。只提示，不为达标强制破坏网格。",
            "size_budget_mb = 0  # 原生目录或 OBJ 资源 MiB 警戒值，不包含报告",
            "",
            "# 出生点仅正式导出需要；脚下实体地面到出生点通常留 20 单位。",
        ]
        if not spawns:
            settings += [
                "# [[spawn]]",
                '# team = "red"',
                "# xyz = [-60, 0, 20]",
                "# yaw = 90",
                "# [[spawn]]",
                '# team = "blue"',
                "# xyz = [60, 0, 20]",
                "# yaw = -90",
            ]
        for team, (x, z, y), yaw in spawns:
            settings += [
                "",
                "[[spawn]]",
                "team = " + pretty(team),
                "xyz = " + pretty([x, y, z]),
                "yaw = " + pretty(yaw),
            ]
        for name in sorted(exits):
            settings += [
                "",
                "[[exit]]",
                "group = " + pretty(name),
                "move_xyz = [0, 0, 0]",
                "width_scale = 1.0",
                "height_scale = 1.0",
                "thickness_scale = 1.0",
            ]
        settings += [
            "",
            "# 也可加新门。origin 是门底中心，axis 是门面朝向，四件自动生成。",
            "# [[new_exit]]",
            '# group = "door_red_side"',
            "# origin = [-80, 0, 0]",
            '# axis = "X"',
            "# width = 60",
            "# thickness = 3",
            "# heights = [8, 14, 10, 20]",
        ]
        (base / "map.toml").write_text("\n".join(settings) + "\n", encoding="utf8", newline="\n")
        write_json(base / "objects.json", items)
        write_json(base / "textures.json", images)
        write_json(
            base / "surfaces.json",
            {
                r: {
                    "flags": flags,
                    "alpha_ref": 0
                    if r in ("limit", "volume", "contact", "cover", "attach")
                    else 130,
                }
                for r, flags in codec.PROPS.items()
                if r not in ("gate", "cap", "sky")
            },
        )
        with src.open("rb") as stream:
            report.update(
                triangles_by_role=dict(by_role),
                source_sha256=hashlib.file_digest(stream, "sha256").hexdigest(),
            )
        write_json(base / "source.json", report)
        if os.path.lexists(dest):
            raise FileExistsError(dest)
        base.rename(dest)
