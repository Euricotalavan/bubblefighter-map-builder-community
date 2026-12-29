from pathlib import Path
import struct
import engine as e, wb_codec as wb, x_native


def numbers(doc, b):
    return doc.prefix(b)[0]


def insert_declarations(raw, definitions):
    """Native loader-safe global Material declarations before any model block."""
    assert raw[8:12] == b"bin "
    p = 16
    depth = 0
    previous = None
    while p < len(raw):
        start = p
        typ = struct.unpack_from("<H", raw, p)[0]
        p += 2
        value = None
        if typ in (1, 2):
            n = struct.unpack_from("<I", raw, p)[0]
            p += 4
            value = raw[p : p + n].decode("ascii")
            p += n
        elif typ == 3:
            p += 4
        elif typ == 5:
            p += 16
        elif typ in (6, 7):
            n = struct.unpack_from("<I", raw, p)[0]
            p += 4 + n * 4
        elif typ == 10:
            depth += 1
        elif typ == 11:
            depth -= 1
        if typ == 1 and value in ("Mesh", "Frame") and depth == 0 and previous != 31:
            return raw[:start] + b"".join(definitions) + raw[start:]
        previous = typ
    raise ValueError("No model boundary for native material declarations")


def insert_mesh_record(doc, rec):
    cut = next((i for i, r in enumerate(doc["records"]) if r["kind"] != 0), len(doc["records"]))
    doc["records"].insert(cut, rec)


def append_world_children(raw, children):
    """Keep one native Frame_World root, not D3DX's synthetic multi-root wrapper.

    710 map201 A/B: identical mesh/material/animation bytes fail loading with five
    roots and enter the map with these four new groups parented to identity World.
    Preserve all existing bytes and insert only before World's closing token.
    """
    if raw[8:16] != b"bin 0032":
        raise ValueError("Native animation assembly requires binary32 X")
    doc = x_native.Document(raw)
    frames = [f for f in doc.blocks if f["kind"] == "Frame"]
    roots = [f for f in frames if not any(g["start"] < f["start"] < g["end"] for g in frames)]
    if len(roots) != 1 or roots[0]["name"] != "Frame_World":
        raise ValueError("動畫層必須只有一個 Frame_World 根節點")
    world = roots[0]
    matrix = doc.child(world, "FrameTransformMatrix")
    if not matrix or numbers(doc, matrix) != [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1]:
        raise ValueError("Frame_World 非單位矩陣，拒絕猜測世界座標")
    p = 16
    index = 0
    while p < len(raw):
        start = p
        typ = struct.unpack_from("<H", raw, p)[0]
        p += 2
        if index == world["end"]:
            if typ != 11:
                raise ValueError("Frame_World closing token mismatch")
            return raw[:start] + children + raw[start:]
        if typ in (1, 2):
            n = struct.unpack_from("<I", raw, p)[0]
            p += 4 + n
        elif typ == 3:
            p += 4
        elif typ == 5:
            p += 16
        elif typ in (6, 7):
            n = struct.unpack_from("<I", raw, p)[0]
            p += 4 + n * 4
        index += 1
    raise ValueError("Frame_World closing boundary missing")


def ensure_animation_layer(out, result):
    folder = Path(out) / "Maps" / result["key"]
    xp = folder / "track_ani.x"
    wp = folder / "track_ani.wb"
    if not xp.exists():
        matrix = [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1]
        xp.write_bytes(
            e.header()
            + e.block("Frame", e.block("FrameTransformMatrix", e.floats(matrix)), "Frame_World")
        )
    if not wp.exists():
        doc = wb.decode((folder / "track.wb").read_bytes())
        doc["records"] = []
        wp.write_bytes(wb.encode(doc))
    result["paths"][f"Maps/{result['key']}/track_ani.x"] = xp
    result["paths"][f"Maps/{result['key']}/track_ani.wb"] = wp


def wrap(previous):
    def export(scene, out, map_id, key):
        result = previous(scene, out, map_id, key)
        ensure_animation_layer(out, result)
        return result

    return export
