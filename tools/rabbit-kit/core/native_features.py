"""Versioned, editable native functional objects. All compilation uses owned copies.
Lifecycle is a native-client binding, never an offline claim of gameplay success.
"""

from pathlib import Path
import copy, json, hashlib, math, re, uuid, threading, os
import native_library as lib, wb_codec as wb

SCHEMA = 1
KINDS = {
    "start_barrier": "原生重生牆組",
    "spawn_aura": "原生出生光圈",
    "sound_emitter": "原生環境音點",
    "team_marker": "隊伍識別標記",
    "minimap": "戰術大小地圖範圍",
    "water_surface": "原生動畫水面",
}
PHASES = {
    "start_barrier": "原生 startingBoundary：等待／開戰／結束（710待驗）",
    "spawn_aura": "原生 readyMarker：生命週期交由710；不自行猜秒數",
    "sound_emitter": "原生 #soundPoint 識別",
    "team_marker": "持續顯示；不是出生光圈",
    "minimap": "編輯與導出同一投影",
    "water_surface": "原生靜態／動畫層成對；水中人物仍待實測",
}
_LOCK = threading.RLock()


def floor_bounds(scene):
    o = next(x for x in scene["objects"] if x["id"] == "floor")
    return [
        o["position"][0] - o["size"][0] / 2,
        o["position"][2] - o["size"][2] / 2,
        o["position"][0] + o["size"][0] / 2,
        o["position"][2] + o["size"][2] / 2,
    ]


def _signature(scene):
    lib.asset.cache_clear()
    lib.register_scene_assets(scene)
    result = {}
    for o in scene["objects"]:
        if o.get("prefab") != "native":
            continue
        a = lib.asset(o["asset_id"])
        if any(p.get("baked_lightmap") for p in a["parts"]):
            result[o["id"]] = hashlib.sha256(
                json.dumps(
                    [
                        list(map(float, o["position"])),
                        list(map(float, o["size"])),
                        float(o.get("rotation", 0)),
                        [[p["vertices"], p["faces"]] for p in a["parts"]],
                    ],
                    sort_keys=True,
                ).encode()
            ).hexdigest()
    if result:
        dynamic = {
            i
            for f in scene.get("native_features", [])
            if f["kind"] in ("start_barrier", "spawn_aura", "water_surface")
            for i in f.get("bindings", [])
        }
        disabled = {
            i
            for f in scene.get("native_features", [])
            if not f.get("enabled", True)
            for i in f.get("bindings", [])
        }
        rows = []
        for o in scene["objects"]:
            if (
                o["prefab"] in ("spawn", "reference")
                or o.get("bounds_only")
                or o.get("runtime_role")
                or o["id"] in dynamic
            ):
                continue
            pose = [
                list(map(float, o["position"])),
                list(map(float, o["size"])),
                float(o.get("rotation", 0)),
            ]
            asset = (
                hashlib.sha256(
                    scene.get("map_assets", {}).get(o.get("asset_id"), "").encode()
                ).hexdigest()
                if o.get("prefab") == "native"
                else None
            )
            rows.append(
                [
                    o["id"],
                    o["prefab"],
                    pose,
                    o.get("asset_id"),
                    asset,
                    o.get("steps"),
                    o.get("thickness"),
                    o.get("arc"),
                    o["id"] not in disabled,
                ]
            )
        result["__scene__"] = hashlib.sha256(
            json.dumps(rows, sort_keys=True, separators=(",", ":")).encode()
        ).hexdigest()
    return result


def migrate(scene):
    if scene.get("native_feature_schema") != SCHEMA:
        raise ValueError("只接受桥接器工程")
    if any(f["kind"] not in ("minimap", "start_barrier") for f in scene.get("native_features", [])):
        raise ValueError("不包含音频、水面动画或外部模板")
    return copy.deepcopy(scene)


def add(*args, **kw):
    raise ValueError("请在 Blender 中设置功能物件")


def synchronize(s):
    rows = {o["id"]: o for o in s["objects"]}
    auras = []
    water = []
    emitters = []
    minimap = None
    barrier = None
    for f in s.get("native_features", []):
        ids = f.get("bindings", [])
        for i in ids:
            if i not in rows:
                raise ValueError(f["id"] + " 缺少受控子物件 " + i)
        if f["kind"] == "start_barrier":
            barrier = f
            for i in ids:
                o = rows[i]
                base = f["base_transforms"][i]
                a = math.radians(f.get("rotation", 0))
                c = math.cos(a)
                q = math.sin(a)
                offset = f.get(
                    "red_offset" if base["position"][0] < 0 else "blue_offset", [0, 0, 0]
                )
                x, y, z = [base["position"][j] + offset[j] for j in range(3)]
                o["position"] = [
                    f["position"][0] + x * c + z * q,
                    f["position"][1] + y,
                    f["position"][2] - x * q + z * c,
                ]
                o["rotation"] = base["rotation"] + f.get("rotation", 0)
        elif ids:
            for i in ids:
                o = rows[i]
                o["position"] = list(f["position"])
                o["rotation"] = f.get("rotation", 0)
                o["size"] = [x * f.get("scale", 1) for x in f["base_transforms"][i]["size"]]
        if not f.get("enabled", True):
            continue
        if f["kind"] == "spawn_aura":
            b = copy.deepcopy(f["native_binding"])
            b["team"] = f["team"]
            auras.append(b)
        elif f["kind"] == "water_surface":
            water.append(copy.deepcopy(f["native_binding"]))
        elif f["kind"] == "sound_emitter":
            emitters.append(dict(key=f.get("sound_key", ""), position=list(f["position"])))
        elif f["kind"] == "minimap":
            minimap = dict(
                enabled=True,
                bounds=floor_bounds(s) if f.get("follow_floor") else list(f["bounds"]),
                projection="X-right-Z-up",
                mini_size=[512, 512],
                big_size=[492, 216],
            )
    meta = s.setdefault("metadata", {})
    old = meta.get("native_spawn_water_fix", {})
    old.update(spawn_auras=auras, water_bindings=water)
    meta["native_spawn_water_fix"] = old
    env = meta.setdefault("environment_finish", {})
    env["audio_emitters"] = emitters
    env.setdefault("graphic_overrides", {})
    s["native_minimap"] = minimap or dict(enabled=False)
    if barrier:
        s["start_barrier_profile"] = copy.deepcopy(barrier["profile"])
    elif not any(o.get("runtime_role") == "native_team_start_boundary" for o in s["objects"]):
        s.pop("start_barrier_profile", None)
    return s


def validate(s, strict=False):
    from native_minimap import validate_artwork

    validate_artwork(s)
    if s.get("native_feature_schema", SCHEMA) != SCHEMA:
        raise ValueError("不支援的原生功能格式")
    if (
        not isinstance(s.get("native_features", []), list)
        or len(s.get("native_features", [])) > 256
    ):
        raise ValueError("原生功能作者資料上限為256件；不代表710客戶端容量已實測")
    rows = {o["id"]: o for o in s["objects"]}
    seen = set()
    bound = set()
    unique = set()
    for f in s.get("native_features", []):
        i = f.get("id", "")
        kind = f.get("kind")
        if (
            not re.fullmatch(r"NF_[A-Za-z0-9_]{1,35}", i)
            or i in seen
            or kind not in ("minimap", "start_barrier")
        ):
            raise ValueError("原生功能物件ID／種類重複或不合法")
        seen.add(i)
        if type(f.get("enabled")) is not bool:
            raise ValueError(i + " enabled須為布林值")
        for n in f.get("position", []) + [f.get("rotation", 0), f.get("scale", 1)]:
            if type(n) not in (int, float) or not math.isfinite(n) or abs(n) > 100000:
                raise ValueError(i + " 座標／比例須為有限數值")
        if len(f.get("position", [])) != 3 or not 0.05 <= f.get("scale", 1) <= 4:
            raise ValueError(i + " 比例須為0.05～4")
        if kind == "start_barrier" and (f.get("scale", 1) != 1 or f.get("rotation", 0) % 90):
            raise ValueError("原生重生牆不可任意縮放；旋轉限90度，避免把實體殼改薄")
        for key in ("red_offset", "blue_offset"):
            if key in f and (
                len(f[key]) != 3
                or any(
                    type(v) not in (int, float) or not math.isfinite(v) or abs(v) > 100000
                    for v in f[key]
                )
            ):
                raise ValueError("基地位移須為三個有限座標")
        if kind in ("spawn_aura", "team_marker") and f.get("team") not in ("red", "blue"):
            raise ValueError("隊伍須為紅或藍；原生光圈不能只換顏色旗標")
        token = (kind, f.get("team")) if kind == "spawn_aura" else (kind, None)
        if kind in ("start_barrier", "spawn_aura", "minimap"):
            if token in unique:
                raise ValueError("原生控制名稱／投影重複")
            unique.add(token)
        for i in f.get("bindings", []):
            if i in bound or i not in rows:
                raise ValueError("功能子物件遺失或被兩個控制器共用：" + i)
            bound.add(i)
        if kind == "start_barrier" and len(f.get("bindings", [])) != 8:
            raise ValueError("重生牆須保留已驗證來源的完整8件")
        if (
            kind in ("spawn_aura", "team_marker", "water_surface")
            and len(f.get("bindings", [])) != 1
        ):
            raise ValueError("原生渲染功能須保留單一邏輯資產綁定")
        if kind == "minimap":
            b = floor_bounds(s) if f.get("follow_floor") else f.get("bounds", [])
            if (
                len(b) != 4
                or any(
                    type(x) not in (int, float) or not math.isfinite(x) or abs(x) > 100000
                    for x in b
                )
                or b[0] >= b[2]
                or b[1] >= b[3]
            ):
                raise ValueError("大小地圖範圍須為有限且遞增的X/Z邊界")
    if strict:
        lib.asset.cache_clear()
        lib.register_scene_assets(s)
        for f in s.get("native_features", []):
            if f["kind"] != "start_barrier" or not f.get("enabled"):
                continue
            for i in f["bindings"]:
                o = rows[i]
                a = lib.asset(o["asset_id"])
                name = a.get("source", {}).get("mesh", "")
                if name not in ("ani_teamready03", "ani_teamready05"):
                    continue
                team = "red" if f["base_transforms"][i]["position"][0] < 0 else "blue"
                angle = -math.radians(o.get("rotation", 0))
                c = math.cos(angle)
                q = math.sin(angle)
                for spawn in (
                    p for p in s["objects"] if p.get("prefab") == "spawn" and p.get("team") == team
                ):
                    dx = spawn["position"][0] - o["position"][0]
                    dz = spawn["position"][2] - o["position"][2]
                    x = dx * c + dz * q
                    z = -dx * q + dz * c
                    if abs(x) > o["size"][0] / 2 - 18 or abs(z) > o["size"][2] / 2 - 18:
                        raise ValueError(
                            "出生點 "
                            + spawn["id"]
                            + " 與本隊重生牆脫鉤／距邊不足18；請同步調整基地或出生點。這是離線保守檢查，不是710膠囊實測。"
                        )
        old = s.get("native_feature_state", {}).get("lightmap_signatures", {})
        current = _signature(s)
        if current and "__scene__" not in old:
            approved = []
            if current.get("__scene__") not in approved:
                raise ValueError(
                    "此舊工程沒有整場景烘焙簽章，無法排除新增／移動遮蔽物；請明確清除烘焙或重新烘焙，不能默認光照仍有效。"
                )
        changed = [i for i, h in old.items() if i in current and current[i] != h]
        if changed:
            raise ValueError(
                "烘焙已過期，請重烘焙或在原生面板清除烘焙後再導出：" + ",".join(changed[:8])
            )
    return dict(
        features=len(seen), profile="710", runtime_verified=False, water_regression_pending=True
    )


def compiled(scene):
    s = migrate(scene)
    synchronize(s)
    validate(s, strict=True)
    disabled = {i for f in s["native_features"] if not f["enabled"] for i in f.get("bindings", [])}
    s["objects"] = [o for o in s["objects"] if o["id"] not in disabled]
    s["native_features"] = [f for f in s["native_features"] if f["enabled"]]
    if not any(o.get("runtime_role") == "native_team_start_boundary" for o in s["objects"]):
        s.pop("start_barrier_profile", None)
    return s


def export(scene, out, map_id, key, base):
    import native_environment_pipeline, native_effects_pipeline

    output = Path(out)
    if output.exists():
        raise FileExistsError("輸出已存在，拒絕覆寫；請選新的隔離輸出：" + str(output))
    with _LOCK:
        s = compiled(scene)
        pipeline = native_effects_pipeline.wrap(native_environment_pipeline.wrap(base))
        stage = output.with_name(output.name + ".pending-" + uuid.uuid4().hex[:8])
        try:
            r = pipeline(s, stage, map_id, key)
            validate_output(stage, r["key"], s)
            os.replace(stage, output)
        except Exception as ex:
            if stage.exists():
                (stage / "EXPORT-INCOMPLETE.json").write_text(
                    json.dumps(
                        dict(complete=False, error=str(ex), native_gameplay_verified=False),
                        ensure_ascii=False,
                    ),
                    "utf-8",
                )
            raise
        r["paths"] = {k: output / Path(v).relative_to(stage) for k, v in r["paths"].items()}
        r["output"] = str(output)
        report = dict(
            schema="NativeFeatures.ExportEvidence.v1",
            profile="710",
            feature_objects=s["native_features"],
            disabled_features=[
                f["id"] for f in scene.get("native_features", []) if not f.get("enabled", True)
            ],
            source_manifest={"scope": "Embedded meshes only"},
            native_gameplay_verified=False,
            render_and_collision_are_separate=True,
            engine_version="0.1.6.0",
            export_complete=True,
        )
        import engine as e

        cleanup = output / "static-export-cleanup.json"
        if cleanup.exists():
            notes = json.loads(cleanup.read_bytes())
            notes.update(
                scope="ordinary static meshes only; native functional animations compiled separately",
                functional_animations_preserved=True,
                native_gameplay_verified=False,
            )
            e.save_json(cleanup, notes)
        (output / "native-feature-evidence.json").write_text(
            json.dumps(report, ensure_ascii=False, indent=2), "utf-8"
        )
        return r


def validate_output(root, key, s):
    import x_native

    docs = {}
    records = {}
    for layer, suffix in [("track", ".wb"), ("track_ani", ".wb"), ("Skydome", ".WB")]:
        folder = Path(root) / "Maps" / key
        raw = (folder / (layer + suffix)).read_bytes()
        doc = wb.decode(raw)
        if wb.encode(doc) != raw:
            raise ValueError("原生WB回環失敗")
        x = x_native.Document((folder / (layer + ".x")).read_bytes())
        rs = {wb.display(r["name_hex"]): r for r in doc["records"] if r["kind"] == 0}
        if x.duplicates or set(rs) != set(x.meshes):
            raise ValueError("X/WB網格、材質或名稱配對不一致：" + layer)
        docs[layer] = x
        records[layer] = rs
        if layer == "track_ani":
            frames = [f for f in x.blocks if f["kind"] == "Frame"]
            roots = [
                f["name"]
                for f in frames
                if not any(g["start"] < f["start"] < g["end"] for g in frames)
            ]
            if roots != ["Frame_World"]:
                raise ValueError("動畫層必須只有一個 Frame_World 根節點；多根節點在710水站載入失敗")
    cfg = s.get("metadata", {}).get("native_spawn_water_fix", {})
    for b in cfg.get("spawn_auras", []):
        for n in b["native_names"]:
            for layer in ["track", "track_ani"]:
                if n not in records[layer] or "<readyMarker" not in wb.display(
                    records[layer][n]["surface_property_hex"]
                ):
                    raise ValueError("出生光圈缺少原生層／readyMarker")
        if not any(t == (1, "AnimationSet") for t in docs["track_ani"].tx):
            raise ValueError("出生光圈模型動畫缺失")
    for b in cfg.get("water_bindings", []):
        n = b["native_output_name"]
        for layer in ["track", "track_ani"]:
            if n not in records[layer] or not any(
                c["count"] for c in records[layer][n]["materials"][0]["animation"]["channels"]
            ):
                raise ValueError("水面靜態／動畫配對或UV動畫缺失")
    walls = {f"ani_teamready0{i}" for i in range(8)}
    if any(o.get("runtime_role") == "native_team_start_boundary" for o in s["objects"]):
        if not all(walls <= set(records[x]) for x in ["track", "track_ani"]):
            raise ValueError("重生牆原生繪製層缺件")
    return True
