"""Caches live only for one file in a new Blender process. Never cache across edits."""

import numpy as np


def install():
    import engine
    import native_library as lib
    import native_minimap as nm

    # Assets are content-bound to a particular embedded blob, and immutable in this process.
    # Cache world transforms across preflight, lightmap validation, compiler and minimaps.
    original = lib.parts
    memo = {}

    def parts(obj):
        key = (obj["asset_id"], tuple(obj["position"]), tuple(obj["size"]), obj.get("rotation", 0))
        if key not in memo:
            memo[key] = original(obj)
        return memo[key]

    lib.parts = parts
    # Prune only triangles whose XZ bounding rectangle excludes this sample, then
    # use the exact original barycentric algorithm (including winding/ceiling tolerances).
    surface = engine.surface_y
    ranges = {}

    def query(geoms, x, z, ceiling=None):
        hits = []
        for label, vs, fs in geoms:
            token = (id(vs), id(fs))
            if token not in ranges:
                tri = np.asarray(vs, dtype=np.float64)[np.asarray(fs, dtype=np.int32)]
                low, high = tri.min(axis=1), tri.max(axis=1)
                pad = (high - low) * 3e-7 + 1e-7
                ranges[token] = (low - pad, high + pad)
            lo, hi = ranges[token]
            indices = np.flatnonzero(
                (lo[:, 0] <= x) & (x <= hi[:, 0]) & (lo[:, 2] <= z) & (z <= hi[:, 2])
            )
            if len(indices):
                hits.append((label, vs, [fs[i] for i in indices]))
        return surface(hits, x, z, ceiling)

    engine.surface_y = query
    # Previews are re-used for Single only, never across a scene boundary.
    tactical = nm.tactical
    last = {}

    def draw(scene, size, *args, **kw):
        token = (id(scene), tuple(size), args, tuple(sorted(kw.items())))
        if token not in last:
            last[token] = (scene, tactical(scene, size, *args, **kw))
        return last[token][1].copy()

    nm.tactical = draw
