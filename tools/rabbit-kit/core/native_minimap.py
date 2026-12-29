"""One projection shared by UI preview, four native images and big-map markers."""

import json, hashlib, base64, io
from PIL import Image, ImageDraw, ImageFont
import engine as e, native_library as lib, wb_codec as wb

ARTWORK_NAMES = (
    "miniMap.png",
    "miniMapSingle.png",
    "bigMap.png",
    "bigMapSingle.png",
    "mapName.png",
)


def artwork_signature(scene):
    # Native synchronization legitimately normalizes integer poses to equal floats.
    rows = []
    for o in scene["objects"]:
        v = dict(o)
        for key in ("position", "size"):
            v[key] = [float(x) for x in o[key]]
        v["rotation"] = float(o.get("rotation", 0))
        rows.append(v)
    payload = [
        rows,
        scene.get("map_assets", {}),
        scene.get("map_textures", {}),
        [float(v) for v in bounds(scene)],
    ]
    return hashlib.sha256(
        json.dumps(
            payload, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False
        ).encode()
    ).hexdigest()


def validate_artwork(scene):
    cfg = scene.get("native_minimap_artwork", {})
    if not cfg.get("enabled"):
        return
    if cfg.get("geometry_sha256") != artwork_signature(scene):
        raise ValueError(
            "原圖大小地圖已過期：幾何／材質／出生點／範圍已變更。請於 F9 切回自動戰術圖，不能冒稱原圖仍對應。"
        )
    if set(cfg.get("images", {})) != set(ARTWORK_NAMES):
        raise ValueError("原圖大小地圖圖面不完整")
    for name in ARTWORK_NAMES:
        row = cfg["images"][name]
        raw = base64.b64decode(row["base64"], validate=True)
        if hashlib.sha256(raw).hexdigest() != row["sha256"]:
            raise ValueError("原圖圖面雜湊不符：" + name)
        im = Image.open(io.BytesIO(raw))
        im.verify()


def artwork_bytes(scene, name):
    cfg = scene.get("native_minimap_artwork", {})
    if not cfg.get("enabled"):
        return None
    validate_artwork(scene)
    return base64.b64decode(cfg["images"][name]["base64"], validate=True)


def bounds(scene, kind="mini"):
    import map_presentation as mp

    if mp.enabled(scene):
        return mp.resolve(scene)[kind + "_bounds"]
    cfg = scene.get("native_minimap", {})
    if cfg.get("enabled") and cfg.get("bounds"):
        return cfg["bounds"]
    from native_features import floor_bounds

    return floor_bounds(scene)


def tactical(scene, size, kind=None):
    import map_presentation as mp

    scene = mp.prepare_export(scene)
    kind = kind or ("mini" if size == (512, 512) else "big")
    if mp.enabled(scene) and mp.config(scene).get("tactical_style") == "native_diagram_v2":
        return diagram(scene, size, kind)
    if scene.get("native_minimap_artwork", {}).get("enabled"):
        raw = artwork_bytes(scene, "miniMap.png" if size == (512, 512) else "bigMap.png")
        return Image.open(io.BytesIO(raw)).convert("RGBA").resize(size)
    w, h = size
    im = Image.new("RGBA", size, "#253e35")
    draw = ImageDraw.Draw(im)
    x0, z0, x1, z1 = bounds(scene, kind)
    if not (x0 < x1 and z0 < z1):
        raise ValueError("大小地圖投影範圍無效")

    def project(v):
        return ((v[0] - x0) / (x1 - x0) * w, (z1 - v[2]) / (z1 - z0) * h)

    lib.asset.cache_clear()
    lib.register_scene_assets(scene)
    surfaces = []
    for o in scene["objects"]:
        if (
            o.get("prefab") in ("spawn", "reference")
            or o.get("runtime_role")
            or o.get("template_background")
            or o.get("bounds_only")
        ):
            continue
        parts = (
            {o["id"] + "_" + p["name"]: p for p in lib.asset(o["asset_id"])["parts"]}
            if o.get("prefab") == "native"
            else {}
        )
        for name, vertices, faces in e.geometries(o):
            part = parts.get(name, {})
            prop = wb.display(part.get("material", {}).get("property_hex", ""))
            if "ignoreRender" in prop:
                continue
            color = (
                "#69c7d0"
                if "groundAttributeWater" in prop
                else "#686956"
                if "cover" in prop
                else "#b59a78"
                if o.get("size", [0, 0, 0])[1] > 15
                else "#91ad78"
            )
            for f in faces:
                tri = [vertices[i] for i in f]
                a, b, c = tri
                ny = (b[2] - a[2]) * (c[0] - a[0]) - (b[0] - a[0]) * (c[2] - a[2])
                if ny > 1e-6:
                    surfaces.append((sum(v[1] for v in tri) / 3, [project(v) for v in tri], color))
    for _, poly, color in sorted(surfaces, key=lambda x: x[0]):
        draw.polygon(poly, fill=color)
    for o in scene["objects"]:
        if o.get("prefab") == "spawn":
            x, y = project(o["position"])
            rr = max(3, w / 100)
            draw.ellipse(
                (x - rr, y - rr, x + rr, y + rr),
                fill="#ed5049" if o.get("team") == "red" else "#49acec",
                outline="white",
                width=1,
            )
    draw.rectangle([0, 0, w - 1, h - 1], outline="#dcebd7", width=2)
    return mp.icons(scene, im, kind) if mp.enabled(scene) else im


def diagram(scene, size, kind):
    """Semantic plan: ground != cover; outlined silhouettes, cutaway station roofs.
    Static RED/BLUE base symbols are distinct from game-controlled live arrows.
    """
    import map_presentation as mp
    from PIL import ImageFilter

    w, h = size
    im = Image.new("RGBA", size, "#00000000")
    x0, z0, x1, z1 = bounds(scene, kind)

    def point(v):
        return ((v[0] - x0) / (x1 - x0) * w, (z1 - v[2]) / (z1 - z0) * h)

    lib.asset.cache_clear()
    lib.register_scene_assets(scene)
    terrain = []
    features = []
    for o in scene["objects"]:
        if (
            o.get("prefab") in ("spawn", "reference")
            or o.get("runtime_role")
            or o.get("template_background")
            or o.get("bounds_only")
        ):
            continue
        parts = (
            {o["id"] + "_" + p["name"]: p for p in lib.asset(o["asset_id"])["parts"]}
            if o.get("prefab") == "native"
            else {}
        )
        for name, vs, faces in e.geometries(o):
            part = parts.get(name, {})
            prop = wb.display(part.get("material", {}).get("property_hex", ""))
            if "ignoreRender" in prop:
                continue
            if "ignoreCollision" in prop and "groundAttributeWater" not in prop:
                continue
            polygons = []
            for face in faces:
                a, b, c = tri = [vs[i] for i in face]
                ny = (b[2] - a[2]) * (c[0] - a[0]) - (b[0] - a[0]) * (c[2] - a[2])
                if ny > 1e-6:
                    polygons.append([point(v) for v in tri])
            if not polygons:
                continue
            ground_y = (
                next(q for q in scene["objects"] if q["id"] == "floor")["position"][1]
                + next(q for q in scene["objects"] if q["id"] == "floor")["size"][1] / 2
            )
            flat_ground = (
                vs
                and max(v[1] for v in vs) - min(v[1] for v in vs) < 2
                and max(v[1] for v in vs) <= ground_y + 3
                and max(max(v[i] for v in vs) - min(v[i] for v in vs) for i in [0, 2]) > 100
            )
            if o["id"] == "floor" or flat_ground:
                color = (
                    "#d5efdf"
                    if "grass" in name
                    else "#efdfcd"
                    if "dirt" in name or "shoulder" in name
                    else "#c4c5b8"
                )
                terrain.append((polygons, color))
                continue
            # Accessible roofs are drawn as light, cutaway zones, before walls/equipment.
            roof = o["id"].endswith("_roof")
            water = "groundAttributeWater" in prop
            color = (
                "#c3ebfa"
                if water
                else "#e8dfd2"
                if roof
                else "#b9c4c4"
                if "cover" in prop
                else "#d1d9bf"
            )
            priority = (
                0
                if roof
                else 1
                if water
                else 3
                if "cover" in prop and max(o.get("size", [0, 0, 0])[::2]) < 150
                else 2
            )
            features.append((priority, o["id"], polygons, color))
    for polygons, color in terrain:
        draw = ImageDraw.Draw(im)
        for poly in polygons:
            draw.polygon(poly, fill=color)
    # One silhouette per object/part avoids internal triangle diagonal clutter.
    for _, ident, polygons, color in sorted(features, key=lambda f: f[0]):
        mask = Image.new("L", size)
        draw = ImageDraw.Draw(mask)
        for poly in polygons:
            draw.polygon(poly, fill=255)
        # Roof stripes are decoration, not tactical obstacles.
        if ident.endswith("_roof_stripes"):
            continue
        border = mask.filter(ImageFilter.MaxFilter(3))
        im.paste("#596a68", (0, 0), border)
        im.paste(color, (0, 0), mask)
    # Native maps have ONE static base label per team, not all player spawn dots.
    draw = ImageDraw.Draw(im)
    for team, label, color in [("red", "RED", "#ed5b62"), ("blue", "BLUE", "#52a1e4")]:
        spawn = [
            o for o in scene["objects"] if o.get("prefab") == "spawn" and o.get("team") == team
        ]
        if not spawn:
            continue
        center = [sum(o["position"][i] for o in spawn) / len(spawn) for i in range(3)]
        u, v = point(center)
        r = 14 if kind == "big" else 15
        draw.ellipse((u - r, v - r, u + r, v + r), fill=color, outline="#677677", width=1)
        draw.text((u, v), label, anchor="mm", fill="white", font=ImageFont.load_default(size=9))
    # Custom landmarks remain explicit user choices; base markers are not duplicated.
    cfg = mp.config(scene)
    if cfg.get("icons"):
        im = mp.icons(scene, im, kind)
    return im
