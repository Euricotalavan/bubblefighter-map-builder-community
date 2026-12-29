"""Community map compiler: environment pass for user-supplied resources."""

from pathlib import Path
import copy, base64, io, struct
from PIL import Image
import engine as e, native_library as lib, wb_codec as wb


def load(scene):
    lib.asset.cache_clear()
    lib.register_scene_assets(scene)


def asset(scene, obj):
    load(scene)
    return copy.deepcopy(lib.asset(obj["asset_id"]))


from native_minimap import tactical, artwork_bytes, validate_artwork


def wrap(original):
    def export(scene, out, map_id=186, key=None):
        validate_artwork(scene)
        cfg = scene.get("metadata", {}).get("environment_finish")
        if not cfg:
            return original(scene, out, map_id, key)
        load(scene)
        lm = {}
        for o in scene["objects"]:
            if o.get("prefab") != "native":
                continue
            a = asset(scene, o)
            for p in a["parts"]:
                if p.get("baked_lightmap"):
                    lm[f"M{map_id}_" + o["id"] + "_" + p["name"]] = p["baked_lightmap"]
        old = e.binary_mesh

        def mesh(label, vs, fs, material, source_uv=None, source_normals=None):
            raw = old(label, vs, fs, material, source_uv, source_normals)
            if label in lm:
                uv = lm[label]["face_uv"]
                assert len(uv) == len(fs), (label, len(uv), len(fs))
                nums = [
                    struct.unpack("<I", struct.pack("<f", q))[0]
                    for face in uv
                    for p in face
                    for q in p
                ]
                assert len(nums) == len(fs) * 6
                # Source Forest03 Object39 uses this exact FVFData layout:258,2*nVerts,UV1 DWORDs.
                raw = raw[:-2] + e.block("FVFData", e.ints([258, len(nums), *nums])) + raw[-2:]
            return raw

        e.binary_mesh = mesh
        try:
            r = original(scene, out, map_id, key)
        finally:
            e.binary_mesh = old
        root = Path(out)
        key = r["key"]
        wp = root / "Maps" / key / "track.wb"
        doc = wb.decode(wp.read_bytes())
        count = 0
        for rec in doc["records"]:
            label = wb.display(rec["name_hex"])
            if rec["kind"] != 0 or label not in lm:
                continue
            info = lm[label]
            texture = scene["map_textures"][info["texture_id"]]
            im = Image.open(io.BytesIO(base64.b64decode(texture["png"]))).convert("RGBA")
            buf = io.BytesIO()
            im.save(buf, format="DDS")
            payload = buf.getvalue()
            assert payload[:4] == b"DDS " and payload[84:88] != b"DX10"
            fn = "LM_" + info["texture_id"] + ".dds"
            mat = rec["materials"][0]
            mat["has_lightmap"] = 1
            mat["lightmap_hex"] = wb.text(fn)
            for prefix in ["Maps", "Dds/Maps"]:
                internal = f"{prefix}/{key}/{fn}"
                p = root / internal
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_bytes(payload)
                r["paths"][internal] = p
            count += 1
        mini = scene.get("native_minimap", {"enabled": True})
        floor = next(o for o in scene["objects"] if o["id"] == "floor")
        bounds = mini.get(
            "bounds",
            [
                floor["position"][0] - floor["size"][0] / 2,
                floor["position"][2] - floor["size"][2] / 2,
                floor["position"][0] + floor["size"][0] / 2,
                floor["position"][2] + floor["size"][2] / 2,
            ],
        )
        lo = [bounds[0], -96, bounds[1]]
        hi = [bounds[2], 800, bounds[3]]
        if mini.get("enabled"):
            for name, pos in [("#bigMapMinPoint", lo), ("#bigMapMaxPoint", hi)]:
                if name in [wb.display(x["name_hex"]) for x in doc["records"]]:
                    raise ValueError("大小地圖界線名稱重複")
                doc["records"].append(
                    dict(
                        name_hex=wb.text(name),
                        kind=1,
                        property_hex=wb.text("<property><spawnPoint/></property>"),
                        transform_bits=list(map(e.bits, [*pos, 0, 0, 0])),
                    )
                )
        for em in cfg["audio_emitters"]:
            doc["records"].append(
                dict(
                    name_hex=wb.text("#soundPoint_" + em["key"]),
                    kind=1,
                    property_hex="",
                    transform_bits=list(map(e.bits, [*em["position"], 0, 0, 0])),
                )
            )
        raw = wb.encode(doc)
        assert wb.encode(wb.decode(raw)) == raw
        wp.write_bytes(raw)
        for name, size in (
            [
                ("miniMap.png", (512, 512)),
                ("miniMapSingle.png", (512, 512)),
                ("bigMap.png", (492, 216)),
                ("bigMapSingle.png", (492, 216)),
            ]
            if mini.get("enabled")
            else []
        ):
            p = root / f"Images/Maps/{key}/{name}"
            raw = artwork_bytes(scene, name)
            if raw is not None:
                p.write_bytes(raw)
            else:
                tactical(scene, size).save(p)
            r["paths"][f"Images/Maps/{key}/{name}"] = p
        raw = artwork_bytes(scene, "mapName.png") if mini.get("enabled") else None
        if raw is not None:
            p = root / f"Images/Maps/{key}/mapName.png"
            p.write_bytes(raw)
            r["paths"][f"Images/Maps/{key}/mapName.png"] = p
        e.save_json(
            root / "finish-pass-native.json",
            dict(
                lightmapped_meshes=count,
                native_FVFData_layout=258,
                emitters=cfg["audio_emitters"],
                big_map_bounds=[lo, hi],
                minimap_projection="X right; Z up; bounds match native bigMap markers",
                gameplay_verified=False,
            ),
        )
        import map_presentation

        return map_presentation.export(scene, root, r)

    export.finish_pass1 = True
    return export
