extends RefCounted
var host
var info:Label
var mode:OptionButton
var overlay_toggle:CheckBox
var overlay:Node3D
var key=""
var selection_key=""
var definition={}
var overlay_shapes=0
var elapsed=0.0

func setup(h):
    host=h
    var scroll=ScrollContainer.new();scroll.name="預覽狀態";host.workspace_inspector_tabs.add_child(scroll)
    scroll.horizontal_scroll_mode=ScrollContainer.SCROLL_MODE_DISABLED
    var box=VBoxContainer.new();box.size_flags_horizontal=Control.SIZE_EXPAND_FILL;scroll.add_child(box)
    var note=Label.new();note.text="診斷顯示只在編輯器有效。\n不改遊戲材質、碰撞、原生旗標。";note.autowrap_mode=TextServer.AUTOWRAP_WORD_SMART;box.add_child(note)
    mode=OptionButton.new();mode.fit_to_longest_item=false
    for text in ["完整預覽：正常可視面","完整預覽：角色碰撞面","完整預覽：含原生不可視面"]:mode.add_item(text)
    box.add_child(mode);mode.item_selected.connect(func(i):host.object_preview.set_display_mode(i);refresh_info())
    overlay_toggle=CheckBox.new();overlay_toggle.text="選取碰撞線框（僅編輯器）";box.add_child(overlay_toggle);overlay_toggle.toggled.connect(func(_v):key="";rebuild_overlay())
    var reset=Button.new();reset.text="返回正常預覽";box.add_child(reset);reset.pressed.connect(func():mode.select(0);host.object_preview.set_display_mode(0);overlay_toggle.set_pressed_no_signal(false);key="";rebuild_overlay();refresh_info())
    info=Label.new();info.autowrap_mode=TextServer.AUTOWRAP_WORD_SMART;box.add_child(info)
    overlay=Node3D.new();overlay.name="EditorOnlyCollisionDiagnostic";host.add_child(overlay)
    refresh_info()

func show_definition(value):definition=value;refresh_info()

func refresh_info():
    if not is_instance_valid(info):return
    if definition.is_empty():info.text="點選物件後顯示來源狀態。";return
    if definition.has("nonmesh_state"):info.text=str(definition.nonmesh_state)+"\n這是工程標記，不是原生網格；不保留上一個模型的預覽。";return
    var visible=0;var hidden=0;var physical=0;var missing=[];var properties=[]
    for part in definition.get("parts",[]):
        if part.get("ignore_render",false):hidden+=1
        else:visible+=1
        if host.data.native_character_collision(part,definition):physical+=1
        var path=str(part.get("texture",""))
        if path!="" and not FileAccess.file_exists(path) and not missing.has(path):missing.append(path)
        var flags=str(part.get("property",""))+str(part.get("surface_property",""))
        if flags!="" and not properties.has(flags):properties.append(flags)
    var state="原生不可視（不是載入失敗）" if visible==0 and hidden>0 else ("缺貼圖" if not missing.is_empty() else "已載入模型／材質")
    if definition.get("proxy",false):state="輪廓占位，尚未完整載入"
    info.text=state+"\n可視分件："+str(visible)+"；不可視："+str(hidden)+"\n角色碰撞面組："+str(physical)+"\n預覽顯示分件："+str(host.object_preview.shown_parts)+"\n診斷橘色＝碰撞，藍色＝不可視輔助。\n非遊戲渲染／貼牆／翻牆驗收。\n原生屬性：\n"+"\n".join(properties)
    if not missing.is_empty():info.text+="\n缺檔：\n"+"\n".join(missing)

func clear_overlay():
    if not is_instance_valid(overlay):return
    for child in overlay.get_children():overlay.remove_child(child);child.free()
    overlay_shapes=0

func rebuild_overlay():
    clear_overlay()
    if not overlay_toggle.button_pressed or not host.edit_mode:return
    for id in host.editing_tools.ids:
        if host.objects.has(id):collect_shapes(host.objects[id],true)

func collect_shapes(node,physical):
    if node is CollisionObject3D:physical=(node.collision_layer&1)!=0
    if node is CollisionShape3D and physical and not node.disabled and node.shape!=null:
        var view=MeshInstance3D.new();view.mesh=node.shape.get_debug_mesh()
        var material=StandardMaterial3D.new();material.shading_mode=BaseMaterial3D.SHADING_MODE_UNSHADED;material.albedo_color=Color("ffa53c");material.no_depth_test=true
        view.material_override=material;overlay.add_child(view);view.global_transform=node.global_transform;overlay_shapes+=1
    for child in node.get_children():collect_shapes(child,physical)

func tick(dt):
    if not is_instance_valid(overlay):return
    overlay.visible=host.edit_mode
    elapsed+=dt
    if elapsed<.2:return
    elapsed=0.0
    var k=JSON.stringify([host.editing_tools.ids,host.scene_data.get("objects",[]),host.edit_mode,overlay_toggle.button_pressed,host.start_phase])
    if k!=key:key=k;rebuild_overlay()

func show_scene_object(o):
    if host==null or o==null:return
    var k=str(host.data.key_for(o));var stamp=str(o.id)+JSON.stringify(o.size)+k
    if selection_key==stamp:return
    selection_key=stamp
    var source=host.data.template(k)
    if not source is Dictionary:
        var state="出生點標記" if o.prefab=="spawn" else "角色尺度參照" if o.prefab=="reference" else "此物件尚無可預覽模型："+k
        host.show_object_preview({"name":str(o.id),"parts":[],"nonmesh_state":state},state);return
    var d=source.duplicate(true)
    if d.get("parts",[]).is_empty():return
    var original=d.get("size",o.size);var factors=[]
    for i in range(3):factors.append(float(o.size[i])/float(original[i]) if absf(float(original[i]))>.000001 else 1.0)
    for p in d.parts:
        for v in p.vertices:
            for i in range(3):v[i]*=factors[i]
    d.size=o.size.duplicate();host.show_object_preview(d,"場景選取："+str(o.id)+"（模型局部座標；位置不影響預覽）")
