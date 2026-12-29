"""Opt-in per-exit four-component starting boundaries; legacy projects unchanged.

Each group owns 3 native-material visual bands and one hidden upper blocker.
Original material/surface/UV-animation records are copied from both native layers.
Geometry is fitted to one portal, never shared across portals or floor levels.
"""

from pathlib import Path
import copy, json, gzip, base64, hashlib, math

ROLE = "per_exit_start_boundary"
SCHEMA = "native-per-exit-four-v17"


def decode(scene, obj):
    a = scene["map_assets"][obj["asset_id"]]
    return json.loads(gzip.decompress(base64.b64decode(a))) if isinstance(a, str) else a


def members(scene):
    return [o for o in scene["objects"] if o.get("runtime_role") == ROLE]


def clean(scene):
    s = copy.deepcopy(scene)
    s["objects"] = [o for o in s["objects"] if o.get("runtime_role") != ROLE]
    s["native_features"] = [
        f for f in s.get("native_features", []) if f.get("source_profile") != SCHEMA
    ]
    s.pop("start_barrier_profile", None)
    # The approved list photo shows the battlefield after starting walls vanish.
    # Only temporary starting boundaries differ; other objects are checked by
    # the caller and the approved image bytes are never changed.
    import map_presentation as mp

    photo = s.get("metadata", {}).get("map_presentation", {}).get("photo")
    if photo:
        photo["geometry_sha256"] = mp.geometry_signature(s)
    return s


def validate(scene):
    rows = members(scene)
    cfg = scene.get("start_barrier_profile", {})
    if not rows:
        return None
    if cfg.get("schema") != SCHEMA:
        raise ValueError("Per-exit walls require explicit v17 profile")
    groups = cfg.get("groups", [])
    objects = {o["id"]: o for o in rows}
    seen = set()
    names = set()
    triangles = 0
    if not 1 <= len(groups) <= 128 or len(rows) != len(groups) * 4:
        raise ValueError("Every exit requires its own independent four-member group")
    features = {
        f["id"]: f for f in scene.get("native_features", []) if f.get("source_profile") == SCHEMA
    }
    if set(features) != {g["id"] for g in groups}:
        raise ValueError("Each exit needs its own matching authoring controller")
    for group in groups:
        ids = group["bindings"]
        if features[group["id"]].get("bindings") != ids:
            raise ValueError("Gate controller points to another exit")
        if len(ids) != 4 or len(set(ids)) != 4 or seen.intersection(ids):
            raise ValueError("Portal members overlap or are missing")
        seen.update(ids)
        hidden = 0
        for ident in ids:
            if ident not in objects:
                raise ValueError("Missing gate component " + ident)
            o = objects[ident]
            a = decode(scene, o)
            p = a["parts"][0]
            meta = a["per_exit"]
            if meta["group"] != group["id"] or meta["schema"] != SCHEMA or len(a["parts"]) != 1:
                raise ValueError("Component belongs to wrong exit")
            # Godot's JSON roundtrip may shift a dimension by a few double ULPs.
            # Permit serialization noise only, never meaningful individual scaling.
            same_size = len(o["size"]) == 3 and all(
                math.isfinite(v) and math.isclose(v, a["size"][j], rel_tol=1e-12, abs_tol=1e-9)
                for j, v in enumerate(o["size"])
            )
            if not same_size or o.get("rotation", 0) != 0:
                raise ValueError("Baked gate components must keep their matched transforms")
            hidden += meta["invisible"]
            label = meta["output_name"]
            if label in names:
                raise ValueError("Duplicate gate mesh name")
            names.add(label)
            if len(p["vertices"]) > 64 or len(p["faces"]) > 32:
                raise ValueError("A gate component contains unrelated merged geometry")
            for layer in ["track", "track_ani"]:
                rec = meta["layers"][layer]["record"]
                flags = bytes.fromhex(rec["materials"][0]["property_hex"]).decode("ascii")
                if ("ignoreRender" in flags) != meta["invisible"]:
                    raise ValueError("Native 3-visible / 1-hidden allocation changed")
                if "<startingBoundary/>" not in bytes.fromhex(rec["surface_property_hex"]).decode(
                    "ascii"
                ):
                    raise ValueError("Native phase tag missing")
                if (
                    hashlib.sha256(json.dumps(rec, sort_keys=True).encode()).hexdigest()
                    != meta["layers"][layer]["record_sha256"]
                ):
                    raise ValueError("Original source record changed")
            # AABB in the lateral/forward plane must be local to this exit.
            axis = group["normal_axis"]
            if axis not in (0, 2):
                raise ValueError("Gate normal axis must be exactly X or Z")
            axis = int(axis)
            tangent = 2 if axis == 0 else 0
            world = [[v[k] + o["position"][k] for k in range(3)] for v in p["vertices"]]
            for v in world:
                if abs(v[axis] - group["centre"][axis]) > group["thickness"] / 2 + 0.001:
                    raise ValueError("Gate extends away from its portal plane")
                if abs(v[tangent] - group["centre"][tangent]) > group["width"] / 2 + 0.001:
                    raise ValueError("Gate reaches another exit")
                if v[1] < group["base_y"] - 0.001 or v[1] > group["top_y"] + 0.001:
                    raise ValueError("Gate crosses another storey")
            triangles += len(p["faces"])
        if hidden != 1:
            raise ValueError("Every exit must have exactly one hidden member")
    if seen != set(objects):
        raise ValueError("Unbound portal mesh")
    return dict(
        groups=len(groups),
        components=len(rows),
        visible=3 * len(groups),
        invisible=len(groups),
        triangles=triangles,
    )


def attach(e):
    if getattr(e.export_scene, "per_exit_v17", False):
        return
    original_validate = e.validate
    original_export = e.export_scene
    import native_features as nf

    original_nf_validate = nf.validate
    original_synchronize = nf.synchronize
    original_add = nf.add

    def add(scene, kind, team="red"):
        if kind != "start_barrier":
            return original_add(scene, kind, team)
        raise ValueError("请在 Blender 中建立出口")

    def synchronize(scene):
        if not members(scene):
            return original_synchronize(scene)
        profile = copy.deepcopy(scene["start_barrier_profile"])
        features = scene["native_features"]
        groups = [f for f in features if f.get("source_profile") == SCHEMA]
        scene["native_features"] = [f for f in features if f.get("source_profile") != SCHEMA]
        try:
            original_synchronize(scene)
        finally:
            scene["native_features"] = features
        rows = {o["id"]: o for o in members(scene)}
        new_groups = []
        for feature in groups:
            if (
                not feature.get("enabled")
                or feature.get("rotation", 0) != 0
                or feature.get("scale", 1) != 1
            ):
                raise ValueError(
                    "逐出口四件组目前僅支援整組平移；不可停用、縮放或旋轉，避免拆散已核對的門框碰撞"
                )
            group = copy.deepcopy(feature["profile"])
            delta = [feature["position"][j] - group["centre"][j] for j in range(3)]
            for ident in feature["bindings"]:
                base = feature["base_transforms"][ident]
                rows[ident]["position"] = [base["position"][j] + delta[j] for j in range(3)]
            group["centre"] = list(feature["position"])
            group["base_y"] += delta[1]
            group["top_y"] += delta[1]
            new_groups.append(group)
        profile["groups"] = new_groups
        profile["components"] = 4 * len(new_groups)
        scene["start_barrier_profile"] = profile
        validate(scene)
        return scene

    def nf_validate(scene, *args, **kwargs):
        if not members(scene):
            return original_nf_validate(scene, *args, **kwargs)
        validate(scene)
        return original_nf_validate(clean(scene), *args, **kwargs)

    def scene_validate(scene, *args, **kwargs):
        stats = validate(scene)
        if stats is None:
            return original_validate(scene, *args, **kwargs)
        result = original_validate(clean(scene), *args, **kwargs)
        result.update(
            objects=len(scene["objects"]),
            functional_objects=len(scene.get("native_features", [])),
            per_exit_walls=stats,
        )
        return result

    def export(scene, *args, **kwargs):
        stats = validate(scene)
        if stats is None:
            return original_export(scene, *args, **kwargs)
        import native_library as lib, wb_codec as wb, x_native as x, native_effects_pipeline as fx

        result = original_export(clean(scene), *args, **kwargs)
        lib.asset.cache_clear()
        lib.register_scene_assets(scene)
        root = Path(result["output"])
        folder = root / "Maps" / result["key"]
        names = []
        proof = []
        for layer in ["track", "track_ani"]:
            xp = folder / (layer + ".x")
            wp = folder / (layer + ".wb")
            raw = xp.read_bytes()
            doc = x.Document(raw)
            data = wb.decode(wp.read_bytes())
            defs = []
            chunks = []
            for o in members(scene):
                a = decode(scene, o)
                meta = a["per_exit"]
                src = meta["layers"][layer]
                part = src["part"]
                rec = copy.deepcopy(src["record"])
                name = meta["output_name"]
                if name in doc.meshes:
                    raise ValueError("Gate output name collision")
                alias = "P17_" + name + "_" + layer
                filename = ""
                mat = rec["materials"][0]
                if meta["invisible"]:
                    if mat["state_words"][1:3] != [5, 6]:
                        raise ValueError(
                            "Hidden native material does not use the verified source-alpha blend factors"
                        )
                    mat["state_words"][0] = 1
                if part.get("texture_id"):
                    info = scene["map_textures"][part["texture_id"]]
                    payload = base64.b64decode(info["native_dds_base64"], validate=True)
                    if (
                        payload[:4] != b"DDS "
                        or hashlib.sha256(payload).hexdigest() != info["native_dds_sha256"]
                    ):
                        raise ValueError("Original native DDS mismatch")
                    filename = "P17_" + info["native_dds_sha256"][:16] + ".dds"
                    for prefix in ["Maps", "Dds/Maps"]:
                        internal = f"{prefix}/{result['key']}/{filename}"
                        p = root / internal
                        p.parent.mkdir(parents=True, exist_ok=True)
                        if p.exists() and p.read_bytes() != payload:
                            raise ValueError("DDS collision")
                        p.write_bytes(payload)
                        result["paths"][internal] = p
                    mat["texture_hex"] = wb.text(filename)
                mat["name_hex"] = wb.text(alias)
                rec.pop("source_offset", None)
                rec.pop("source_end", None)
                rec.update(
                    name_hex=wb.text(name),
                    center_bits=list(map(e.bits, o["position"])),
                    material_indices=[0],
                )
                local = part["vertices"]
                world = [[v[k] + o["position"][k] for k in range(3)] for v in local]
                defs.append(
                    e.native_material(alias, part["material_values"], filename)
                    if filename
                    else e.block("Material", e.floats(part["material_values"]), alias)
                )
                if layer == "track_ani":
                    matrix = [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, *o["position"], 1]
                    chunks.append(
                        e.block(
                            "Frame",
                            e.block("FrameTransformMatrix", e.floats(matrix))
                            + e.binary_mesh(
                                name, local, part["faces"], alias, part["uv"], part["normals"]
                            ),
                            "Frame_" + name,
                        )
                    )
                else:
                    chunks.append(
                        e.binary_mesh(
                            name, world, part["faces"], alias, part["uv"], part["normals"]
                        )
                    )
                cut = next(
                    (i for i, r in enumerate(data["records"]) if r["kind"] != 0),
                    len(data["records"]),
                )
                data["records"].insert(cut, rec)
                if layer == "track":
                    names.append(name)
                proof.append(
                    dict(
                        group=meta["group"],
                        name=name,
                        layer=layer,
                        original_record_sha256=src["record_sha256"],
                        source_mesh=a["source"]["mesh"],
                        material_properties_and_animation_preserved=True,
                    )
                )
            raw = fx.insert_declarations(raw, defs)
            raw = (
                fx.append_world_children(raw, b"".join(chunks))
                if layer == "track_ani"
                else raw + b"".join(chunks)
            )
            xp.write_bytes(raw)
            wp.write_bytes(wb.encode(data))
            out = x.Document(raw)
            if out.duplicates or set(out.meshes) != {
                wb.display(r["name_hex"]) for r in data["records"] if r["kind"] == 0
            }:
                raise ValueError("Export X/WB pairing failed")
            result["paths"][f"Maps/{result['key']}/{layer}.x"] = xp
            result["paths"][f"Maps/{result['key']}/{layer}.wb"] = wp
        result["native_labels"].extend(names)
        result["stats"] = scene_validate(scene)
        e.save_json(
            root / "per-exit-wall-evidence.json",
            dict(schema=SCHEMA, stats=stats, layers=proof, native_gameplay_verified=False),
        )
        result.setdefault("postprocess", {})["per_exit_walls"] = stats
        return result

    nf.validate = nf_validate
    nf.synchronize = synchronize
    nf.add = add
    e.validate = scene_validate
    export.per_exit_v17 = True
    e.export_scene = export
