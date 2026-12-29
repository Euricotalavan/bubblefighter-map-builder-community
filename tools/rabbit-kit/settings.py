"""Strong types, readable diagnostics and local relative paths for a Rabbit Kit workspace."""

import json
import math
import re
import tomllib

import mesh_codec as codec

UID = re.compile("[a-zA-Z_][A-Za-z0-9_]{0,45}")
GATE = re.compile(r"door_(red|blue)_([a-zA-Z0-9_]{1,18})_([0-3])")
GROUP = re.compile(r"door_(red|blue)_[a-zA-Z0-9_]{1,18}")
FLAGS = {
    "ground",
    "cover",
    "ignoreBullet",
    "ignoreCamera",
    "ignoreCollision",
    "ignoreLight",
    "ignoreShade",
    "ignoreRender",
    "climb",
    "twoSided",
}
SPECIAL = {"gate", "cap", "sky"}
PROTECTED = set(codec.PROPS) - {"art"}
MODES = ("strict", "balanced", "light")
ROLES = set(codec.PROPS) | {"ramp", "unmarked"}


def need(test, where):
    if not test:
        raise ValueError(where)


def obj(x, required, optional="", at="配置"):
    need(isinstance(x, dict), at + " 应为对象")
    missing = set(required.split()) - set(x)
    extra = set(x) - set((required + " " + optional).split())
    need(not missing, at + " 缺少 " + ", ".join(sorted(missing)))
    need(not extra, at + " 未知字段 " + ", ".join(sorted(extra)))
    return x


def flag(x, label):
    need(type(x) is bool, label + " 只能填 true 或 false")
    return x


def number(x, label, low=-99000, high=99000, integer=False):
    need(
        type(x) in (int, float)
        and (not integer or type(x) is int)
        and low <= x <= high
        and math.isfinite(x),
        f"{label} 需要{'整数' if integer else '数值'} {low} ~ {high}",
    )
    return x


def vector(x, label, n=3, low=-99000, high=99000):
    need(isinstance(x, list) and len(x) == n, f"{label} 必须有 {n} 个数")
    return [number(v, label, low, high) for v in x]


def text(x, at, limit=128):
    need(
        isinstance(x, str) and 1 <= len(x.strip()) <= limit and not any(ord(c) < 32 for c in x),
        at + " 文字无效",
    )
    return x.strip()


def local(root, name, suffixes=None, limit=32_000_000):
    name = text(name, "文件名", 240)
    parts = name.replace("\\", "/").split("/")
    need(
        not any(n in ("", ".", "..") or ":" in n or n.endswith((" ", ".")) for n in parts),
        "文件只允许工程内的相对路径：" + name,
    )
    p = root.joinpath(*parts).resolve()
    need(p.is_relative_to(root.resolve()) and p.is_file(), "找不到工程内的文件：" + name)
    if suffixes:
        need(p.suffix.lower() in suffixes, "不支持的文件类型：" + name)
    need(p.stat().st_size <= limit, "文件过大：" + name)
    return p


def read_json(root, name):
    def unique(items):
        d = {}
        for key, val in items:
            need(key not in d, name + " 重复字段 " + key)
            d[key] = val
        return d

    try:
        data = json.loads(local(root, name).read_text("utf-8-sig"), object_pairs_hook=unique)
    except json.JSONDecodeError as e:
        raise ValueError(f"{name} 第 {e.lineno} 行第 {e.colno} 列：{e.msg}") from e
    need(isinstance(data, dict), name + " 需要 JSON 对象")
    return data


def read(root, args):
    cfg = tomllib.loads(local(root, "map.toml", limit=2_000_000).read_text("utf-8-sig"))
    obj(
        cfg,
        "schema title id write_project scale move_xyz card bounds_xy optimize",
        "spawn exit new_exit",
        at="map.toml",
    )
    need(cfg["schema"] == 1, "需要 schema = 1")
    x = cfg["optimize"]
    obj(
        x,
        "enabled keep_ratio max_error min_triangles uv_weight texture_edge allow_unmarked triangle_budget size_budget_mb",
        "mode",
        at="optimize",
    )
    x.setdefault("mode", "balanced")
    for k in (
        "keep_ratio",
        "mode",
        "max_error",
        "texture_edge",
        "uv_weight",
        "allow_unmarked",
        "triangle_budget",
        "size_budget_mb",
    ):
        v = getattr(args, k, None)
        if v is not None:
            x[k] = v
    if getattr(args, "original", False):
        x["enabled"] = False
    need(x["mode"] in MODES, "mode 必须为 strict / balanced / light")
    for k in ("allow_unmarked", "enabled"):
        flag(x[k], k)
    number(x["keep_ratio"], "keep_ratio", 0.01, 1)
    number(x["max_error"], "max_error", 0, 1000)
    number(x["min_triangles"], "min_triangles", 4, 4000000, True)
    number(x["uv_weight"], "uv_weight", 0, 1000)
    number(x["triangle_budget"], "triangle_budget", 0, 4000000, True)
    number(x["size_budget_mb"], "size_budget_mb", 0, 16384)
    edge(x["texture_edge"], "texture_edge")
    cfg["title"] = text(cfg["title"], "title", 40)
    number(cfg["id"], "id", 1, 9999, True)
    flag(cfg["write_project"], "write_project")
    number(cfg["scale"], "scale", 0.0001, 10000)
    vector(cfg["move_xyz"], "move_xyz")
    b = cfg["bounds_xy"]
    if b != []:
        vector(b, "bounds_xy", 4)
        need(b[0] < b[2] and b[1] < b[3], "bounds_xy 顺序为 Xmin, Ymin, Xmax, Ymax")
    need(type(cfg["card"]) is str, "选图照片应是路径")
    if cfg["card"]:
        local(root, cfg["card"], (".png", ".jpg", ".jpeg"))
    for k in ("spawn", "exit", "new_exit"):
        need(type(cfg.setdefault(k, [])) is list, k + " 必须使用双方括号 [[" + k + "]]")
    for i, sp in enumerate(cfg["spawn"]):
        obj(sp, "team xyz yaw", at="spawn " + str(i))
        need(sp["team"] in ("red", "blue"), "出生点队伍请用 red / blue")
        vector(sp["xyz"], "spawn.xyz")
        number(sp["yaw"], "spawn.yaw", -360, 360)
    return cfg


def edge(x, at, inherit=False):
    if inherit and type(x) is int and x == -1:
        return x
    need(
        type(x) is int and (x == 0 or 32 <= x <= 4096),
        at + " 应为 0 或 32~4096" + ("，-1 继承全局设置" if inherit else ""),
    )
    return x


def surfaces(root):
    data = read_json(root, "surfaces.json")
    need(set(data) == set(codec.PROPS) - SPECIAL, "surfaces.json 不可增删角色类别")
    for role, row in data.items():
        obj(row, "flags alpha_ref", at="surfaces." + role)
        flags = row["flags"]
        need(
            isinstance(flags, list)
            and all(type(f) is str and f in FLAGS for f in flags)
            and len(set(flags)) == len(flags),
            role + " 原生标志不支持或重复",
        )
        base = codec.PROPS[role]
        for tag in ["ignoreRender", "ground", "ignoreCollision"]:
            need(
                (tag in base) == (tag in flags), role + " 不可改变 " + tag + "；请改物件分件的 role"
            )
        if "cover" in flags or "climb" in flags:
            need("ground" in flags, "贴墙／翻越需要地面碰撞")
        codec.PROPS[role] = flags
        codec.ALPHA[role] = number(row["alpha_ref"], role + ".alpha_ref", 0, 255, True)
    return data
