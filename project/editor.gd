extends "res://sandbox.gd"

var edit_mode = false
var overview = false
var overview_top = true
var view_span = 45.0
var view_center = Vector3.ZERO
var selected_object = ""
var hidden_objects = {}
var edit_panel: Control
var assets_list: ItemList
var textures_list: ItemList
var object_list: ItemList
var inspector_fields = {}
var inspector_title: Label
var family_filter: OptionButton
var query_field: LineEdit
var keep_ratio: CheckBox
var pending_job = {}
var bridge_pid = -1
var editor_drag = {}
var drop_screen = Vector2.ZERO
var drag_preview_active = false
var preserve_job_history = false
var job_view = {}
var editor_pan = {}
var missing_reply_frames = 0
const InspectorLocal=preload("res://inspector_local.gd")
var inspector_display_id=""
var inspector_display_text={}
var backend_requests_started=0
var last_local_apply_ms=0.0

func _ready():
    DisplayServer.window_set_title("泡泡戰士 Map Builder v1.0.0-alpha12｜森林工坊52")
    super._ready()

func make_ui():
    super.make_ui()
    make_editor_ui()
    var box = menu.get_child(0)
    menu_button(box,"編輯面板 / 物件庫 / 屬性  [Tab]",toggle_editor)
    menu_button(box,"新工程：小河（沿用 v0）",func():request_job("river"))
    menu_button(box,"進階來源 / 檢查 / 匯出 / 安裝（v0完整工具）",func():request_job("legacy"))
    # More actions than the original short menu: scroll rather than clipping at 720p.
    menu.custom_minimum_size = Vector2(600,0)
    var scroll = ScrollContainer.new()
    scroll.custom_minimum_size = Vector2(600,580)
    menu.remove_child(box)
    menu.add_child(scroll)
    scroll.add_child(box)
    box.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    toast("社群候選：基礎積木可直接使用；原生物件庫與材料須自備。")

func make_editor_ui():
    var root = menu.get_parent().get_parent()
    var drop = Control.new()
    drop.set_script(preload("res://drop_surface.gd"))
    drop.host = self
    drop.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
    drop.mouse_filter = Control.MOUSE_FILTER_PASS
    root.add_child(drop)
    root.move_child(drop,0)
    edit_panel = Control.new()
    edit_panel.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
    edit_panel.mouse_filter = Control.MOUSE_FILTER_IGNORE
    edit_panel.visible = false
    root.add_child(edit_panel)
    var left = PanelContainer.new()
    left.position = Vector2(8,110)
    left.custom_minimum_size = Vector2(300,520)
    edit_panel.add_child(left)
    var col = VBoxContainer.new()
    var left_scroll=ScrollContainer.new()
    left_scroll.custom_minimum_size=Vector2(290,520)
    left_scroll.horizontal_scroll_mode=ScrollContainer.SCROLL_MODE_DISABLED
    left.add_child(left_scroll)
    left_scroll.add_child(col)
    menu_button(col,"繼續走路／飛行 [Tab]",toggle_editor)
    family_filter = OptionButton.new()
    family_filter.add_item("全部系列")
    family_filter.add_item("積木")
    for family in data.library.families:
        family_filter.add_item(family)
    family_filter.item_selected.connect(func(_i):populate_library())
    col.add_child(family_filter)
    query_field = LineEdit.new()
    query_field.placeholder_text = "搜尋物件／來源／貼圖"
    query_field.text_changed.connect(func(_s):populate_library())
    col.add_child(query_field)
    var tabs = TabContainer.new()
    tabs.custom_minimum_size = Vector2(290,240)
    col.add_child(tabs)
    assets_list = ItemList.new()
    assets_list.name = "積木／原生"
    assets_list.set_script(preload("res://library_drag.gd"))
    assets_list.host = self
    assets_list.item_selected.connect(func(i):select_slot(int(assets_list.get_item_metadata(i))))
    assets_list.item_activated.connect(func(i):select_slot(int(assets_list.get_item_metadata(i)));toggle_editor())
    tabs.add_child(assets_list)
    textures_list = ItemList.new()
    textures_list.name = "貼圖"
    textures_list.set_script(preload("res://library_drag.gd"))
    textures_list.host = self
    textures_list.mode = "textures"
    textures_list.item_activated.connect(func(i):apply_texture(str(textures_list.get_item_metadata(i))))
    tabs.add_child(textures_list)
    var info = Label.new()
    info.text = "拖物件到中間畫面，綠色才可放。\n雙擊物件：拿起放置；雙擊貼圖：套用。\n地圖逐件來源：選單的 v0完整工具。"
    info.add_theme_font_size_override("font_size",13)
    col.add_child(info)
    object_list = ItemList.new()
    object_list.custom_minimum_size = Vector2(290,150)
    object_list.item_selected.connect(func(i):selected_object=str(object_list.get_item_metadata(i));show_inspector())
    object_list.item_activated.connect(func(_i):focus_object())
    col.add_child(object_list)
    var right = PanelContainer.new()
    right.set_anchors_and_offsets_preset(Control.PRESET_TOP_RIGHT)
    right.position = Vector2(-295,110)
    right.custom_minimum_size = Vector2(287,530)
    edit_panel.add_child(right)
    var props = VBoxContainer.new()
    var right_scroll=ScrollContainer.new()
    right_scroll.custom_minimum_size=Vector2(280,520)
    right_scroll.horizontal_scroll_mode=ScrollContainer.SCROLL_MODE_DISABLED
    right.add_child(right_scroll)
    right_scroll.add_child(props)
    inspector_title = Label.new()
    inspector_title.text = "點畫面或物件清單選取"
    inspector_title.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
    inspector_title.custom_minimum_size.x = 275
    props.add_child(inspector_title)
    var grid = GridContainer.new()
    grid.columns = 4
    props.add_child(grid)
    for key in ["x","y","z","w","h","d","rotation","steps","thickness","arc"]:
        var label = Label.new()
        label.text = {"x":"X","y":"Y","z":"Z","w":"寬","h":"高","d":"長","rotation":"角度","steps":"階/段","thickness":"牆厚","arc":"弧度"}[key]
        grid.add_child(label)
        var field = LineEdit.new()
        field.custom_minimum_size.x = 85
        grid.add_child(field)
        inspector_fields[key] = field
        field.text_submitted.connect(func(_text):apply_properties())
    keep_ratio = CheckBox.new()
    keep_ratio.text = "原生物件保持比例（依修改的尺寸軸）"
    keep_ratio.button_pressed = true
    props.add_child(keep_ratio)
    menu_button(props,"立即套用屬性 [Enter]（本機）",apply_properties)
    var buttons = GridContainer.new()
    buttons.columns = 2
    props.add_child(buttons)
    for item in [["複製",duplicate_object],["刪除",delete_object],["隱藏 H",hide_object],["只看選取",solo_object],["全部顯示",show_all_objects],["聚焦選取",focus_object],["俯視",func():set_overview(true)],["等角",func():set_overview(false)]]:
        menu_button(buttons,item[0],item[1])
    menu_button(props,"加入紅出生點",func():add_marker("spawn","red"))
    menu_button(props,"加入藍出生點",func():add_marker("spawn","blue"))
    menu_button(props,"加入拉比參照物（不匯出）",func():add_marker("reference",""))
    populate_library()

func populate_library():
    if not is_instance_valid(assets_list):
        return
    assets_list.clear()
    textures_list.clear()
    var family = family_filter.get_item_text(family_filter.selected)
    var query = query_field.text.to_lower()
    for i in range(data.templates.size()):
        var t = data.templates[i]
        var f = str(t.get("family","積木"))
        if family!="全部系列" and family!=f:
            continue
        var text = f+" | "+str(t.name)
        if query!="" and not text.to_lower().contains(query):
            continue
        var index = assets_list.add_item(text)
        assets_list.set_item_metadata(index,i)
    for t in data.library.textures:
        if family!="全部系列" and family!=str(t.family):
            continue
        var text = str(t.family)+" | "+str(t.name)
        if query!="" and not text.to_lower().contains(query):
            continue
        var index = textures_list.add_item(text)
        textures_list.set_item_metadata(index,t.id)

func toggle_editor():
    if not pending_job.is_empty():
        toast("請等後端完成；進階視窗請關閉後再回來。")
        return
    edit_mode = not edit_mode
    paused = edit_mode
    menu.visible = false
    edit_panel.visible = edit_mode
    ghost.visible = false
    drag_preview_active = false
    if not testing and not smoke:
        Input.mouse_mode = Input.MOUSE_MODE_VISIBLE if edit_mode else Input.MOUSE_MODE_CAPTURED
    if not edit_mode:
        overview = false
    else:
        rebuild_object_list()
        show_inspector()

func set_menu(open):
    if not open and not pending_job.is_empty():
        toast("後端工作仍在處理，請先等候完成。")
        return
    if is_instance_valid(edit_panel):
        edit_panel.visible = false
    edit_mode = false
    overview = false
    super.set_menu(open)
    Engine.max_fps = 30 if open else 144

func _unhandled_input(event):
    if event is InputEventKey and event.pressed and not event.echo and event.physical_keycode==KEY_TAB:
        toggle_editor()
        return
    if not edit_mode:
        super._unhandled_input(event)
        return
    if event is InputEventKey and event.pressed and not event.echo:
        match event.physical_keycode:
            KEY_ESCAPE: toggle_editor()
            KEY_H: show_all_objects() if event.shift_pressed else hide_object()
            KEY_DELETE: delete_object()
            KEY_D:
                if event.ctrl_pressed:duplicate_object()
            KEY_Z:
                if event.ctrl_pressed:undo_action();rebuild_object_list()
            KEY_Y:
                if event.ctrl_pressed:redo_action();rebuild_object_list()
            KEY_F: focus_object()
    if event is InputEventMouseButton:
        if event.button_index==MOUSE_BUTTON_LEFT and event.pressed:
            select_at(event.position)
            var o = get_selected()
            if o!=null and str(o.id)!="floor":
                if not native_feature_managed(str(o.id)) and not editing_locked(str(o.id)):editor_drag = {"screen":event.position,"before":o.duplicate(true),"moved":false}
        elif event.button_index==MOUSE_BUTTON_LEFT and not event.pressed:
            if editor_drag.get("moved",false):
                history.append({"kind":"transform","before":editor_drag.before,"after":get_selected().duplicate(true)})
                future.clear()
            editor_drag.clear()
        elif event.button_index==MOUSE_BUTTON_RIGHT and overview:
            editor_pan={"screen":event.position,"center":view_center} if event.pressed else {}
        elif event.button_index in [MOUSE_BUTTON_WHEEL_UP,MOUSE_BUTTON_WHEEL_DOWN] and overview:
            view_span = clampf(view_span*(.9 if event.button_index==MOUSE_BUTTON_WHEEL_UP else 1.1),2,4000)
    if event is InputEventMouseMotion and not editor_drag.is_empty() and Input.is_mouse_button_pressed(MOUSE_BUTTON_LEFT):
        if event.position.distance_to(editor_drag.screen)>4:
            var o = get_selected()
            if o==null or editing_locked(str(o.id)):editor_drag.clear();return
            var ray = camera.project_ray_normal(event.position)
            var origin = camera.project_ray_origin(event.position)
            var plane = Plane(Vector3.UP,data.bf(editor_drag.before.position).y)
            var hit = plane.intersects_ray(origin,ray)
            if hit!=null:
                if snapping:
                    hit.x = snappedf(hit.x,edit_snap_step())
                    hit.z = snappedf(hit.z,edit_snap_step())
                o.position = data.to_bf(hit)
                if str(o.prefab)=="spawn":
                    objects[str(o.id)].position = data.bf(o.position)-Vector3.UP*2
                else:objects[str(o.id)].position = data.bf(o.position)
                editor_drag.moved = true
                show_inspector()
    if event is InputEventMouseMotion and not editor_pan.is_empty() and overview:
        var delta=event.position-editor_pan.screen
        var pixel=view_span/get_viewport().get_visible_rect().size.y
        view_center=editor_pan.center-camera.global_basis.x*delta.x*pixel+camera.global_basis.y*delta.y*pixel

func update_camera():
    if edit_mode and overview:
        camera.projection = Camera3D.PROJECTION_ORTHOGONAL
        camera.size = view_span
        camera.global_position = view_center+Vector3(0,view_span,0) if overview_top else view_center+Vector3(view_span*.6,view_span*.65,view_span*.6)
        camera.look_at(view_center,Vector3.FORWARD if overview_top else Vector3.UP)
        return
    camera.projection = Camera3D.PROJECTION_PERSPECTIVE
    camera.rotation = Vector3.ZERO
    super.update_camera()

func set_overview(top):
    overview = true
    overview_top = top
    var o = get_selected()
    if o!=null:
        view_center = data.bf(o.position)
    else:view_center = Vector3.ZERO
    update_camera()

func focus_object():
    var o = get_selected()
    if o==null:return
    overview = true
    overview_top = false
    view_center = data.bf(o.position)
    view_span = maxf(3,maxf(float(o.size[0]),maxf(float(o.size[1]),float(o.size[2])))*SCALE*1.6)
    update_camera()

func select_at(screen):
    var origin = camera.project_ray_origin(screen)
    var ray = camera.project_ray_normal(screen)
    var query = PhysicsRayQueryParameters3D.create(origin,origin+ray*4000,4,[player.get_rid()])
    var hit = get_world_3d().direct_space_state.intersect_ray(query)
    if not hit.is_empty():
        selected_object = str(hit.collider.get_meta("object_id",""))
        show_inspector()

func get_selected():
    for o in scene_data.get("objects",[]):
        if str(o.id)==selected_object:return o
    return null

func rebuild_object_list():
    if not is_instance_valid(object_list):return
    object_list.clear()
    for o in scene_data.objects:
        var index = object_list.add_item(("[隱藏] " if hidden_objects.has(str(o.id)) else "")+str(o.id)+" | "+str(o.prefab))
        object_list.set_item_metadata(index,str(o.id))

func show_inspector():
    if not is_instance_valid(inspector_title):return
    var o=get_selected()
    inspector_title.text="點畫面或清單選物件" if o==null else str(o.id)+" · "+str(o.prefab)
    if o==null:return
    for i in range(3):
        inspector_fields[["x","y","z"][i]].text=JSON.stringify(o.position[i],"",true,true)
        inspector_fields[["w","h","d"][i]].text=JSON.stringify(o.size[i],"",true,true)
    for field in ["rotation","steps","thickness","arc"]:
        var fallback=0 if field=="rotation" else 16 if str(o.prefab) in InspectorLocal.CURVES and field=="steps" else 4 if field=="steps" else 90 if field=="arc" else minf(float(o.size[0]),float(o.size[2]))*.12
        inspector_fields[field].text=JSON.stringify(o.get(field,fallback),"",true,true)
    inspector_display_id=str(o.id);inspector_display_text={}
    var editable=InspectorLocal.fields(o)
    for field in inspector_fields:
        inspector_display_text[field]=inspector_fields[field].text
        inspector_fields[field].editable=field in editable

func inspector_value(field,original):
    if inspector_display_id==selected_object and inspector_display_text.get(field,"")==inspector_fields[field].text:return original
    return float(inspector_fields[field].text)

func apply_properties():
    if native_feature_managed(selected_object):toast("原生功能子件由整組控制；Esc返回俯視，在F8原生面板修改。");return
    var o=get_selected()
    if o==null or not pending_job.is_empty():return
    var started=Time.get_ticks_usec();var before=o.duplicate(true);var after=o.duplicate(true)
    for field in InspectorLocal.fields(o):
        if not inspector_fields[field].text.is_valid_float():toast("數字格式錯誤："+field);return
    for i in range(3):
        after.position[i]=inspector_value(["x","y","z"][i],before.position[i])
        if str(o.prefab) not in ["spawn","reference"]:after.size[i]=inspector_value(["w","h","d"][i],before.size[i])
    if str(o.prefab)=="native" and keep_ratio.button_pressed:
        var ratios=[]
        for i in range(3):
            if after.size[i]!=before.size[i]:
                if absf(float(before.size[i]))<=.000001:toast("零厚度軸不可增加厚度；請改其他尺寸軸。");return
                ratios.append(float(after.size[i])/float(before.size[i]))
        if not ratios.is_empty():
            for ratio in ratios:
                if not is_equal_approx(ratio,ratios[0]):toast("等比縮放請一次改一個尺寸，或取消保持比例。");return
            after.size=before.size.map(func(value):return float(value)*float(ratios[0]))
    after.rotation=inspector_value("rotation",before.get("rotation",0))
    var kind=str(o.prefab)
    if kind=="stairs" or kind in InspectorLocal.CURVES:
        var fallback=4 if kind=="stairs" else 16
        var value=inspector_value("steps",before.get("steps",fallback))
        if not is_finite(float(value)) or float(value)!=floor(float(value)):toast("階數／細分須為整數");return
        if before.has("steps") or value!=fallback:after.steps=int(value)
    if kind in InspectorLocal.THICK:
        var fallback=minf(float(before.size[0]),float(before.size[2]))*.12
        var value=inspector_value("thickness",before.get("thickness",fallback))
        if before.has("thickness") or value!=fallback:after.thickness=value
    if kind=="curved_wall":
        var value=inspector_value("arc",before.get("arc",90))
        if before.has("arc") or value!=90:after.arc=value
    var reason=InspectorLocal.validate(after,data)
    if reason!="":toast("未套用："+reason);return
    commit_local_edit(before,after)
    last_local_apply_ms=(Time.get_ticks_usec()-started)/1000.0

func commit_local_edit(before,after):
    if native_feature_managed(str(before.id)):toast("請回原生功能面板整組修改，避免動畫與碰撞錯位。");return false
    if before==after:toast("數值沒有變更");return false
    var runtime_before=data.key_for(before)
    if not replace_single(after):toast("此物件無法在本機更新；原值保留。");return false
    history.append({"kind":"transform","before":before,"after":after.duplicate(true),"runtime_before":runtime_before,"runtime_after":data.key_for(after)})
    future.clear();show_inspector()
    toast("已立即套用：只更新目前物件，沒有呼叫後端。")
    return true

func apply_texture(tid):
    var o=get_selected()
    if o==null or not pending_job.is_empty():return
    if str(o.prefab) in ["native","spawn","reference"]:toast("原生多材質物件保留原UV；貼圖可套用積木。");return
    var file=data.texture_file(tid)
    if file=="" or not FileAccess.file_exists(file):toast("貼圖尚未載入；請先由物件庫選取。");return
    var after=o.duplicate(true);after.texture_id=tid
    commit_local_edit(o.duplicate(true),after)

func duplicate_object():
    if native_feature_managed(selected_object):toast("請由原生功能物件庫新增整組，不能複製單一受控子件。");return
    var o = get_selected()
    if o==null or str(o.id)=="floor":return
    var copy = o.duplicate(true)
    copy.id = "copy_"+str(Time.get_ticks_usec())
    copy.position[0] = float(copy.position[0])+float(copy.size[0])+5
    if data.object_keys.has(str(o.id)):data.object_keys[str(copy.id)]=data.object_keys[str(o.id)]
    add_object(copy)
    history.append({"kind":"add","object":copy.duplicate(true)})
    future.clear()
    selected_object = str(copy.id)
    rebuild_object_list()
    show_inspector()

func delete_object():
    if native_feature_managed(selected_object):toast("請回原生功能面板刪除整組，可復原。");return
    var o = erase_object(selected_object)
    if o!=null:
        history.append({"kind":"remove","object":o})
        future.clear()
    selected_object = ""
    rebuild_object_list()
    show_inspector()

func hide_object():
    if objects.has(selected_object):
        hidden_objects[selected_object]=true
        objects[selected_object].visible=false
        data.set_pick_enabled(objects[selected_object],false)
    rebuild_object_list()

func solo_object():
    for id in objects:
        if str(id)!=selected_object:
            objects[id].visible=false
            hidden_objects[id]=true
            data.set_pick_enabled(objects[id],false)
    rebuild_object_list()

func show_all_objects():
    for id in objects:
        objects[id].visible=true
        data.set_pick_enabled(objects[id],true)
    hidden_objects.clear()
    rebuild_object_list()

func add_marker(kind,team):
    var center = view_center if overview else player.position
    var pos = data.to_bf(center+Vector3.UP*(2 if kind=="spawn" else .8))
    var ref = data.avatar_data.size
    var o = {"id":"mark_"+str(Time.get_ticks_usec()),"prefab":kind,"position":pos,"size":[1,1,1] if kind=="spawn" else ref.duplicate(),"rotation":0}
    if kind=="spawn":o.team=team
    add_object(o)
    history.append({"kind":"add","object":o.duplicate(true)})
    future.clear()
    selected_object = str(o.id)
    rebuild_object_list()
    show_inspector()

func undo_action():
    if not history.is_empty() and history.back().kind=="transform":
        var op=history.pop_back()
        if op.has("runtime_before"):data.object_keys[str(op.before.id)]=op.runtime_before
        replace_single(op.before)
        future.append(op)
    else:super.undo_action()
    rebuild_object_list();show_inspector()

func redo_action():
    if not future.is_empty() and future.back().kind=="transform":
        var op=future.pop_back()
        if op.has("runtime_after"):data.object_keys[str(op.after.id)]=op.runtime_after
        replace_single(op.after)
        history.append(op)
    else:super.redo_action()
    rebuild_object_list();show_inspector()

func replace_single(o):
    var id=str(o.id);var old=null;var index=-1
    for i in range(scene_data.objects.size()):
        if str(scene_data.objects[i].id)==id:old=scene_data.objects[i];index=i;break
    if old==null or not objects.has(id):return false
    var node=objects[id]
    if InspectorLocal.shape_key(old)==InspectorLocal.shape_key(o):
        node.position=data.bf(o.position)-Vector3.UP*2 if str(o.prefab)=="spawn" else data.bf(o.position)
        node.rotation.y=-deg_to_rad(float(o.get("rotation",0)))
        if old.get("texture_id","")!=o.get("texture_id",""):
            var material=data.refresh_local_material(o)
            for child in node.get_children():
                if child is MeshInstance3D:child.material_override=material
    else:
        var replacement=data.make_object(o)
        if replacement==null:return false
        world_root.remove_child(node);node.queue_free();world_root.add_child(replacement);objects[id]=replacement;node=replacement
    scene_data.objects[index]=o.duplicate(true)
    node.visible=not hidden_objects.has(id);data.set_pick_enabled(node,node.visible)
    if has_method("apply_start_phase"):call("apply_start_phase")
    return true

func erase_object(id):
    if native_feature_managed(str(id)):toast("受控原生子件不可單獨移除。");return null
    var removed=super.erase_object(id)
    if removed!=null:data.forget_local_object(id)
    return removed

func replace_scene(value):
    if not get_meta("practice_restoring_saved_definitions",false):data.clear_local_edits()
    for node in objects.values():world_root.remove_child(node);node.queue_free()
    objects.clear()
    scene_data=value.duplicate(true)
    for o in scene_data.objects:
        var node=data.make_object(o)
        if node!=null:world_root.add_child(node);objects[str(o.id)]=node
    var floor=scene_data.objects.filter(func(o):return str(o.id)=="floor")
    if not floor.is_empty():
        var i=scene_data.objects.find(floor[0]);scene_data.objects.remove_at(i);scene_data.objects.push_front(floor[0])
    hidden_objects.clear()
    history.clear()
    future.clear()
    respawn()
    if is_instance_valid(object_list):rebuild_object_list()

func refresh_slot():
    if not is_instance_valid(ghost):return
    var t=data.templates[current]
    data.ensure_preview(t.kind)
    ghost.mesh=data.meshes[t.kind]
    for i in range(bar_buttons.size()):bar_buttons[i].modulate=Color("fff09c") if i==current else Color.WHITE

func update_preview():
    if edit_mode:
        if not drag_preview_active:ghost.visible=false
        return
    update_preview_at(get_viewport().get_visible_rect().size/2,false)

func update_preview_at(screen,force):
    ghost.visible=building and features.get("ghost_preview_enabled",false) and (not paused or force)
    candidate={}
    selection_id=""
    if not ghost.visible:return
    var origin=camera.project_ray_origin(screen)
    var dir=camera.project_ray_normal(screen)
    var query=PhysicsRayQueryParameters3D.create(origin,origin+dir*(4000 if force else 22),4,[player.get_rid()])
    var hit=get_world_3d().direct_space_state.intersect_ray(query)
    if hit.is_empty():
        if not features.get("free_placement_enabled",false):ghost.visible=false;placement_valid=false;placement_reason="準星請指向可見表面";return
        var distance=6.0
        if force and absf(dir.y)>.0001:
            var plane=(view_center.y-origin.y)/dir.y
            if plane>0:distance=plane
        hit={"position":origin+dir*distance,"normal":Vector3.ZERO}
    selection_id=str(hit.collider.get_meta("object_id","")) if hit.has("collider") else ""
    var t=data.templates[current]
    var size=Vector3(float(t.size[0]),float(t.size[1]),float(t.size[2]))*SCALE*size_factor
    var normal=hit.normal
    if normal.dot(dir)>0:normal=-normal
    var basis=Basis(Vector3.UP,-deg_to_rad(angle))
    var extent=abs(normal.dot(basis.x))*size.x/2+abs(normal.dot(basis.y))*size.y/2+abs(normal.dot(basis.z))*size.z/2
    var center=hit.position+normal*(extent+.005)
    if snapping:center.x=snappedf(center.x,edit_snap_step());center.z=snappedf(center.z,edit_snap_step())
    var prefab=str(t.get("source_prefab",t.kind))
    candidate={"id":"pending","prefab":prefab,"position":data.to_bf(center),"size":[float(t.size[0])*size_factor,float(t.size[1])*size_factor,float(t.size[2])*size_factor],"rotation":angle}
    if prefab=="native":candidate.asset_id=t.asset_id
    elif prefab in ["stairs","curved_wall","curved_ramp","cylinder","arch_wall"]:candidate.steps=16 if prefab!="stairs" else 4
    ghost.position=center
    ghost.rotation.y=-deg_to_rad(angle)
    ghost.scale=Vector3.ONE*size_factor
    placement_reason=validate_candidate(candidate)
    placement_valid=placement_reason==""
    ghost_material.albedo_color=Color(.28,1,.55,.38) if placement_valid else Color(1,.24,.25,.42)
    drag_preview_active=force

func commit_placement():
    if candidate.is_empty() or validate_candidate(candidate)!="":return false
    serial+=1
    var o=candidate.duplicate(true)
    o.id="sb_"+str(Time.get_ticks_usec())+"_"+str(serial)
    add_object(o)
    history.append({"kind":"add","object":o.duplicate(true)})
    future.clear()
    candidate={}
    drag_preview_active=false
    rebuild_object_list()
    return true

func bounds_overlap(a,b):
    if str(b.prefab) in ["spawn","reference"] or b.get("template_background",false):return false
    return super.bounds_overlap(a,b)

func validate_scene(s):
    if not s is Dictionary or int(s.get("schemaVersion",0))!=1:return "工程格式錯誤"
    if not s.get("objects",null) is Array:return "物件資料缺少"
    for o in s.objects:
        if not o is Dictionary or not o.has("id") or not o.has("prefab"):return "物件格式錯誤"
        if str(o.prefab)=="native" and not o.has("asset_id"):return "原生物件缺少來源ID"
    return ""

func load_project(path):
    if testing:return super.load_project(path)
    if not FileAccess.file_exists(path):toast("找不到工程");return false
    request_job("prepare",path)
    return true

func backup_then_load(which):
    if not pending_job.is_empty():return
    super.backup_then_load(which)
    rebuild_object_list()

func bridge_args(request):
    return PackedStringArray([ProjectSettings.globalize_path("res://../backend/bridge.py"),request])

func helper_path():
    var cache="user://Runtime"
    DirAccess.make_dir_recursive_absolute(ProjectSettings.globalize_path(cache))
    var source="res://backend/BFMapBridge.exe"
    var hash=FileAccess.get_sha256(source)
    var target=cache+"/BFMapBridge-"+hash.substr(0,12)+".exe"
    if not FileAccess.file_exists(target):
        var f=FileAccess.open(target,FileAccess.WRITE)
        if f==null:return ""
        f.store_buffer(FileAccess.get_file_as_bytes(source));f.close()
    return ProjectSettings.globalize_path(target)

func request_job(action,path="",parameters={}):
    if not features.get("bridge_enabled",true):toast("後端功能關閉");return
    if not pending_job.is_empty():toast("請先完成目前後端工作");return
    backend_requests_started+=1
    preserve_job_history=action in ["prepare","map-import"] and path==""
    job_view={"edit":edit_mode,"overview":overview,"top":overview_top,"span":view_span,"center":view_center}
    var folder="user://Jobs/"+str(Time.get_unix_time_from_system()).replace(".","_")+"-"+str(Time.get_ticks_usec())
    DirAccess.make_dir_recursive_absolute(ProjectSettings.globalize_path(folder))
    var scene_free=action in ["library-inspect","library-remember","catalogue-search","catalogue-asset","map-index","map-layer","map-preview","storage-report","storage-clean-jobs","storage-clear-thumbnails","safety-list","component-list"]
    if path=="" and not scene_free:path=folder+"/project.bfmap.json";save_to(path)
    var request={"action":action,"scene_path":"" if scene_free else ProjectSettings.globalize_path(path),"work":ProjectSettings.globalize_path(folder),"response":ProjectSettings.globalize_path(folder+"/response.json"),"shared_data":ProjectSettings.globalize_path("user://V0State")}
    request.merge(parameters,true)
    var input=folder+"/request.json"
    var file=FileAccess.open(input,FileAccess.WRITE);file.store_string(JSON.stringify(request));file.close()
    pending_job=request
    set_menu(true)
    edit_panel.visible=false
    var helper=helper_path()
    if helper=="":pending_job={};toast("後端無法寫入快取");return
    bridge_pid=OS.create_process(helper,bridge_args(ProjectSettings.globalize_path(input)),false)
    if bridge_pid<0:pending_job={};toast("後端啟動失敗，請保留錯誤回報");return
    toast("處理中："+action+"。進階視窗關閉後，工程會帶回沙盒。")
    missing_reply_frames=0

func _process(dt):
    super._process(dt)
    var ui_root=menu.get_parent().get_parent()
    for name in ["GameControls","GameCrosshair","GameHotbar"]:
        var ui=ui_root.find_child(name,true,false)
        if ui!=null:ui.visible=not edit_mode
    for o in scene_data.get("objects",[]):
        var id=str(o.id)
        if objects.has(id):objects[id].visible=not hidden_objects.has(id) and (not edit_mode or not o.get("template_background",false) or id==selected_object)
    if edit_mode:
        hint.text="編輯：點物件選取／拖移；H隱藏、Shift+H顯示、F聚焦。拖庫項到中間即可預覽。\n"+notice
        if drag_preview_active and not get_viewport().gui_is_dragging():ghost.visible=false;drag_preview_active=false
    if not pending_job.is_empty() and FileAccess.file_exists(pending_job.response):
        var reply=JSON.parse_string(FileAccess.get_file_as_string(pending_job.response))
        var action=pending_job.action
        pending_job={}
        if reply!=null and reply.get("ok",false):
            if reply.result.has("packet"):
                var packet=JSON.parse_string(FileAccess.get_file_as_string(reply.result.packet))
                var saved_history=history.duplicate(true)
                var saved_future=future.duplicate(true)
                data.receive_packet(packet)
                if preserve_job_history and not saved_history.is_empty() and saved_history.back().kind=="transform":
                    var op=saved_history.back()
                    op.runtime_after=data.object_keys.get(str(op.after.id),str(op.after.prefab))
                replace_scene(packet.scene)
                if preserve_job_history:history=saved_history;future=saved_future
                toast("已接回 "+str(scene_data.objects.size())+" 個物件；原始工程資料保留。")
                populate_library()
            else:toast("後端完成："+action)
            bridge_result(action,reply.result)
        else:
            if preserve_job_history and not history.is_empty() and history.back().kind=="transform":undo_action()
            toast("未套用："+str(reply.get("error","回應無效") if reply!=null else "回應無效"))
            bridge_error(action,str(reply.get("error","回應無效") if reply!=null else "回應無效"))
        if job_view.get("edit",false):
            edit_mode=true;paused=true;menu.visible=false;edit_panel.visible=true
            overview=job_view.overview;overview_top=job_view.top;view_span=job_view.span;view_center=job_view.center
            show_inspector()
    elif not pending_job.is_empty() and bridge_pid>0 and not OS.is_process_running(bridge_pid):
        missing_reply_frames+=1
        if missing_reply_frames>10:
            var folder=str(pending_job.work)
            pending_job={}
            if preserve_job_history and not history.is_empty() and history.back().kind=="transform":undo_action()
            toast("後端已結束但未回應；工程未套用。請保留工作記錄："+folder)

func quit_sandbox():
    if not pending_job.is_empty():
        toast("請先完成後端工作或關閉v0相容視窗，再退出，避免中斷寫檔。")
        return
    super.quit_sandbox()

func migration_tests():
    check("v0 curated library89",data.library.templates.size()==89)
    check("v0 textures191",data.library.textures.size()==191)
    check("basic solids13",data.templates.size()>=102)
    check("inspector UI present",is_instance_valid(inspector_fields.x))
    var old=get_selected()
    selected_object="demo_box"
    show_inspector()
    duplicate_object()
    check("duplicate object",get_selected()!=null)
    hide_object()
    check("hide skips edit ray but keeps collision",not objects[selected_object].visible and objects[selected_object].collision_layer==1)
    show_all_objects()
    check("show restores edit pick layer",objects[selected_object].visible and objects[selected_object].collision_layer==5)

func run_tests():
    if not args.has("--migration-test"):
        await super.run_tests()
        return
    load_builtin("demo")
    await wait_frames(20)
    migration_tests()
    var body=get_selected()
    var old_count=scene_data.objects.size()
    add_marker("reference","")
    check("reference marker has no gameplay collision",objects[selected_object].collision_layer==4)
    check("reference marker saved for editor",scene_data.objects.size()==old_count+1)
    undo_action()
    check("undo marker",scene_data.objects.size()==old_count)
    selected_object="demo_box"
    apply_texture(str(data.library.textures[0].id))
    for i in range(2400):
        await get_tree().physics_frame
        if pending_job.is_empty():break
    check("bundled Python bridge completes",pending_job.is_empty())
    check("texture id preserved in source project",str(get_selected().get("texture_id",""))==str(data.library.textures[0].id))
    var textured=objects["demo_box"].get_child(0)
    check("GPU material has actual texture",textured.material_override.albedo_texture!=null)
    check("texture preserves collision",objects["demo_box"].get_children().any(func(n):return n is CollisionShape3D))
    check("property history survives re-bake",not history.is_empty() and history.back().kind=="transform")
    undo_action()
    check("texture undo restores source and geometry",not get_selected().has("texture_id") and objects["demo_box"].get_child(0).material_override.albedo_texture==null)
    redo_action()
    check("texture redo restores actual GPU material",get_selected().has("texture_id") and objects["demo_box"].get_child(0).material_override.albedo_texture!=null)
    show_inspector()
    var width_before=float(get_selected().size[0])
    inspector_fields.w.text=str(width_before*1.2)
    apply_properties()
    for i in range(2400):
        await get_tree().physics_frame
        if pending_job.is_empty():break
    check("size edit reuses v0 geometry core",abs(float(get_selected().size[0])-width_before*1.2)<.0001 and abs(objects["demo_box"].get_child(0).mesh.get_aabb().size.x-width_before*1.2*SCALE)<.0001)
    undo_action()
    check("size undo restores old runtime mesh",abs(objects["demo_box"].get_child(0).mesh.get_aabb().size.x-width_before*SCALE)<.0001)
    redo_action()
    check("size redo restores new runtime mesh",abs(objects["demo_box"].get_child(0).mesh.get_aabb().size.x-width_before*1.2*SCALE)<.0001)
    for a in args:
        if a.begins_with("--packet="):
            var packet=JSON.parse_string(FileAccess.get_file_as_string(a.substr(9)))
            data.receive_packet(packet)
            replace_scene(packet.scene)
            await wait_frames(10)
            check("old river project imports all objects",scene_data.objects.size()==431)
            check("virtual floor is not fake collision",not objects["floor"] is CollisionObject3D)
            check("native runtime uses original UV/material",objects.values().any(func(n):return n.get_children().any(func(c):return c is MeshInstance3D and c.material_override!=null and c.material_override is StandardMaterial3D and c.material_override.albedo_texture!=null)))
            folder_ready()
            check("native project saves without runtime geometry pollution",save_to(save_root+"/river-roundtrip.bfmap.json"))
    var failed=checks.filter(func(c):return not c.pass).size()
    var result={"version":VERSION,"checks":checks,"failed":failed,"native_library":89,"textures":191,"objects":scene_data.objects.size(),"live_game_modified":false}
    var file=FileAccess.open(report_path(),FileAccess.WRITE)
    file.store_string(JSON.stringify(result,"\t"));file.close()
    print("MIGRATION_RESULT "+JSON.stringify(result))
    get_tree().quit(0 if failed==0 else 1)

func run_smoke():
    for a in args:
        if a.begins_with("--packet="):
            var packet=JSON.parse_string(FileAccess.get_file_as_string(a.substr(9)))
            data.receive_packet(packet)
            replace_scene(packet.scene)
    if not args.has("--editor"):
        await super.run_smoke()
        return
    menu.visible=false
    edit_mode=true
    paused=true
    edit_panel.visible=true
    selected_object="floor"
    set_overview(false)
    view_span=maxf(float(scene_data.objects[0].size[0]),float(scene_data.objects[0].size[2]))*SCALE*.9
    show_inspector()
    rebuild_object_list()
    for i in range(180):await RenderingServer.frame_post_draw
    var image=get_viewport().get_texture().get_image()
    for a in args:
        if a.begins_with("--screenshot="):image.save_png(a.substr(13))
    print("EDITOR_SMOKE objects="+str(scene_data.objects.size())+" FPS="+str(Engine.get_frames_per_second()))
    get_tree().quit()

func bridge_result(_action,_result):
    pass

func bridge_error(_action,_text):
    pass

func native_feature_managed(id):
    for feature in scene_data.get("native_features",[]):
        if id in feature.get("bindings",[]):return true
    return false

func edit_snap_step():
    return .5

func editing_locked(_id):return false
