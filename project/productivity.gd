extends RefCounted
var host
var shortcuts=preload("res://shortcuts.gd").new()
var search:LineEdit
var kind:OptionButton
var palette:Window
var command_search:LineEdit
var commands:ItemList
var actions=[]
var filtered=[]
var scale_choice:OptionButton
var left_on=true
var right_on=true
var ui_scale=1.0
var last_layout=Vector2.ZERO
var views:Window
var cameras=[]
var viewports=[]
var view_boxes=[]
var view_settings=[{"zoom":1.0,"pan":Vector3.ZERO},{"zoom":1.0,"pan":Vector3.ZERO}]
var view_drag=-1
var maximized=-1
var toolbar:HBoxContainer
var section:OptionButton
var ready=false
var filtering=false
const PREF="user://workspace-ui.json"

func setup(h):
    host=h;host.tree_exiting.connect(dispose)
    var scene_tab=host.workspace_inspector_tabs.get_tab_control(1)
    search=LineEdit.new();search.placeholder_text="ID／類型／隊伍／來源ID（Alt點場景循環選）";scene_tab.add_child(search);scene_tab.move_child(search,0);search.text_changed.connect(func(_s):host.rebuild_object_list())
    kind=OptionButton.new()
    for text in ["全部物件","原生模型","基本積木","出生與標記","目前隱藏"]:kind.add_item(text)
    scene_tab.add_child(kind);scene_tab.move_child(kind,1);kind.item_selected.connect(func(_i):host.rebuild_object_list())
    button(scene_tab,"鎖定／解鎖選取",toggle_lock)
    toolbar=host.workspace_buttons[0].get_parent()
    button(toolbar,"命令",open_palette);button(toolbar,"左庫",func():left_on=not left_on;save_ui());button(toolbar,"右欄",func():right_on=not right_on;save_ui())
    scale_choice=OptionButton.new()
    for text in ["UI 100%","UI 115%","UI 130%","UI 150%"]:scale_choice.add_item(text)
    toolbar.add_child(scale_choice);scale_choice.item_selected.connect(func(i):ui_scale=[1.0,1.15,1.3,1.5][i];last_layout=Vector2.ZERO;save_ui())
    if FileAccess.file_exists(PREF):
        var p=JSON.parse_string(FileAccess.get_file_as_string(PREF))
        if p is Dictionary:
            var value=p.get("scale",0);var i=clampi(int(value),0,3) if value is int or value is float else 0
            scale_choice.select(i);ui_scale=[1.0,1.15,1.3,1.5][i];left_on=p.get("left",true)==true;right_on=p.get("right",true)==true
    shortcuts.setup(host)
    palette=Window.new();palette.title="命令面板 · Ctrl+K／Ctrl+P";palette.size=Vector2i(560,440);host.add_child(palette);palette.hide();palette.close_requested.connect(func():palette.hide())
    var box=VBoxContainer.new();box.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT);palette.add_child(box)
    command_search=LineEdit.new();command_search.placeholder_text="搜尋命令或工具名稱";box.add_child(command_search);commands=ItemList.new();commands.size_flags_vertical=Control.SIZE_EXPAND_FILL;box.add_child(commands)
    command_search.text_changed.connect(func(_s):fill_commands());command_search.text_submitted.connect(func(_s):run_command(0 if commands.get_selected_items().is_empty() else commands.get_selected_items()[0]));commands.item_activated.connect(run_command)
    actions=[{"name":"新建工程","call":host.workspace_new},{"name":"開啟工程","call":func():host.dialog.popup_centered_ratio(.75)},{"name":"儲存工程 Ctrl+S","call":host.workspace_save_project},{"name":"另存工程 Ctrl+Shift+S","call":func():host.workspace_save.popup_centered_ratio(.7)},{"name":"復原 Ctrl+Z","call":host.undo_action},{"name":"重做 Ctrl+Y","call":host.redo_action},{"name":"2D俯視 Ctrl+1","call":host.workspace_set_mode.bind("2D")},{"name":"3D編輯 Ctrl+2","call":host.workspace_set_mode.bind("3D")},{"name":"角色預覽 Ctrl+3","call":host.workspace_set_mode.bind("角色")},{"name":"適合視窗","call":host.workspace_fit},{"name":"同步俯視與側視","call":open_views},{"name":"聚焦選取","call":host.focus_object}]
    for i in range(host.design_tools.tools.size()):actions.append({"name":str(host.design_tools.tools[i].name),"call":open_design.bind(i)})
    for i in range(host.workspace_inspector_tabs.get_tab_count()):actions.append({"name":"工具頁："+host.workspace_inspector_tabs.get_tab_title(i),"call":show_tab.bind(i)})
    section=OptionButton.new();section.fit_to_longest_item=false;section.clip_text=true;section.tooltip_text="右側工具分區；Ctrl+K可搜尋全部命令"
    for i in range(host.workspace_inspector_tabs.get_tab_count()):section.add_item(host.workspace_inspector_tabs.get_tab_title(i))
    var parent=host.workspace_inspector_tabs.get_parent();parent.add_child(section);parent.move_child(section,0);section.item_selected.connect(func(i):host.workspace_inspector_tabs.current_tab=i)
    host.workspace_inspector_tabs.tabs_visible=false
    ready=true;host.rebuild_object_list();tick()

func button(parent,text,fn):
    var b=Button.new();b.text=text;parent.add_child(b);b.pressed.connect(fn)
func show_tab(i):right_on=true;host.workspace_inspector_tabs.current_tab=i
func open_design(i):
    show_tab(6);host.design_tools.choice.select(i);host.design_tools.fill_form()
    # Resolve the actual tab rather than assuming indices after future extensions.
    for j in range(host.workspace_inspector_tabs.get_tab_count()):
        if host.workspace_inspector_tabs.get_tab_title(j)=="設計檢查":host.workspace_inspector_tabs.current_tab=j
func open_palette():
    command_search.text="";fill_commands();palette.popup_centered();command_search.grab_focus()
func fill_commands():
    commands.clear();filtered=[];var q=command_search.text.to_lower().strip_edges()
    for i in range(actions.size()):
        if q=="" or str(actions[i].name).to_lower().contains(q):commands.add_item(shortcuts.action_label(str(actions[i].name)));filtered.append(i)
    if commands.item_count:commands.select(0)
func run_command(i):
    if i<0 or i>=filtered.size():return false
    var fn=actions[filtered[i]].call;palette.hide();fn.call();return true
func handle_key(event):
    if not ready or not event is InputEventKey or not event.pressed or event.echo:return false
    var key=event.physical_keycode if event.physical_keycode else event.keycode
    if event.ctrl_pressed and key in [KEY_K,KEY_P]:open_palette();return true
    var focus=host.get_viewport().gui_get_focus_owner()
    if is_instance_valid(focus) and (focus is LineEdit or focus is TextEdit):return false
    return shortcuts.handle(event)

func filter_outline():
    if not ready or filtering:return
    filtering=true;var rows=[];var q=search.text.to_lower().strip_edges();var locks=host.scene_data.get("editor_design",{}).get("locked_ids",[])
    for i in range(host.object_list.item_count):
        var id=str(host.object_list.get_item_metadata(i));var o=host.editing_tools.object_for(id)
        if o==null:continue
        var native=str(o.prefab)=="native";var marker=str(o.prefab) in ["spawn","reference"]
        if kind.selected==1 and not native:continue
        if kind.selected==2 and (native or marker):continue
        if kind.selected==3 and not marker:continue
        if kind.selected==4 and not host.hidden_objects.has(id):continue
        var text=id+" "+str(o.prefab)+" "+str(o.get("asset_id",""))+" "+str(o.get("team",""))
        if q!="" and not text.to_lower().contains(q):continue
        rows.append({"id":id,"text":("[鎖定] " if locks.has(id) else "")+host.object_list.get_item_text(i)})
    host.object_list.clear()
    for row in rows:
        var i=host.object_list.add_item(row.text);host.object_list.set_item_metadata(i,row.id)
    filtering=false
func locked(id):return host.scene_data.get("editor_design",{}).get("locked_ids",[]).has(id)
func toggle_lock():
    var ids=host.editing_tools.ids
    if ids.is_empty():return false
    var after=host.scene_data.duplicate(true)
    if not after.has("editor_design"):after.editor_design={}
    var locks=after.editor_design.get("locked_ids",[]).duplicate();var all_locked=ids.all(func(id):return locks.has(id))
    for id in ids:
        if all_locked:locks.erase(id)
        elif not locks.has(id):locks.append(id)
    after.editor_design.locked_ids=locks;return host.editing_tools.commit(after,ids)
func can_save():
    if host.get_selected()==null:return true
    for field in host.inspector_fields:
        var input=host.inspector_fields[field]
        if not input.editable:continue
        var before=str(host.inspector_display_text.get(field,input.text))
        if before!=input.text and (not input.text.is_valid_float() or not before.is_valid_float() or float(input.text)!=float(before)):
            host.toast("屬性欄還有未套用內容；先套用或復原欄位，再保存，避免以為已保存修改。");return false
    return true
func save_ui():
    var f=FileAccess.open(PREF,FileAccess.WRITE)
    if f!=null:f.store_string(JSON.stringify({"scale":scale_choice.selected,"left":left_on,"right":right_on}));f.close()
func tick():
    if not ready:return
    if section.selected!=host.workspace_inspector_tabs.current_tab:section.select(host.workspace_inspector_tabs.current_tab)
    var logical_width=host.get_viewport().get_visible_rect().size.x/ui_scale
    host.workspace_left.visible=left_on and host.edit_mode and (logical_width>=840 or not right_on);host.workspace_right.visible=right_on and host.edit_mode
    var screen=host.get_viewport().get_visible_rect().size
    if screen!=last_layout:
        last_layout=screen;host.workspace_root.scale=Vector2.ONE*ui_scale;host.workspace_root.offset_right=screen.x/ui_scale-screen.x;host.workspace_root.offset_bottom=screen.y/ui_scale-screen.y
        var w=screen.x/ui_scale
        for b in host.workspace_buttons:
            if b.get_parent()==toolbar:b.visible=w>=1100 or b.text in ["新建","開啟","儲存","工具 / 匯出"]
        host.workspace_left.offset_right=mini(342,maxf(280,w*.28));host.workspace_right.offset_left=-mini(294,maxf(280,w*.26))
    if host.library_browser.mode.selected==1:
        host.assets_list.max_columns=2 if host.assets_list.size.x>=300 else 1
    if is_instance_valid(views) and views.visible:
        for i in range(cameras.size()):
            var camera=cameras[i];var span=maxf(5,host.view_span*view_settings[i].zoom);var center=host.view_center+view_settings[i].pan;camera.size=span;camera.position=center+(Vector3(0,span*3,0) if i==0 else Vector3(span*3,span*.1,0));camera.look_at(center,Vector3.FORWARD if i==0 else Vector3.UP)
func open_views():
    if not is_instance_valid(views):
        views=Window.new();views.title="同步視圖 · 共用同一工程";views.size=Vector2i(680,360);host.add_child(views);views.close_requested.connect(close_views)
        var row=HBoxContainer.new();row.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT);views.add_child(row)
        for i in range(2):
            var pane=VBoxContainer.new();pane.size_flags_horizontal=Control.SIZE_EXPAND_FILL;pane.size_flags_vertical=Control.SIZE_EXPAND_FILL;row.add_child(pane);view_boxes.append(pane)
            var title=Label.new();title.text=("俯視" if i==0 else "側視")+" · 右拖平移／滾輪縮放";pane.add_child(title)
            button(pane,"最大化／還原此視圖",maximize_view.bind(i))
            var box=SubViewportContainer.new();box.stretch=true;box.size_flags_horizontal=Control.SIZE_EXPAND_FILL;box.size_flags_vertical=Control.SIZE_EXPAND_FILL;pane.add_child(box)
            var viewport=SubViewport.new();viewport.size=Vector2i(330,330);viewport.world_3d=host.get_world_3d();viewport.render_target_update_mode=SubViewport.UPDATE_ALWAYS;box.add_child(viewport);viewports.append(viewport)
            var camera=Camera3D.new();camera.projection=Camera3D.PROJECTION_ORTHOGONAL;camera.near=.05;camera.far=50000;viewport.add_child(camera);camera.current=true;cameras.append(camera)
            box.gui_input.connect(pick_view.bind(camera,box,viewport))
    for viewport in viewports:viewport.render_target_update_mode=SubViewport.UPDATE_ALWAYS
    views.popup_centered();tick()
func pick_view(event,camera,box,viewport):
    var index=cameras.find(camera)
    if event is InputEventMouseButton:
        if event.button_index==MOUSE_BUTTON_RIGHT:view_drag=index if event.pressed else -1;box.accept_event();return
        if event.pressed and event.button_index in [MOUSE_BUTTON_WHEEL_UP,MOUSE_BUTTON_WHEEL_DOWN]:view_settings[index].zoom=clampf(view_settings[index].zoom*(.85 if event.button_index==MOUSE_BUTTON_WHEEL_UP else 1.18),.05,20);box.accept_event();return
    if event is InputEventMouseMotion and view_drag==index and event.button_mask&MOUSE_BUTTON_MASK_RIGHT:
        var units=camera.size/maxf(1,box.size.y);view_settings[index].pan+=(-camera.global_basis.x*event.relative.x+camera.global_basis.y*event.relative.y)*units;box.accept_event();return
    if not event is InputEventMouseButton or not event.pressed or event.button_index!=MOUSE_BUTTON_LEFT:return
    var at=event.position*Vector2(viewport.size)/box.size;var from=camera.project_ray_origin(at);var to=from+camera.project_ray_normal(at)*50000
    var hit=host.get_world_3d().direct_space_state.intersect_ray(PhysicsRayQueryParameters3D.create(from,to,4))
    if not hit.is_empty():
        var id=str(hit.collider.get_meta("object_id",""))
        if id!="":host.editing_tools.set_selection([id],id);host.show_inspector()

func close_views():
    views.hide()
    for viewport in viewports:viewport.render_target_update_mode=SubViewport.UPDATE_DISABLED

func cycle_at(screen):
    if not host.pending_job.is_empty() or not can_save():return false
    var origin=host.camera.project_ray_origin(screen);var end=origin+host.camera.project_ray_normal(screen)*50000
    var excluded=[];var ids=[]
    for i in range(128):
        var query=PhysicsRayQueryParameters3D.create(origin,end,4);query.exclude=excluded
        var hit=host.get_world_3d().direct_space_state.intersect_ray(query)
        if hit.is_empty():break
        excluded.append(hit.rid);var id=str(hit.collider.get_meta("object_id",""))
        if id!="" and id!="floor" and not ids.has(id) and not host.hidden_objects.has(id):ids.append(id)
    if ids.is_empty():host.toast("此位置沒有可選物件。");return false
    var index=(ids.find(host.selected_object)+1)%ids.size();host.editing_tools.set_selection([ids[index]],ids[index]);host.show_inspector();host.toast("重疊選取 "+str(index+1)+"/"+str(ids.size())+" · "+ids[index]);return true

func maximize_view(index):
    maximized=-1 if maximized==index else index
    for i in range(view_boxes.size()):view_boxes[i].visible=maximized<0 or maximized==i
    views.size=Vector2i(680,360) if maximized<0 else Vector2i(900,520)

func dispose():
    # Bound methods stored in actions otherwise form RefCounted self-cycles.
    actions.clear();filtered.clear();shortcuts.actions.clear();shortcuts.host=null
    cameras.clear();viewports.clear();view_boxes.clear()
