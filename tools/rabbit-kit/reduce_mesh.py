"""UV-aware per-surface simplification. Only positions, UVs and indices enter the local library."""

import ctypes as ct
from io import BytesIO
from functools import lru_cache
from pathlib import Path

import numpy as np
from PIL import Image


@lru_cache(1)
def function():
    dll = Path(__file__).resolve().parent / "lib/mesh-reduce.dll"
    if not dll.is_file():
        raise RuntimeError(
            "缺少减面库 lib/mesh-reduce.dll。请用完整便携版，或把 enabled 改为 false。"
        )
    fn = ct.CDLL(str(dll)).meshopt_simplifyWithAttributes
    p = ct.c_void_p
    size = ct.c_size_t
    fn.argtypes = [
        p,
        p,
        size,
        p,
        size,
        size,
        p,
        size,
        p,
        size,
        p,
        size,
        ct.c_float,
        ct.c_uint,
        ct.POINTER(ct.c_float),
    ]
    fn.restype = size
    return fn


def area(tris):
    vs = tris[:, :, :3].astype(np.float64)
    return np.linalg.norm(np.cross(vs[:, 1] - vs[:, 0], vs[:, 2] - vs[:, 0]), axis=1)


def swatches(tris, paint):
    """Prove each UV rectangle is a single color, including two texels of padding.

    Box-built models often have a fresh UV island for every face on a flat palette.
    Group only identical RGBA values; never infer a palette from its filename.
    """
    if paint is None or max(paint["size"]) > 2048:
        return None
    w, h = paint["size"]
    uv = tris[:, :, 3:]
    if uv.min() < 0 or uv.max() > 1:
        return None
    determinant = uv_area(tris)
    if np.any(determinant < 1e-10):
        return None
    if "_pixels" not in paint:
        with Image.open(BytesIO(paint["png"])) as im:
            paint["_pixels"] = np.asarray(im.convert("RGBA"))[::-1].copy()
    pixels = paint["_pixels"]
    if max(w, h) <= 32 and np.all(pixels == pixels[0, 0]):
        return np.zeros(len(tris), dtype=np.int32), uv[:1].copy()
    bounds = np.floor(np.concatenate([uv.min(1), uv.max(1)], 1) * [w, h, w, h]).astype(np.int32)
    if (
        np.any(bounds[:, 0:2] < 2)
        or np.any(bounds[:, 2:] >= [w - 2, h - 2])
        or np.max(bounds[:, 2:] - bounds[:, :2]) > 80
    ):
        return None
    unique, inv = np.unique(bounds, axis=0, return_inverse=True)
    if len(unique) > 8192:
        return None
    rgba = []
    for x, y, X, Y in unique:
        tile = pixels[y - 2 : Y + 3, x - 2 : X + 3]
        if not np.all(tile == tile[0, 0]):
            return None
        rgba.append(tile[0, 0])
    _, starts, colors = np.unique(
        np.array(rgba)[inv.ravel()], axis=0, return_index=True, return_inverse=True
    )
    return colors.ravel(), uv[starts].copy()


def uv_area(t):
    a = t[:, 1, 3:] - t[:, 0, 3:]
    b = t[:, 2, 3:] - t[:, 0, 3:]
    return np.abs(a[:, 0] * b[:, 1] - b[:, 0] * a[:, 1])


def components(vertex_positions, indices):
    """Find connected pieces in position space, not split UV space."""
    # Vertices have already been sorted by XYZ and then UV.
    change = np.any(vertex_positions[1:, :3] != vertex_positions[:-1, :3], axis=1)
    welded = np.cumsum(np.r_[False, change], dtype=np.int32)
    faces = welded[indices].reshape(-1, 3)
    link = np.arange(int(welded[-1]) + 1, dtype=np.int32)
    for _ in range(64):
        owners = link[faces]
        low = owners.min(axis=1)
        if np.all(owners == low[:, None]):
            break
        for j in range(3):
            np.minimum.at(link, owners[:, j], low)
        link = link[link]
    else:
        raise ValueError("网格过于复杂，请分件后再简化")
    _, labels = np.unique(link[welded], return_inverse=True)
    return labels.ravel(), welded


def audit(old, new, ids, welded, original, changed, error):
    """Return failures per connected piece. Never sacrifice a whole piece to meet a budget."""
    before = ids[original[:, 0]]
    after = ids[changed[:, 0]]
    count = int(before.max()) + 1
    masks = {}

    def mask(reason, selection):
        bad = np.zeros(count, dtype=bool)
        bad[after[selection]] = True
        masks[reason] = bad

    prior = area(old)
    now = area(new)
    mask("area", now < 1e-6)
    ratio = np.bincount(after, weights=now, minlength=count) / np.bincount(
        before, weights=prior, minlength=count
    )
    masks["area"] |= (ratio < 0.95) | (ratio > 1.05)
    mask("uv", uv_area(new) < 1e-10)
    keys = np.sort(welded[changed], axis=1)
    order = np.lexsort(keys.T)
    mask("duplicate", order[1:][np.all(np.diff(keys[order], axis=0) == 0, axis=1)])

    def extent(t, labels):
        lo = np.full((count, 3), np.inf)
        hi = -lo
        np.minimum.at(lo, labels, t[:, :, :3].min(1))
        np.maximum.at(hi, labels, t[:, :, :3].max(1))
        return lo, hi

    lo, hi = extent(old, before)
    a, b = extent(new, after)
    limit = np.minimum(2 * error, np.maximum(0.002, 0.01 * (hi - lo).max(1))) + 0.0001
    masks["bounds"] = (np.abs(lo - a).max(1) > limit) | (np.abs(hi - b).max(1) > limit)
    bad = np.logical_or.reduce(list(masks.values()))
    kept = np.bincount(after, minlength=count) >= np.bincount(before, minlength=count)
    if np.all(kept | bad):
        for reason in ("duplicate", "uv", "area", "bounds"):
            if np.any(masks[reason]):
                return old, "fallback:" + reason
        return old, "limit"
    if np.any(bad | kept):
        retain = bad | kept
        new = np.concatenate([new[~retain[after]], old[retain[before]]])
    return new, "partial" if np.any(bad) else "reduced"


def shrink(tris, ratio, error, uv_weight, mode="balanced", paint=None):
    """Simplify only labeled decoration. Keep open borders and validate each island."""
    target = max(4, round(len(tris) * ratio))
    if target >= len(tris) or error <= 0:
        return tris, 0.0, "keep"
    flat = swatches(tris, paint) if mode != "strict" else None
    xyzuv = np.ascontiguousarray(tris.reshape(-1, 5), dtype=np.float32)
    if flat is not None:
        colors, patches = flat
        xyzuv = xyzuv.copy()
        xyzuv[:, 3] = np.repeat(colors, 3)
        xyzuv[:, 4] = 0
    unique, inv = np.unique(xyzuv, axis=0, return_inverse=True)
    verts = np.ascontiguousarray(unique, dtype=np.float32)
    indices = np.ascontiguousarray(inv.ravel(), dtype=np.uint32)
    locks = np.zeros(len(verts), dtype=np.uint8)
    ids, welded = components(verts, indices)
    # Anchor the six coordinate extremes of each piece before downsampling.
    count_v = int(ids.max()) + 1
    first = np.arange(len(verts), dtype=np.int32)
    for n in range(3):
        for sign in (-1, 1):
            vals = sign * verts[:, n]
            extremes = np.full(count_v, -np.inf, dtype=np.float32)
            np.maximum.at(extremes, ids, vals)
            chosen = np.full(count_v, len(verts), dtype=np.int32)
            valid = vals == extremes[ids]
            np.minimum.at(chosen, ids[valid], first[valid])
            locks[chosen] = 1
    if flat is not None:
        # A position with two colors is a hard transition; never collapse it across patches.
        shared = np.all(verts[1:, :3] == verts[:-1, :3], axis=1)
        locks[1:] |= shared
        locks[:-1] |= shared
    result = np.empty_like(indices)
    weights = np.array([uv_weight, uv_weight], dtype=np.float32)
    if not (
        verts.shape[1] == 5
        and len(indices) == len(tris) * 3
        and verts.strides == (20, 4)
        and int(indices.max()) < len(verts)
        and np.isfinite(verts).all()
        and np.isfinite(weights).all()
    ):
        raise ValueError("输入顶点或 UV 不合法")
    measured = ct.c_float()
    # v0.25 LockBorder=1, ErrorAbsolute=4, Regularize=16. No permissive seam collapse.
    options = {"strict": 21, "balanced": 21, "light": 5}[mode]
    count = function()(
        result.ctypes.data,
        indices.ctypes.data,
        indices.size,
        verts.ctypes.data,
        len(verts),
        20,
        verts.ctypes.data + 12,
        20,
        weights.ctypes.data,
        2,
        locks.ctypes.data,
        3 * target,
        error,
        options,
        ct.byref(measured),
    )
    if count >= indices.size:
        return tris, 0.0, "limit"
    if not 12 <= count <= indices.size or count % 3 or int(result[:count].max()) >= len(verts):
        return tris, 0.0, "fallback:indices"
    final = result[:count].reshape(-1, 3)
    x = verts[final]
    if flat is not None:
        if not np.all(x[:, :, 3] == x[:, 0:1, 3]):
            return tris, 0.0, "fallback:palette"
        x[:, :, 3:] = patches[x[:, 0, 3].astype(np.int32)]
    if not np.isfinite(measured.value) or measured.value > error + 1.0e-5:
        return tris, 0.0, "fallback:error"
    checked, state = audit(tris, x, ids, welded, indices.reshape(-1, 3), final, error)
    return checked, float(measured.value), state
