"""Runs inside a disposable, isolated Blender instance from smoke.py."""

import json
import sys
from pathlib import Path

import bpy

archive, work = map(Path, sys.argv[sys.argv.index("--") + 1 :])
assert bpy.app.background
assert Path(bpy.utils.user_resource("SCRIPTS")).resolve().is_relative_to(work)
assert Path(bpy.utils.user_resource("CONFIG")).resolve().is_relative_to(work)
assert bpy.ops.preferences.addon_install(filepath=str(archive), overwrite=False) == {"FINISHED"}
if "RabbitBridge" not in bpy.context.preferences.addons:
    assert bpy.ops.preferences.addon_enable(module="RabbitBridge") == {"FINISHED"}

import RabbitBridge as rb

assert rb.HERE.resolve().is_relative_to(work)
ops = bpy.ops.rabbit_bridge
sample = work / "我的练习场.blend"
assert ops.copy_example(filepath=str(sample)) == {"FINISHED"}
assert sample.read_bytes() == (rb.HERE / "Starter.blend").read_bytes()
try:
    ops.copy_example(filepath=str(sample))
except RuntimeError:
    pass
assert sample.read_bytes() == (rb.HERE / "Starter.blend").read_bytes()
assert bpy.ops.wm.open_mainfile(filepath=str(sample), use_scripts=False) == {"FINISHED"}
wm = bpy.context.window_manager
opt = wm.rabbit_bridge
opt.dest = str(work / "测试 输出")
bpy.context.preferences.filepaths.save_version = 0
assert bpy.ops.wm.save_as_mainfile(filepath=str(sample)) == {"FINISHED"}
assert bpy.data.is_saved and Path(bpy.data.filepath) == sample
assert ops.export() == {"FINISHED"}
assert rb._running is not None
rb._running[0].wait(timeout=240)
rb.finish(wm)
assert wm.rabbit_last, wm.rabbit_status
folder = Path(wm.rabbit_last)
print("ADDON_OUTPUT", folder, wm.rabbit_status)
report = json.loads((folder / "report.json").read_bytes())
assert report["mode"] == "blend" and report["triangle_count"] == 276
assert report["gates"]["visible"] == 6 and report["gates"]["invisible"] == 2
assert report["spawns"] == {"red": 1, "blue": 1}
assert report["mesh_objects"] == 23 and report["native_files"] == 45
assert report["x_wb_checked"] and report["dds_checked"]
assert not any(report[k] for k in ("packed", "installed", "game_tested", "server_tested"))
assert not (folder / "Packed").exists()
(work / "result.txt").write_text(str(folder), encoding="utf8")
if bpy.app.timers.is_registered(rb.poll):
    bpy.app.timers.unregister(rb.poll)

# Use an actual changed Blender scene, not a pre-built project, for the edit check.
sc = bpy.context.scene
center = sc.objects["cover__center"]
center.location.y += 7
center.scale.x = -center.scale.x
bpy.context.preferences.filepaths.save_version = 0


def save(name):
    assert bpy.ops.wm.save_as_mainfile(filepath=str(work / (name + ".blend"))) == {"FINISHED"}


save("moved")
bpy.ops.object.select_all(action="DESELECT")
center.select_set(True)
bpy.context.view_layer.objects.active = center
opt.role = "art"
assert ops.assign() == {"FINISHED"} and center["bf_role"] == "art"
opt.role = "cover"
assert ops.assign() == {"FINISHED"} and center["bf_role"] == "cover"
sc.cursor.location = (85, 0, 0)
opt.team = "blue"
assert ops.spawn() == {"FINISHED"}
assert bpy.context.object["team"] == "blue" and bpy.context.object.location.z == 20
sc.cursor.location = (70, 40, 0)
opt.axis = "Y"
opt.width = 42
assert ops.gate() == {"FINISHED"}
bpy.context.view_layer.update()
gate = bpy.context.object
assert gate.name.startswith("Group_door_blue_") and len(gate.children) == 4
assert sorted(x["bf_role"] for x in gate.children) == ["cap", "gate", "gate", "gate"]
assert all(abs(o.dimensions.x - 42) < 0.001 for o in gate.children)
save("new-gate")
bpy.data.objects.remove(next(x for x in gate.children if x["bf_role"] == "cap"), do_unlink=True)
save("broken-gate")
bpy.data.objects.remove(sc.objects["spawn_red_1"], do_unlink=True)
save("missing-red")
# A tiny, independently modelled scene without special exit markers.
for obj in list(sc.objects):
    bpy.data.objects.remove(obj, do_unlink=True)
bpy.ops.mesh.primitive_plane_add(size=200, location=(0, 0, 0))
surface = bpy.context.object
surface.name = "练习地面"
opt.role = "floor"
assert ops.assign() == {"FINISHED"}
for team, x in (("red", -60), ("blue", 60)):
    sc.cursor.location = (x, 0, 0)
    opt.team = team
    assert ops.spawn() == {"FINISHED"}
save("simple")
assert bpy.ops.preferences.addon_disable(module="RabbitBridge") == {"FINISHED"}
assert not hasattr(wm, "rabbit_bridge")
print("ADDON_INSTALL_EXPORT_DISABLE_OK")
