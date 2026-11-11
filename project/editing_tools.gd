extends RefCounted
var host
var ids=[]
var status:Label
var fields=[]
var grid:SpinBox
var snap:CheckBox
var pivot_choice:OptionButton
var ready=false
var syncing=false
var last_primary=""
var panel_index=-1
var component_hashes={}
var component_delete:ConfirmationDialog
var component_delete_pending={}
var group_drag_toggle:CheckBox
var group_drag_ids=[]
var group_drag_primary=""
var group_drag={}
var group_drag_commits=0
var component_name:LineEdit
var component_choice:OptionButton
var component_anchor=[]
var component_pending={}

func setup(h):
    host=h
    var scroll=ScrollContainer.new();scroll.name="多選工具";host.workspace_inspector_tabs.add_child(scroll)
    panel_index=scroll.get_index();scroll.horizontal_scroll_mode=ScrollContainer.SCROLL_MODE_DISABLED
    var box=VBoxContainer.new();box.size_flags_horizontal=Control.SIZE_EXPAND_FILL;scroll.add_child(box)
    status=Label.new();status.autowrap_mode=TextServer.AUTOWRAP_WORD_SMART;box.add_child(status)
    var note=Label.new();note.text="在場景清單按Ctrl／Shift多選；\n對齊以最後點選物件為基準。\n右側屬性仍只修改主選物件。";note.autowrap_mode=TextServer.AUTOWRAP_WORD_SMART;box.add_child(note)
    group_drag_toggle=CheckBox.new();group_drag_toggle.text="群組拖曳｜固定目前選取";box.add_child(group_drag_toggle);group_drag_toggle.toggled.connect(set_group_drag)
    var movegrid=GridContainer.new();movegrid.columns=2;box.add_child(movegrid)
    for axis in ["ΔX","ΔY","ΔZ"]:
        var l=Label.new();l.text=axis;movegrid.add_child(l)
        var value=SpinBox.new();value.min_value=-50000;value.max_value=50000;value.step=1;value.custom_minimum_size.x=135;movegrid.add_child(value);fields.append(value)
    button(box,"整批移動",func():move_selection([fields[0].value,fields[1].value,fields[2].value]))
    pivot_choice=OptionButton.new();pivot_choice.add_item("旋轉軸：群組包圍盒中心");pivot_choice.add_item("旋轉軸：主選物件");pivot_choice.fit_to_longest_item=false;box.add_child(pivot_choice)
    button(box,"整組旋轉90°",func():rotate_selection(90))
    button(box,"底部對齊主選物件",func():align_selection("bottom"))
    button(box,"X中心對齊主選物件",func():align_selection("x"))
    button(box,"Z中心對齊主選物件",func():align_selection("z"))
    button(box,"各自貼到下方實體地面",ground_selection)
    button(box,"整批複製（使用上方Δ位移）",func():duplicate_selection([fields[0].value,fields[1].value,fields[2].value]))
    button(box,"整批刪除（可一次復原）",delete_selection)
    snap=CheckBox.new();snap.text="放置／拖曳網格吸附";snap.button_pressed=host.snapping;box.add_child(snap);snap.toggled.connect(func(v):host.snapping=v)
    var label=Label.new();label.text="吸附間距（原生單位）";box.add_child(label)
    grid=SpinBox.new();grid.min_value=.01;grid.max_value=1000;grid.step=.01;grid.value=5;box.add_child(grid)
    var components_label=Label.new();components_label.text="自己的組件（只保存選中依賴）";box.add_child(components_label)
    component_name=LineEdit.new();component_name.placeholder_text="組件名稱；同名更新同一份";box.add_child(component_name)
    button(box,"把選取保存為組件",save_component)
    component_choice=OptionButton.new();component_choice.fit_to_longest_item=false;component_choice.clip_text=true;component_choice.add_item("先重新整理組件庫");box.add_child(component_choice)
    button(box,"重新整理組件庫",func():if host.pending_job.is_empty():host.request_job("component-list"))
    button(box,"刪除庫內選取組件…（不刪場景）",ask_delete_component)
    component_delete=ConfirmationDialog.new();component_delete.title="刪除自己的組件";host.workspace_root.add_child(component_delete);component_delete.confirmed.connect(confirm_delete_component)
    var coords=GridContainer.new();coords.columns=2;box.add_child(coords)
    for axis in ["插入X","插入底部Y","插入Z"]:
        var l=Label.new();l.text=axis;coords.add_child(l);var n=SpinBox.new();n.min_value=-50000;n.max_value=50000;n.step=1;coords.add_child(n);component_anchor.append(n)
    button(box,"插入選取組件（可整批復原）",insert_component)
    var scene_tab=host.workspace_inspector_tabs.get_tab_control(1)
    button(scene_tab,"多選／對齊工具…",func():host.workspace_inspector_tabs.current_tab=panel_index)
    for c in host.object_list.item_selected.get_connections():host.object_list.item_selected.disconnect(c.callable)
    host.object_list.select_mode=ItemList.SELECT_MULTI
    host.object_list.multi_selected.connect(on_list_selection)
    host.object_list.item_clicked.connect(func(index,_at,mouse_button):
        var id=str(host.object_list.get_item_metadata(index))
        if mouse_button==MOUSE_BUTTON_LEFT and ids.has(id):
            host.selected_object=id;last_primary=id;host.show_inspector();refresh())
    ready=true;refresh()

func button(parent,text,fn):
    var b=Button.new();b.text=text;parent.add_child(b);b.pressed.connect(fn);return b

func object_for(id,scene={}):
    var data=host.scene_data if scene.is_empty() else scene
    for o in data.get("objects",[]):
        if str(o.id)==str(id):return o
    return null

func set_selection(values,primary=""):
    ids=[]
    for id in values:
        if str(id)!="floor" and object_for(str(id))!=null and not ids.has(str(id)):ids.append(str(id))
    host.selected_object="floor" if primary=="floor" and ids.is_empty() and object_for("floor")!=null else (primary if ids.has(primary) else (str(ids.back()) if not ids.is_empty() else ""))
    last_primary=host.selected_object;sync_list();refresh()

func on_list_selection(index,selected):
    if syncing:return
    if group_drag_toggle.button_pressed:
        set_selection(group_drag_ids,group_drag_primary);host.toast("群組拖曳已固定選取；先取消勾選再改選。");return
    var id=str(host.object_list.get_item_metadata(index))
    if selected and id!="floor" and not ids.has(id):ids.append(id)
    elif not selected:ids.erase(id)
    host.selected_object=id if selected else (str(ids.back()) if not ids.is_empty() else "")
    last_primary=host.selected_object;host.show_inspector();refresh()

func sync_list():
    if not ready:return
    syncing=true;host.object_list.deselect_all()
    for i in range(host.object_list.item_count):
        var id=str(host.object_list.get_item_metadata(i))
        if ids.has(id) or (id=="floor" and host.selected_object=="floor"):host.object_list.select(i,false)
    syncing=false

func tick():
    if not ready:return
    var kept=ids.filter(func(id):return object_for(id)!=null)
    if kept.size()!=ids.size() or (host.selected_object!="" and object_for(host.selected_object)==null):set_selection(kept,host.selected_object)
    if host.selected_object!=last_primary:
        set_selection([host.selected_object],host.selected_object)
    if snap.button_pressed!=host.snapping:snap.set_pressed_no_signal(host.snapping)

func refresh():
    if not ready:return
    status.text="已選 "+str(ids.size())+" 件\n主選："+host.selected_object

func validated():
    if host.productivity.ready and not host.productivity.can_save():return false
    if not host.pending_job.is_empty():host.toast("後端工作中，未修改選取。");return false
    if ids.is_empty():host.toast("先在場景清單選取物件；floor不可批次編輯。");return false
    for id in ids:
        var o=object_for(id)
        if host.productivity.ready and host.productivity.locked(id):host.toast("多選含鎖定物件，整批未修改。");return false
        if o==null or host.native_feature_managed(id) or o.get("runtime_role","") in ["per_exit_start_boundary","native_team_start_boundary"]:
            host.toast("選取含受控原生組件：請使用專用整組工具，未套用任何修改。");return false
        for group in host.forest_groups().values():
            if id in group.get("object_ids",[]):host.toast("選取含森林生成組件，請用森林整組工具；整批未修改。");return false
        for values in [o.get("position",[]),o.get("size",[])]:
            if values.size()!=3:return false
            for v in values:
                if not is_finite(float(v)):return false
    return true

func bounds(o):
    var angle=deg_to_rad(float(o.get("rotation",0)));var c=absf(cos(angle));var s=absf(sin(angle))
    var size=Vector3(c*float(o.size[0])+s*float(o.size[2]),float(o.size[1]),s*float(o.size[0])+c*float(o.size[2]))
    return AABB(Vector3(float(o.position[0]),float(o.position[1]),float(o.position[2]))-size/2,size)

func commit(after,new_ids,after_mapping={},primary_after=""):
    for o in after.objects:
        if not ids.has(str(o.id)) and not new_ids.has(str(o.id)):continue
        for v in o.position:
            if not is_finite(float(v)) or absf(float(v))>50000:host.toast("結果超出安全座標，整批未修改。");return false
    if JSON.stringify(host.scene_data)==JSON.stringify(after):return false
    var hidden=host.hidden_objects.duplicate(true)
    var primary=primary_after if new_ids.has(primary_after) else (host.selected_object if new_ids.has(host.selected_object) else (str(new_ids.back()) if not new_ids.is_empty() else ""))
    var op={"kind":"workspace_scene","before":host.scene_data.duplicate(true),"after":after,"mapping_before":host.data.object_keys.duplicate(true),"mapping_after":host.data.object_keys.duplicate(true) if after_mapping.is_empty() else after_mapping,"batch_selection_before":ids.duplicate(),"batch_selection_after":new_ids.duplicate(),"batch_primary_before":host.selected_object,"batch_primary_after":primary,"batch_hidden_before":hidden,"batch_hidden_after":hidden.duplicate(true),"batch_phase_before":host.start_phase,"batch_phase_after":host.start_phase}
    host.history.append(op);host.future.clear();host.workspace_restore_operation(op,true);return true

func restore_ui(op,forward):
    host.hidden_objects=(op.batch_hidden_after if forward else op.batch_hidden_before).duplicate(true)
    for id in host.objects:
        var node=host.objects[id];node.visible=not host.hidden_objects.has(id);host.data.set_pick_enabled(node,node.visible)
    set_selection(op.batch_selection_after if forward else op.batch_selection_before,op.batch_primary_after if forward else op.batch_primary_before)
    host.start_phase=op.get("batch_phase_after",true) if forward else op.get("batch_phase_before",true)
    host.apply_start_phase()

func move_selection(delta):
    if not validated():return false
    if delta.size()!=3 or delta.any(func(v):return not is_finite(float(v))):return false
    var after=host.scene_data.duplicate(true)
    for id in ids:
        var o=object_for(id,after)
        for j in range(3):o.position[j]=float(o.position[j])+float(delta[j])
    return commit(after,ids)

func rotate_selection(degrees):
    if not validated() or not is_finite(float(degrees)):return false
    var box=bounds(object_for(ids[0]))
    for id in ids:box=box.merge(bounds(object_for(id)))
    var pivot=box.get_center()
    if pivot_choice.selected==1:
        var p=object_for(host.selected_object).position;pivot=Vector3(p[0],p[1],p[2])
    var after=host.scene_data.duplicate(true);var rad=deg_to_rad(float(degrees));var c=cos(rad);var s=sin(rad)
    for id in ids:
        var o=object_for(id,after);var x=float(o.position[0])-pivot.x;var z=float(o.position[2])-pivot.z
        o.position[0]=pivot.x+c*x-s*z;o.position[2]=pivot.z+s*x+c*z;o.rotation=fposmod(float(o.get("rotation",0))+degrees,360)
    return commit(after,ids)

func align_selection(axis):
    if not validated() or axis not in ["bottom","x","z"]:return false
    var ref=bounds(object_for(host.selected_object));var after=host.scene_data.duplicate(true)
    for id in ids:
        var o=object_for(id,after)
        if axis=="bottom":o.position[1]=ref.position.y+float(o.size[1])/2
        elif axis=="x":o.position[0]=ref.get_center().x
        else:o.position[2]=ref.get_center().z
    return commit(after,ids)

func ground_selection():
    if not validated():return false
    var excluded=[host.player.get_rid()]
    for id in ids:
        if host.objects.has(id):collect_rids(host.objects[id],excluded)
    var after=host.scene_data.duplicate(true)
    for id in ids:
        var o=object_for(id,after);var foot=float(o.position[1])-float(o.size[1])/2
        var ray=PhysicsRayQueryParameters3D.create(host.data.bf([o.position[0],foot+.01,o.position[2]]),host.data.bf([o.position[0],-50000,o.position[2]]),1,excluded)
        var hit=host.get_world_3d().direct_space_state.intersect_ray(ray)
        if hit.is_empty():host.toast("有物件下方沒有實體地面，整批未修改。");return false
        o.position[1]=float(host.data.to_bf(hit.position)[1])+float(o.size[1])/2
    return commit(after,ids)

func collect_rids(node,list):
    if node is CollisionObject3D:list.append(node.get_rid())
    for child in node.get_children():collect_rids(child,list)

func duplicate_selection(delta):
    if not validated() or delta.size()!=3 or delta.any(func(v):return not is_finite(float(v))):return false
    var after=host.scene_data.duplicate(true);var new_ids=[];var mapping=host.data.object_keys.duplicate(true)
    for id in ids:
        var copy=object_for(id).duplicate(true);copy.id="batch_"+str(Time.get_ticks_usec())+"_"+str(new_ids.size())
        for j in range(3):copy.position[j]=float(copy.position[j])+float(delta[j])
        if mapping.has(id):mapping[copy.id]=mapping[id]
        after.objects.append(copy);new_ids.append(copy.id)
    if after.objects.size()>int(host.features.get("max_objects",1000)):host.toast("超出工程物件上限，未複製。");return false
    var primary=new_ids[ids.find(host.selected_object)] if ids.has(host.selected_object) else str(new_ids.back())
    return commit(after,new_ids,mapping,primary)

func delete_selection():
    if not validated():return false
    var after=host.scene_data.duplicate(true);after.objects=after.objects.filter(func(o):return not ids.has(str(o.id)))
    var mapping=host.data.object_keys.duplicate(true)
    for id in ids:mapping.erase(id)
    return commit(after,[],mapping)

func save_component():
    if not validated():return false
    host.request_job("component-capture","",{"object_ids":ids.duplicate(),"name":component_name.text});return true

func insert_component():
    if not host.pending_job.is_empty() or component_choice.selected<0:return false
    var path=component_choice.get_item_metadata(component_choice.selected)
    if not path is String or path=="":host.toast("先選擇組件檔。");return false
    component_pending={"before":host.scene_data.duplicate(true),"history":host.history.duplicate(true),"mapping":host.data.object_keys.duplicate(true),"hidden":host.hidden_objects.duplicate(true),"selection":ids.duplicate(),"primary":host.selected_object,"phase":host.start_phase}
    host.request_job("component-insert","",{"component_path":path,"anchor":[component_anchor[0].value,component_anchor[1].value,component_anchor[2].value]});return true

func bridge_result(action,result):
    if action=="component-list":
        component_choice.clear();component_hashes={}
        for row in result.components:
            var i=component_choice.item_count;component_choice.add_item(str(row.name)+"（"+str(row.objects)+"件）");component_choice.set_item_metadata(i,str(row.path));component_hashes[str(row.path)]=str(row.get("sha256",""))
        if component_choice.item_count==0:component_choice.add_item("尚無自己的組件")
    elif action=="component-capture":
        var row=result.saved_component;component_choice.clear();component_choice.add_item(str(row.name)+"（"+str(row.objects)+"件）");component_choice.set_item_metadata(0,str(row.path));component_hashes[str(row.path)]=str(row.get("sha256",""));host.toast("已保存組件；原工程未修改。")
    elif action=="component-delete":
        host.toast("已刪除庫內組件；已放入場景的物件不變。");host.request_job("component-list")
    elif action=="component-insert" and not component_pending.is_empty():
        var old=component_pending;component_pending={}
        var op={"kind":"workspace_scene","before":old.before,"after":host.scene_data.duplicate(true),"mapping_before":old.mapping,"mapping_after":host.data.object_keys.duplicate(true),"batch_selection_before":old.selection,"batch_selection_after":result.component_inserted_ids,"batch_primary_before":old.primary,"batch_primary_after":str(result.component_inserted_ids.back()),"batch_hidden_before":old.hidden,"batch_hidden_after":old.hidden.duplicate(true),"batch_phase_before":old.phase,"batch_phase_after":old.phase}
        host.history=old.history;host.history.append(op);host.future.clear();restore_ui(op,true);host.rebuild_object_list();host.show_inspector();host.toast("已插入組件；可一次復原。")

func ask_delete_component():
    if not host.pending_job.is_empty() or component_choice.selected<0:return false
    var path=component_choice.get_item_metadata(component_choice.selected)
    if not path is String or not component_hashes.has(path):host.toast("先重新整理並選一件自己的組件。");return false
    component_delete_pending={"component_path":path,"expected_sha256":component_hashes[path],"confirmation":"DELETE_COMPONENT"}
    component_delete.dialog_text="刪除庫內「"+component_choice.get_item_text(component_choice.selected)+"」？\n不刪已放入工程的物件，也不影響原生資源。";component_delete.popup_centered();return true
func confirm_delete_component():
    if host.pending_job.is_empty() and not component_delete_pending.is_empty():host.request_job("component-delete","",component_delete_pending.duplicate())
    component_delete_pending={}
func set_group_drag(on):
    if on:
        if not validated():group_drag_toggle.set_pressed_no_signal(false);return false
        group_drag_ids=ids.duplicate();group_drag_primary=host.selected_object
    else:
        cancel_group_drag();group_drag_ids=[]
    return true
func group_hit(screen):
    var origin=host.camera.project_ray_origin(screen);var ray=host.camera.project_ray_normal(screen)
    for id in group_drag_ids:
        var o=object_for(id)
        if o==null or host.hidden_objects.has(id):continue
        var b=bounds(o);var box=AABB(host.data.bf([b.position.x,b.position.y,b.end.z]),b.size*host.SCALE)
        if box.intersects_ray(origin,ray)!=null:return true
    return false
func group_plane_hit(screen,y):return Plane(Vector3.UP,float(y)*host.SCALE).intersects_ray(host.camera.project_ray_origin(screen),host.camera.project_ray_normal(screen))
func group_input(event):
    if not group_drag_toggle.button_pressed or not host.edit_mode:return false
    if event is InputEventKey and event.pressed and not group_drag.is_empty():
        if event.physical_keycode==KEY_ESCAPE:cancel_group_drag()
        return true
    if event is InputEventMouseButton and event.button_index==MOUSE_BUTTON_LEFT:
        if event.pressed:
            if not group_hit(event.position) or not validated():return true
            var point=group_plane_hit(event.position,object_for(group_drag_primary).position[1])
            if point==null:return true
            var positions={}
            for id in group_drag_ids:positions[id]=host.objects[id].position
            group_drag={"before":host.scene_data.duplicate(true),"point":point,"y":object_for(group_drag_primary).position[1],"nodes":positions,"moved":false}
        elif not group_drag.is_empty():finish_group_drag()
        return true
    if event is InputEventMouseMotion and not group_drag.is_empty():
        var hit=group_plane_hit(event.position,group_drag.y)
        if hit==null:return true
        var delta=host.data.to_bf(hit-group_drag.point);delta[1]=0
        if host.snapping:delta[0]=snappedf(delta[0],grid.value);delta[2]=snappedf(delta[2],grid.value)
        for id in group_drag_ids:
            var before=object_for(id,group_drag.before)
            if before==null or object_for(id)==null:cancel_group_drag();return true
            for j in range(3):
                if absf(float(before.position[j])+delta[j])>50000:return true
        for id in group_drag_ids:
            var before=object_for(id,group_drag.before);var o=object_for(id)
            for j in range(3):o.position[j]=float(before.position[j])+delta[j]
            host.objects[id].position=group_drag.nodes[id]+host.data.bf(delta)
        group_drag.moved=delta.any(func(v):return abs(v)>.00001);host.show_inspector();return true
    return false
func finish_group_drag():
    if group_drag.is_empty():return false
    var old=group_drag;group_drag={}
    if not old.moved:return true
    var after=host.scene_data.duplicate(true);host.scene_data=old.before
    var ok=commit(after,group_drag_ids,host.data.object_keys.duplicate(true),group_drag_primary)
    if ok and old.nodes.size()>=2:group_drag_commits+=1
    return ok
func cancel_group_drag():
    if group_drag.is_empty():return
    host.scene_data=group_drag.before
    for id in group_drag.nodes:
        if host.objects.has(id):host.objects[id].position=group_drag.nodes[id]
    group_drag={};host.show_inspector()
