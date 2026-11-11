extends RefCounted
var host
var label:Label
var fields=[]
var apply_button:Button
var add_button:Button
var legacy
var key=""
var apply_count=0
var last_applied_group=""
func setup(h):
    host=h;var scroll=host.workspace_inspector_tabs.get_tab_control(2);legacy=host.forest_ui;legacy.reparent(host.workspace_root)
    var box=VBoxContainer.new();box.size_flags_horizontal=Control.SIZE_EXPAND_FILL;scroll.add_child(box)
    label=Label.new();label.autowrap_mode=TextServer.AUTOWRAP_WORD_SMART;box.add_child(label)
    for axis in ["整組ΔX","整組ΔY","整組ΔZ"]:
        var l=Label.new();l.text=axis;box.add_child(l);var f=SpinBox.new();f.min_value=-50000;f.max_value=50000;f.step=.1;box.add_child(f);fields.append(f)
    apply_button=Button.new();apply_button.text="套用整組平移（一次復原）";box.add_child(apply_button);apply_button.pressed.connect(apply)
    add_button=Button.new();add_button.text="新增逐出口重生牆（3可視＋1不可視）";box.add_child(add_button);add_button.pressed.connect(host.workspace_open_exit_setup)
    legacy.reparent(box);refresh()
func members():
    var o=host.get_selected()
    if o==null:return []
    if o.get("runtime_role","")=="per_exit_start_boundary":return host.scene_data.objects.filter(func(v):return v.get("gate_group","")==o.get("gate_group",""))
    for f in host.scene_data.get("native_features",[]):
        if str(o.id) in f.get("bindings",[]):return host.scene_data.objects.filter(func(v):return str(v.id) in f.bindings)
    return []
func refresh():
    if not is_instance_valid(label):return
    var list=members();legacy.visible=host.forest_selected_group_id()!=""
    var next=host.selected_object+":"+str(list.map(func(v):return v.id))
    if next==key:return
    key=next
    for f in fields:f.value=0;f.visible=not list.is_empty()
    apply_button.disabled=list.is_empty()
    if list.is_empty():label.text="先在場景選一件受控組件子件。\n一般積木請用屬性或多選工具；原生出口可由下方按鈕新增。";return
    var o=host.get_selected();label.text=("逐出口重生牆｜3可視＋1不可視" if o.get("runtime_role","")=="per_exit_start_boundary" else "原生功能整組")+"\n包含 "+str(list.size())+" 件；不拆散控制器。"
func apply():
    var list=members()
    if list.is_empty() or not host.pending_job.is_empty():return false
    if host.productivity.ready and not host.productivity.can_save():return false
    for o in list:
        if host.productivity.locked(str(o.id)):host.toast("整組含鎖定物件，未修改。");return false
    var delta=[fields[0].value,fields[1].value,fields[2].value]
    if delta.all(func(v):return is_zero_approx(v)):return false
    var before=host.scene_data.duplicate(true);var after=before.duplicate(true);var ids=list.map(func(v):return str(v.id))
    for o in after.objects:
        if str(o.id) in ids:
            for j in range(3):
                o.position[j]+=delta[j]
                if absf(o.position[j])>50000:host.toast("座標超出範圍，未修改。");return false
    for f in after.get("native_features",[]):
        if f.get("bindings",[]).any(func(id):return str(id) in ids):
            for j in range(3):f.position[j]+=delta[j]
    var o=host.get_selected()
    for g in after.get("start_barrier_profile",{}).get("groups",[]):
        if str(g.id)==str(o.get("gate_group","")):
            for j in range(3):g.centre[j]+=delta[j]
            g.base_y+=delta[1];g.top_y+=delta[1]
    var op={"kind":"workspace_scene","before":before,"after":after,"mapping_before":host.data.object_keys.duplicate(true),"mapping_after":host.data.object_keys.duplicate(true)};host.history.append(op);host.future.clear();host.workspace_restore_operation(op,true);apply_count+=1;last_applied_group=str(o.get("gate_group",""));key="";refresh();return true
