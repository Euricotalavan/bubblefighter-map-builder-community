"""Build an embedded map from evaluated Blender topology. No client installation lookup."""

import collections
import io
import re

import map_presentation as mp
import mesh_codec as codec
import native_features as nf
import native_minimap as nm
import numpy as np
import per_exit_walls as gw
from PIL import Image

GATE = re.compile(r"door_(red|blue)_([a-zA-Z0-9_]{1,18})_([0-3])$")


def gates(s, prefix):
    portals = collections.defaultdict(dict)
    for o in s["objects"]:
        if o.get("runtime_role") != gw.ROLE:
            continue
        m = GATE.fullmatch(o["id"])
        if not m:
            raise ValueError(o["id"] + "：重生墙命名应为 door_red_main_0 至 _3")
        team, name, n = m.groups()
        portals[(team, name)][int(n)] = o
    groups = []
    for (team, name), v in portals.items():
        key = team + "_" + name
        if set(v) != {0, 1, 2, 3}:
            raise ValueError(key + " 要有 0、1、2 三段可见墙，3 是上方透明碰撞")
        parts = [v[i] for i in range(4)]
        first = parts[0]
        axis = 0 if first["size"][0] < first["size"][2] else 2
        tang = 2 - axis
        thickness = max(x["size"][axis] for x in parts)
        w = first["size"][tang]
        base = first["position"][1] - first["size"][1] / 2
        top = base
        if w <= thickness or thickness < 0.01:
            raise ValueError(key + "：重生墙应有厚度且正交放置")
        for i, a in enumerate(parts):
            if (
                abs(top - a["position"][1] + a["size"][1] / 2) > 0.01
                or abs(a["size"][tang] - w) > 0.01
                or any(abs(a["position"][j] - first["position"][j]) > 0.01 for j in (0, 2))
            ):
                raise ValueError(key + "：出口四件要等宽、垂直连续并对正；请勿分别移动")
            top = a["position"][1] + a["size"][1] / 2
            if i == 2:
                visible = top - base
        gid = "NF_" + prefix + "_" + key
        mid = list(first["position"])
        mid[1] = (base + top) * 0.5
        ids = [a["id"] for a in parts]
        g = dict(
            id=gid,
            team=team,
            level="street",
            bindings=ids,
            normal_axis=axis,
            centre=mid,
            width=w,
            thickness=thickness,
            base_y=base,
            top_y=top,
            native_visible_height=visible,
        )
        groups.append(g)
        s["native_features"].append(
            dict(
                id=gid,
                kind="start_barrier",
                enabled=True,
                label=("红队" if team == "red" else "蓝队") + " | " + name,
                source_profile=gw.SCHEMA,
                position=mid,
                rotation=0,
                scale=1,
                team=team,
                bindings=ids,
                base_transforms={
                    a["id"]: {j: a[j] for j in ("position", "rotation", "size")} for a in parts
                },
                profile=g,
                runtime_verified=False,
            )
        )
    if groups:
        s["start_barrier_profile"] = dict(
            schema=gw.SCHEMA,
            groups=groups,
            components=4 * len(groups),
            source_map="Blender",
            source_layers=["track", "track_ani"],
            material_policy="native-runtime-v1",
            native_game_tested=False,
        )
        gw.validate(s)


def sky(groups, paints):
    # Original solid-colour sky cube, inward facing, never used for floor or collision.
    arr = io.BytesIO()
    Image.new("RGBA", (8, 8), (151, 204, 238, 255)).save(arr, "PNG")
    raw = arr.getvalue()
    k = "img_" + codec.sha(raw)[:18]
    paints[k] = dict(name="晴空", size=[8, 8], png=raw)
    v = (
        np.array(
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
            float,
        )
        * 1800
    )
    f = np.array(
        [
            [0, 1, 2],
            [0, 2, 3],
            [4, 6, 5],
            [4, 7, 6],
            [0, 5, 1],
            [0, 4, 5],
            [3, 6, 7],
            [3, 2, 6],
            [0, 7, 4],
            [0, 3, 7],
            [1, 6, 2],
            [1, 5, 6],
        ]
    )
    tri = np.concatenate([v[f], np.tile([[0.0, 0.0], [1.0, 0.0], [1.0, 1.0]], (12, 1, 1))], axis=2)
    groups["rb_internal_sky"] = dict(
        title="晴空", sky=True, desc="生成的天空", sets={("sky", k, False): [tri]}
    )


def card(s, src, report):
    if src:
        with Image.open(src) as im:
            if max(im.size) > 4096:
                raise ValueError("选图图像过大")
            im = im.convert("RGB")
            im.thumbnail((1280, 720))
        label = "manual"
    else:
        im = nm.tactical(s, (900, 480), kind="big").convert("RGB")
        label = "diagram"
    stream = io.BytesIO()
    im.save(stream, "PNG")
    data = stream.getvalue()
    cfg = mp.config(s)
    cfg["photo"] = dict(
        png=codec.b64(data),
        sha256=codec.sha(data),
        geometry_sha256=mp.geometry_signature(s),
        camera=cfg["camera"],
        source=label,
        renderer="Rabbit Bridge",
    )
    report["card"] = label


def texture_set(paints):
    textures = {}
    lookup = {}
    for k, im in paints.items():
        digest = codec.sha(im["png"])
        tid = "Q" + digest[:20]
        lookup[k] = tid
        row = dict(
            id=tid,
            name=im["name"],
            family="Blender",
            size=im["size"],
            png=codec.b64(im["png"]),
            source="Blender",
            source_ref="textures/" + k + ".png",
            source_sha256=digest,
        )
        if "dds" in im:
            row.update(
                native_dds_base64=codec.b64(im["dds"]), native_dds_sha256=codec.sha(im["dds"])
            )
        textures[tid] = row
    return textures, lookup


def build(groups, paints, sp, report, args):
    family = "rb"
    if not any(g["sky"] for g in groups.values()):
        sky(groups, paints)
        report["generated_sky"] = True
    title = args.title
    textures, tid = texture_set(paints)
    objs = [
        dict(
            id="floor",
            prefab="platform",
            position=[0, -3, 0],
            size=[1, 6, 1],
            rotation=0,
            bounds_only=True,
        )
    ]
    s = dict(
        schemaVersion=1,
        coordinateSystem="game-left-handed-y-up",
        units="game",
        title=title,
        editorVersion="RabbitKit-1.0",
        objects=objs,
        map_textures=textures,
        map_assets={},
        native_feature_schema=1,
        native_features=[],
        metadata=dict(
            creator="Blender",
            environment_finish=dict(audio_emitters=[]),
            map_presentation=dict(
                schema=1,
                enabled=True,
                icons=[],
                tactical_style="native_diagram_v2",
                camera=dict(yaw=-25, elevation=50, focus="floor"),
            ),
        ),
    )
    seq = collections.Counter()
    for team, pos, yaw in sp:
        objs.append(
            dict(
                id="spawn_" + team + str(seq[team]),
                prefab="spawn",
                position=pos,
                size=[1, 1, 1],
                rotation=yaw,
                team=team,
            )
        )
        seq[team] += 1
    bounds = []
    support = []
    for k, g in groups.items():
        roles = {a[0] for a in g["sets"]}
        deco = roles <= {"art", "sky"}
        if g["sky"] and not deco:
            raise ValueError(k + " 天空层含碰撞")
        gate = GATE.fullmatch(k)
        if gate or roles & {"gate", "cap"}:
            if (
                not gate
                or len(g["sets"]) != 1
                or roles != ({"cap"} if gate[3] == "3" else {"gate"})
            ):
                raise ValueError(k + "：出口命名或材质不符合三显一隐")
        v = np.concatenate(
            [tri[:, :, [0, 2, 1]].reshape(-1, 3) for rows in g["sets"].values() for tri in rows]
        )
        low, hi = np.round(v.min(0), 4), np.round(v.max(0), 4)
        center = np.round((hi + low) * 0.5, 5)
        size = np.round(np.maximum([0.001] * 3, hi - low), 4).tolist()
        if not deco:
            bounds.append((low, hi))
        design = (
            "native_decoration"
            if deco
            else "gameplay_cover"
            if "cover" in roles or "attach" in roles
            else "ramp"
            if g.get("ramp") or k.startswith(("ramp_", "stair_"))
            else "floor_upper"
            if k in ("drum_stage", "gallery")
            else "floor_ground"
            if "floor" in roles
            else "terrain_mass"
        )
        obj = dict(
            id=k,
            prefab="native",
            position=center.tolist(),
            size=size,
            rotation=0,
            source_label=g["title"],
            construction_label=g["title"],
            design_role=design,
        )
        if g["sky"]:
            obj["template_background"] = True
        parts = []
        for (role, tex, glow), batches in g["sets"].items():
            tri = np.concatenate(batches)
            if role not in ("art", "sky", "gate", "cap", "limit", "contact"):
                support.append(tri[:, :, [0, 2, 1]])
            for i in range(0, len(tri), 16500):
                parts.append(
                    codec.mkpart(
                        tri[i : i + 16500],
                        role,
                        tex,
                        glow,
                        center,
                        "p%02d_" % len(parts) + role,
                        tid[tex],
                    )
                )
        asset = dict(
            family="Blender",
            category="decoration" if deco else "map_object",
            label=g["title"],
            source_center_offset=[0, 0, 0],
            size=size,
            original_bounds=[low.tolist(), hi.tolist()],
            surface_property_hex="",
            parts=parts,
            source=dict(map="Blender", mesh=k, entry="scene.blend", package="Original"),
            unresolved_textures=[],
            source_note=g["desc"],
        )
        if gate:
            codec.gateinfo(asset, obj, family)
        obj["asset_id"] = codec.dynamic(s, asset)
        objs.append(obj)
    if not bounds or not support:
        raise ValueError("没有可站的实体地面，请标记地板")
    ground_check(support, sp)
    lo = np.min([a for a, b in bounds], axis=0)
    hi = np.max([b for a, b in bounds], axis=0)
    if args.bounds:
        x0, y0, x1, y1 = args.bounds
        lo[0], lo[2], hi[0], hi[2] = x0, y0, x1, y1
        pad = 0
    else:
        pad = 0.2
    objs[0].update(
        position=[float((lo[0] + hi[0]) / 2), float(lo[1] - 3), float((lo[2] + hi[2]) / 2)],
        size=[float(hi[0] - lo[0] + pad), 6, float(hi[2] - lo[2] + pad)],
    )
    gates(s, family)
    s["native_features"].append(
        dict(
            id="NF_" + family + "_minimap",
            kind="minimap",
            enabled=True,
            label="战术图",
            position=[0, 0, 0],
            rotation=0,
            scale=1,
            team="red",
            bounds=nf.floor_bounds(s),
            follow_floor=True,
            bindings=[],
            runtime_verified=False,
        )
    )
    nf.synchronize(s)
    s["native_feature_state"] = dict(lightmap_signatures={})
    card(s, args.card, report)
    return s


def ground_check(support, sp):
    # Collision triangles only: decoration and invisible door caps cannot hide missing spawn floors.
    t = np.concatenate(support)
    a = t[:, 0]
    b = t[:, 1] - a
    c = t[:, 2] - a
    det = b[:, 0] * c[:, 2] - b[:, 2] * c[:, 0]
    nz = abs(det) > 1e-8
    a, b, c, det = a[nz], b[nz], c[nz], det[nz]
    for team, (x, y, z), _ in sp:
        dx = x - a[:, 0]
        dz = z - a[:, 2]
        u = (dx * c[:, 2] - dz * c[:, 0]) / det
        v = (dz * b[:, 0] - dx * b[:, 2]) / det
        h = a[:, 1] + u * b[:, 1] + v * c[:, 1]
        mask = (u >= -1e-6) & (v >= -1e-6) & (u + v <= 1.000001) & (h <= y + 1e-5)
        if not mask.any() or y - np.max(h[mask]) < 9.999:
            raise ValueError(team + " 出生点下方没有实体地面或净高不足 10")
