"""Regenerate the two-anchor test court. Run on a new Blender --factory-startup --background only."""

import sys
from pathlib import Path

import bpy

p = Path(sys.argv[sys.argv.index("--") + 1])
if not bpy.app.background or p.exists():
    raise ValueError("Use a fresh path / Blender background only.")
bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
sc.name = "练习场"
sc["bf_title"] = "港湾练习场"


def rgb(col):
    return [((int(col[i : i + 2], 16) / 255 + 0.055) / 1.055) ** 2.4 for i in (0, 2, 4)] + [1]


def box(name, loc, size, col, role):
    bpy.ops.mesh.primitive_cube_add(size=1, location=loc)
    o = bpy.context.object
    o.name = name
    o.dimensions = size
    o["bf_role"] = role
    m = bpy.data.materials.get(col) or bpy.data.materials.new(col)
    m.diffuse_color = rgb(col)
    o.data.materials.append(m)
    return o


box("floor__court", (0, 0, -2), (360, 180, 4), "C2AE8F", "floor")
box("floor__strip", (0, 0, 0.05), (260, 56, 0.10), "A2B8B2", "floor")
for side in [-1, 1]:
    team = "red" if side < 0 else "blue"
    color = "C1483F" if side < 0 else "3477A0"
    box("end_" + team, (side * 178, 0, 26), (4, 180, 52), "355162", "border")
    box("side_" + team, (0, side * 88, 26), (352, 4, 52), "436E74", "border")
    box("cover__" + team, (side * 51, side * 30, 7.75), (8, 41, 15.5), color, "cover")
    box("awning_" + team, (side * 9, side * 80, 24), (38, 6, 5), "DA9D35", "art")
    # Deliberately dense display lanterns: a safe target to try simplification on.
    bpy.ops.mesh.primitive_uv_sphere_add(
        segments=80, ring_count=56, radius=8, location=(side * 9, side * 80, 37)
    )
    lamp = bpy.context.object
    lamp.name = "art__lantern_" + team
    lamp["标题"] = "红灯笼" if side < 0 else "蓝灯笼"
    lamp["bf_role"] = "art"
    lamp.data.materials.append(bpy.data.materials[color])
    box("pole_" + team, (side * 9, side * 80, 28), (2, 2, 4), "DA9D35", "art")
    for sign in (-1, 1):
        box(
            f"spawn_side_{team}_{sign}",
            (side * 124, sign * 62, 26),
            (6, 48, 52),
            "476673",
            "border",
        )
    for i, (base, height) in enumerate(((0, 8), (8, 14), (22, 10), (32, 20))):
        o = box(
            f"door_{team}_main_{i}",
            (side * 124, 0, base + height / 2),
            (6 if i == 3 else 3, 76, height),
            color if i == 1 else "F2BF58",
            "cap" if i == 3 else "gate",
        )
        if i == 3:
            o.display_type = "WIRE"
            o.hide_render = True
    bpy.ops.object.empty_add(type="ARROWS", location=(side * 148, 0, 20))
    o = bpy.context.object
    o.name = "spawn_" + team + "_1"
    o["team"] = team
    o["game_yaw"] = -90 * side
    o.empty_display_size = 12
box("cover__center", (0, 0, 6.1), (12, 34, 12), "D39A47", "cover")
bpy.ops.object.select_all(action="DESELECT")
for s in bpy.data.screens:
    for a in s.areas:
        if a.type == "VIEW_3D":
            a.spaces.active.clip_end = 5000
            a.spaces.active.region_3d.view_distance = 375
            a.spaces.active.shading.color_type = "MATERIAL"
bpy.context.preferences.filepaths.save_version = 0
bpy.ops.wm.save_as_mainfile(filepath=str(p.resolve()), compress=False, check_existing=True)
