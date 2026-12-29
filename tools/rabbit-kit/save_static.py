"""Regenerate a static, packed Blender model in a separate background process."""

from pathlib import Path
from collections import Counter
import json
import sys

import bpy
import numpy as np

HIDDEN = {"cap", "contact", "limit", "volume"}


def reconstruct(meta, folder, dest):
    if not bpy.app.background or dest.exists() or bpy.data.filepath:
        raise ValueError("只允许独立后台 Blender 写入新文件")
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    data = json.loads((meta / "snapshot.json").read_bytes())
    sc.name = data["title"]
    sc["bf_title"] = data["title"]
    sc["rabbit_note"] = "静态模型副本。原工程的修改器、动画和节点树不在此文件中。"
    images = {}
    mats = {}

    def material(part):
        key = part["texture"]
        role = part["role"]
        mk = (key, role, part["glow"])
        if mk in mats:
            return mats[mk]
        if key not in images:
            image = bpy.data.images.load(
                str(folder / "textures" / (key + ".png")), check_existing=True
            )
            image.pack()
            image.filepath_raw = "//textures/" + key + ".png"
            for part_file in image.packed_files:
                part_file.filepath = image.filepath_raw
            images[key] = image
        mat = bpy.data.materials.new(role + "_" + key)
        mat["collision"] = role
        mat["illumination"] = 1.0 if part["glow"] else 0.0
        mat.use_nodes = True
        shader = next(n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
        sampler = mat.node_tree.nodes.new("ShaderNodeTexImage")
        sampler.location = (-320, 300)
        sampler.image = images[key]
        mat.node_tree.links.new(sampler.outputs["Color"], shader.inputs["Base Color"])
        mat.node_tree.links.new(sampler.outputs["Alpha"], shader.inputs["Alpha"])
        mats[mk] = mat
        return mat

    total = 0
    lo = np.full(3, np.inf)
    hi = -lo
    for uid, obj in data["objects"].items():
        mesh = bpy.data.meshes.new(uid)
        vertices = []
        faces = []
        uv = []
        slots = []
        base = 0
        slot_map = {}
        for part in obj["parts"]:
            tri = np.load(meta / part["mesh"], allow_pickle=False)
            if (
                tri.dtype != np.dtype("<f4")
                or tri.shape[1:] != (3, 5)
                or not np.isfinite(tri).all()
            ):
                raise ValueError(uid + " 非法网格")
            xyz, inds = np.unique(tri[:, :, :3].reshape(-1, 3), axis=0, return_inverse=True)
            lo = np.minimum(lo, xyz.min(axis=0))
            hi = np.maximum(hi, xyz.max(axis=0))
            vertices.append(xyz)
            faces.append(inds.ravel().astype(np.int32) + base)
            uv.append(tri[:, :, 3:].reshape(-1, 2))
            base += len(xyz)
            m = material(part)
            if m.name not in slot_map:
                slot_map[m.name] = len(mesh.materials)
                mesh.materials.append(m)
            slots.append(np.full(len(tri), slot_map[m.name], dtype=np.int32))
        v = np.concatenate(vertices)
        f = np.concatenate(faces)
        count = len(f) // 3
        mesh.vertices.add(len(v))
        mesh.vertices.foreach_set("co", v.ravel())
        mesh.loops.add(len(f))
        mesh.loops.foreach_set("vertex_index", f)
        mesh.polygons.add(count)
        mesh.polygons.foreach_set("loop_start", np.arange(0, len(f), 3, dtype=np.int32))
        mesh.polygons.foreach_set("material_index", np.concatenate(slots))
        mesh.update(calc_edges=True)
        if mesh.validate(verbose=False) or len(mesh.polygons) != count:
            raise ValueError(uid + " Blender 回读拓扑不一致，不写副本")
        mesh.uv_layers.new(name="UVMap").data.foreach_set("uv", np.concatenate(uv).ravel())
        ob = bpy.data.objects.new(uid, mesh)
        sc.collection.objects.link(ob)
        ob["id"] = uid
        ob["标题"] = obj["name"]
        ob.name = obj["name"] if not uid.startswith("door_") else uid
        if all(p["role"] in HIDDEN for p in obj["parts"]):
            ob.display_type = "WIRE"
            ob.hide_render = True
        total += count

    seq = Counter()
    for team, (x, z, y), yaw in data["spawn"]:
        seq[team] += 1
        o = bpy.data.objects.new("spawn_" + team + "_" + str(seq[team]), None)
        o.empty_display_type = "ARROWS"
        o.empty_display_size = 10
        o["team"] = team
        o["game_yaw"] = yaw
        o.location = (x, y, z)
        sc.collection.objects.link(o)
    span = max(1.0, float(np.max(hi - lo)))
    for screen in bpy.data.screens:
        for area in screen.areas:
            if area.type == "VIEW_3D":
                view = area.spaces.active
                view.clip_end = max(5000, span * 10)
                view.region_3d.view_distance = span * 1.2
                view.region_3d.view_location = tuple((hi + lo) / 2)
                view.shading.color_type = "TEXTURE"
    bpy.context.preferences.filepaths.save_version = 0
    if "FINISHED" not in bpy.ops.wm.save_as_mainfile(
        filepath=str(dest), compress=True, check_existing=True, relative_remap=False
    ):
        raise ValueError("未能写入 Blender 副本")
    print("RABBIT_STATIC:", total, "triangles", len(images), "packed images")


if __name__ == "__main__":
    reconstruct(*map(Path, sys.argv[sys.argv.index("--") + 1 :]))
