"""Embedded Blender map export. No installation operations."""

from pathlib import Path
import json, math, re, copy, struct, hashlib, os, uuid, io, xml.etree.ElementTree as ET
import wb_codec as wb
import native_library as lib
from x_header import header

ASSETS = Path(__file__).resolve().parent / "assets"
VERSION = "1.0.0"
KINDS = ("platform", "spawn", "native")


def exportable_scene(scene):
    scene = copy.deepcopy(scene)
    scene["objects"] = [o for o in scene["objects"] if o.get("prefab") != "reference"]
    return scene


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def save_json(p, value):
    p = Path(p)
    payload = json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False).encode("utf-8")
    p.parent.mkdir(parents=True, exist_ok=True)
    temp = p.with_name(p.name + ".pending-" + uuid.uuid4().hex)
    with temp.open("xb") as stream:
        stream.write(payload)
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(temp, p)


def sub(a, b):
    return [a[i] - b[i] for i in range(3)]


def cross(a, b):
    return [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]


def dot(a, b):
    return sum(x * y for x, y in zip(a, b))


def geometries(o):
    if o.get("bounds_only") and o["id"] == "floor":
        return []
    if o["prefab"] == "native":
        return lib.geometries(o)
    if o["prefab"] == "spawn":
        return []
    raise ValueError("不支持旧积木，请在 Blender 转为网格")


def outward(vs, fs):
    center = [sum(v[i] for v in vs) / len(vs) for i in range(3)]
    edges = {}
    for f in fs:
        a, b, c = [vs[i] for i in f]
        n = cross(sub(b, a), sub(c, a))
        fc = [(a[i] + b[i] + c[i]) / 3 for i in range(3)]
        if dot(n, sub(fc, center)) <= 1e-6:
            raise ValueError("發現朝內或退化三角面，已拒絕匯出")
        for x, y in zip(f, (*f[1:], f[0])):
            key = tuple(sorted((x, y)))
            edges[key] = edges.get(key, 0) + 1
    if any(n != 2 for n in edges.values()):
        raise ValueError("模型不是封閉實體")


def surface_y(geoms, x, z, ceiling=None):
    heights = []
    for _, vs, fs in geoms:
        for f in fs:
            a, b, c = [vs[i] for i in f]
            n = cross(sub(b, a), sub(c, a))
            if abs(n[1]) <= 1e-8:
                continue
            denom = (b[2] - c[2]) * (a[0] - c[0]) + (c[0] - b[0]) * (a[2] - c[2])
            if abs(denom) < 1e-8:
                continue
            u = ((b[2] - c[2]) * (x - c[0]) + (c[0] - b[0]) * (z - c[2])) / denom
            v = ((c[2] - a[2]) * (x - c[0]) + (a[0] - c[0]) * (z - c[2])) / denom
            if min(u, v, 1 - u - v) >= -1e-7:
                heights.append(u * a[1] + v * b[1] + (1 - u - v) * c[1])
    heights = [v for v in heights if ceiling is None or v <= ceiling + 1e-6]
    return max(heights) if heights else None


def placement_top(scene, x, z):
    floor = next(o for o in scene["objects"] if o["id"] == "floor")
    if not floor.get("bounds_only"):
        return floor["position"][1] + floor["size"][1] / 2
    lib.register_scene_assets(scene)
    geoms = [
        g
        for o in scene["objects"]
        if o["prefab"] not in ("spawn", "reference")
        and not o.get("template_background")
        and not (o["prefab"] == "native" and lib.asset(o["asset_id"])["category"] == "decoration")
        for g in geometries(o)
    ]
    top = surface_y(geoms, x, z)
    if top is not None:
        return top
    # Empty space has no automatic support: use local spawn elevation for manual Y editing,
    # never the below-map bounds handle. Strict export still checks actual spawn support.
    return next((o["position"][1] - 20 for o in scene["objects"] if o["prefab"] == "spawn"), 100)


def validate(scene, placement=True):
    if "native_feature_schema" in scene:
        from native_features import validate as validate_native_features

        validate_native_features(scene, strict=placement)
    lib.register_scene_assets(scene)
    if scene.get("start_barrier_profile") or any(o.get("runtime_role") for o in scene["objects"]):
        raise ValueError("重生墙必须经过逐出口检查，不能混入静态层")
    if scene.get("metadata", {}).get("forest_components", {}).get("groups") or any(
        o.get("forest_group_id") for o in scene.get("objects", [])
    ):
        raise ValueError("不包含外部库")
    if scene.get("schemaVersion") != 1 or scene.get("coordinateSystem") != "game-left-handed-y-up":
        raise ValueError("不支援的工程格式或座標系")
    objects = scene.get("objects")
    title = scene.get("title", "我的地圖")
    if not isinstance(title, str) or not 1 <= len(title.strip()) <= 40:
        raise ValueError("地圖名稱須為1～40字")
    if not isinstance(objects, list) or not 3 <= len(objects) <= 5000:
        raise ValueError("地圖物件須為3～5000個")
    seen = set()
    teams = {"red": 0, "blue": 0}
    geoms = []
    decor_labels = set()
    for o in objects:
        ident = o.get("id", "")
        if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]{0,45}", ident) or ident in seen:
            raise ValueError("物件ID重複或格式不合法")
        seen.add(ident)
        if o.get("prefab") not in KINDS:
            raise ValueError("未知預製件")
        for key in ["position", "size"]:
            a = o.get(key, [])
            if len(a) != 3 or any(
                type(v) not in (int, float) or not math.isfinite(v) or abs(v) > 100000 for v in a
            ):
                raise ValueError("座標／尺寸必須是有限數值")
        if o["prefab"] == "native":
            if o.get("asset_id", "").startswith("U") and o["asset_id"] not in scene.get(
                "map_assets", {}
            ):
                raise ValueError("地圖物件缺少隨工程保存的模型資料")
            lib.scale_factors(o)
            if (
                placement
                and lib.asset(o["asset_id"]).get("unresolved_textures")
                and not scene.get("allow_placeholder_export", False)
            ):
                raise ValueError(
                    "來源含未解決貼圖，保留模型但預設拒絕匯出；請查看讀取報告，修復貼圖或在讀取器明確勾選接受占位貼圖"
                )
        elif min(o["size"]) <= 0 or (o["prefab"] != "spawn" and min(o["size"]) < 1):
            raise ValueError("實體尺寸不可小於1")
        if o.get("texture_id"):
            lib.texture_info(o["texture_id"])
        if type(o.get("rotation", 0)) not in (int, float) or not math.isfinite(
            o.get("rotation", 0)
        ):
            raise ValueError("角度不合法")
        if o["prefab"] == "stairs" and (
            type(o.get("steps", 4)) is not int or not 1 <= o.get("steps", 4) <= 24
        ):
            raise ValueError("階梯須為1～24階")
        if o["prefab"] == "spawn":
            if o.get("team") not in teams:
                raise ValueError("出生點須指定紅／藍隊")
            teams[o["team"]] += 1
        for item in geometries(o):
            if o["prefab"] != "native":
                outward(item[1], item[2])
            else:
                if (
                    not item[1]
                    or any(len(f) != 3 or min(f) < 0 or max(f) >= len(item[1]) for f in item[2])
                    or any(not math.isfinite(n) for v in item[1] for n in v)
                ):
                    raise ValueError("原生模型結構無效")
            # Background is intentionally allowed beyond the playable floor and cannot support spawn.
            geoms.append(item)
            if o["prefab"] == "native" and lib.asset(o["asset_id"])["category"] == "decoration":
                decor_labels.add(item[0])
    floor = next((o for o in objects if o["id"] == "floor" and o["prefab"] == "platform"), None)
    if floor is None or floor.get("rotation", 0) % 360 != 0:
        raise ValueError("須保留未旋轉的主地板 floor；進階地形尚未支援")
    xmin = floor["position"][0] - floor["size"][0] / 2
    xmax = floor["position"][0] + floor["size"][0] / 2
    zmin = floor["position"][2] - floor["size"][2] / 2
    zmax = floor["position"][2] + floor["size"][2] / 2
    for label, vs, _ in geoms:
        if label in decor_labels:
            continue
        if placement and any(
            not (xmin - 1e-6 <= v[0] <= xmax + 1e-6 and zmin - 1e-6 <= v[2] <= zmax + 1e-6)
            for v in vs
        ):
            raise ValueError(label + " 超出主地板範圍；請先擴大主地板")
    if not all(1 <= v <= 8 for v in teams.values()):
        raise ValueError("每隊須有1～8個出生點")
    for o in objects:
        if placement and o["prefab"] == "spawn":
            x, y, z = o["position"]
            ground = surface_y(
                [g for g in geoms if g[0] not in decor_labels],
                x,
                z,
                y - 10 if floor.get("bounds_only") else None,
            )
            if ground is None or y < ground + 10 or not (xmin < x < xmax and zmin < z < zmax):
                raise ValueError("出生點 " + o["id"] + " 下方無地面、高度太低或超出主地板")
    return dict(
        objects=len(objects),
        functional_objects=len(scene.get("native_features", [])),
        meshes=len(geoms),
        triangles=sum(len(f) for _, _, f in geoms),
        spawn_anchors=teams,
    )


def tok(n):
    return struct.pack("<H", n)


def name(s):
    b = s.encode("ascii")
    return tok(1) + struct.pack("<I", len(b)) + b


def ints(xs):
    return tok(6) + struct.pack("<I", len(xs)) + struct.pack("<" + "I" * len(xs), *xs)


def floats(xs):
    return tok(7) + struct.pack("<I", len(xs)) + struct.pack("<" + "f" * len(xs), *xs)


def block(kind, content, label=None):
    return name(kind) + (name(label) if label else b"") + tok(10) + content + tok(11)


def face_uv(vertices, face, tile=30):
    tri = [vertices[i] for i in face]
    n = cross(sub(tri[1], tri[0]), sub(tri[2], tri[0]))
    axis = max(range(3), key=lambda i: abs(n[i]))
    axes = [i for i in range(3) if i != axis]
    return [[p[axes[0]] / tile, -p[axes[1]] / tile] for p in tri]


def binary_mesh(label, vertices, faces, material, source_uv=None, source_normals=None):
    vs = []
    normals = []
    uv = []
    fs = []
    for face in faces:
        tri = [vertices[i] for i in face]
        n = cross(sub(tri[1], tri[0]), sub(tri[2], tri[0]))
        length = math.sqrt(dot(n, n))
        n = [v / length for v in n]
        fs.append([len(vs), len(vs) + 1, len(vs) + 2])
        vs += tri
        normals += [source_normals[i] for i in face] if source_normals is not None else [n] * 3
        uv += [source_uv[i] for i in face] if source_uv is not None else face_uv(vertices, face)
    words = [v for f in fs for v in [3, *f]]
    data = ints([len(vs)]) + floats([v for p in vs for v in p]) + ints([len(fs), *words])
    data += block(
        "MeshNormals",
        ints([len(normals)]) + floats([v for n in normals for v in n]) + ints([len(fs), *words]),
    )
    data += block("MeshTextureCoords", ints([len(uv)]) + floats([v for p in uv for v in p]))
    data += block(
        "MeshMaterialList",
        ints([1, len(fs), *([0] * len(fs))]) + tok(10) + name(material) + tok(11),
    )
    return block("Mesh", data, label)


def bits(v):
    return struct.unpack("<I", struct.pack("<f", v))[0]


def check_material_binding(record, slot_count, face_slots):
    indices = record["material_indices"]
    if (
        len(indices) != len(record["materials"])
        or len(set(indices)) != len(indices)
        or any(type(i) is not int or not 0 <= i < slot_count for i in indices)
        or not set(face_slots).issubset(indices)
    ):
        raise ValueError("模型／碰撞材質槽不一致：" + wb.display(record["name_hex"]))
    # WB also serializes a destination ordinal after each textured material's
    # filename. The native reader uses it to index material/texture arrays; fixing
    # the preceding material_indices mask alone does NOT remap this second field.
    for mat in record["materials"]:
        if wb.display(mat["texture_hex"]) != "No Texture":
            ordinal = mat.get("texture_field")
            if type(ordinal) is not int or not 0 <= ordinal < len(indices):
                raise ValueError("WB材質寫入編號超出模型槽位：" + wb.display(record["name_hex"]))


def native_material(label, values, filename):
    b = filename.encode("ascii")
    string = tok(2) + struct.pack("<I", len(b)) + b + tok(20)
    return block("Material", floats(values) + block("TextureFilename", string), label)


STATIC_RUNTIME_TAGS = {
    "readyMarker",
    "readyMarkerSingle",
    "startingBoundary",
    "startingBoundarySingle",
    "readyBlockObject",
    "spawnMarkerZombie",
    "spawnMarkerHorde",
    "spawnMarkerSniper",
    "BPShadow",
}
STATIC_HELPER_TAGS = STATIC_RUNTIME_TAGS - {"BPShadow"}


def static_surface_property(value):
    if not value:
        return value, []
    root = ET.fromstring(wb.display(value))
    removed = []
    for child in list(root):
        if child.tag in STATIC_RUNTIME_TAGS:
            removed.append(child.tag)
            root.remove(child)
    return (
        wb.text(ET.tostring(root, encoding="unicode")) if len(root) or root.attrib else ""
    ), removed


def static_material(mat):
    mat = copy.deepcopy(mat)
    # Geometry was baked at its source default pose. Its original animation
    # controller/name/track is not exported, so never attach orphan runtime keys.
    if "animation" in mat:
        mat["animation"] = dict(
            scale_bits=mat["animation"].get("scale_bits", bits(1.0)),
            channels=[dict(count=0) for _ in range(6)],
        )
    return mat


def require_export_ready(scene):
    """Report malformed native parts before creating an export output directory.
    This preflight never repairs, drops or silently invents source geometry/materials.
    """
    lib.register_scene_assets(scene)
    issues = []
    animation_owned = {
        ident
        for feature in scene.get("native_features", [])
        if feature.get("kind") in ["start_barrier", "spawn_aura", "water_surface"]
        for ident in feature.get("bindings", [])
    }
    for key in ["spawn_auras", "water_bindings"]:
        animation_owned.update(
            row.get("object_id")
            for row in scene.get("metadata", {}).get("native_spawn_water_fix", {}).get(key, [])
        )
    for o in scene["objects"]:
        if o.get("prefab") != "native":
            continue
        source_asset = lib.asset(o["asset_id"])
        assembly = source_asset.get("native_assembly_schema")
        asset_source = source_asset.get("source", {})
        entry = str(asset_source.get("entry", "")).replace("\\", "/").lower()
        frame_animated = asset_source.get("frame_animation_targeted", False) or (
            entry.endswith("_ani.x") and "frame_animation_targeted" not in asset_source
        )
        if (
            frame_animated
            and not source_asset.get("static_animation_confirmed")
            and o["id"] not in animation_owned
            and o.get("runtime_role")
            not in ["per_exit_start_boundary", "native_team_start_boundary"]
        ):
            issues.append(
                o["id"]
                + ": 原生Frame動畫需要完整功能管線；一般靜態匯出不可默默丟棄。請保留來源，或明確建立STATIC_COPY靜態副本"
            )
        animated = any(
            c.get("count", 0)
            for part in source_asset.get("parts", [])
            for c in part.get("material", {}).get("animation", {}).get("channels", [])
        )
        if (
            animated
            and o["id"] not in animation_owned
            and o.get("runtime_role")
            not in ["per_exit_start_boundary", "native_team_start_boundary"]
        ):
            issues.append(
                o["id"]
                + ": 原生材質動畫需要完整功能編譯管線；不能以一般靜態物件匯出而清空動畫。請保留原物件，或在工作台明確建立靜態副本"
            )
        if assembly is not None and assembly != 1:
            issues.append(o["id"] + ": unsupported native assembly schema")
        if assembly == 1 and (source_asset.get("surface_property_hex") or o.get("runtime_role")):
            issues.append(
                o["id"]
                + ": functional surfaces/roles must remain independent native features, not static assemblies"
            )
        for part, vertices, _ in lib.parts(o):
            site = o["id"] + "/" + str(part.get("name", "<unnamed>"))
            part_center = part.get("native_center_offset")
            if assembly == 1:
                if (
                    not isinstance(part_center, list)
                    or len(part_center) != 3
                    or any(
                        type(v) not in (int, float) or not math.isfinite(v) or abs(v) > 100000
                        for v in part_center
                    )
                ):
                    issues.append(site + ": native_center_offset requires3 finite bounded numbers")
                if any(
                    c.get("count", 0)
                    for c in part.get("material", {}).get("animation", {}).get("channels", [])
                ):
                    issues.append(
                        site
                        + ": animated material requires native functional pipeline, not static assembly"
                    )
            elif part_center is not None:
                issues.append(site + ": per-component centre requires native_assembly_schema1")
            if not str(part.get("name", "")).isascii():
                issues.append(site + ": name 含非ASCII字元；請保留中文顯示標籤，另設ASCII網格名稱")
            values = part.get("material_values")
            if (
                not isinstance(values, list)
                or len(values) != 11
                or any(type(v) not in (int, float) or not math.isfinite(v) for v in values)
            ):
                issues.append(
                    site + ": material_values 須有11個有限數值；請從來源材質補齊，不自動填白色"
                )
            bad = 0
            for face in part["faces"]:
                tri = [vertices[i] for i in face]
                n = cross(sub(tri[1], tri[0]), sub(tri[2], tri[0]))
                if dot(n, n) == 0:
                    bad += 1
            if bad:
                issues.append(site + ": faces 有" + str(bad) + "個零面積三角形；請修復後再匯出")
            if len(issues) >= 64:
                break
        if len(issues) >= 64:
            break
    if issues:
        raise ValueError("匯出預檢未通過（尚未建立輸出資料夾）：\n" + "\n".join(issues))


def export_scene(scene, out, map_id=186, key=None):
    scene = exportable_scene(
        scene
    )  # Editor-only references never reach geometry, WB, thumbnails or packed resources.
    stats = validate(scene)
    require_export_ready(scene)
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    key = key or f"rel_BFEditor_{map_id:04d}"
    profile = json.loads((ASSETS / "profile.json").read_text("utf-8"))
    x = header()
    doc = dict(version=2, header_float_bits=profile["header_float_bits"], records=[])
    geoms = []
    native_labels = []
    material_serial = 0
    extra_files = {}
    definitions = []
    chunks = []
    sky_meshes = []
    sky_records = []
    static_cleanup = []
    ani_meshes = []
    ani_records = []

    def textured(mat, values, tid, label):
        nonlocal x, material_serial
        lib.texture_info(tid)
        image = lib.image(tid)
        content = hashlib.sha256(image.tobytes() + str(image.size).encode()).hexdigest()[:20]
        filename = "BFM_" + content + ".dds"
        unique = "BFMAT_" + str(map_id) + "_" + str(material_serial)
        material_serial += 1
        # Game-facing images are real legacy RGBA DDS, not preview PNG/TGA alone.
        # Keep both the self-contained model-local file and the engine DDS mirror.
        definitions.append(native_material(unique, values, filename))
        mat["name_hex"] = wb.text(unique)
        mat["texture_hex"] = wb.text(filename)
        mat["texture_field"] = 0
        mat["has_lightmap"] = 0
        mat.pop("lightmap_hex", None)
        if f"Maps/{key}/{filename}" in extra_files:
            return unique, 0
        buf = io.BytesIO()
        image.save(buf, format="DDS")
        payload = buf.getvalue()
        if payload[:4] != b"DDS " or payload[84:88] == b"DX10":
            raise ValueError("貼圖未輸出相容的舊版DDS格式")
        extra_files[f"Maps/{key}/{filename}"] = payload
        extra_files[f"Dds/Maps/{key}/{filename}"] = payload
        # WB indices address MeshMaterialList LOCAL slots, not global X declarations.
        # binary_mesh emits exactly one local material and face slot 0, even for a
        # material whose global name was appended after the native template materials.
        return unique, 0

    for o in scene["objects"]:
        if o["prefab"] == "native":
            asset = lib.asset(o["asset_id"])
            root = (
                ET.fromstring(wb.display(asset["surface_property_hex"]))
                if asset["surface_property_hex"]
                else ET.Element("property")
            )
            start_boundary = False
            helper_tags = sorted({child.tag for child in root} & STATIC_HELPER_TAGS)
            if helper_tags and not start_boundary:
                static_cleanup.append(
                    dict(
                        object=o["id"],
                        source=asset.get("source", {}),
                        removed_tags=helper_tags,
                        action="omit_original_runtime_helper",
                    )
                )
                continue
            angle = math.radians(o.get("rotation", 0))
            scale = lib.scale_factors(o)
            offset = lib.rotate(
                [v * scale[i] for i, v in enumerate(asset["source_center_offset"])], angle
            )
            center = [o["position"][i] + offset[i] for i in range(3)]
            for part, vs, ns in lib.parts(o):
                part_center = center
                if asset.get("native_assembly_schema") == 1:
                    part_offset = lib.rotate(
                        [part["native_center_offset"][i] * scale[i] for i in range(3)], angle
                    )
                    part_center = [o["position"][i] + part_offset[i] for i in range(3)]
                label = (
                    asset["source"]["mesh"]
                    if start_boundary
                    else f"M{map_id}_" + o["id"] + "_" + part["name"]
                )
                mat = static_material(part["material"])
                if start_boundary:
                    raise ValueError("不支持旧版整圈墙")
                if part.get("texture_id"):
                    material, index = textured(
                        mat, part["material_values"], part["texture_id"], label
                    )
                else:
                    material = "BFNO_" + str(map_id) + "_" + str(material_serial)
                    material_serial += 1
                    index = 0
                    definitions.append(block("Material", floats(part["material_values"]), material))
                chunk = binary_mesh(label, vs, part["faces"], material, part["uv"], ns)
                surface, removed = (
                    (asset["surface_property_hex"], [])
                    if start_boundary
                    else static_surface_property(asset["surface_property_hex"])
                )
                if removed:
                    static_cleanup.append(dict(mesh=label, removed_tags=removed))
                record = dict(
                    name_hex=wb.text(label),
                    kind=0,
                    surface_property_hex=surface,
                    center_bits=list(map(bits, part_center)),
                    material_indices=[index],
                    materials=[mat],
                )
                if o.get("template_background"):
                    sky_meshes.append(chunk)
                    sky_records.append(record)
                else:
                    chunks.append(chunk)
                    doc["records"].append(record)
                geoms.append((label, vs, part["faces"]))
                native_labels.append(label)
            continue
        if o["prefab"] != "spawn" and not (o.get("bounds_only") and o["id"] == "floor"):
            raise ValueError("Only self-contained Blender objects are supported")

    def point(label, p, angle=0, prop=""):
        doc["records"].append(
            dict(
                name_hex=wb.text(label),
                kind=1,
                property_hex=wb.text(prop),
                transform_bits=list(map(bits, [*p, angle, 0, 0])),
            )
        )

    for team, num in [("red", 1), ("blue", 2)]:
        anchors = [o for o in scene["objects"] if o["prefab"] == "spawn" and o["team"] == team]
        for i in range(8):
            o = anchors[i % len(anchors)]
            point(
                f"#spawn_T{num}{i + 1}",
                o["position"],
                math.radians(o.get("rotation", 90 if num == 1 else -90)),
            )
    floor = next(o for o in scene["objects"] if o["id"] == "floor")
    p = floor["position"]
    s = floor["size"]
    xmin = p[0] - s[0] / 2
    xmax = p[0] + s[0] / 2
    zmin = p[2] - s[2] / 2
    zmax = p[2] + s[2] / 2
    top = p[1] + s[1] / 2
    low = [xmin, p[1] - s[1] / 2 - 60, zmin]
    high = [xmax, max(800, max(v[1] for _, vs, _ in geoms for v in vs) + 500), zmax]
    for label, v in [
        ("#mapMinPoint", low),
        ("#mapMaxPoint", high),
        ("#miniMapMinPoint", low),
        ("#miniMapMaxPoint", high),
    ]:
        point(label, v, prop="<property><spawnPoint/></property>")
    # Every exported mesh (including each split native part) has one LOCAL slot.
    # Refuse output rather than silently drop its ground/cover collision properties.
    for rec in doc["records"]:
        if rec["kind"] == 0:
            check_material_binding(rec, 1, {0})
    data = wb.encode(doc)
    assert wb.encode(wb.decode(data)) == data
    # Some native readers enumerate material declarations before reading meshes.
    # Never interleave new global materials with already-emitted mesh objects.
    x = b"".join([x, *definitions, *chunks])
    files = {
        f"Maps/{key}/track.x": x,
        f"Maps/{key}/track.wb": data,
        f"Maps/{key}/{key}.ini": b"[PATHINFO]\r\ntotalpath=0\r\n[NPC_INFO]\r\nnpccount=0\r\n",
    }
    if ani_records:
        if len(ani_records) != 8:
            raise ValueError("Native team-boundary render layer requires all eight components")
        matrix = block(
            "FrameTransformMatrix",
            floats(
                [1.0, 0.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 0.0, 1.0]
            ),
        )
        files[f"Maps/{key}/track_ani.x"] = (
            header()
            + b"".join(definitions)
            + block("Frame", matrix + b"".join(ani_meshes), "Frame_World")
        )
        files[f"Maps/{key}/track_ani.wb"] = wb.encode(
            dict(version=2, header_float_bits=profile["header_float_bits"], records=ani_records)
        )
    if not sky_records:
        raise ValueError("缺少天空网格")
    if sky_records:
        files[f"Maps/{key}/Skydome.x"] = header() + b"".join(definitions) + b"".join(sky_meshes)
        files[f"Maps/{key}/Skydome.WB"] = wb.encode(
            dict(version=2, header_float_bits=profile["header_float_bits"], records=sky_records)
        )
    nav = '<mesh majorRelease="5" minorRelease="2"><mesh3D><verts>'
    for a, b in [(xmin, zmin), (xmin, zmax), (xmax, zmax), (xmax, zmin)]:
        nav += f'<vert x="{round(a)}" y="{round(b)}" z="x{bits(top):08x}"/>'
    nav += '</verts><tris><tri edge0StartVert="0" edge1StartVert="1" edge2StartVert="2" edge2Connection="1"/><tri edge0StartVert="0" edge1StartVert="2" edge2StartVert="3" edge0Connection="0"/></tris></mesh3D></mesh>'
    files[f"Maps/{key}/navi_mesh.xml"] = nav.encode("ascii")
    # Bounded boundary raster, same nonzero-inside rule as native MapBound query.
    bx = xmin - 50
    bz = zmin - 50
    ex = xmax + 50
    ez = zmax + 50
    w = max(16, min(512, math.ceil((ex - bx) / 10)))
    h = max(16, min(512, math.ceil((ez - bz) / 10)))
    mask = bytearray(w * h)
    for row in range(h):
        z = bz + (h - row) * (ez - bz) / h
        for col in range(w):
            xx = bx + col * (ex - bx) / w
            if xmin < xx < xmax and zmin < z < zmax:
                mask[row * w + col] = 255
    import map_presentation as mp

    if mp.enabled(scene):
        factor = mp.resolve(scene)["factor"]
        if factor > 1:
            rows = [
                bytes(v for cell in mask[i * w : (i + 1) * w] for v in [cell] * factor)
                for i in range(h)
            ]
            mask = bytearray(b"".join(row for row in rows for _ in range(factor)))
            w *= factor
            h *= factor
    files[f"Mapbound/{key}.raw"] = bytes(mask)
    section = f"[{key}]\r\nIMAGE_WIDTH={w}\r\nIMAGE_HEIGHT={h}\r\nBIGMAP_MIN_X={bx}\r\nBIGMAP_MIN_Y={low[1]}\r\nBIGMAP_MIN_Z={bz}\r\nBIGMAP_MAX_X={ex}\r\nBIGMAP_MAX_Y={high[1]}\r\nBIGMAP_MAX_Z={ez}\r\n"
    # Thumbnail, minimap and name-image always created, not inherited from another map.
    from PIL import Image, ImageDraw, ImageFont

    fontpath = next(
        (
            Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts" / n
            for n in ["msjh.ttc", "msyh.ttc", "simhei.ttf", "arial.ttf"]
            if (Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts" / n).exists()
        ),
        None,
    )
    for filename, size in profile["image_sizes"].items():
        im = Image.new("RGBA", tuple(size), (24, 39, 49, 255))
        draw = ImageDraw.Draw(im)
        if filename != "mapName.png":
            draw_projected_minimap(draw, scene, size, (xmin, xmax, zmin, zmax))
        font = (
            ImageFont.truetype(str(fontpath), 14 if filename == "mapName.png" else 19)
            if fontpath
            else ImageFont.load_default()
        )
        draw.text((3, 0), scene["title"], font=font, fill="white")
        stream = io.BytesIO()
        im.save(stream, format="PNG")
        files[f"Images/Maps/{key}/{filename}"] = stream.getvalue()
    files.update(extra_files)
    paths = {}
    for internal, payload in files.items():
        dest = out / internal
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(payload)
        paths[internal] = dest
    save_json(
        out / "static-export-cleanup.json",
        dict(
            reason="renamed static geometry has no original gameplay/animation controllers",
            meshes=static_cleanup,
            animation_channels_cleared=True,
            game_crash_fix_verified=False,
        ),
    )
    stats = dict(
        stats,
        meshes=sum(r["kind"] == 0 for r in doc["records"]) + len(sky_records),
        triangles=sum(len(fs) for _, vs, fs in geoms),
        runtime_helpers_omitted=sum(
            r.get("action") == "omit_original_runtime_helper" for r in static_cleanup
        ),
    )
    return dict(
        paths=paths,
        key=key,
        id=map_id,
        stats=stats,
        boundary_section=section,
        native_labels=native_labels,
    )


def draw_projected_minimap(draw, scene, size, bounds):
    """Rasterize real upper triangles, not whole compound-mesh bounding boxes."""
    xmin, xmax, zmin, zmax = bounds
    surfaces = []
    colors = {
        "floor_ground": "#b3bc74",
        "floor_upper": "#c6a577",
        "terrain_mass": "#455c3e",
        "world_boundary": "#263c32",
        "world_foundation": "#576c45",
        "gameplay_cover": "#8a7553",
        "spawn_screen": "#a58d58",
        "ramp": "#d3b87d",
    }

    def project(v):
        return ((v[0] - xmin) / (xmax - xmin) * size[0], (zmax - v[2]) / (zmax - zmin) * size[1])

    for o in scene["objects"]:
        if (
            o["prefab"] in ("spawn", "reference")
            or o.get("template_background")
            or o.get("bounds_only")
            or o.get("forest_art")
            or o.get("design_role") == "native_decoration"
        ):
            continue
        # Animated ready walls are transient, not permanent route obstructions.
        if (
            o.get("runtime_role")
            or o.get("from_start_barrier")
            or str(o.get("asset_id", "")).startswith("UStart")
        ):
            continue
        color = colors.get(o.get("design_role"), "#917d55")
        for _, vs, faces in geometries(o):
            for f in faces:
                a, b, c = [vs[i] for i in f[:3]]
                # An upward-facing triangle is clockwise in the game's XZ plane.
                ny = (b[2] - a[2]) * (c[0] - a[0]) - (b[0] - a[0]) * (c[2] - a[2])
                if ny > 1e-6:
                    surfaces.append(
                        (sum(vs[i][1] for i in f) / len(f), [project(vs[i]) for i in f], color)
                    )
    for _, poly, color in sorted(surfaces, key=lambda r: r[0]):
        draw.polygon(poly, fill=color)
    for o in scene["objects"]:
        if o["prefab"] == "spawn":
            x, y = project(o["position"])
            r = max(1, min(size) / 90)
            draw.ellipse(
                (x - r, y - r, x + r, y + r),
                fill="#ef7773" if o.get("team") == "red" else "#6eb7ed",
            )


_CORE_EXPORT_SCENE = export_scene


def export_scene(scene, out, map_id=None, key=None):
    from native_features import export as export_native_features
    import map_presentation

    scene = map_presentation.prepare_export(scene)
    if map_id is None:
        own = scene.get("installation", {})
        map_id = own.get("id", 186)
        key = key or own.get("key")
    return export_native_features(scene, out, map_id, key, _CORE_EXPORT_SCENE)
