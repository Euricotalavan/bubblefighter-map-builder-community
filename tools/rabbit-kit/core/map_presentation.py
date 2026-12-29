"""Shared native map projection, world-space annotations and aerial list photo.
PNG dimensions match MapBound raster dimensions. Mini-map world bounds are square.
Raster supersampling duplicates the original mask, preserving physical queries.
"""

import copy, math, base64, hashlib, io, json
from pathlib import Path
from PIL import Image, ImageOps, ImageDraw


def config(scene):
    return scene.get("metadata", {}).get("map_presentation", {})


def enabled(scene):
    return bool(config(scene).get("enabled"))


def resolve(scene):
    f = next(o for o in scene["objects"] if o["id"] == "floor")
    x, _, z = f["position"]
    sx, _, sz = f["size"]
    big = [x - sx / 2 - 50, z - sz / 2 - 50, x + sx / 2 + 50, z + sz / 2 + 50]
    side = max(big[2] - big[0], big[3] - big[1])
    mini = [x - side / 2, z - side / 2, x + side / 2, z + side / 2]
    bw = max(16, min(512, math.ceil((big[2] - big[0]) / 10)))
    bh = max(16, min(512, math.ceil((big[3] - big[1]) / 10)))
    factor = max(1, min(3, 512 // max(bw, bh)))
    return dict(
        big_bounds=big,
        mini_bounds=mini,
        big_size=[bw * factor, bh * factor],
        mini_size=[512, 512],
        base_size=[bw, bh],
        factor=factor,
    )


def world_to_pixel(scene, x, z, kind="big"):
    r = resolve(scene)
    b = r[kind + "_bounds"]
    w, h = r[kind + "_size"]
    return [(float(x) - b[0]) / (b[2] - b[0]) * w, (b[3] - float(z)) / (b[3] - b[1]) * h]


def pixel_to_world(scene, u, v, kind="big"):
    r = resolve(scene)
    b = r[kind + "_bounds"]
    w, h = r[kind + "_size"]
    return [b[0] + u / w * (b[2] - b[0]), b[3] - v / h * (b[3] - b[1])]


def setup(scene):
    s = copy.deepcopy(scene)
    cfg = s.setdefault("metadata", {}).setdefault("map_presentation", {})
    cfg.update(enabled=True, schema=1)
    cfg.setdefault("icons", [])
    cfg.setdefault("tactical_style", "native_diagram_v2")
    cfg.setdefault("camera", dict(yaw=-43.0, elevation=50.0, focus="CW1_p00"))
    # Retain legacy image bytes for rollback, but explicitly regenerate projection.
    if s.get("native_minimap_artwork"):
        s["native_minimap_artwork"]["enabled"] = False
    import native_features as nf

    s = nf.migrate(s)
    if not any(f["kind"] == "minimap" for f in s.get("native_features", [])):
        s, _ = nf.add(s, "minimap")
    s.setdefault("metadata", {}).setdefault("environment_finish", {}).setdefault(
        "audio_emitters", []
    )
    return s


def geometry_signature(scene):
    from native_minimap import artwork_signature

    return artwork_signature(scene)


def validate(scene):
    if not enabled(scene):
        return
    cfg = config(scene)
    if cfg.get("schema") != 1:
        raise ValueError("不支援的地圖圖像版本")
    for item in cfg.get("icons", []):
        if len(item.get("position", [])) != 2 or any(
            type(x) not in (int, float) or not math.isfinite(x) for x in item["position"]
        ):
            raise ValueError("圖示座標必須是有限的X/Z")
        if item.get("kind") not in ("red", "blue", "point"):
            raise ValueError("圖示類型不支援")
    thumb = cfg.get("photo")
    if thumb:
        raw = base64.b64decode(thumb["png"], validate=True)
        if hashlib.sha256(raw).hexdigest() != thumb["sha256"]:
            raise ValueError("清單照片雜湊不符")
        if thumb["geometry_sha256"] != geometry_signature(scene):
            raise ValueError("場景已改動，請至「地圖圖像」重新拍攝清單照片，避免匯出舊畫面")
        Image.open(io.BytesIO(raw)).verify()


def icons(scene, im, kind):
    draw = ImageDraw.Draw(im)
    for row in config(scene).get("icons", []):
        u, v = world_to_pixel(scene, *row["position"], kind)
        r = 3 if kind == "big" else 4
        color = {"red": "#e84949", "blue": "#3ca2ec", "point": "#ffdb63"}[row["kind"]]
        draw.ellipse((u - r, v - r, u + r, v + r), fill=color, outline="white")
        draw.text((u + 5, v - 6), row.get("label", "")[:24], fill="white")
    return im


def export(scene, root, result):
    if not enabled(scene):
        return result
    validate(scene)
    import native_minimap as nm, wb_codec as wb, engine as e

    root = Path(root)
    key = result["key"]
    r = resolve(scene)
    folder = root / "Maps" / key
    doc = wb.decode((folder / "track.wb").read_bytes())
    for rec in doc["records"]:
        if rec["kind"] != 1:
            continue
        n = wb.display(rec["name_hex"])
        if n not in ("#miniMapMinPoint", "#miniMapMaxPoint", "#bigMapMinPoint", "#bigMapMaxPoint"):
            continue
        b = r["mini_bounds" if "mini" in n else "big_bounds"]
        ismax = "Max" in n
        rec["transform_bits"][0] = e.bits(b[2 if ismax else 0])
        rec["transform_bits"][2] = e.bits(b[3 if ismax else 1])
    (folder / "track.wb").write_bytes(wb.encode(doc))
    for kind, prefix in [("big", "bigMap"), ("mini", "miniMap")]:
        for suffix in ("", "Single"):
            path = root / f"Images/Maps/{key}/{prefix}{suffix}.png"
            nm.tactical(scene, tuple(r[kind + "_size"]), kind=kind).save(path)
            result["paths"][path.relative_to(root).as_posix()] = path
    thumb = config(scene).get("photo")
    if thumb:
        photo = Image.open(io.BytesIO(base64.b64decode(thumb["png"]))).convert("RGB")
        targets = [
            (f"Images/RoomStage/DlgMapSetting/MapImages/{key}.png", (400, 210)),
            (f"Images/RoomStage/DlgMapSetting/MapImages/{key}_preview.png", (197, 61)),
            (f"Images/RoomStage/NewRoom2/MapImages/{key}.png", (284, 80)),
        ]
        for internal, size in targets:
            path = root / internal
            path.parent.mkdir(parents=True, exist_ok=True)
            ImageOps.fit(photo, size, method=Image.Resampling.LANCZOS).save(path)
            result["paths"][internal] = path
    (root / "map-presentation.json").write_text(
        json.dumps(
            dict(
                projection=r,
                thumbnail=bool(thumb),
                boundary_membership_unchanged=True,
                native_icon_alignment_verified=False,
            ),
            indent=2,
        ),
        "utf-8",
    )
    return result


def automatic(scene):
    # Explicit settings and imported native artwork always win over defaults.
    return "map_presentation" not in scene.get("metadata", {}) and not scene.get(
        "native_minimap_artwork", {}
    ).get("enabled")


def prepare_export(scene):
    return setup(scene) if automatic(scene) else scene
