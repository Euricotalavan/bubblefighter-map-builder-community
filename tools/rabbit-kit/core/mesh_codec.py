import base64
import copy
import gzip
import hashlib
import json
import struct

import numpy as np
import per_exit_walls as gw
import wb_codec as wb


def sha(b):
    return hashlib.sha256(b).hexdigest()


def enc(s):
    return json.dumps(s, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode()


def b64(b):
    return base64.b64encode(b).decode()


def bits(v):
    return struct.unpack("<I", struct.pack("<f", float(v)))[0]


def dynamic(scene, a):
    aid = "U" + sha(enc(a))[:20]
    a["id"] = aid
    scene["map_assets"][aid] = b64(gzip.compress(enc(a), compresslevel=5, mtime=0))
    return aid


PROPS = {
    "floor": ["ground"],
    "base": ["ground"],
    "cover": ["ground", "ignoreCamera", "cover"],
    "attach": ["ground", "ignoreCamera", "cover"],
    "contact": ["ignoreCamera", "ground", "cover", "ignoreRender"],
    "border": ["ground"],
    "gate": ["ground", "ignoreLight", "ignoreCamera"],
    "cap": ["ignoreCamera", "ignoreBullet", "ignoreRender", "ground"],
    "volume": ["ground", "ignoreRender"],
    "limit": ["ground", "ignoreRender", "ignoreCamera", "ignoreBullet"],
    "sky": ["ignoreCollision", "ignoreLight", "ignoreCamera", "ignoreBullet", "ignoreShade"],
    "art": ["ignoreCollision", "ignoreBullet", "ignoreCamera"],
}


ALPHA = {}


def mat(role, tex, glow=False):
    hidden = role in ("limit", "cap", "volume", "contact")
    flags = PROPS[role].copy()
    if glow and role == "art":
        flags += ["ignoreLight"]
    prop = "<property>" + "".join("<" + g + "/>" for g in flags) + "</property>"
    animated = role == "gate"
    return dict(
        texture_hex=wb.text(tex + ".dds"),
        texture_field=0,
        name_hex=wb.text("SC_" + tex),
        color_bits=[bits(1.0)] * 6 + [0] * 3,
        property_hex=wb.text(prop),
        has_lightmap=0,
        state_words=[
            int(hidden or animated),
            5,
            6,
            0,
            5,
            ALPHA.get(
                role,
                0
                if hidden
                else 92
                if animated
                else 0
                if role in ("cover", "attach", "contact")
                else 130,
            ),
            1,
            1,
        ],
        animation=dict(scale_bits=bits(1), channels=[dict(count=0) for _ in range(6)]),
    )


def mkpart(tris, role, tex, glow, center, name, tid):
    # Blender Z-up/RH -> client Y-up/LH; reverse winding exactly once. V from upper edge.
    vs = tris[:, [0, 2, 1]][:, :, [0, 2, 1]]
    uv = tris[:, [0, 2, 1], 3:].copy()
    uv[:, :, 1] = 1 - uv[:, :, 1]
    n = np.cross(vs[:, 1] - vs[:, 0], vs[:, 2] - vs[:, 0])
    n /= np.linalg.norm(n, axis=1)[:, None]
    assert np.isfinite(n).all() and np.isfinite(uv).all()
    vs = vs - center
    a = np.concatenate(
        [np.round(vs, 5), np.round(uv, 7), np.repeat(np.round(n, 6)[:, None, :], 3, axis=1)], axis=2
    ).reshape(-1, 8)
    # Do not weld across UV seams or hard normals.
    a[a == 0] = 0
    unique, inv = np.unique(a, axis=0, return_inverse=True)
    return dict(
        name=name,
        vertices=unique[:, :3].tolist(),
        faces=inv.reshape(-1, 3).tolist(),
        normals=unique[:, 5:].tolist(),
        uv=unique[:, 3:5].tolist(),
        texture_id=tid,
        material=mat(role, tex, glow),
        material_values=[1.0, 1.0, 1.0, 1.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0],
    )


SURF = wb.text("<property><startingBoundary/>\r\n<alphaBias value='-0.002'/></property>")


def gateinfo(a, o, prefix="rb"):
    # Game phase metadata only. Original band geometry, DDS, glyphs and UV keys; no native visual donor.
    k = o["id"].removeprefix("door_")
    portal, j = k.rsplit("_", 1)
    gid = "NF_" + prefix + "_" + portal
    name = "ani_teamready_" + prefix + "_" + portal + "_" + j
    invisible = j == "3"
    o.update(runtime_role=gw.ROLE, runtime_team=portal.split("_")[0], gate_group=gid)
    a["source"]["mesh"] = name
    a["surface_property_hex"] = SURF
    p = a["parts"][0]
    layers = {}
    if j in ("0", "2"):
        # Two opposite scrolling edge ribbons; the center inscription is stationary.
        target = bits(1 if j == "2" else -1)
        p["material"]["animation"]["channels"] = [
            {"count": 0},
            dict(count=2, key_type=0, keys=[[0, 0, 0, target], [8800, target, target, 0]]),
        ] + [
            dict(count=2, key_type=0, keys=[[0, bits(unit), 0, 0], [0, bits(unit), 0, 0]])
            for unit in (0, 1, 1, 0)
        ]
    for label in ("track", "track_ani"):
        m = copy.deepcopy(p["material"])
        r = dict(
            name_hex=wb.text(name),
            kind=0,
            surface_property_hex=SURF,
            center_bits=list(map(bits, o["position"])),
            material_indices=[0],
            materials=[m],
        )
        layers[label] = dict(
            record=r,
            part=copy.deepcopy(p),
            record_sha256=sha(json.dumps(r, sort_keys=True).encode()),
        )
    a["per_exit"] = dict(
        schema=gw.SCHEMA,
        group=gid,
        invisible=invisible,
        layers=layers,
        output_name=name,
        native_source_layers=["track", "track_ani"],
        hidden_draw_policy="original-transparent-DDS-zero-alpha" if invisible else None,
    )
