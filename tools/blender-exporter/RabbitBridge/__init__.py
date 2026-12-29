"""Rabbit Bridge: Blender tools for original maps. Hand off compilation to a clean background process."""

bl_info = {
    "name": "泡泡地图 · Rabbit Bridge",
    "author": "Map Builder Community",
    "version": (1, 0, 0),
    "blender": (4, 3, 0),
    "location": "3D 视图 > N > 泡泡地图",
    "description": "Blender 转可编辑工程和原生资源；不操作游戏客户端",
    "category": "Import-Export",
}
import json
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime
from pathlib import Path

import bpy
from bpy.props import (
    EnumProperty,
    FloatProperty,
    IntProperty,
    PointerProperty,
    StringProperty,
)

ROLES = [
    ("floor", "地板", "实体地面"),
    ("ramp", "斜坡", "实体坡面"),
    ("cover", "掩体", "贴墙候选，需实机确认"),
    ("border", "实体墙", "不可贴墙的边界或普通墙"),
    ("art", "装饰", "不参与角色和子弹碰撞"),
    ("limit", "空气墙", "只挡人，不显示"),
    ("volume", "隐形实心碰撞", "挡人和子弹"),
    ("sky", "天空", "只放远天空；房屋、树木应选装饰"),
    ("skip", "不导出", "跳过当前物体"),
    ("auto", "恢复自动识别", "优先使用原材质设置，再读取名称前缀"),
]
TEAM = [("red", "红队", ""), ("blue", "蓝队", "")]
HERE = Path(__file__).resolve().parent
_running = None


class RBOptions(bpy.types.PropertyGroup):
    number: IntProperty(name="测试编号", min=1, max=9999, default=900)
    title: StringProperty(name="地图名", maxlen=40, description="留空使用场景标题或文件名")
    dest: StringProperty(
        name="输出父目录", subtype="DIR_PATH", default="//RabbitExport", options={"SKIP_SAVE"}
    )
    reference: StringProperty(
        name="同版工程",
        subtype="FILE_PATH",
        description="只用于未改变几何、贴图和出生点的同版 .bfmap.json",
        options={"SKIP_SAVE"},
    )
    artwork: StringProperty(
        name="手绘图清单",
        subtype="FILE_PATH",
        description="同版交接目录下的 07-QA/pack-check.json；不匹配则拒绝",
        options={"SKIP_SAVE"},
    )
    card: StringProperty(
        name="选图照片",
        subtype="FILE_PATH",
        description="留空使用战术示意图或已核对的原照片",
        options={"SKIP_SAVE"},
    )
    packer: StringProperty(
        name="自备封包器",
        subtype="FILE_PATH",
        description="默认无需提供；仅接受说明中的已验证版本",
        options={"SKIP_SAVE"},
    )
    role: EnumProperty(name="类型", items=ROLES, default="floor")
    team: EnumProperty(name="队伍", items=TEAM, default="red")
    axis: EnumProperty(
        name="门朝向", items=[("X", "朝 X 轴", ""), ("Y", "朝 Y 轴", "")], default="X"
    )
    width: FloatProperty(name="门宽", min=15, max=400, default=64)


class RBCopyExample(bpy.types.Operator):
    bl_idname = "rabbit_bridge.copy_example"
    bl_label = "另存练习场…"
    bl_description = "保存一份独立的练习地图，不切换当前工程，也不会覆盖你的文件"
    filepath: StringProperty(subtype="FILE_PATH", options={"SKIP_SAVE"})

    def invoke(self, ctx, event):
        self.filepath = "Starter.blend"
        ctx.window_manager.fileselect_add(self)
        return {"RUNNING_MODAL"}

    def execute(self, ctx):
        if not self.filepath.strip():
            self.report({"ERROR"}, "请选择另存路径")
            return {"CANCELLED"}
        dest = Path(bpy.path.abspath(self.filepath))
        if dest.suffix.lower() != ".blend":
            dest = dest.with_name(dest.name + ".blend")
        try:
            with (HERE / "Starter.blend").open("rb") as src, dest.open("xb") as target:
                shutil.copyfileobj(src, target)
        except FileExistsError:
            self.report({"ERROR"}, "已有同名文件，未覆盖。请改名另存")
            return {"CANCELLED"}
        except OSError as ex:
            self.report({"ERROR"}, "请使用完整发行包并选择可写目录：" + str(ex))
            return {"CANCELLED"}
        self.report({"INFO"}, "已另存；请从 文件 > 打开 载入 " + str(dest))
        return {"FINISHED"}


class RBAssign(bpy.types.Operator):
    bl_idname = "rabbit_bridge.assign"
    bl_label = "应用到所选网格"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, ctx):
        role = ctx.window_manager.rabbit_bridge.role
        meshes = [o for o in ctx.selected_objects if o.type == "MESH"]
        if not meshes:
            self.report({"ERROR"}, "请先选择至少一个网格")
            return {"CANCELLED"}
        if any(str(o.get("id") or o.name).startswith("door_") for o in meshes):
            self.report({"ERROR"}, "请勿拆改重生墙四个子件的功能")
            return {"CANCELLED"}
        for o in meshes:
            for key in ("bf_role", "bf_skip"):
                if key in o:
                    del o[key]
            if role == "skip":
                o["bf_skip"] = True
            elif role != "auto":
                o["bf_role"] = role
        self.report({"INFO"}, "已标注 %d 个网格" % len(meshes))
        return {"FINISHED"}


class RBSpawn(bpy.types.Operator):
    bl_idname = "rabbit_bridge.spawn"
    bl_label = "放出生点（高 20）"
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, ctx):
        return ctx.mode == "OBJECT"

    def execute(self, ctx):
        team = ctx.window_manager.rabbit_bridge.team
        if sum(o.type == "EMPTY" and o.get("team") == team for o in ctx.scene.objects) >= 8:
            self.report({"ERROR"}, "每队最多 8 个出生点")
            return {"CANCELLED"}
        p = ctx.scene.cursor.location.copy()
        p.z += 20
        bpy.ops.object.empty_add(type="ARROWS", location=p)
        o = ctx.object
        o.name = "spawn_" + team + "_anchor"
        o.empty_display_size = 12
        o["team"] = team
        o["game_yaw"] = 90 if team == "red" else -90
        return {"FINISHED"}


class RBGate(bpy.types.Operator):
    bl_idname = "rabbit_bridge.gate"
    bl_label = "放一组重生墙"
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, ctx):
        return ctx.mode == "OBJECT"

    def execute(self, ctx):
        opt = ctx.window_manager.rabbit_bridge
        names = {str(o.get("id") or o.name) for o in ctx.scene.objects}
        ids = ["door_%s_exit%02d" % (opt.team, i) for i in range(1, 129)]
        key = next((n for n in ids if not any(n + "_" + str(j) in names for j in range(4))), None)
        if not key:
            self.report({"ERROR"}, "出口已达上限")
            return {"CANCELLED"}
        xyz = ctx.scene.cursor.location.copy()
        bpy.ops.object.empty_add(type="CUBE", location=xyz)
        root = ctx.object
        root.name = "Group_" + key
        root.empty_display_size = 2
        for i, (z, h) in enumerate(((0, 8), (8, 14), (22, 10), (32, 20))):
            bpy.ops.mesh.primitive_cube_add(size=1, location=(0, 0, 0))
            o = ctx.object
            o.name = key + "_" + str(i)
            o.parent = root
            o.location = (0, 0, z + h / 2)
            t = 6 if i == 3 else 3
            o.dimensions = (t, opt.width, h) if opt.axis == "X" else (opt.width, t, h)
            o["bf_role"] = "cap" if i == 3 else "gate"
            m = bpy.data.materials.new("RB_" + opt.team + "_" + str(i))
            m.diffuse_color = (
                ((0.8, 0.06, 0.04, 1) if opt.team == "red" else (0.05, 0.25, 0.8, 1))
                if i == 1
                else (1.0, 0.58, 0.08, 1)
            )
            o.data.materials.append(m)
            if i == 3:
                o.display_type = "WIRE"
                o.hide_render = True
        bpy.ops.object.select_all(action="DESELECT")
        root.select_set(True)
        ctx.view_layer.objects.active = root
        self.report({"INFO"}, "已选中整组父物体；请整组移动，勿单独拉伸子件")
        return {"FINISHED"}


def command(source, opt, folder):
    argv = [
        bpy.app.binary_path,
        "--background",
        "--factory-startup",
        "--disable-autoexec",
        str(source),
        "--python-exit-code",
        "7",
        "--python",
        str(HERE / "bridge" / "publish_mesh.py"),
        "--",
        "--id",
        str(opt.number),
        "--out",
        str(folder),
    ]
    if opt.title.strip():
        argv.extend(["--title", opt.title.strip()])
    for name in ("reference", "artwork", "card", "packer"):
        val = getattr(opt, name).strip()
        if val:
            argv.extend(["--" + name, str(Path(bpy.path.abspath(val)).resolve())])
    return argv


def finish(wm):
    global _running
    if _running is None:
        return None
    p, log, path = _running
    if p.poll() is None:
        return 0.5
    _running = None
    log.seek(0)
    text = log.read().decode("utf8", "replace")
    log.close()
    if p.returncode == 0 and (path / "report.json").is_file():
        j = json.loads((path / "report.json").read_bytes())
        msg = "已导出 %d 个原生文件%s" % (j["native_files"], "和 4 个单图包" if j["packed"] else "")
        wm.rabbit_last = str(path)
        icon = "CHECKMARK"
    else:
        lines = [s for s in text.splitlines() if "RABBIT_ERROR" in s]
        msg = (
            lines[-1].split("RABBIT_ERROR", 1)[1].strip()
            if lines
            else "导出失败；请在系统控制台检查信息"
        )
        print(text[-4096:])
        icon = "ERROR"
    wm.rabbit_status = msg
    for win in wm.windows:
        for area in win.screen.areas:
            if area.type == "VIEW_3D":
                area.tag_redraw()
    if not bpy.app.background:
        wm.popup_menu(
            lambda self, ctx: self.layout.label(text=msg[:112]), title="泡泡地图", icon=icon
        )
    return None


class RBExport(bpy.types.Operator):
    bl_idname = "rabbit_bridge.export"
    bl_label = "导出已保存的地图"
    bl_description = "在独立的后台进程中编译，不启动游戏、不覆盖现有目录"

    def execute(self, ctx):
        global _running
        wm = ctx.window_manager
        opt = wm.rabbit_bridge
        if _running:
            self.report({"WARNING"}, "上一次导出仍在运行")
            return {"CANCELLED"}
        # In Blender 4.3.2 background mode is_dirty remains true even immediately
        # after a successful save. The interactive button still requires Ctrl+S.
        if (
            not bpy.data.filepath
            or not Path(bpy.data.filepath).is_file()
            or (not bpy.app.background and bpy.data.is_dirty)
        ):
            self.report({"ERROR"}, "请先 Ctrl+S 保存 .blend，再导出")
            return {"CANCELLED"}
        if sys.platform != "win32" or sys.version_info[:2] != (3, 11):
            self.report({"ERROR"}, "当前预编译包适用于 Windows x64 和 Blender 4.3.2（Python 3.11）")
            return {"CANCELLED"}
        if not opt.dest.strip():
            self.report({"ERROR"}, "请选择输出父目录")
            return {"CANCELLED"}
        dest = Path(bpy.path.abspath(opt.dest)).resolve()
        out = dest / ("BF_%04d_" % opt.number + datetime.now().strftime("%Y%m%d_%H%M%S_%f"))
        cmd = command(Path(bpy.data.filepath), opt, out)
        log = tempfile.TemporaryFile(mode="w+b")
        try:
            p = subprocess.Popen(
                cmd, stdout=log, stderr=subprocess.STDOUT, creationflags=subprocess.CREATE_NO_WINDOW
            )
        except Exception as exc:
            log.close()
            self.report({"ERROR"}, str(exc))
            return {"CANCELLED"}
        wm.rabbit_status = "正在后台编译和回读…"
        wm.rabbit_last = ""
        _running = (p, log, out)
        bpy.app.timers.register(poll, first_interval=0.4, persistent=True)
        return {"FINISHED"}


def poll():
    return finish(bpy.context.window_manager)


class RBPanel(bpy.types.Panel):
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "泡泡地图"
    bl_label = "Rabbit Bridge · 离线导出"
    bl_idname = "RABBIT_PT_export"

    def draw(self, ctx):
        col = self.layout
        wm = ctx.window_manager
        opt = wm.rabbit_bridge
        col.operator("rabbit_bridge.copy_example", icon="DUPLICATE")
        box = col.box()
        box.label(text="1 · 给网格标注用途")
        box.prop(opt, "role")
        box.operator("rabbit_bridge.assign")
        if ctx.object and ctx.object.type == "MESH":
            box.label(
                text="当前："
                + str(
                    "跳过" if ctx.object.get("bf_skip") else ctx.object.get("bf_role", "自动识别")
                )
            )
        box = col.box()
        box.label(text="2 · 把 3D 游标放到地面")
        box.prop(opt, "team")
        box.operator("rabbit_bridge.spawn")
        row = box.row(align=True)
        row.prop(opt, "axis", text="")
        row.prop(opt, "width")
        box.operator("rabbit_bridge.gate")
        box = col.box()
        box.label(text="3 · 保存后导出，不写游戏")
        for k in ("number", "title", "dest"):
            box.prop(opt, k)
        box.label(text="可选 · 默认全部留空")
        for k in ("reference", "artwork", "card", "packer"):
            box.prop(opt, k)
        row = box.row()
        row.enabled = _running is None
        row.operator("rabbit_bridge.export", icon="EXPORT")
        text = wm.rabbit_status
        for i in range(0, min(len(text), 150), 20):
            col.label(text=text[i : i + 20])
        if wm.rabbit_last:
            col.operator(
                "wm.path_open", text="打开本次输出", icon="FILE_FOLDER"
            ).filepath = wm.rabbit_last


def menu(self, ctx):
    self.layout.operator("rabbit_bridge.export", text="泡泡地图 · 依 N 面板设置导出")


classes = (RBOptions, RBCopyExample, RBAssign, RBSpawn, RBGate, RBExport, RBPanel)


def register():
    for c in classes:
        bpy.utils.register_class(c)
    bpy.types.WindowManager.rabbit_bridge = PointerProperty(type=RBOptions)
    bpy.types.WindowManager.rabbit_status = StringProperty(options={"SKIP_SAVE"})
    bpy.types.WindowManager.rabbit_last = StringProperty(options={"SKIP_SAVE"})
    bpy.types.TOPBAR_MT_file_export.append(menu)


def unregister():
    global _running
    if bpy.app.timers.is_registered(poll):
        bpy.app.timers.unregister(poll)
    if _running:
        # The child owns an independent handle and may finish its isolated output safely.
        _running[1].close()
        _running = None
    bpy.types.TOPBAR_MT_file_export.remove(menu)
    del (
        bpy.types.WindowManager.rabbit_last,
        bpy.types.WindowManager.rabbit_status,
        bpy.types.WindowManager.rabbit_bridge,
    )
    for c in reversed(classes):
        bpy.utils.unregister_class(c)
