extends VBoxContainer
## Parametric Forest workshop. All geometry changes use baked backend recipes.
var host
var catalog={}
var presets=[]
var filtered=[]
var selected_preset={}
var fields={}
var edit_group=""
var last_selection_group=""
var changing=false
var preview_delay=-1.0
var search:LineEdit
var result_count:Label
var cutaway_button:CheckButton
var family:OptionButton
var choices:ItemList
var description:Label
var parameter_grid:GridContainer
var coordinates={}
var status:Label
var mode_label:Label
var guidance:Label
var grid_step:SpinBox
var auto_ground:CheckBox
var update_button:Button
var target_group:OptionButton
var target_port:OptionButton
var own_port:OptionButton
var preview_ports=[]

func setup(owner):
    host=owner;name="森林工坊"
    size_flags_horizontal=Control.SIZE_EXPAND_FILL
    var title=Label.new();title.text="森林工坊｜地形 → 院落 → 橋坡 → 掩體";title.add_theme_font_size_override("font_size",14);add_child(title)
    var quick=HBoxContainer.new();add_child(quick);button("拿起放置",func():host.forest_begin_placement(),quick);button("更新整組",func():host.forest_commit(true),quick);button("選組參數",func():sync_selection(true),quick)
    var frequent=HBoxContainer.new();add_child(frequent)
    button("座標新增整組",func():host.forest_commit(false),frequent)
    cutaway_button=CheckButton.new();cutaway_button.text="剖視／看下層";cutaway_button.tooltip_text="僅隱藏屋頂／覆土視覺及編輯拾取，實體碰撞與匯出不變。";cutaway_button.toggled.connect(func(value):host.forest_set_cutaway(value));frequent.add_child(cutaway_button)
    search=LineEdit.new();search.placeholder_text="搜尋用途／名稱／id／P1 P2 P3";search.clear_button_enabled=true;search.text_changed.connect(func(_q):fill_choices());add_child(search)
    result_count=Label.new();result_count.text="正在讀取組件用途索引";add_child(result_count)
    var note=Label.new();note.text="尺寸以原生單位u表示。調參數會重建幾何／UV，\n不是硬拉原生模型；不更動無敵與出生牆規則。";note.autowrap_mode=TextServer.AUTOWRAP_WORD_SMART;note.custom_minimum_size.x=265;add_child(note)
    button("重新讀取森林分類／預設",func():host.forest_request_catalog())
    family=OptionButton.new();family.item_selected.connect(func(_i):fill_choices());add_child(family)
    choices=ItemList.new();choices.custom_minimum_size=Vector2(265,150);choices.item_selected.connect(select_preset);choices.item_activated.connect(func(i):select_preset(i);host.forest_begin_placement());add_child(choices)
    description=Label.new();description.autowrap_mode=TextServer.AUTOWRAP_WORD_SMART;description.custom_minimum_size.x=265;add_child(description)
    mode_label=Label.new();mode_label.text="先讀取預設，再選擇組件";add_child(mode_label)
    parameter_grid=GridContainer.new();parameter_grid.columns=2;add_child(parameter_grid)
    guidance=Label.new();guidance.autowrap_mode=TextServer.AUTOWRAP_WORD_SMART;guidance.custom_minimum_size.x=265;add_child(guidance)
    button("刷新實際材質預覽（不加入工程）",request_preview)
    var position_title=Label.new();position_title.text="放置基準：腳底，不是物件包圍盒中心";add_child(position_title)
    var pos=GridContainer.new();pos.columns=2;add_child(pos)
    for key in ["x","y","z","rotation"]:
        var label=Label.new();label.text={"x":"腳底 X","y":"腳底 Y／高程","z":"腳底 Z","rotation":"整組角度 °"}[key];pos.add_child(label)
        var spin=SpinBox.new();spin.min_value=-50000;spin.max_value=50000;spin.step=1;spin.custom_minimum_size.x=135;spin.value_changed.connect(func(_v):update_guidance());pos.add_child(spin);coordinates[key]=spin
    var grid_row=HBoxContainer.new();add_child(grid_row);var grid_label=Label.new();grid_label.text="放置網格 u";grid_row.add_child(grid_label)
    grid_step=SpinBox.new();grid_step.min_value=0;grid_step.max_value=100;grid_step.step=1;grid_step.value=10;grid_row.add_child(grid_step)
    auto_ground=CheckBox.new();auto_ground.text="點世界放置時，腳底貼實際地面";auto_ground.button_pressed=true;add_child(auto_ground)
    var row=HBoxContainer.new();add_child(row);button("腳底落地",func():host.forest_ground_coordinates(),row);button("旋轉90°",func():coordinates.rotation.value=fposmod(coordinates.rotation.value+90,360),row)
    button("拿起整組 → 點世界放置（R轉向／Esc取消）",func():host.forest_begin_placement())
    button("依上方腳底座標新增整組",func():host.forest_commit(false))
    update_button=button("重生成選取組件（一次復原）",func():host.forest_commit(true));update_button.disabled=true
    var edits=HBoxContainer.new();add_child(edits);button("讀取選取組",func():sync_selection(true),edits);button("整組複製",func():host.forest_duplicate_group(),edits);button("整組刪除",func():host.forest_delete_group(),edits)
    var history_row=HBoxContainer.new();add_child(history_row);button("復原 Ctrl+Z",func():host.undo_action(),history_row);button("重做 Ctrl+Y",func():host.redo_action(),history_row)
    var snap_title=Label.new();snap_title.text="接點對齊：先選本件，再選目標組件／接點";snap_title.autowrap_mode=TextServer.AUTOWRAP_WORD_SMART;snap_title.custom_minimum_size.x=265;add_child(snap_title)
    target_group=OptionButton.new();target_group.fit_to_longest_item=false;target_group.item_selected.connect(func(_i):fill_target_ports());add_child(target_group)
    target_port=OptionButton.new();target_port.fit_to_longest_item=false;add_child(target_port)
    own_port=OptionButton.new();own_port.fit_to_longest_item=false;add_child(own_port)
    button("對齊腳底與角度（再按新增／重生成）",align_port)
    status=Label.new();status.text="正在準備森林工坊。";status.autowrap_mode=TextServer.AUTOWRAP_WORD_SMART;status.custom_minimum_size.x=265;add_child(status)
    for child in get_children():
        if child is Button:child.clip_text=true;child.add_theme_font_size_override("font_size",13)

func button(text,action,parent=null):
    var b=Button.new();b.text=text;b.pressed.connect(action);(self if parent==null else parent).add_child(b);return b

func _process(dt):
    if preview_delay>=0:
        preview_delay-=dt
        if preview_delay<0:request_preview()

func set_catalog(value):
    catalog=value;presets=value.get("presets",[]);family.clear();family.add_item("全部用途／類型")
    var names=[]
    for p in presets:
        var f=str(p.get("family","其他"))
        if not names.has(f):names.append(f)
    for f in names:family.add_item(f)
    family.select(0);fill_choices()
    status.text="已載入 "+str(presets.size())+" 個可調森林組件；搜尋用途，或選分類查看。"
    refresh_targets()

func searchable_text(p):
    var text=str(p.get("label",""))+" "+str(p.get("id",""))+" "+str(p.get("description",""))+" "+str(p.get("mechanism",""))
    for key in ["use_case","use_cases","tags","design_use_cases","section_notes"]:
        text+=" "+str(p.get(key,""))
    return text.to_lower()

func purpose_text(p):
    var uses=p.get("use_cases",p.get("use_case",[]))
    var purpose=" · ".join(PackedStringArray(uses)) if uses is Array else str(uses)
    return str(p.get("description",""))+("\n用途："+purpose if purpose!="" else "")

func fill_choices():
    var old_id=str(selected_preset.get("id",""))
    choices.clear();filtered=[]
    if family.selected<0:return
    var f=family.get_item_text(family.selected);var query=search.text.strip_edges().to_lower()
    var terms=query.split(" ",false)
    for p in presets:
        if query=="" and family.selected>0 and str(p.get("family","其他"))!=f:continue
        var haystack=searchable_text(p);var matched=true
        for term in terms:
            if not haystack.contains(term):matched=false;break
        if not matched:continue
        filtered.append(p);choices.add_item(str(p.get("label",p.id)));choices.set_item_tooltip(filtered.size()-1,purpose_text(p)+"\nID："+str(p.id)+" · "+str(p.get("family","")))
    result_count.text="找到 "+str(filtered.size())+" / "+str(presets.size())+" 件"+("（跨分類搜尋）" if query!="" else "")
    if filtered.is_empty():
        selected_preset={};edit_group="";preview_delay=-1;description.text="沒有符合用途的組件；清除搜尋或換個關鍵字。";mode_label.text="無選件，不能新增";update_button.disabled=true
        populate_parameters({});preview_ports=[];own_port.clear()
        if is_instance_valid(host.object_preview):host.object_preview.show_definition({"name":"無符合搜尋的組件","parts":[]},host.data);host.object_preview_label.text="沒有符合搜尋的森林組件；清除搜尋再選擇。"
        return
    for i in range(filtered.size()):
        if str(filtered[i].id)==old_id:
            choices.select(i);return # Preserve unsaved parameters for the selected recipe.
    choices.select(0);select_preset(0)

func select_preset(index):
    if changing or index<0 or index>=filtered.size():return
    selected_preset=filtered[index];edit_group="";last_selection_group=host.forest_selected_group_id()
    mode_label.text="新增："+str(selected_preset.get("label",selected_preset.id));description.text=purpose_text(selected_preset);update_button.disabled=true
    populate_parameters(selected_preset.get("defaults",{}));preview_ports=[];preview_delay=.3

func populate_parameters(values):
    changing=true
    for child in parameter_grid.get_children():parameter_grid.remove_child(child);child.queue_free()
    fields={}
    for parameter in selected_preset.get("parameters",[]):
        var key=str(parameter.key);var label=Label.new();label.text=str(parameter.get("label",key));parameter_grid.add_child(label)
        var control
        if parameter.has("options"):
            control=OptionButton.new()
            for option in parameter.options:
                var v=option.get("value",option.get("id","")) if option is Dictionary else option
                control.add_item(str(option.get("label",v)) if option is Dictionary else str(option));control.set_item_metadata(control.item_count-1,v)
                if str(v)==str(values.get(key,selected_preset.get("defaults",{}).get(key,""))):control.select(control.item_count-1)
            control.item_selected.connect(func(_i):parameter_changed())
        elif str(parameter.get("type","")) in ["bool","boolean"]:
            control=CheckBox.new();control.button_pressed=bool(values.get(key,false));control.toggled.connect(func(_v):parameter_changed())
        else:
            control=SpinBox.new();control.min_value=float(parameter.get("min",0));control.max_value=float(parameter.get("max",5000));control.step=float(parameter.get("step",1));control.value=float(values.get(key,selected_preset.get("defaults",{}).get(key,0)));control.value_changed.connect(func(_v):parameter_changed())
        control.custom_minimum_size.x=130;parameter_grid.add_child(control);fields[key]=control
    changing=false;update_guidance()

func parameter_changed():
    if changing:return
    update_guidance();preview_delay=.6

func values():
    var result=selected_preset.get("defaults",{}).duplicate(true)
    for key in fields:
        var field=fields[key]
        if field is SpinBox:result[key]=field.value
        elif field is CheckBox:result[key]=field.button_pressed
        elif field is OptionButton and field.selected>=0:result[key]=field.get_item_metadata(field.selected)
    return result

func configuration():
    return {"preset":str(selected_preset.get("id","")),"params":values(),"anchor":{"x":coordinates.x.value,"y":coordinates.y.value,"z":coordinates.z.value},"rotation":coordinates.rotation.value,"group_id":edit_group}

func request_preview():
    preview_delay=-1
    if selected_preset.is_empty():return
    host.forest_request_preview(configuration())

func update_guidance():
    if not is_instance_valid(guidance):return
    var v=values();var rise=float(v.get("rise",v.get("height",0)));var run=float(v.get("run",v.get("length",v.get("depth",0))));var text="腳底座標與整組角度不會拉伸UV。"
    if str(selected_preset.get("id","")).contains("ramp") or str(selected_preset.get("id","")).contains("slope"):
        if run>0:text+="\n名義坡度 "+str(snappedf(rad_to_deg(atan(absf(rise)/run)),.1))+"°（以實際預覽／後端提示為準）"
    if str(selected_preset.get("id","")).contains("bridge"):
        text+="\n相對腳底橋底淨高約 "+str(snappedf(rise-float(v.get("thickness",8)),.1))+"u；下方地形與腳墩另檢。"
    guidance.text=text

func preview_received(meta):
    preview_ports=meta.get("ports",[]);own_port.clear()
    for p in preview_ports:
        own_port.add_item(port_label(p));own_port.set_item_metadata(own_port.item_count-1,p);own_port.set_item_disabled(own_port.item_count-1,str(p.get("kind","walk"))=="sight")
    select_first_usable_port(own_port)
    var warnings=meta.get("warnings",[]);status.text="實際材質預覽已更新；尚未加入工程。"+("\n"+"\n".join(PackedStringArray(warnings)) if not warnings.is_empty() else "")

func sync_selection(force=false):
    var gid=host.forest_selected_group_id()
    if not force and gid==last_selection_group:return
    last_selection_group=gid
    if gid=="":return
    var groups=host.forest_groups()
    if not groups.has(gid):return
    var g=groups[gid];var preset_id=str(g.get("preset",g.get("recipe","")));var found={}
    for p in presets:
        if str(p.id)==preset_id:found=p;break
    if found.is_empty():status.text="組件預設尚未載入，請重新讀取分類。";return
    changing=true;search.text=""
    for i in range(family.item_count):
        if family.get_item_text(i)==str(found.get("family","其他")):family.select(i);break
    changing=false;fill_choices();changing=true
    for i in range(filtered.size()):
        if str(filtered[i].id)==preset_id:choices.select(i);break
    selected_preset=found;edit_group=gid;populate_parameters(g.get("params",{}));changing=false
    var a=g.get("anchor",{})
    if a is Array:a={"x":a[0],"y":a[1],"z":a[2]}
    if a.is_empty() and g.has("foot"):a={"x":g.foot[0],"y":g.foot[1],"z":g.foot[2]}
    for key in ["x","y","z"]:coordinates[key].value=float(a.get(key,0))
    coordinates.rotation.value=float(g.get("rotation",0));mode_label.text="整組編輯："+gid;description.text=purpose_text(found);update_button.disabled=false;preview_delay=.3
    status.text="已讀取整組。尺寸、腳底、旋轉請在此調整，再重生成；一次Ctrl+Z可復原。";refresh_targets()

func clear_group_binding():
    # A create undo/deleted group must not leave an apparently editable recipe
    # linked to a vanished ID. Keep the chosen recipe as a fresh default only.
    edit_group="";last_selection_group="";update_button.disabled=true
    populate_parameters(selected_preset.get("defaults",{}));preview_ports=[];own_port.clear()
    mode_label.text="新增："+str(selected_preset.get("label",selected_preset.get("id",""))) if not selected_preset.is_empty() else "無選件，不能新增"
    status.text="原編輯組不在此快照；已解除綁定，更新停用。可重新選組，或按預設新增。"

func refresh_targets():
    target_group.clear()
    for gid in host.forest_groups():
        if gid==edit_group:continue
        var g=host.forest_groups()[gid];target_group.add_item(str(g.get("label",g.get("preset",gid)))+" · "+str(gid).right(8));target_group.set_item_metadata(target_group.item_count-1,gid)
    fill_target_ports()

func fill_target_ports():
    target_port.clear()
    if target_group.selected<0:return
    var gid=str(target_group.get_item_metadata(target_group.selected));var g=host.forest_groups().get(gid,{})
    for port in g.get("ports",[]):
        target_port.add_item(port_label(port));target_port.set_item_metadata(target_port.item_count-1,port);target_port.set_item_disabled(target_port.item_count-1,str(port.get("kind","walk"))=="sight")
    select_first_usable_port(target_port)

func port_label(port):
    var kind=str(port.get("kind","walk"));var p=host.forest_port_position(port)
    return ("[射窗·不可接路] " if kind=="sight" else ("[路口] " if kind=="walk" else "[腳點] "))+str(port.get("label",port.get("id","接點")))+" · "+str(port.get("layer","通用層"))+" · Y="+str(snappedf(p.y,.1))+"u"

func select_first_usable_port(control):
    control.select(-1)
    for i in range(control.item_count):
        if not control.is_item_disabled(i):control.select(i);return


func align_port():
    if target_port.selected<0 or own_port.selected<0:status.text="需要先生成實際預覽，並至少已有一個帶接點的組件。";return
    var own=own_port.get_item_metadata(own_port.selected);var target=target_port.get_item_metadata(target_port.selected)
    if own.get("kind","walk")=="sight" or target.get("kind","walk")=="sight":status.text="射窗是視線口，不可當行走接點。";return
    host.forest_align_ports(own,target)
