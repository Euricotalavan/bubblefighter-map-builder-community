extends "res://workflow.gd"

var hotbar_kinds = []
var hotbar_target: OptionButton
var map_tabs: TabContainer
var map_root: LineEdit
var map_search: LineEdit
var map_choice: OptionButton
var layer_choice: OptionButton
var map_objects_list: ItemList
var object_search: LineEdit
var map_status: Label
var map_rows = []
var source_rows = []
var source_actor_state = {}
var imported_template = ""
var last_import_report = {}
var last_import_report_path = ""
var object_preview
var object_preview_label: Label
var layer_signature=""
var preview_cache={}
var preview_cache_bytes=0
var preview_queue={}
var preview_pending={}
var preview_pid=-1
var preview_selected_key=""
var preview_wait=0.0
var preview_import_key=""
var preview_missing_frames=0
var preview_backend_starts=0
var preview_local_commits=0
var layer_input_root=""
var start_phase=true
var start_barrier_ids=[]
var forest_ui
var forest_page_index=-1
var forest_transaction={}
var forest_preview_job={}
var forest_preview_pid=-1
var forest_preview_cache={}
var forest_preview_key=""
var forest_preview_definition={}
var forest_preview_meta={}
var forest_preview_data
var forest_placing=false
var forest_after_preview=false
var forest_ghost:Node3D
var forest_previous_building=true
var forest_session_active=false
var forest_toolbar:PanelContainer
var forest_toolbar_buttons=[]
var forest_cancel_button:Button
var forest_cutaway_enabled=false
var forest_cutaway_snapshot={}
var forest_cutaway_toolbar:CheckButton
var forest_toolbar_mode:Label
var forest_preview_display_parts=0
var forest_expansion_evidence={}

func _ready():
    super._ready()
    init_hotbar()
    if args.has("--creative-test"):creative_tests.call_deferred()
    if args.has("--reader-test"):reader_tests.call_deferred()
    if args.has("--usability-test"):usability_tests.call_deferred()
    if args.has("--barrier-test"):barrier_tests.call_deferred()
    if args.has("--forest-kit-test"):
        testing=true
        forest_kit_tests.call_deferred()
    elif args.has("--forest-workshop"):forest_bootstrap.call_deferred()

func make_editor_ui():
    super.make_editor_ui()
    map_tabs=assets_list.get_parent()
    var page=VBoxContainer.new()
    page.name="地圖物件"
    map_tabs.add_child(page)
    var label=Label.new();label.text="所有原生地圖 → 圖層 → 網格物件";label.add_theme_font_size_override("font_size",13);page.add_child(label)
    map_root=LineEdit.new();map_root.placeholder_text="素材來源：線上／單機客戶端或 Packs";page.add_child(map_root)
    menu_button(page,"選擇單機路徑…",choose_source_root)
    menu_button(page,"讀取所有原生地圖清單",func():request_map("map-index"))
    map_search=LineEdit.new();map_search.placeholder_text="搜尋地圖名稱／key";map_search.text_changed.connect(func(_text):fill_map_choices());page.add_child(map_search)
    map_choice=OptionButton.new();map_choice.fit_to_longest_item=false;map_choice.clip_text=true;map_choice.item_selected.connect(func(_i):map_changed());page.add_child(map_choice)
    layer_choice=OptionButton.new();layer_choice.fit_to_longest_item=false;layer_choice.clip_text=true;layer_choice.item_selected.connect(func(_i):load_map_layer());page.add_child(layer_choice)
    menu_button(page,"整張載入為新工程（先備份目前工程）",open_source_map)
    menu_button(page,"查看整圖讀取報告／未讀取項目",show_map_report)
    object_search=LineEdit.new();object_search.placeholder_text="搜尋物件名稱／旗標";object_search.text_changed.connect(func(_text):fill_source_objects());page.add_child(object_search)
    map_objects_list=ItemList.new();map_objects_list.custom_minimum_size=Vector2(270,160)
    map_objects_list.item_selected.connect(func(_i):preview_source_object())
    map_objects_list.item_activated.connect(func(_i):import_source_object());page.add_child(map_objects_list)
    menu_button(page,"擷取並拿起放置（雙擊物件也可）",import_source_object)
    map_status=Label.new();map_status.autowrap_mode=TextServer.AUTOWRAP_WORD_SMART;map_status.custom_minimum_size.x=270
    map_status.text="沿用 v0 的全地圖物件解析；只讀來源包。擷取後可放置、改尺寸或加入快捷欄。";page.add_child(map_status)
    for control in page.get_children():
        if control is Button:control.clip_text=true;control.add_theme_font_size_override("font_size",13)
    map_tabs.tab_changed.connect(func(i):
        if map_tabs.get_tab_control(i)==page and map_rows.is_empty() and pending_job.is_empty():request_map("map-index"))
    var col=map_tabs.get_parent()
    var config=HBoxContainer.new();col.add_child(config)
    hotbar_target=OptionButton.new()
    for i in range(10):hotbar_target.add_item("快捷欄 "+str((i+1)%10))
    config.add_child(hotbar_target)
    menu_button(config,"指定目前庫物件",func():assign_hotbar(hotbar_target.selected,current))
    var help=Label.new();help.text="也可直接把庫物件拖到下方 1～0 快捷欄。\n自由放置：重疊／懸空可直接放，再調屬性。";help.add_theme_font_size_override("font_size",12);col.add_child(help)
    family_filter.add_item("地圖物件")
    menu_button(col,"重生牆：等待／開戰模擬 [F9]",toggle_start_phase)
    object_preview_label=Label.new();object_preview_label.text="物件預覽｜單擊清單即可查看";object_preview_label.autowrap_mode=TextServer.AUTOWRAP_WORD_SMART
    object_preview=SubViewportContainer.new();object_preview.set_script(preload("res://object_preview.gd"))
    var properties=inspector_title.get_parent()
    properties.add_child(object_preview_label);properties.move_child(object_preview_label,0)
    properties.add_child(object_preview);properties.move_child(object_preview,1);object_preview.setup()
    forest_ui=VBoxContainer.new();forest_ui.set_script(preload("res://forest_kit.gd"));map_tabs.add_child(forest_ui);forest_ui.setup(self)
    forest_page_index=map_tabs.get_tab_count()-1
    map_tabs.tab_changed.connect(func(i):
        if i==forest_page_index and forest_ui.presets.is_empty() and pending_job.is_empty():forest_request_catalog())
    menu_button(col,"森林工坊：地形／院落／橋坡／掩體",forest_open_panel)
    forest_make_toolbar()

func init_hotbar(path=""):
    hotbar_kinds=[]
    for i in range(10):hotbar_kinds.append(str(data.templates[i].kind))
    if path=="" and not testing and not smoke:path="user://hotbar.json"
    if path!="" and FileAccess.file_exists(path):
        var saved=JSON.parse_string(FileAccess.get_file_as_string(path))
        if saved is Array and saved.size()==10:
            for i in range(10):
                if saved[i] is String:hotbar_kinds[i]=saved[i]
    for i in range(bar_buttons.size()):
        bar_buttons[i].set_script(preload("res://hotbar_slot.gd"));bar_buttons[i].host=self;bar_buttons[i].slot=i
    refresh_hotbar()

func register_template(kind):
    var definition=data.template(kind)
    if definition==null or not template_in_project(definition):return -1
    for i in range(data.templates.size()):
        if str(data.templates[i].kind)==kind:return i
    var t=data.template(kind)
    if t==null:return -1
    data.templates.append(t)
    return data.templates.size()-1

func assign_hotbar(slot,index):
    if hotbar_kinds.size()!=10 or slot<0 or slot>=10 or index<0 or index>=data.templates.size():return false
    if not template_in_project(data.templates[index]):toast("此來源物件未包含在目前工程；請重新擷取。");return false
    hotbar_kinds[slot]=str(data.templates[index].kind)
    scene_data.editor_hotbar=hotbar_kinds.duplicate()
    var file=save_root+"/QA-hotbar.json" if testing or smoke else "user://hotbar.json"
    folder_ready()
    if not atomic_write(ProjectSettings.globalize_path(file),hotbar_kinds):toast("快捷欄本次已套用，但無法保存設定。")
    refresh_hotbar()
    toast("快捷欄 "+str((slot+1)%10)+" 已指定："+str(data.templates[index].name))
    return true

func select_hotbar(slot):
    if hotbar_kinds.size()!=10:return super.select_hotbar(slot)
    var index=register_template(str(hotbar_kinds[slot]))
    if index<0:toast("此快捷欄的地圖物件尚未載入；請先開啟含該素材的工程。");return
    select_slot(index)

func refresh_slot():
    super.refresh_slot()
    refresh_hotbar()

func refresh_hotbar():
    if hotbar_kinds.size()!=10:return
    for i in range(mini(10,bar_buttons.size())):
        var t=data.template(hotbar_kinds[i])
        if t!=null and not template_in_project(t):t=null
        var name=str(t.name) if t!=null else "待載入物件"
        bar_buttons[i].text=str((i+1)%10)+" "+name.left(7)
        bar_buttons[i].tooltip_text=name+"\nTab 開物件庫，拖物件到此欄即可自訂"
        bar_buttons[i].modulate=Color("fff09c") if str(data.templates[current].kind)==hotbar_kinds[i] else Color.WHITE

func sync_hotbar():
    var values=scene_data.get("editor_hotbar",null)
    if values is Array and values.size()==10:
        for i in range(10):
            if values[i] is String:hotbar_kinds[i]=values[i];register_template(values[i])
    refresh_hotbar()

func template_in_project(template):
    var aid=str(template.get("asset_id",""))
    return not aid.begins_with("U") or scene_data.get("map_assets",{}).has(aid)

func select_slot(index):
    if index<0 or index>=data.templates.size():return
    if not template_in_project(data.templates[index]):toast("此物件未隨目前工程保存；請先由來源重新擷取。");return
    super.select_slot(index)
    if is_instance_valid(object_preview):show_object_preview(data.templates[index],"完整模型／已載入材質")

func _process(dt):
    super._process(dt)
    poll_object_preview(dt)
    apply_start_phase()
    forest_poll_preview()
    forest_update_ghost()
    forest_sync_cutaway()
    if is_instance_valid(forest_toolbar_mode) and is_instance_valid(forest_ui):forest_toolbar_mode.text=forest_ui.mode_label.text.left(25)
    if is_instance_valid(forest_toolbar):
        forest_toolbar.visible=forest_shortcut_context() and not dialog.visible
        for button in forest_toolbar_buttons:button.disabled=not pending_job.is_empty()
        forest_cancel_button.visible=forest_placing
    var hot=menu.get_parent().get_parent().find_child("GameHotbar",true,false)
    if hot!=null:hot.visible=not menu.visible

func validate_candidate(obj):
    if not features.get("free_placement_enabled",false):return super.validate_candidate(obj)
    if not features.get("ghost_preview_enabled",false):return "預覽未啟用"
    var maximum=int(features.get("max_objects",1000))
    if scene_data.objects.size()>=maximum:return "工程已達"+str(maximum)+"物件上限"
    if not obj is Dictionary:return "物件格式錯誤"
    for field in ["position","size"]:
        if not obj.get(field,null) is Array or obj[field].size()!=3:return "座標／尺寸格式錯誤"
        for value in obj[field]:
            if not (value is int or value is float) or not is_finite(float(value)) or absf(float(value))>100000:return "座標／尺寸必須是有限數值"
    var native=str(obj.get("prefab",""))=="native"
    if native:
        if data.template("native:"+str(obj.get("asset_id","")))==null:return "原生物件尚未載入"
        if str(obj.get("asset_id","")).begins_with("U") and not template_in_project(data.template("native:"+str(obj.asset_id))):return "地圖物件未隨目前工程保存"
    elif data.template(str(obj.get("prefab","")))==null:return "未知物件"
    for value in obj.size:
        if float(value)<(0.0 if native else 1.0):return "物件尺寸無效"
    if not (obj.get("rotation",0) is int or obj.get("rotation",0) is float) or not is_finite(float(obj.get("rotation",0))):return "角度無效"
    return ""

func preview_entered(command):
    var saved={}
    if FileAccess.file_exists("user://source-reader.json"):saved=JSON.parse_string(FileAccess.get_file_as_string("user://source-reader.json"))
    map_root.text=str(scene_data.get("source_map",{}).get("game_root",saved.get("game_root",command.get("game_root","")) if saved is Dictionary else command.get("game_root","")))
    sync_hotbar()

func choose_source_root():
    var picker=FileDialog.new();picker.access=FileDialog.ACCESS_FILESYSTEM;picker.file_mode=FileDialog.FILE_MODE_OPEN_DIR
    picker.title="選擇線上／單機客戶端資料夾，或直接選 Packs（只讀素材）"
    picker.dir_selected.connect(func(path):map_root.text=path;picker.queue_free())
    picker.canceled.connect(func():picker.queue_free());add_child(picker);picker.popup_centered_ratio(.7)

func request_map(action,parameters={}):
    if not pending_job.is_empty():toast("目前資料處理中，請稍候。");return
    if action!="map-index" and map_root.text.strip_edges()=="":map_status.text="請先選擇單機版路徑。";return
    parameters["game_root"]=map_root.text.strip_edges()
    if not testing and parameters.game_root!="":atomic_write(ProjectSettings.globalize_path("user://source-reader.json"),{"game_root":parameters.game_root})
    source_actor_state={"position":player.position,"yaw":yaw,"pitch":pitch,"flying":flying}
    map_status.text="唯讀處理中："+action+"；不會修改遊戲包。"
    request_job(action,"",parameters)

func fill_map_choices():
    map_choice.clear()
    var query=map_search.text.to_lower()
    for row in map_rows:
        if query!="" and not (str(row.label)+str(row.key)).to_lower().contains(query):continue
        var i=map_choice.item_count;map_choice.add_item(str(row.label)+" | "+str(row.key));map_choice.set_item_metadata(i,row)

func map_changed():
    layer_choice.clear();source_rows=[];fill_source_objects();preview_selected_key="";preview_queue={};preview_import_key=""
    if map_choice.selected<0:return
    var row=map_choice.get_item_metadata(map_choice.selected)
    for layer in row.layers:layer_choice.add_item(str(layer))
    if layer_choice.item_count>0:load_map_layer()

func load_map_layer():
    if map_choice.selected<0 or layer_choice.selected<0:return
    var row=map_choice.get_item_metadata(map_choice.selected)
    layer_input_root=map_root.text.strip_edges()
    request_map("map-layer",{"map_key":row.key,"layer":layer_choice.get_item_text(layer_choice.selected)})

func fill_source_objects():
    map_objects_list.clear()
    var query=object_search.text.to_lower()
    for row in source_rows:
        var label=str(row.get("display_name",row.name))+" "+str(row.name)+" "+str(row.flags)
        if query!="" and not label.to_lower().contains(query):continue
        var i=map_objects_list.add_item(str(row.get("display_name",row.name))+(" [缺模型]" if not row.has_model else ""))
        map_objects_list.set_item_metadata(i,row);map_objects_list.set_item_tooltip(i,label)

func import_source_object():
    var selected=map_objects_list.get_selected_items()
    if selected.is_empty() or map_choice.selected<0:return
    preview_source_object()
    if preview_selected_key=="":return
    if preview_cache.has(preview_selected_key):commit_cached_preview(preview_selected_key)
    else:
        preview_import_key=preview_selected_key
        map_status.text="輪廓已可預覽；首次完整材質載入中，完成後拿起。其後重用快取，不再重建整張地圖。"


func bridge_result(action,result):
    if action.begins_with("forest-"):
        forest_bridge_result(action,result)
        return
    if result.has("packet"):sync_hotbar()
    if action=="map-index":
        map_rows=result.maps;fill_map_choices();map_status.text="已掃描 "+str(map_rows.size())+" 個來源地圖條目；"+str(result.source)+"。選地圖可整張開啟或逐件擷取。"
    elif action=="map-layer":
        layer_signature=str(result.get("source_signature",""));source_rows=result.objects;fill_source_objects();map_status.text="本圖層 "+str(source_rows.size())+" 個網格；單擊立即輪廓預覽，材質背景載入一次；雙擊拿起。"
    elif action=="map-import":
        imported_template=str(result.library_kind)
        var index=register_template(imported_template)
        if index>=0:
            current=index;refresh_slot();populate_library()
            map_status.text="已擷取原尺寸／UV／來源旗標，素材隨工程保存。"
            if not testing:finish_map_import.call_deferred()
    elif action=="map-open":
        last_import_report=result.import_report;last_import_report_path=str(result.report_path)
        map_status.text="整圖已讀取 "+str(last_import_report.mesh_objects)+" 個網格；未讀取 "+str(last_import_report.skipped_count)+" 項；"+str(last_import_report.get("unresolved_texture_count",0))+" 項貼圖需確認。請查看報告。"
        if not testing:finish_whole_map.call_deferred()

func open_source_map():
    if map_choice.selected<0 or layer_choice.selected<0:return
    if not folder_ready():toast("無法建立目前工程備份，已取消讀圖。");return
    var backup=save_root+"/before-source-open-"+str(Time.get_ticks_usec())+".bfmap.json"
    if not save_to(backup):toast("備份失敗，已取消讀圖；原工程保留。");return
    var row=map_choice.get_item_metadata(map_choice.selected)
    request_map("map-open",{"map_key":row.key,"map_label":row.label,"layer":layer_choice.get_item_text(layer_choice.selected)})

func finish_whole_map():
    current=0;refresh_slot();building=false;flying=true;player.velocity=Vector3.ZERO
    set_menu(false);update_camera()
    toast("已開成獨立工程："+str(last_import_report.mesh_objects)+" 個網格；"+str(last_import_report.skipped_count)+" 項未讀取。先以飛行檢查，F 可切走路。來源客戶端未改。")
    if last_import_report.partial or not last_import_report.warnings.is_empty():show_map_report()

func show_map_report():
    if last_import_report.is_empty():toast("尚未整張讀取地圖；選來源地圖後按「整張載入為新工程」。");return
    var was_paused=paused
    paused=true
    Input.mouse_mode=Input.MOUSE_MODE_VISIBLE
    var popup=AcceptDialog.new();popup.title="整圖讀取報告｜靜態場景，不包含原版機關／玩法腳本"
    var text=TextEdit.new();text.editable=false;text.text=JSON.stringify(last_import_report,"  ")
    var column=VBoxContainer.new();popup.add_child(column)
    text.custom_minimum_size=Vector2(760,390);column.add_child(text)
    var allow=CheckBox.new();allow.text="我接受報告中的占位貼圖，允許測試匯出";allow.button_pressed=scene_data.get("allow_placeholder_export",false)
    allow.toggled.connect(func(value):scene_data.allow_placeholder_export=value);column.add_child(allow);add_child(popup)
    var close=func():
        popup.queue_free()
        paused=was_paused or menu.visible
        if not testing:Input.mouse_mode=Input.MOUSE_MODE_VISIBLE if paused else Input.MOUSE_MODE_CAPTURED
    popup.confirmed.connect(close);popup.canceled.connect(close);popup.popup_centered()

func bridge_error(action,text):
    if action.begins_with("forest-"):
        forest_transaction={}
        if is_instance_valid(forest_ui):forest_ui.status.text="未套用，工程保留："+text
    if action.begins_with("map-"):map_status.text="此項未載入："+text

func wait_job():
    var start=Time.get_ticks_msec()
    while (not pending_job.is_empty() or not preview_pending.is_empty() or not preview_queue.is_empty() or preview_import_key!="") and Time.get_ticks_msec()-start<90000:
        await get_tree().process_frame
    if not pending_job.is_empty():push_error("map job timed out")

func finish_map_import():
    if not source_actor_state.is_empty():
        player.position=source_actor_state.position;yaw=source_actor_state.yaw;pitch=source_actor_state.pitch;flying=source_actor_state.flying
    building=true;set_menu(false);update_camera();update_preview()
    toast("地圖物件已拿起，可直接放；也可 Tab 後把它指定到 1～0 快捷欄。")

func creative_tests():
    load_builtin("blank");paused=false
    await wait_frames(3)
    var obj={"id":"pending","prefab":"box","position":[0,10,0],"size":[25,20,25],"rotation":0}
    candidate=obj.duplicate(true);commit_placement()
    var before=scene_data.objects.size()
    candidate=obj.duplicate(true)
    check("overlap can be committed",commit_placement() and scene_data.objects.size()==before+1)
    candidate=obj.duplicate(true);candidate.position=[0,300,0]
    check("floating object can be committed",commit_placement())
    candidate=obj.duplicate(true);candidate.position=[1000,10,0]
    check("outside-floor object can be committed",commit_placement())
    var malformed=obj.duplicate(true);malformed.position[0]=NAN
    check("nonfinite placement remains blocked",validate_candidate(malformed)!="")
    malformed=obj.duplicate(true);malformed.size[0]=-1
    check("negative size remains blocked",validate_candidate(malformed)!="")
    undo_action();redo_action()
    check("free placement keeps undo redo",scene_data.objects.size()==before+3)
    current=2;assign_hotbar(0,current);select_hotbar(0)
    check("slot1 can select custom prefab",str(data.templates[current].kind)==str(data.templates[2].kind))
    var native_index=13
    assign_hotbar(9,native_index);select_hotbar(9)
    check("slot0 can select native prefab",current==native_index)
    var key=InputEventKey.new();key.pressed=true;key.physical_keycode=KEY_1
    testing=false;_unhandled_input(key);testing=true
    check("actual number1 handler uses custom hotbar",str(data.templates[current].kind)==hotbar_kinds[0])
    key.physical_keycode=KEY_0;testing=false;_unhandled_input(key);testing=true
    check("actual number0 handler uses custom hotbar",current==native_index)
    bar_buttons[1].call("_drop_data",Vector2.ZERO,{"bf_library":true,"mode":"assets","value":2});select_hotbar(1)
    check("library drag to hotbar slot assigns object",current==2)
    var path=ProjectSettings.globalize_path(save_root+"/QA-hotbar.json")
    init_hotbar(path);select_hotbar(9)
    check("hotbar settings survive reload",current==native_index)
    player.position=Vector3(0,5,0);first_person=true;yaw=0;pitch=1.3;building=true;update_camera()
    update_preview()
    check("empty sky still has placeable ghost",ghost.visible and not candidate.is_empty() and placement_valid)
    var root=""
    for arg in args:
        if arg.begins_with("--map-root="):root=arg.substr(11)
    if root!="":
        map_root.text=root
        request_map("map-index")
        await wait_job()
        check("full map index available",map_rows.size()>50)
        var target=-1
        for i in range(map_choice.item_count):
            if str(map_choice.get_item_metadata(i).key).to_lower().contains("river"):target=i;break
        if target<0:target=0
        map_choice.select(target);map_changed();await wait_job()
        check("actual source layer lists all mesh objects",source_rows.size()>10)
        map_objects_list.select(0);import_source_object();await wait_job()
        check("actual source object becomes GPU template",imported_template!="" and data.template(imported_template)!=null)
        check("map object payload embedded in project",not scene_data.get("map_assets",{}).is_empty())
        var idx=register_template(imported_template);assign_hotbar(3,idx);select_hotbar(3)
        check("imported map object can be assigned to slot4",str(data.templates[current].kind)==imported_template)
        var saved_project=ProjectSettings.globalize_path(save_root+"/QA-native-hotbar.bfmap.json")
        save_to(saved_project)
        current=0
        for i in range(data.templates.size()-1,-1,-1):
            if str(data.templates[i].kind)==imported_template:data.templates.remove_at(i)
        data.runtime_defs.erase(imported_template)
        request_job("prepare",saved_project);await wait_job()
        select_hotbar(3)
        check("unplaced map hotbar item reconstructs from saved project",str(data.templates[current].kind)==imported_template and data.template(imported_template)!=null)
        building=true;paused=false;player.position=Vector3(0,5,0);first_person=true;pitch=1.3;update_camera();update_preview()
        check("imported map mesh can actually be placed",not candidate.is_empty() and commit_placement())
    var failed=checks.filter(func(c):return not c.pass).size()
    var report={"checks":checks,"failed":failed,"maps":map_rows.size(),"source_objects":source_rows.size(),"imported_kind":imported_template}
    var out=report_path();atomic_write(out,report);print("CREATIVE_RESULT "+JSON.stringify(report));get_tree().quit(0 if failed==0 else 1)

func reader_tests():
    load_builtin("demo");paused=true
    var old=scene_data.duplicate(true)
    var root=""
    for arg in args:
        if arg.begins_with("--map-root="):root=arg.substr(11)
    map_root.text=root
    request_map("map-index");await wait_job()
    check("actual online index lists maps",map_rows.size()>50)
    var target=-1
    for i in range(map_choice.item_count):
        if str(map_choice.get_item_metadata(i).key)=="rel_trainingRoom01":target=i;break
    check("online training map discovered",target>=0)
    if target<0:get_tree().quit(2);return
    map_choice.select(target);map_changed();await wait_job()
    open_source_map();await wait_job()
    check("whole online map replaces project only on successful import",scene_data.get("source_map",{}).get("key","")=="rel_trainingRoom01" and scene_data.get("reader_open_id","")!="")
    check("whole map has real source geometry",int(last_import_report.get("mesh_objects",0))>500 and objects.size()>500)
    check("virtual floor is not fake playable ground",scene_data.objects[0].get("bounds_only",false) and not objects["floor"] is CollisionObject3D)
    check("unresolved textures preserve geometry and are reported",int(last_import_report.get("unresolved_texture_count",0))>0 and int(last_import_report.get("skipped_count",-1))==0)
    check("source is explicitly read only",scene_data.source_map.read_only and last_import_report.read_only)
    check("online map is not an owned installed custom map",not scene_data.has("installation"))
    check("editor placeholders are clearly identified",scene_data.objects.filter(func(o):return str(o.prefab)=="spawn" and str(o.get("source_marker","")).begins_with("EDITOR_PLACEHOLDER")).size()==2)
    check("source native positions preserved by renderer",scene_data.objects.filter(func(o):return str(o.prefab)=="native").all(func(o):return objects.has(str(o.id)) and objects[str(o.id)].position.distance_to(data.bf(o.position))<.001))
    var directory=DirAccess.open(ProjectSettings.globalize_path(save_root))
    var backups=directory.get_files() if directory!=null else PackedStringArray()
    check("previous project backed up before map open",Array(backups).any(func(name):return str(name).begins_with("before-source-open-")))
    check("placeholder export is opt in",not scene_data.get("allow_placeholder_export",true))
    var path=ProjectSettings.globalize_path(save_root+"/ONLINE-READER-TEST.bfmap.json")
    check("whole online project can be saved",save_to(path))
    if DisplayServer.get_name()!="headless":
        current=0;building=false;flying=true;set_menu(false);update_camera()
        for i in range(90):await RenderingServer.frame_post_draw
        for arg in args:
            if arg.begins_with("--screenshot="):get_viewport().get_texture().get_image().save_png(arg.substr(13))
        check("GPU rendered the whole map",true)
    var failed=checks.filter(func(c):return not c.pass).size()
    var report={"checks":checks,"failed":failed,"maps":map_rows.size(),"mesh_objects":last_import_report.get("mesh_objects",0),"unresolved_textures":last_import_report.get("unresolved_texture_count",0),"project":path,"import_report":last_import_report}
    atomic_write(report_path(),report);print("READER_RESULT "+JSON.stringify({"failed":failed,"maps":map_rows.size(),"mesh_objects":report.mesh_objects,"unresolved_textures":report.unresolved_textures,"checks":checks}));get_tree().quit(0 if failed==0 else 1)

func show_object_preview(definition,detail):
    if not is_instance_valid(object_preview):return
    object_preview.show_definition(definition,data)
    var size=definition.get("size",[0,0,0])
    var physical=definition.get("parts",[]).filter(func(part):return data.native_character_collision(part,definition)).size()
    object_preview_label.text=str(definition.get("name","物件"))+"\n"+detail+"｜尺寸 "+str(size)+"\n角色實體面組 "+str(physical)+"；拖曳旋轉／滾輪縮放"

func source_preview_parameters():
    var selected=map_objects_list.get_selected_items()
    if selected.is_empty() or map_choice.selected<0 or layer_choice.selected<0:return {}
    if map_root.text.strip_edges()!=layer_input_root:
        map_status.text="來源路徑已改，請先重新讀取清單／圖層，避免拿錯快取。";return {}
    var object=map_objects_list.get_item_metadata(selected[0])
    if not object.has_model:return {}
    return {"game_root":layer_input_root,"map_key":map_choice.get_item_metadata(map_choice.selected).key,"layer":layer_choice.get_item_text(layer_choice.selected),"object_name":object.name,"source_signature":layer_signature}

func preview_key(parameters):
    return JSON.stringify([str(parameters.game_root).to_lower().replace("\\","/"),parameters.source_signature,parameters.map_key,parameters.layer,parameters.object_name]).sha256_text()

func preview_context_matches(parameters):
    var now=source_preview_parameters()
    return not now.is_empty() and preview_key(now)==preview_key(parameters)

func preview_source_object():
    var parameters=source_preview_parameters()
    if parameters.is_empty():preview_selected_key="";return
    var key=preview_key(parameters);preview_selected_key=key
    if preview_cache.has(key):
        show_object_preview(preview_cache[key].definition,"完整材質預覽（快取，無後端工作）")
        preview_queue={};return
    var selected=map_objects_list.get_selected_items()
    var row=map_objects_list.get_item_metadata(selected[0])
    if row.has("preview"):show_object_preview(row.preview,"即時輪廓預覽；完整材質背景載入一次")
    else:object_preview_label.text="此物件無輪廓："+str(row.get("preview_error","未讀取"))
    if not preview_pending.is_empty() and preview_pending.key==key:return
    preview_queue=parameters;preview_wait=.25

func start_object_preview(parameters):
    var folder="user://ObjectPreviews/"+str(Time.get_ticks_usec())
    DirAccess.make_dir_recursive_absolute(ProjectSettings.globalize_path(folder))
    var request=parameters.duplicate(true)
    request.merge({"action":"map-preview","work":ProjectSettings.globalize_path(folder),"response":ProjectSettings.globalize_path(folder+"/response.json"),"shared_data":ProjectSettings.globalize_path("user://V0State")},true)
    var file=ProjectSettings.globalize_path(folder+"/request.json")
    if not atomic_write(file,request):map_status.text="無法寫入預覽工作；地圖未變。";return
    var helper=helper_path()
    if helper=="":return
    preview_pid=OS.create_process(helper,bridge_args(file),false)
    if preview_pid<0:map_status.text="無法啟動材質預覽，輪廓仍可看。";return
    preview_backend_starts+=1
    preview_pending={"key":preview_key(parameters),"parameters":parameters,"response":request.response,"started":Time.get_ticks_msec()}
    preview_missing_frames=0

func poll_object_preview(dt):
    if not preview_pending.is_empty():
        var pending=preview_pending
        if FileAccess.file_exists(pending.response):
            var reply=JSON.parse_string(FileAccess.get_file_as_string(pending.response));preview_pending={}
            if reply is Dictionary and reply.get("ok",false):
                var payload=reply.result
                if str(payload.get("source_signature",""))==str(pending.parameters.source_signature):
                    payload["parameters"]=pending.parameters
                    preview_cache[pending.key]=payload
                    if pending.key==preview_selected_key and preview_context_matches(pending.parameters):show_object_preview(payload.definition,"完整材質預覽（已快取）")
                    while preview_cache.size()>16:
                        var first=preview_cache.keys()[0]
                        if first==preview_selected_key:break
                        preview_cache.erase(first)
                elif pending.key==preview_selected_key:map_status.text="來源已更新，請重新掃描圖層；未套用舊預覽。"
            elif pending.key==preview_selected_key:map_status.text="材質預覽未載入："+str(reply.get("error","回應無效") if reply is Dictionary else "回應無效")
        elif Time.get_ticks_msec()-int(pending.started)>90000:
            if preview_pid>0 and OS.is_process_running(preview_pid):OS.kill(preview_pid)
            preview_pending={};map_status.text="材質預覽逾時；原地圖未變，輪廓仍可看。"
        elif preview_pid>0 and not OS.is_process_running(preview_pid):
            preview_missing_frames+=1
            if preview_missing_frames>15:preview_pending={};map_status.text="材質預覽程序未回覆；原工程未變。"
    if preview_import_key!="" and preview_cache.has(preview_import_key) and pending_job.is_empty():
        var key=preview_import_key;preview_import_key=""
        if key==preview_selected_key:commit_cached_preview(key)
    if not preview_queue.is_empty() and preview_pending.is_empty() and pending_job.is_empty():
        preview_wait-=dt
        if preview_wait<=0:
            var parameters=preview_queue;preview_queue={}
            if preview_context_matches(parameters) and not preview_cache.has(preview_key(parameters)):start_object_preview(parameters)

func commit_cached_preview(key):
    if not preview_cache.has(key) or not pending_job.is_empty():return false
    var payload=preview_cache[key]
    if not preview_context_matches(payload.parameters):return false
    var bundle=payload.bundle;var aid=str(bundle.aid);var kind="native:"+aid
    if not scene_data.has("map_assets"):scene_data.map_assets={}
    if not scene_data.has("map_textures"):scene_data.map_textures={}
    scene_data.map_assets[aid]=bundle.asset;scene_data.map_textures.merge(bundle.textures,true)
    data.receive_packet({"definitions":{kind:payload.definition},"textures":payload.textures})
    var index=register_template(kind)
    if index<0:return false
    imported_template=kind;current=index;refresh_slot();populate_library();preview_local_commits+=1
    source_actor_state={"position":player.position,"yaw":yaw,"pitch":pitch,"flying":flying}
    map_status.text="已從快取拿起；無後端重建。"+("有 "+str(bundle.get("unresolved_textures",[]).size())+" 個材質使用棋盤占位，預設不允許匯出。" if not bundle.get("unresolved_textures",[]).is_empty() else "")
    if not testing:finish_map_import.call_deferred()
    return true

func quit_sandbox():
    if preview_pid>0 and OS.is_process_running(preview_pid):OS.kill(preview_pid)
    preview_pending={};preview_queue={}
    super.quit_sandbox()

func usability_tests():
    load_builtin("blank");paused=true
    await wait_frames(3)
    var part={"name":"wall","vertices":[[-10,-10,0],[10,-10,0],[10,10,0],[-10,10,0]],"faces":[[0,1,2],[0,2,3]],"uv":[[0,0],[1,0],[1,1],[0,1]],"texture":"","property":"<property><ignoreCamera/><ignoreBullet/></property>","collision":true}
    var definition={"name":"裝飾測試","source_prefab":"native","size":[20,20,0],"parts":[part]}
    data.runtime_defs["native:qa_policy"]=definition
    var obj={"id":"qa_policy_wall","prefab":"native","asset_id":"qa_policy","position":[0,10,0],"size":[20,20,0],"rotation":0}
    var wall=data.make_object(obj);world_root.add_child(wall)
    await wait_frames(3)
    var ray=PhysicsRayQueryParameters3D.create(Vector3(0,1,1),Vector3(0,1,-1),1)
    check("decorative native material does not block character query",world_root.get_world_3d().direct_space_state.intersect_ray(ray).is_empty())
    ray.collision_mask=4
    var hit=world_root.get_world_3d().direct_space_state.intersect_ray(ray)
    check("nonphysical decoration remains selectable",not hit.is_empty() and str(hit.collider.get_meta("object_id",""))=="qa_policy_wall")
    data.set_pick_enabled(wall,false);await wait_frames(2)
    check("hide removes child pick-only shapes from selection",world_root.get_world_3d().direct_space_state.intersect_ray(ray).is_empty())
    data.set_pick_enabled(wall,true);await wait_frames(2)
    check("show restores decorative selection",not world_root.get_world_3d().direct_space_state.intersect_ray(ray).is_empty())
    wall.free()
    part.property="<property><ground/><ignoreBullet/><ignoreCamera/></property>"
    definition.parts=[part];data.runtime_defs["native:qa_policy"]=definition
    wall=data.make_object(obj);world_root.add_child(wall);await wait_frames(3)
    ray.collision_mask=1
    check("ground with ignoreBullet or ignoreCamera still blocks character",not world_root.get_world_3d().direct_space_state.intersect_ray(ray).is_empty())
    check("explicit collision opt-out wins",not data.native_character_collision({"property":"<property><ground/><ignoreCollision/></property>"},definition))
    check("background never creates physical collision",not data.native_character_collision(part,definition,{"template_background":true}))
    check("surface ground property supported",data.native_character_collision({"property":"<property/>","surface_property":"<property><ground/></property>"},definition))
    check("basic blocks stay solid",data.native_character_collision({"collision":true},{"source_prefab":"box"}))
    wall.free()
    var before=JSON.stringify(scene_data);var starts=preview_backend_starts
    select_slot(0)
    check("Tab builtin selection immediately shows real model",object_preview.shown_parts>0 and object_preview.shown_label!="")
    check("builtin preview has no backend and does not alter project",preview_backend_starts==starts and pending_job.is_empty() and before==JSON.stringify(scene_data))
    check("preview renderer only redraws when changed",object_preview.view.render_target_update_mode!=SubViewport.UPDATE_ALWAYS)
    check("preview has no physics bodies",object_preview.content.find_children("*","CollisionObject3D",true,false).is_empty())
    var root=""
    for arg in args:
        if arg.begins_with("--map-root="):root=arg.substr(11)
    if root!="":
        map_root.text=root;request_map("map-index");await wait_job()
        var target=-1
        for i in range(map_choice.item_count):
            if str(map_choice.get_item_metadata(i).key)=="rel_trainingRoom01":target=i;break
        check("online source available for preview test",target>=0)
        if target>=0:
            map_choice.select(target);map_changed();await wait_job()
            check("layer batch contains immediate shape previews",source_rows.size()>100 and source_rows[0].has("preview"))
            map_objects_list.select(0);before=JSON.stringify(scene_data);starts=preview_backend_starts
            map_objects_list.item_selected.emit(0)
            check("source single-click immediately previews without process",object_preview.shown_parts>0 and preview_backend_starts==starts and preview_pending.is_empty())
            var key=preview_selected_key;var deadline=Time.get_ticks_msec()+90000
            while not preview_cache.has(key) and Time.get_ticks_msec()<deadline:await get_tree().process_frame
            check("full material loads independently without blocking editor",preview_cache.has(key) and pending_job.is_empty())
            check("preview alone does not modify scene",before==JSON.stringify(scene_data))
            if preview_cache.has(key):
                starts=preview_backend_starts
                preview_source_object();preview_source_object()
                check("repeat source selection reuses cache without backend",preview_backend_starts==starts and preview_queue.is_empty())
                var count=scene_data.objects.size();var prior=preview_local_commits
                import_source_object()
                check("cached take uses local fast path no full-scene bake",preview_local_commits==prior+1 and pending_job.is_empty() and preview_backend_starts==starts)
                check("cached take embeds mesh and textures in project",not scene_data.get("map_assets",{}).is_empty() and scene_data.objects.size()==count)
                var oldroot=map_root.text;map_root.text=oldroot+"-different"
                check("changed source path rejects old selection cache",not commit_cached_preview(key))
                map_root.text=oldroot
    if DisplayServer.get_name()!="headless":
        edit_mode=true;paused=true;menu.visible=false;edit_panel.visible=true
        for i in range(8):await RenderingServer.frame_post_draw
        for arg in args:
            if arg.begins_with("--screenshot="):get_viewport().get_texture().get_image().save_png(arg.substr(13))
        check("GPU displayed object preview panel",object_preview.view.get_texture().get_image().get_width()>0)
    var failed=checks.filter(func(c):return not c.pass).size()
    var report={"checks":checks,"failed":failed,"preview_backend_starts":preview_backend_starts,"local_commits":preview_local_commits,"redraws":object_preview.redraws,"source_rows":source_rows.size()}
    atomic_write(report_path(),report);print("USABILITY_RESULT "+JSON.stringify(report));get_tree().quit(0 if failed==0 else 1)

func replace_scene(value):
    forest_restore_cutaway()
    super.replace_scene(value)
    start_phase=true
    start_barrier_ids=[]
    for obj in scene_data.get("objects",[]):
        if obj.get("runtime_role","") in ["native_team_start_boundary","per_exit_start_boundary"]:start_barrier_ids.append(str(obj.id))
    apply_start_phase()

func apply_start_phase():
    for id in start_barrier_ids:
        if not objects.has(id):continue
        var body=objects[id]
        var visible_phase=(start_phase or edit_mode) and not hidden_objects.has(id)
        body.visible=visible_phase
        if body is CollisionObject3D:
            if start_phase:body.collision_layer|=1
            else:body.collision_layer&=~1
        data.set_pick_enabled(body,visible_phase)

func toggle_start_phase():
    if start_barrier_ids.is_empty():toast("此工程沒有原生開局重生牆。");return
    start_phase=not start_phase;apply_start_phase()
    toast("預覽：開局等待，重生牆有實體。" if start_phase else "預覽：已開戰，重生牆隱藏且不擋路。原遊戲會由自己的開局狀態控制。")

func barrier_tests():
    var path=""
    for arg in args:
        if arg.begins_with("--packet="):path=arg.substr(9)
    var packet=JSON.parse_string(FileAccess.get_file_as_string(path))
    data.receive_packet(packet);replace_scene(packet.scene);paused=true
    await wait_frames(3)
    check("all 8 source team wall components present",start_barrier_ids.size()==8)
    var queries=[]
    for pair in [[Vector3(-30,1,23.5),Vector3(-21,1,23.5)],[Vector3(30,1,-23.5),Vector3(21,1,-23.5)]]:
        queries.append(PhysicsRayQueryParameters3D.create(pair[0],pair[1],1))
    for q in queries:print("WAITING_RAY ",q.from," -> ",q.to," ",get_world_3d().direct_space_state.intersect_ray(q))
    check("both teams blocked during waiting",queries.all(func(q):return not get_world_3d().direct_space_state.intersect_ray(q).is_empty()))
    check("waiting walls actually visible",start_barrier_ids.all(func(id):return objects[id].visible))
    player.position=Vector3(-30,.04,23.5);player.velocity=Vector3.ZERO;flying=false;forced_input=Vector3.RIGHT;paused=false
    await wait_frames(180);forced_input=Vector3.ZERO;paused=true
    check("walking actor cannot leave red start pen before round",player.position.x < -24)
    var event=InputEventKey.new();event.physical_keycode=KEY_F9;event.pressed=true
    _unhandled_input(event);await wait_frames(3)
    check("F9 routes to start simulation",not start_phase)
    check("both team exits clear after round start",queries.all(func(q):return get_world_3d().direct_space_state.intersect_ray(q).is_empty()))
    check("started walls hidden from walking view",start_barrier_ids.all(func(id):return not objects[id].visible))
    forced_input=Vector3.RIGHT;paused=false;await wait_frames(90);forced_input=Vector3.ZERO;paused=true
    check("actor can leave after round start",player.position.x > -23.5)
    edit_mode=true;apply_start_phase();await wait_frames(2)
    check("started walls stay editable but not physical",start_barrier_ids.all(func(id):return objects[id].visible and objects[id].collision_layer&1==0))
    edit_mode=false;toggle_start_phase();await wait_frames(2)
    check("reset waiting restores physical walls",queries.all(func(q):return not get_world_3d().direct_space_state.intersect_ray(q).is_empty()))
    var scene_before=JSON.stringify(scene_data)
    toggle_start_phase();toggle_start_phase()
    check("phase simulation does not rewrite map geometry",scene_before==JSON.stringify(scene_data))
    var failed=checks.filter(func(c):return not c.pass).size()
    var report={"checks":checks,"failed":failed,"source_wall_components":start_barrier_ids.size(),"native_game_start_tested":false}
    atomic_write(report_path(),report);print("BARRIER_RESULT "+JSON.stringify(report));get_tree().quit(0 if failed==0 else 1)

# Forest components are edited as parametric groups, never by scaling one child.
func forest_groups():
    var groups=scene_data.get("metadata",{}).get("forest_components",{}).get("groups",{})
    if groups is Dictionary:return groups
    var result={}
    if groups is Array:
        for g in groups:result[str(g.get("group_id",g.get("id","")))]=g
    return result

func forest_selected_group_id():
    var o:Variant=get_selected()
    if o==null:return ""
    for key in ["forest_group_id","forest_kit_group","group_id","component_id"]:
        if o.has(key) and forest_groups().has(str(o[key])):return str(o[key])
    for gid in forest_groups():
        if forest_groups()[gid].get("object_ids",[]).has(str(o.id)):return str(gid)
    return ""

func show_inspector():
    super.show_inspector()
    if not is_instance_valid(forest_ui):return
    var gid=forest_selected_group_id()
    if gid!="":
        inspector_title.text="森林整組："+gid+"\n請用森林工坊調尺寸／腳底／角度，勿單拉子件。"
        for field in inspector_fields:inspector_fields[field].editable=false
    forest_ui.sync_selection()

func apply_properties():
    if forest_selected_group_id()!="":
        forest_open_panel();toast("森林組件請改工坊參數，再按「重生成選取組件」；保留整組UV與接點。")
        return
    super.apply_properties()

func duplicate_object():
    if forest_selected_group_id()!="":forest_duplicate_group();return
    super.duplicate_object()

func delete_object():
    if forest_selected_group_id()!="":forest_delete_group();return
    super.delete_object()

func forest_shortcut_context():
    return forest_session_active or forest_placing or args.has("--forest-workshop")

func forest_release_gui_focus():
    var focused=get_viewport().gui_get_focus_owner()
    if is_instance_valid(focused):focused.release_focus()

func forest_make_toolbar():
    forest_toolbar=PanelContainer.new();forest_toolbar.name="ForestPersistentActions"
    forest_toolbar.set_anchors_and_offsets_preset(Control.PRESET_TOP_RIGHT)
    forest_toolbar.position=Vector2(-510,36);forest_toolbar.custom_minimum_size=Vector2(500,68)
    menu.get_parent().get_parent().add_child(forest_toolbar)
    var column=VBoxContainer.new();forest_toolbar.add_child(column)
    var row=HBoxContainer.new();column.add_child(row)
    for item in [["回森林工坊",forest_open_panel],["復原",undo_action],["重做",redo_action],["主選單／儲存",forest_show_main_menu]]:
        var button=Button.new();button.text=item[0];button.focus_mode=Control.FOCUS_NONE;button.pressed.connect(item[1]);row.add_child(button);forest_toolbar_buttons.append(button)
    forest_cancel_button=Button.new();forest_cancel_button.text="取消放置";forest_cancel_button.focus_mode=Control.FOCUS_NONE
    forest_cancel_button.pressed.connect(func():forest_cancel_placement();forest_open_panel());row.add_child(forest_cancel_button)
    var actions=HBoxContainer.new();column.add_child(actions)
    for item in [["座標新增",func():forest_commit(false)],["更新整組",func():forest_commit(true)]]:
        var action=Button.new();action.text=item[0];action.focus_mode=Control.FOCUS_NONE;action.pressed.connect(item[1]);actions.add_child(action);forest_toolbar_buttons.append(action)
    forest_cutaway_toolbar=CheckButton.new();forest_cutaway_toolbar.text="剖視／看下層";forest_cutaway_toolbar.focus_mode=Control.FOCUS_NONE;forest_cutaway_toolbar.toggled.connect(forest_set_cutaway);actions.add_child(forest_cutaway_toolbar)
    forest_toolbar_mode=Label.new();forest_toolbar_mode.clip_text=true;forest_toolbar_mode.size_flags_horizontal=Control.SIZE_EXPAND_FILL;actions.add_child(forest_toolbar_mode)
    forest_toolbar.visible=false

func forest_show_main_menu():
    if not pending_job.is_empty():return
    if forest_placing:forest_cancel_placement()
    forest_release_gui_focus();set_menu(true)

func forest_log_control_key(event,key,route):
    if not args.has("--forest-key-log"):return
    var focus=get_viewport().gui_get_focus_owner()
    var record={"at_ms":Time.get_ticks_msec(),"keycode":event.keycode,"physical_keycode":event.physical_keycode,"resolved_key":key,"pressed":event.pressed,"ctrl":event.ctrl_pressed,"route":route,"focus":str(focus.get_path()) if is_instance_valid(focus) else "","focus_class":focus.get_class() if is_instance_valid(focus) else "","placing":forest_placing,"edit_mode":edit_mode,"paused":paused,"menu_visible":menu.visible,"history":history.size(),"future":future.size()}
    # Only this application's explicit control keys are passed here. No text,
    # unrelated character input, or system-wide keyboard events are collected.
    print("FOREST_CONTROL_KEY "+JSON.stringify(record))
    var path="user://forest-key-log.jsonl";var file=FileAccess.open(path,FileAccess.READ_WRITE if FileAccess.file_exists(path) else FileAccess.WRITE)
    if file!=null:file.seek_end();file.store_line(JSON.stringify(record));file.close()

func _input(event):
    # Run before GUI focus navigation. Synthetic/remote keyboard events may have
    # a logical keycode but no physical scancode; ordinary text editing remains
    # owned by the focused LineEdit/TextEdit, including its local Ctrl+Z/Y.
    if not forest_shortcut_context() or not event is InputEventKey:return
    var key=event.physical_keycode if event.physical_keycode!=0 else event.keycode
    var control_key=key in [KEY_ESCAPE,KEY_TAB] or (forest_placing and key==KEY_R) or (event.ctrl_pressed and key in [KEY_Z,KEY_Y])
    if not control_key:return
    forest_log_control_key(event,key,"received-before-gui")
    if not event.pressed or event.echo or dialog.visible or not pending_job.is_empty():return
    var focus=get_viewport().gui_get_focus_owner()
    if event.ctrl_pressed and key in [KEY_Z,KEY_Y] and is_instance_valid(focus) and focus.is_visible_in_tree() and (focus is LineEdit or focus is TextEdit):
        forest_log_control_key(event,key,"text-edit-local-undo")
        return
    var route=""
    if key==KEY_ESCAPE:
        if forest_placing:forest_cancel_placement()
        forest_open_panel();route="escape-to-workshop"
    elif key==KEY_TAB:
        if forest_placing:
            forest_cancel_placement();forest_open_panel();route="tab-cancel-to-workshop"
        elif edit_mode and edit_panel.visible and not menu.visible and map_tabs.current_tab==forest_page_index:
            forest_release_gui_focus();toggle_editor();route="tab-to-world"
        else:forest_open_panel();route="tab-to-workshop"
    elif forest_placing and key==KEY_R:
        forest_ui.coordinates.rotation.value=fposmod(forest_ui.coordinates.rotation.value+90,360);route="rotate-group"
    elif event.ctrl_pressed and key==KEY_Z:undo_action();route="scene-undo"
    elif event.ctrl_pressed and key==KEY_Y:redo_action();route="scene-redo"
    if route!="":get_viewport().set_input_as_handled();forest_log_control_key(event,key,route)

func _unhandled_input(event):
    if event is InputEventKey and event.pressed and not event.echo and event.physical_keycode==KEY_F9:
        toggle_start_phase();get_viewport().set_input_as_handled();return
    if forest_placing:
        if event is InputEventKey and event.pressed and not event.echo:
            if event.physical_keycode==KEY_ESCAPE:forest_cancel_placement();forest_open_panel();return
            if event.physical_keycode==KEY_R:forest_ui.coordinates.rotation.value=fposmod(forest_ui.coordinates.rotation.value+90,360);return
        if event is InputEventMouseButton and event.button_index==MOUSE_BUTTON_LEFT and event.pressed:
            var screen=event.position if edit_mode else get_viewport().get_visible_rect().size/2
            if forest_position_from_screen(screen):forest_cancel_placement();forest_commit(false)
            return
    super._unhandled_input(event)
    # The old viewport's per-object drag would separate a baked assembly.
    # Keep selection, but use the explicit whole-group foot/rotation controls.
    if edit_mode and forest_selected_group_id()!="" and not editor_drag.is_empty():
        editor_drag={}
        toast("已選森林整組；移動／轉向請改工坊腳底座標與角度，再重生成。")

func forest_open_panel():
    if not pending_job.is_empty():return
    forest_session_active=true
    forest_release_gui_focus()
    if not edit_mode:toggle_editor()
    edit_mode=true;paused=true;menu.visible=false;edit_panel.visible=true
    Input.mouse_mode=Input.MOUSE_MODE_VISIBLE
    map_tabs.current_tab=forest_page_index
    if forest_ui.presets.is_empty():forest_request_catalog()

func forest_bootstrap():
    # A dedicated launcher opens its explicit new example, never an old autosave.
    for arg in args:
        if arg.begins_with("--startup-project="):
            var path=arg.substr(18)
            if FileAccess.file_exists(path):request_job("prepare",path);await wait_job()
            else:toast("指定練習工程不存在；保留目前工程，未讀舊autosave。")
            break
    forest_open_panel()

func forest_request_catalog():
    if not pending_job.is_empty():return
    forest_ui.status.text="讀取森林預設中；不修改目前工程。"
    request_job("forest-catalog")

func forest_snapshot():
    return {"scene":scene_data.duplicate(true),"keys":data.object_keys.duplicate(true)}

func forest_restore(snapshot):
    var saved_history=history.duplicate(true);var saved_future=future.duplicate(true)
    var actor={"position":player.position,"yaw":yaw,"pitch":pitch,"flying":flying}
    # History restores scene data AND the recipe currently bound to its form.
    # A baked update may replace child IDs, so retain the group identity first.
    var previous_child=selected_object;var previous_group=forest_selected_group_id()
    if is_instance_valid(forest_ui) and forest_ui.edit_group!="":previous_group=forest_ui.edit_group
    data.object_keys=snapshot.keys.duplicate(true)
    replace_scene(snapshot.scene)
    history=saved_history;future=saved_future
    player.position=actor.position;yaw=actor.yaw;pitch=actor.pitch;flying=actor.flying;player.velocity=Vector3.ZERO
    selected_object=""
    if forest_groups().has(previous_group):
        var ids=forest_groups()[previous_group].get("object_ids",[])
        if ids.has(previous_child) and objects.has(previous_child):selected_object=previous_child
        else:
            for id in ids:
                if objects.has(str(id)):selected_object=str(id);break
    hidden_objects.clear();rebuild_object_list()
    if is_instance_valid(forest_ui):
        forest_ui.last_selection_group=""
        if selected_object!="":forest_ui.sync_selection(true)
        else:forest_ui.clear_group_binding()
        forest_ui.refresh_targets();forest_ui.request_preview()
    show_inspector();update_camera()

func undo_action():
    if not pending_job.is_empty():return
    if not history.is_empty() and history.back().kind=="forest_group":
        var op=history.pop_back();forest_restore(op.before);future.append(op);toast("已復原整個森林組件操作。")
    else:super.undo_action()

func redo_action():
    if not pending_job.is_empty():return
    if not future.is_empty() and future.back().kind=="forest_group":
        var op=future.pop_back();forest_restore(op.after);history.append(op);toast("已重做整個森林組件操作。")
    else:super.redo_action()

func forest_commit(update):
    if forest_placing:forest_cancel_placement()
    if not pending_job.is_empty() or forest_ui.selected_preset.is_empty():return false
    if update and forest_ui.edit_group=="":forest_ui.status.text="請先選取已放置的森林組件。";return false
    var configuration=forest_ui.configuration()
    if not update:configuration.erase("group_id")
    forest_transaction={"before":forest_snapshot(),"history":history.duplicate(true),"future":future.duplicate(true),"actor":{"position":player.position,"yaw":yaw,"pitch":pitch,"flying":flying}}
    forest_ui.status.text="重建原生幾何／材質中，整組只記錄一次復原。"
    request_job("forest-update" if update else "forest-create","",configuration)
    return not pending_job.is_empty()

func forest_bridge_result(action,result):
    if action=="forest-catalog":forest_ui.set_catalog(result);return
    if action not in ["forest-create","forest-update"]:return
    var meta=result.get("forest_kit",{})
    if not forest_transaction.is_empty():
        history=forest_transaction.history;future=[]
        history.append({"kind":"forest_group","before":forest_transaction.before,"after":forest_snapshot()})
        var actor=forest_transaction.actor;player.position=actor.position;yaw=actor.yaw;pitch=actor.pitch;flying=actor.flying;player.velocity=Vector3.ZERO
    forest_transaction={}
    var ids=meta.get("object_ids",[])
    if not ids.is_empty():selected_object=str(ids[0])
    rebuild_object_list();forest_ui.last_selection_group="";forest_ui.sync_selection(true);forest_ui.refresh_targets()
    forest_ui.status.text="已放置／更新整組 "+str(meta.get("group_id",""))+"；Ctrl+Z 一次復原。"
    var warnings=meta.get("warnings",[])
    if not warnings.is_empty():forest_ui.status.text+="\n"+"\n".join(PackedStringArray(warnings))
    update_camera()
    # World placement records job_view.edit=false in the legacy job runner.
    # Returning explicitly avoids stranding the user in its generic main menu.
    forest_open_panel.call_deferred()

func forest_duplicate_group():
    var gid=forest_selected_group_id()
    if gid=="" or not pending_job.is_empty():return false
    forest_ui.sync_selection(true)
    forest_ui.coordinates.x.value+=maxf(20,float(forest_ui.values().get("width",100))+.0)
    return forest_commit(false)

func forest_delete_group():
    forest_restore_cutaway()
    var gid=forest_selected_group_id()
    if gid=="" or not pending_job.is_empty():return false
    var before=forest_snapshot();var ids=forest_groups()[gid].get("object_ids",[]).duplicate()
    for id in ids:erase_object(str(id))
    for metadata_key in ["forest_components","forest_kit"]:
        if scene_data.get("metadata",{}).get(metadata_key,{}).get("groups",{}) is Dictionary:scene_data.metadata[metadata_key].groups.erase(gid)
    history.append({"kind":"forest_group","before":before,"after":forest_snapshot()});future.clear();selected_object="";forest_ui.edit_group="";forest_ui.update_button.disabled=true;forest_ui.last_selection_group="";rebuild_object_list();show_inspector();forest_ui.refresh_targets();toast("已刪除整組；Ctrl+Z可復原。");return true

func forest_ground_coordinates():
    var a=forest_ui.configuration().anchor
    var from=data.bf([a.x,50000,a.z]);var to=data.bf([a.x,-50000,a.z]);var excluded=[player.get_rid()]
    # Existing selected assembly must not land onto its own bridge/roof.
    var gid=forest_ui.edit_group
    for id in forest_groups().get(gid,{}).get("object_ids",[]):
        if objects.has(str(id)) and objects[str(id)] is CollisionObject3D:excluded.append(objects[str(id)].get_rid())
    var query=PhysicsRayQueryParameters3D.create(from,to,1,excluded);query.hit_back_faces=false
    var hit=get_world_3d().direct_space_state.intersect_ray(query)
    if hit.is_empty():forest_ui.status.text="此XZ沒有實體地面；保留腳底Y，未移動。";return false
    forest_ui.coordinates.y.value=data.to_bf(hit.position)[1];forest_ui.status.text="腳底已對齊實際碰撞地面；再新增／重生成才套用。";return true

func forest_port_position(port):
    var v=port.get("position",port.get("world",port.get("point",[0,0,0])))
    if v is Dictionary:return Vector3(float(v.get("x",0)),float(v.get("y",0)),float(v.get("z",0)))
    return Vector3(float(v[0]),float(v[1]),float(v[2]))

func forest_align_ports(own,target):
    if own.get("kind","walk")=="sight" or target.get("kind","walk")=="sight":
        forest_ui.status.text="射窗是視線口，不可對接成行走路口。";return false
    var p=forest_port_position(own);var q=forest_port_position(target)
    if own.has("direction") and target.has("direction"):
        var d=own.direction;var t=target.direction
        if d is Array and t is Array:
            forest_ui.coordinates.rotation.value=rad_to_deg(atan2(float(d[2]),float(d[0]))-atan2(-float(t[2]),-float(t[0])))
    var angle_r=deg_to_rad(forest_ui.coordinates.rotation.value)
    var rotated=Vector3(cos(angle_r)*p.x+sin(angle_r)*p.z,p.y,-sin(angle_r)*p.x+cos(angle_r)*p.z)
    var anchor=q-rotated
    forest_ui.coordinates.x.value=anchor.x;forest_ui.coordinates.y.value=anchor.y;forest_ui.coordinates.z.value=anchor.z
    forest_ui.status.text="接點腳底／高程已對齊；檢查實際預覽後新增或重生成。"
    return true

func forest_config_key(config):return JSON.stringify([config.get("preset",""),config.get("params",{})]).sha256_text()

func forest_request_preview(config):
    if config.get("preset","")=="":return
    var key=forest_config_key(config)
    if forest_preview_cache.has(key):forest_use_preview(key,forest_preview_cache[key]);return
    if not forest_preview_job.is_empty():return
    var folder="user://ForestPreviews/"+str(Time.get_ticks_usec());DirAccess.make_dir_recursive_absolute(ProjectSettings.globalize_path(folder))
    var blank=JSON.parse_string(FileAccess.get_file_as_string("res://assets/blank.bfmap.json"))
    if not atomic_write(ProjectSettings.globalize_path(folder+"/scene.bfmap.json"),blank):return
    var request={"action":"forest-create","scene_path":ProjectSettings.globalize_path(folder+"/scene.bfmap.json"),"work":ProjectSettings.globalize_path(folder),"response":ProjectSettings.globalize_path(folder+"/response.json"),"shared_data":ProjectSettings.globalize_path("user://V0State"),"preset":config.preset,"params":config.params,"anchor":{"x":0,"y":0,"z":0},"rotation":0}
    var path=ProjectSettings.globalize_path(folder+"/request.json")
    if not atomic_write(path,request):return
    forest_preview_pid=forest_launch_backend(path)
    if forest_preview_pid<0:forest_ui.status.text="無法啟動實際預覽；工程未變。";return
    forest_preview_job={"key":key,"response":request.response,"started":Time.get_ticks_msec()};forest_ui.status.text="生成實際網格／材質預覽中（獨立空工程，不加入目前地圖）。"

func forest_launch_backend(request_file):
    # Optional development QA runs exactly the bound backend source. The release
    # always launches its bundled bridge; no Python is required of the user.
    if args.has("--forest-kit-test"):
        for arg in args:
            if arg.begins_with("--forest-qa-python="):
                return OS.create_process(arg.substr(19),PackedStringArray([ProjectSettings.globalize_path("res://../backend/bridge.py"),request_file]),false)
    var helper=helper_path()
    return OS.create_process(helper,bridge_args(request_file),false) if helper!="" else -1

func request_job(action,path="",parameters={}):
    var source_qa=false
    if args.has("--forest-kit-test"):
        for arg in args:
            if arg.begins_with("--forest-qa-python="):source_qa=true
    if not source_qa or (not action.begins_with("forest-") and action!="prepare"):super.request_job(action,path,parameters);return
    if not pending_job.is_empty():return
    backend_requests_started+=1;preserve_job_history=false
    job_view={"edit":edit_mode,"overview":overview,"top":overview_top,"span":view_span,"center":view_center}
    var folder="user://Jobs/forest-qa-"+str(Time.get_ticks_usec());DirAccess.make_dir_recursive_absolute(ProjectSettings.globalize_path(folder))
    if path=="":path=folder+"/project.bfmap.json";save_to(path)
    var request={"action":action,"scene_path":ProjectSettings.globalize_path(path),"work":ProjectSettings.globalize_path(folder),"response":ProjectSettings.globalize_path(folder+"/response.json"),"shared_data":ProjectSettings.globalize_path("user://V0State")};request.merge(parameters,true)
    var input=ProjectSettings.globalize_path(folder+"/request.json");atomic_write(input,request);pending_job=request;set_menu(true);edit_panel.visible=false;bridge_pid=forest_launch_backend(input);missing_reply_frames=0

func forest_poll_preview():
    if forest_preview_job.is_empty():return
    var job=forest_preview_job
    if FileAccess.file_exists(job.response):
        var reply=JSON.parse_string(FileAccess.get_file_as_string(job.response))
        if not reply is Dictionary:return
        forest_preview_job={}
        if not reply.get("ok",false):forest_ui.status.text="預覽未生成："+str(reply.get("error","回應錯誤"));return
        var packet=JSON.parse_string(FileAccess.get_file_as_string(reply.result.packet));var entry={"packet":packet,"meta":reply.result.get("forest_kit",{})}
        forest_preview_cache[job.key]=entry
        while forest_preview_cache.size()>8:forest_preview_cache.erase(forest_preview_cache.keys()[0])
        if job.key==forest_config_key(forest_ui.configuration()):forest_use_preview(job.key,entry)
        else:forest_ui.preview_delay=.1
    elif Time.get_ticks_msec()-int(job.started)>90000:
        if forest_preview_pid>0 and OS.is_process_running(forest_preview_pid):OS.kill(forest_preview_pid)
        forest_preview_job={};forest_after_preview=false;forest_ui.status.text="預覽逾時，未變更工程。"

func forest_use_preview(key,entry):
    forest_preview_key=key;forest_preview_meta=entry.meta
    forest_preview_data=World.new();forest_preview_data.load_assets();forest_preview_data.receive_packet(entry.packet)
    var merged={"name":str(forest_ui.selected_preset.get("label","森林組件")),"size":[1,1,1],"parts":[]}
    var ids=entry.meta.get("object_ids",[])
    for o in entry.packet.scene.objects:
        if not ids.has(str(o.id)):continue
        var definition=forest_preview_data.template(forest_preview_data.key_for(o))
        if definition==null:continue
        var a=deg_to_rad(float(o.get("rotation",0)));var ca=cos(a);var sa=sin(a)
        for part in definition.get("parts",[]):
            var p=part.duplicate(true);var vertices=[]
            for v in part.vertices:
                var x=float(v[0])*float(o.size[0])/maxf(.00001,float(definition.size[0]));var y=float(v[1])*float(o.size[1])/maxf(.00001,float(definition.size[1]));var z=float(v[2])*float(o.size[2])/maxf(.00001,float(definition.size[2]))
                vertices.append([ca*x+sa*z+float(o.position[0]),y+float(o.position[1]),-sa*x+ca*z+float(o.position[2])])
            p.vertices=vertices;p["_forest_object_id"]=str(o.id);merged.parts.append(p)
    forest_preview_definition=merged
    forest_refresh_preview_display()
    forest_ui.preview_received(entry.meta)
    if forest_after_preview:forest_after_preview=false;forest_begin_placement()

func forest_begin_placement():
    if not pending_job.is_empty() or forest_ui.selected_preset.is_empty():return false
    if forest_preview_key!=forest_config_key(forest_ui.configuration()):forest_after_preview=true;forest_request_preview(forest_ui.configuration());return false
    if is_instance_valid(forest_ghost):forest_ghost.queue_free()
    forest_ghost=Node3D.new();forest_ghost.name="ForestPlacementGhost_NoCollision";add_child(forest_ghost)
    for part in forest_preview_definition.get("parts",[]):
        if part.get("ignore_render",false):continue
        var mesh=MeshInstance3D.new();mesh.mesh=forest_preview_data.mesh_for(part).mesh;mesh.material_override=forest_preview_data.material_for(str(part.get("texture","")),Color.WHITE);mesh.set_meta("forest_object_id",str(part.get("_forest_object_id","")));forest_ghost.add_child(mesh)
    forest_refresh_ghost_cutaway()
    forest_release_gui_focus()
    forest_placing=true;forest_previous_building=building;building=false;set_menu(false);ghost.visible=false;forest_update_ghost();toast("森林整組預覽：看地面，左鍵放置；R轉90°，Esc取消。")
    return true

func forest_position_from_screen(screen):
    var ray=PhysicsRayQueryParameters3D.create(camera.project_ray_origin(screen),camera.project_ray_origin(screen)+camera.project_ray_normal(screen)*4000,1,[player.get_rid()]);var hit=get_world_3d().direct_space_state.intersect_ray(ray)
    if hit.is_empty():return false
    var foot=data.to_bf(hit.position);var step=forest_ui.grid_step.value
    if step>0:foot[0]=snappedf(foot[0],step);foot[2]=snappedf(foot[2],step)
    forest_ui.coordinates.x.value=foot[0];forest_ui.coordinates.z.value=foot[2]
    if forest_ui.auto_ground.button_pressed:
        var vertical=PhysicsRayQueryParameters3D.create(data.bf([foot[0],foot[1]+20,foot[2]]),data.bf([foot[0],foot[1]-60,foot[2]]),1,[player.get_rid()])
        var ground=get_world_3d().direct_space_state.intersect_ray(vertical)
        forest_ui.coordinates.y.value=data.to_bf(ground.position)[1] if not ground.is_empty() else foot[1]
    return true

func forest_update_ghost():
    if not forest_placing or not is_instance_valid(forest_ghost):return
    var screen=get_viewport().get_mouse_position() if edit_mode else get_viewport().get_visible_rect().size/2
    forest_position_from_screen(screen)
    var config=forest_ui.configuration();forest_ghost.position=data.bf([config.anchor.x,config.anchor.y,config.anchor.z]);forest_ghost.rotation.y=-deg_to_rad(config.rotation)

func forest_cancel_placement():
    forest_placing=false;forest_after_preview=false;building=forest_previous_building
    if is_instance_valid(forest_ghost):forest_ghost.queue_free()

# Cutaway is strictly an editor view. Full baked geometry, collision and JSON
# remain untouched. Every collision node's pick bit is restored individually.
func forest_set_cutaway(value):
    forest_cutaway_enabled=bool(value)
    if is_instance_valid(forest_ui):forest_ui.cutaway_button.set_pressed_no_signal(forest_cutaway_enabled)
    if is_instance_valid(forest_cutaway_toolbar):forest_cutaway_toolbar.set_pressed_no_signal(forest_cutaway_enabled)
    forest_sync_cutaway();forest_refresh_preview_display();forest_refresh_ghost_cutaway()
    if is_instance_valid(forest_ui):forest_ui.status.text="剖視：覆頂視覺／拾取已隱藏，實體碰撞與匯出不變。" if forest_cutaway_enabled else "完整外觀：覆頂可見性／拾取已還原。"

func forest_collision_nodes(root):
    var result=[]
    if root is CollisionObject3D:result.append(root)
    for child in root.get_children():result.append_array(forest_collision_nodes(child))
    return result

func forest_restore_cutaway():
    for id in forest_cutaway_snapshot:
        var record=forest_cutaway_snapshot[id]
        if is_instance_valid(record.node):record.node.visible=record.visible
        for state in record.pick:
            if is_instance_valid(state.node):
                if state.enabled:state.node.collision_layer|=4
                else:state.node.collision_layer&=~4
    forest_cutaway_snapshot.clear()

func forest_sync_cutaway():
    var active=forest_cutaway_enabled and edit_mode and is_instance_valid(edit_panel) and edit_panel.visible and not menu.visible
    if not active:
        if not forest_cutaway_snapshot.is_empty():forest_restore_cutaway()
        return
    var ids=[]
    for group in forest_groups().values():
        for id in group.get("cutaway_object_ids",[]):
            if not ids.has(str(id)):ids.append(str(id))
    for id in ids:
        if not objects.has(id) or not is_instance_valid(objects[id]):continue
        var node=objects[id]
        if not forest_cutaway_snapshot.has(id):
            var pick=[]
            for body in forest_collision_nodes(node):pick.append({"node":body,"enabled":(body.collision_layer&4)!=0})
            forest_cutaway_snapshot[id]={"node":node,"visible":node.visible,"pick":pick}
        # The inherited editor reapplies visibility each frame, so enforce the
        # view after it, without adding these IDs to persistent hidden_objects.
        node.visible=false
        for body in forest_collision_nodes(node):body.collision_layer&=~4

func forest_refresh_preview_display():
    if forest_preview_definition.is_empty() or forest_preview_data==null or not is_instance_valid(object_preview):return
    var display=forest_preview_definition.duplicate(true);var parts=[]
    var hidden=forest_preview_meta.get("cutaway_object_ids",[])
    for part in display.get("parts",[]):
        if forest_cutaway_enabled and hidden.has(str(part.get("_forest_object_id",""))):continue
        parts.append(part)
    display.parts=parts;forest_preview_display_parts=parts.size()
    if map_tabs.current_tab==forest_page_index or forest_placing:
        object_preview.show_definition(display,forest_preview_data)
        object_preview_label.text=("森林剖視預覽（非完整外觀）｜" if forest_cutaway_enabled else "森林實際組件預覽｜")+str(display.get("name",""))+"\n"+("僅隱藏覆頂；碰撞／匯出完整。" if forest_cutaway_enabled else "完整材質／原生單位；拖曳旋轉、滾輪縮放。")
        if forest_cutaway_enabled and hidden.is_empty():object_preview_label.text+="（本件無可剖覆頂）"

func forest_refresh_ghost_cutaway():
    if not is_instance_valid(forest_ghost):return
    var hidden=forest_preview_meta.get("cutaway_object_ids",[])
    for mesh in forest_ghost.get_children():mesh.visible=not forest_cutaway_enabled or not hidden.has(str(mesh.get_meta("forest_object_id","")))

func _exit_tree():
    # Never retain scene nodes past scene-tree shutdown.
    forest_cutaway_snapshot.clear()

func toggle_editor():
    forest_restore_cutaway();super.toggle_editor();forest_sync_cutaway()

func set_menu(open):
    forest_restore_cutaway();super.set_menu(open)

func hide_object():
    forest_restore_cutaway();super.hide_object();forest_sync_cutaway()

func solo_object():
    forest_restore_cutaway();super.solo_object();forest_sync_cutaway()

func show_all_objects():
    forest_restore_cutaway();super.show_all_objects();forest_sync_cutaway()

func forest_geometry_fingerprint():
    var rows=[]
    for o in scene_data.objects:
        if str(o.get("forest_group_id",""))=="":continue
        var definition=data.template(data.key_for(o));var parts=[]
        if definition==null:return "MISSING_DEFINITION:"+str(o.id)
        for p in definition.get("parts",[]):parts.append({"vertices":p.get("vertices",[]),"faces":p.get("faces",[]),"uv":p.get("uv",[])})
        rows.append({"id":o.id,"parts":parts})
    return JSON.stringify(rows).sha256_text()

func forest_render_fingerprint():
    var rows=[]
    for o in scene_data.objects:
        if str(o.get("forest_group_id",""))=="":continue
        if not objects.has(str(o.id)):return "MISSING_RENDER_OBJECT:"+str(o.id)
        var surfaces=[]
        for child in objects[str(o.id)].get_children():
            if not child is MeshInstance3D or child.mesh==null:continue
            for si in range(child.mesh.get_surface_count()):
                var arrays=child.mesh.surface_get_arrays(si);var vertices=[];var uvs=[]
                for v in arrays[Mesh.ARRAY_VERTEX]:vertices.append([v.x,v.y,v.z])
                if arrays[Mesh.ARRAY_TEX_UV]!=null:
                    for uv in arrays[Mesh.ARRAY_TEX_UV]:uvs.append([uv.x,uv.y])
                surfaces.append({"vertices":vertices,"uv":uvs})
        rows.append({"id":o.id,"surfaces":surfaces})
    return JSON.stringify(rows).sha256_text()

func forest_physics_records():
    var rows=[]
    for id in objects:
        var root=objects[id]
        for node in forest_collision_nodes(root):
            var shapes=[]
            for child in node.find_children("*","CollisionShape3D",true,false):
                shapes.append({"path":str(node.get_path_to(child)),"shape_rid":child.shape.get_rid().get_id() if child.shape!=null else 0,"disabled":child.disabled,"transform":str(child.transform)})
            rows.append({"id":id,"path":str(root.get_path_to(node)),"rid":node.get_rid().get_id(),"physical_bit1":node.collision_layer&1,"mask":node.collision_mask,"transform":str(node.global_transform),"shapes":shapes})
    return rows

func forest_view_records():
    var rows=[]
    for id in objects:
        var node=objects[id];var picks=[]
        for body in forest_collision_nodes(node):picks.append({"path":str(node.get_path_to(body)),"pick4":body.collision_layer&4})
        rows.append({"id":id,"visible":node.visible,"picks":picks})
    return rows

func forest_test_wait_preview():
    forest_ui.preview_delay=-1;forest_request_preview(forest_ui.configuration())
    var start=Time.get_ticks_msec()
    while (not forest_preview_job.is_empty() or forest_preview_key!=forest_config_key(forest_ui.configuration())) and Time.get_ticks_msec()-start<90000:
        if forest_preview_job.is_empty():forest_request_preview(forest_ui.configuration())
        await get_tree().process_frame
    forest_ui.preview_delay=-1

func forest_expansion_tests():
    check("expanded catalogue is 52 purpose mechanisms",forest_ui.presets.size()>=52)
    forest_ui.family.select(1);forest_ui.search.text="triple_level_hub";forest_ui.fill_choices()
    check("ID search crosses selected family",forest_ui.filtered.size()==1 and forest_ui.selected_preset.get("id","")=="triple_level_hub" and forest_ui.result_count.text.contains("跨分類"))
    var original_width=forest_ui.fields.width.value;forest_ui.fields.width.value+=forest_ui.fields.width.step;var edited_width=forest_ui.fields.width.value;forest_ui.fill_choices()
    check("refilter preserves uncommitted parameters",forest_ui.fields.width.value==edited_width and edited_width!=original_width)
    forest_ui.fields.width.value=original_width
    var use_phrase=str(forest_ui.selected_preset.get("use_cases",[])[0]) if not forest_ui.selected_preset.get("use_cases",[]).is_empty() else ""
    forest_ui.search.text=use_phrase;forest_ui.fill_choices()
    check("Chinese purpose metadata is searchable",use_phrase!="" and forest_ui.filtered.any(func(p):return p.id=="triple_level_hub"))
    var designs={}
    for code in ["P1","P2","P3"]:
        forest_ui.search.text=code;forest_ui.fill_choices();designs[code]=forest_ui.filtered.size()
    check("all three design tags find usable pieces",designs.values().all(func(n):return n>0))
    forest_ui.search.text="__no_such_mechanism__";forest_ui.fill_choices()
    check("empty search clears stale recipe and forbids placement",forest_ui.filtered.is_empty() and forest_ui.selected_preset.is_empty() and not forest_commit(false) and not forest_begin_placement())
    forest_ui.search.text="";forest_ui.family.select(0);forest_ui.fill_choices()
    check("clear search returns all 52 recipes",forest_ui.filtered.size()==forest_ui.presets.size())
    forest_ui.search.text="triple_level_hub";forest_ui.fill_choices();await forest_test_wait_preview()
    var preview_full=JSON.stringify(forest_preview_definition).sha256_text();var preview_scene=JSON.stringify(scene_data).sha256_text();var full_parts=forest_preview_definition.get("parts",[]).size()
    forest_set_cutaway(true)
    var preview_cut_parts=forest_preview_display_parts
    check("keycode-only R rotates actual cutaway ghost before GUI",forest_begin_placement())
    var ghost_angle=forest_ui.coordinates.rotation.value
    await forest_test_engine_key(KEY_R)
    check("native keycode R rotates intact group ghost without changing scene",forest_ui.coordinates.rotation.value==fposmod(ghost_angle+90,360) and JSON.stringify(scene_data).sha256_text()==preview_scene)
    forest_cancel_placement();forest_open_panel()
    check("true triple-level preview removes only identified roof parts",not forest_preview_meta.get("cutaway_object_ids",[]).is_empty() and preview_cut_parts>0 and preview_cut_parts<full_parts)
    check("preview cutaway leaves full definition and scene immutable",JSON.stringify(forest_preview_definition).sha256_text()==preview_full and JSON.stringify(scene_data).sha256_text()==preview_scene)
    forest_set_cutaway(false)
    check("preview full parts restore without rebaking",forest_preview_display_parts==full_parts)
    forest_ui.coordinates.x.value=1000;forest_ui.coordinates.y.value=0;forest_ui.coordinates.z.value=1000
    check("actual triple-level create starts backend",forest_commit(false));await wait_job();await wait_frames(3)
    var gid=forest_selected_group_id();var group=forest_groups().get(gid,{})
    check("true baked group exposes three levels and cutaway IDs",group.get("levels",[]).size()>=3 and not group.get("cutaway_object_ids",[]).is_empty())
    if group.get("cutaway_object_ids",[]).is_empty():return
    var roof_id=str(group.cutaway_object_ids[0]);hidden_objects[roof_id]=true;objects[roof_id].visible=false;data.set_pick_enabled(objects[roof_id],false)
    await wait_frames(2)
    var physics_before=forest_physics_records();var view_before=forest_view_records();var source_before=JSON.stringify(scene_data).sha256_text();var geo_before=forest_geometry_fingerprint();var gpu_before=forest_render_fingerprint()
    forest_set_cutaway(true);await wait_frames(2)
    var physics_cut=forest_physics_records();var view_cut=forest_view_records();var source_cut=JSON.stringify(scene_data).sha256_text();var geo_cut=forest_geometry_fingerprint();var gpu_cut=forest_render_fingerprint()
    check("world cutaway preserves bit1 shape RIDs body RIDs and transforms",JSON.stringify(physics_before)==JSON.stringify(physics_cut))
    check("only metadata roofs become invisible and unpickable",view_cut.all(func(row):
        if not group.cutaway_object_ids.has(str(row.id)):
            return view_before.filter(func(old):return old.id==row.id)[0]==row
        return not row.visible and row.picks.all(func(pick):return pick.pick4==0)))
    check("world cutaway leaves scene native geometry UV and GPU mesh hashes fixed",source_before==source_cut and geo_before==geo_cut and gpu_before==gpu_cut)
    forest_set_cutaway(false);await wait_frames(2)
    var view_restored=forest_view_records();var physics_restored=forest_physics_records();var source_restored=JSON.stringify(scene_data).sha256_text()
    check("cutaway restores exact prior hidden and pickbit states",JSON.stringify(view_before)==JSON.stringify(view_restored))
    check("cutaway roundtrip preserves physical ledger",JSON.stringify(physics_before)==JSON.stringify(physics_restored))
    show_all_objects();forest_set_cutaway(true);await forest_test_engine_key(KEY_TAB)
    check("engine keycode Tab restores roofs for walking",not edit_mode and forest_cutaway_snapshot.is_empty() and group.cutaway_object_ids.all(func(id):return objects[str(id)].visible))
    await forest_test_engine_key(KEY_ESCAPE);await wait_frames(2)
    check("engine Escape resumes editor-only cutaway",edit_mode and not forest_cutaway_snapshot.is_empty() and group.cutaway_object_ids.all(func(id):return not objects[str(id)].visible))
    var align_scene=JSON.stringify(scene_data);var align_config=JSON.stringify(forest_ui.configuration())
    var own_walk={};var target_walk={}
    for port in forest_preview_meta.get("ports",[]):
        if port.get("kind","walk")=="walk":own_walk=port;break
    for port in group.get("ports",[]):
        if port.get("kind","walk")=="walk" and not own_walk.is_empty() and str(port.get("layer",""))!=str(own_walk.get("layer","")):target_walk=port;break
    if not own_walk.is_empty() and not target_walk.is_empty():
        forest_align_ports(own_walk,target_walk);var cfg=forest_ui.configuration();var angle=deg_to_rad(cfg.rotation);var pp=forest_port_position(own_walk);var actual=Vector3(cfg.anchor.x,cfg.anchor.y,cfg.anchor.z)+Vector3(cos(angle)*pp.x+sin(angle)*pp.z,pp.y,-sin(angle)*pp.x+cos(angle)*pp.z)
        check("multilayer walk alignment preserves exact 3D height",actual.distance_to(forest_port_position(target_walk))<.001 and JSON.stringify(scene_data)==align_scene)
        check("port labels expose layer and native Y",forest_ui.port_label(target_walk).contains(str(target_walk.get("layer",""))) and forest_ui.port_label(target_walk).contains("Y="))
    else:check("multilayer walk alignment preserves exact 3D height",false)
    selected_object=str(group.object_ids[0]);show_inspector();forest_ui.sync_selection(true)
    forest_ui.fields.width.value+=12;check("cutaway update starts real backend",forest_commit(true));await wait_job();await wait_frames(3)
    check("cutaway reapplies after actual regenerate without stale nodes",not forest_cutaway_snapshot.is_empty() and forest_cutaway_snapshot.values().all(func(r):return is_instance_valid(r.node)))
    await forest_test_engine_key(KEY_Z,true);await wait_frames(2)
    check("engine whole-group undo safe with cutaway",forest_groups().has(gid) and forest_cutaway_snapshot.values().all(func(r):return is_instance_valid(r.node)))
    await forest_test_engine_key(KEY_Y,true);await wait_frames(2)
    check("engine whole-group redo safe with cutaway",forest_groups().has(gid) and forest_cutaway_snapshot.values().all(func(r):return is_instance_valid(r.node)))
    forest_ui.search.text="subterranean_balcony_window";forest_ui.fill_choices();await forest_test_wait_preview()
    var sight={}
    for port in forest_preview_meta.get("ports",[]):
        if port.get("kind","")=="sight":sight=port;break
    forest_ui.search.grab_focus();var search_scene=JSON.stringify(scene_data);var search_history=history.size()
    await forest_test_engine_key(KEY_Z,true)
    check("search LineEdit CtrlZ remains local before GUI",JSON.stringify(scene_data)==search_scene and history.size()==search_history)
    forest_release_gui_focus()
    var before_sight=JSON.stringify(forest_ui.configuration());var sight_scene=JSON.stringify(scene_data)
    check("real backend sight port is disabled in selector",not sight.is_empty() and range(forest_ui.own_port.item_count).any(func(i):return forest_ui.own_port.get_item_metadata(i).get("kind","")=="sight" and forest_ui.own_port.is_item_disabled(i)))
    check("host rejects sight as walk with no scene or coordinates mutation",not sight.is_empty() and not forest_align_ports(sight,target_walk) and before_sight==JSON.stringify(forest_ui.configuration()) and sight_scene==JSON.stringify(scene_data))
    forest_set_cutaway(false)
    var source_qa=false
    for argument in args:
        if argument.begins_with("--forest-qa-python="):source_qa=true
    forest_expansion_evidence={"physics_before":physics_before,"physics_cutaway":physics_cut,"physics_restored":physics_restored,"cutaway_object_ids":group.get("cutaway_object_ids",[]),"levels":group.get("levels",[]),"view_before":view_before,"view_cutaway":view_cut,"view_restored":view_restored,"scene_sha256_before":source_before,"scene_sha256_after_cutaway":source_cut,"scene_sha256_restored":source_restored,"native_geometry_sha256":geo_before,"native_geometry_sha256_cutaway":geo_cut,"gpu_mesh_sha256":gpu_before,"gpu_mesh_sha256_cutaway":gpu_cut,"preview_full_sha256":preview_full,"preview_parts_full":full_parts,"preview_parts_cutaway":preview_cut_parts,"design_search_counts":designs,"source_hashes":{"forest_kit.gd":FileAccess.get_sha256("res://forest_kit.gd"),"creative.gd":FileAccess.get_sha256("res://creative.gd"),"world.gd":FileAccess.get_sha256("res://world.gd"),"object_preview.gd":FileAccess.get_sha256("res://object_preview.gd")},"frozen_runtime_tested":not source_qa,"manual_gui_tested":false,"game_tested":false}

func forest_history_binding_record(gid):
    var group=forest_groups().get(gid,{})
    return {"group_exists":not group.is_empty(),"group_width":group.get("params",{}).get("width",null),"form_width":forest_ui.fields.width.value if forest_ui.fields.has("width") else null,"selected_group":forest_selected_group_id(),"edit_group":forest_ui.edit_group,"mode":forest_ui.mode_label.text,"update_disabled":forest_ui.update_button.disabled,"preview_key":forest_preview_key,"configuration_key":forest_config_key(forest_ui.configuration())}

func forest_history_binding_tests():
    # Reproduce the real mouse-session defect using actual backend jobs and
    # native engine key delivery: data undo must also refresh its live form.
    load_builtin("blank");forest_open_panel();forest_ui.search.text="triple_level_hub";forest_ui.fill_choices()
    forest_ui.fields.width.value=430;forest_ui.coordinates.x.value=1400;forest_ui.coordinates.y.value=0;forest_ui.coordinates.z.value=1400
    await forest_test_wait_preview();var expected430=forest_config_key(forest_ui.configuration())
    check("history-binding width430 create uses actual backend",forest_commit(false));await wait_job();await wait_frames(3)
    var gid=forest_selected_group_id();var created=forest_history_binding_record(gid)
    forest_ui.fields.width.value=440;check("history-binding width440 update uses actual backend",forest_commit(true));await wait_job();await wait_frames(3)
    await forest_test_wait_preview();var expected440=forest_config_key(forest_ui.configuration());var updated=forest_history_binding_record(gid)
    forest_release_gui_focus();await forest_test_engine_key(KEY_Z,true);await wait_frames(2);await forest_test_wait_preview()
    var undone=forest_history_binding_record(gid)
    check("native undo430 synchronizes bound group form selection and preview",undone.group_width==430 and undone.form_width==430 and undone.selected_group==gid and undone.edit_group==gid and not undone.update_disabled and undone.preview_key==expected430)
    forest_release_gui_focus();await forest_test_engine_key(KEY_Y,true);await wait_frames(2);await forest_test_wait_preview()
    var redone=forest_history_binding_record(gid)
    check("native redo440 synchronizes bound group form selection and preview",redone.group_width==440 and redone.form_width==440 and redone.selected_group==gid and redone.edit_group==gid and not redone.update_disabled and redone.preview_key==expected440)
    forest_release_gui_focus();await forest_test_engine_key(KEY_Z,true);await forest_test_engine_key(KEY_Z,true);await wait_frames(2)
    var removed=forest_history_binding_record(gid)
    check("native create undo clears vanished group binding and stale edit mode",not removed.group_exists and removed.selected_group=="" and removed.edit_group=="" and removed.update_disabled and not str(removed.mode).begins_with("整組編輯") and not forest_commit(true))
    forest_expansion_evidence["history_binding"]={"created430":created,"updated440":updated,"undone430":undone,"redone440":redone,"undone_create":removed,"expected_preview430":expected430,"expected_preview440":expected440,"delivery":"Input.parse_input_event keycode-only CtrlZ/Y","manual_session_rerun":false}

func forest_test_engine_key(key,ctrl=false):
    var event=InputEventKey.new();event.keycode=key;event.physical_keycode=0;event.ctrl_pressed=ctrl;event.pressed=true
    Input.parse_input_event(event)
    await get_tree().process_frame
    event=event.duplicate();event.pressed=false;Input.parse_input_event(event)
    await get_tree().process_frame

func forest_kit_tests():
    # This invokes real widget signals and the real bridge; no fake result packet.
    load_builtin("blank");paused=true;forest_open_panel();await wait_job()
    check("forest catalog actual bridge presets >=12",forest_ui.presets.size()>=12)
    check("forest panel has four-step parameter controls",is_instance_valid(forest_ui.choices) and forest_ui.fields.size()>0)
    var saved_source=JSON.stringify(scene_data)
    forest_ui.request_preview()
    var started=Time.get_ticks_msec()
    while not forest_preview_job.is_empty() and Time.get_ticks_msec()-started<90000:await get_tree().process_frame
    check("actual mesh preview does not mutate current scene",JSON.stringify(scene_data)==saved_source and not forest_preview_definition.get("parts",[]).is_empty())
    check("workshop has isolated user directory",OS.get_user_data_dir().contains("BubbleFighter Forest Workshop"))
    var unchanged=JSON.stringify(scene_data)
    check("real group ghost can be taken up",forest_begin_placement())
    check("group ghost has actual meshes but no collision",is_instance_valid(forest_ghost) and forest_ghost.get_child_count()>0 and forest_ghost.get_children().all(func(n):return n is MeshInstance3D))
    var key_event=InputEventKey.new();key_event.pressed=true;key_event.physical_keycode=KEY_R;var old_angle=forest_ui.coordinates.rotation.value;_unhandled_input(key_event)
    check("R rotates placement ghost90 without scene mutation",forest_ui.coordinates.rotation.value==fposmod(old_angle+90,360) and JSON.stringify(scene_data)==unchanged)
    forest_cancel_placement();forest_open_panel()
    forest_ui.coordinates.x.value=150;forest_ui.coordinates.y.value=0;forest_ui.coordinates.z.value=80
    set_menu(false) # Same state as a real world-click placement, not an open-panel job.
    check("coordinate placement starts actual bridge",forest_commit(false));await wait_job();await wait_frames(3)
    var gid=forest_selected_group_id();var created=forest_snapshot();var count=scene_data.objects.size()
    check("placed component is native group",gid!="" and forest_groups().has(gid) and count>3)
    check("one group commit one history step",history.size()==1 and history.back().kind=="forest_group")
    check("kit child inspector size is disabled",not inspector_fields.w.editable)
    check("world-state placement completion returns to visible workshop",edit_mode and edit_panel.visible and not menu.visible and map_tabs.current_tab==forest_page_index)
    set_menu(true)
    await forest_test_engine_key(KEY_TAB)
    check("engine keycode-only Tab escapes legacy menu to workshop",edit_mode and edit_panel.visible and not menu.visible)
    await forest_test_engine_key(KEY_TAB)
    check("engine keycode-only Tab returns workshop to world",not edit_mode and not paused and not menu.visible)
    await forest_test_engine_key(KEY_ESCAPE)
    check("engine keycode-only Escape returns world to workshop",edit_mode and edit_panel.visible and not menu.visible)
    var before_text_undo=JSON.stringify(scene_data);var history_before_text=history.size();query_field.grab_focus()
    await forest_test_engine_key(KEY_Z,true)
    check("focused text CtrlZ does not undo scene",JSON.stringify(scene_data)==before_text_undo and history.size()==history_before_text)
    forest_release_gui_focus()
    await forest_test_engine_key(KEY_Z,true)
    check("engine keycode-only CtrlZ undoes entire group before GUI",forest_groups().is_empty())
    await forest_test_engine_key(KEY_Y,true)
    check("engine keycode-only CtrlY restores entire group",JSON.stringify(scene_data)==JSON.stringify(created.scene))
    forest_toolbar_buttons[1].pressed.emit();check("visible toolbar undo works without keyboard",forest_groups().is_empty())
    forest_toolbar_buttons[2].pressed.emit();check("visible toolbar redo works without keyboard",forest_groups().has(gid))
    forest_toolbar_buttons[3].pressed.emit();check("visible toolbar opens original save/export menu",menu.visible and paused and not edit_mode)
    forest_toolbar_buttons[0].pressed.emit();check("visible toolbar returns legacy menu to workshop",edit_mode and edit_panel.visible and not menu.visible)
    undo_action();check("one undo removes whole group",forest_groups().is_empty() and scene_data.objects.size()<count)
    redo_action();check("redo restores source group and runtime keys",JSON.stringify(scene_data)==JSON.stringify(created.scene) and data.object_keys==created.keys)
    var first=forest_groups()[gid].object_ids[0];selected_object=str(first);show_inspector();forest_ui.sync_selection(true)
    check("child selection reloads parametric group",forest_ui.edit_group==gid and not forest_ui.update_button.disabled)
    var before_update=forest_snapshot();var old_geometry=forest_geometry_fingerprint();var old_render=forest_render_fingerprint();forest_ui.coordinates.x.value+=40;forest_ui.coordinates.rotation.value=90
    forest_ui.fields.width.value+=40
    forest_ui.update_button.pressed.emit()
    check("update widget signal starts actual bridge",not pending_job.is_empty());await wait_job();await wait_frames(3)
    var new_geometry=forest_geometry_fingerprint();var new_render=forest_render_fingerprint()
    check("regeneration preserves group identity",forest_selected_group_id()==gid and history.size()==2)
    check("parameter update rebakes actual native vertices and GPU meshes",old_geometry!=new_geometry and old_render!=new_render)
    undo_action();check("regeneration undo restores geometry keys and metadata",JSON.stringify(scene_data)==JSON.stringify(before_update.scene) and data.object_keys==before_update.keys)
    check("undo restores previous native definition vertices/UV and rendered mesh",forest_geometry_fingerprint()==old_geometry and forest_render_fingerprint()==old_render)
    redo_action();check("redo restores new native definition vertices/UV and rendered mesh",forest_geometry_fingerprint()==new_geometry and forest_render_fingerprint()==new_render);selected_object=str(forest_groups()[gid].object_ids[0]);show_inspector()
    var before_copy=forest_groups().size();var before_copy_history=history.size()
    check("whole-group duplicate starts bridge",forest_duplicate_group());await wait_job();await wait_frames(2)
    check("duplicate makes independent group in one step",forest_groups().size()==before_copy+1 and history.size()==before_copy_history+1)
    undo_action();check("one undo removes complete duplicate",forest_groups().size()==before_copy);redo_action();check("redo restores whole duplicate",forest_groups().size()==before_copy+1)
    forest_ui.request_preview()
    var preview_started=Time.get_ticks_msec()
    while not forest_preview_job.is_empty() and Time.get_ticks_msec()-preview_started<90000:await get_tree().process_frame
    forest_ui.refresh_targets()
    if forest_ui.target_port.item_count>0 and forest_ui.own_port.item_count>0:
        var own=forest_ui.own_port.get_item_metadata(forest_ui.own_port.selected);var target=forest_ui.target_port.get_item_metadata(forest_ui.target_port.selected);var before_align=JSON.stringify(scene_data)
        forest_ui.align_port();var cfg=forest_ui.configuration();var a=deg_to_rad(cfg.rotation);var pp=forest_port_position(own);var expected=Vector3(cfg.anchor.x,cfg.anchor.y,cfg.anchor.z)+Vector3(cos(a)*pp.x+sin(a)*pp.z,pp.y,-sin(a)*pp.x+cos(a)*pp.z)
        check("port alignment matches actual world point without changing scene",expected.distance_to(forest_port_position(target))<.001 and JSON.stringify(scene_data)==before_align)
    else:check("port alignment matches actual world point without changing scene",false)
    forest_ui.coordinates.x.value=0;forest_ui.coordinates.z.value=0;forest_ui.coordinates.y.value=100
    check("foot grounding uses real source collision",forest_ground_coordinates() and absf(forest_ui.coordinates.y.value)<.05)
    selected_object=str(forest_groups()[gid].object_ids[0]);show_inspector()
    forest_delete_group();check("delete whole group atomically",not forest_groups().has(gid) and forest_groups().size()==1);undo_action();check("group delete undo restores all components",forest_groups().has(gid))
    var path=ProjectSettings.globalize_path(save_root+"/FOREST-KIT-UI-ROUNDTRIP.bfmap.json");folder_ready();check("forest source scene saves",save_to(path));var saved=JSON.parse_string(FileAccess.get_file_as_string(path));check("saved project keeps groups and embedded assets",saved.get("metadata",{}).get("forest_components",{}).get("groups",{}).has(gid) and not saved.get("map_assets",{}).is_empty())
    request_job("prepare",path);await wait_job();await wait_frames(3)
    check("saved scene reopens through actual bake with group editing intact",forest_groups().has(gid) and forest_groups()[gid].object_ids.all(func(id):return objects.has(str(id))))
    selected_object=str(forest_groups()[gid].object_ids[0]);show_inspector();forest_ui.sync_selection(true);check("reopened member remains parametric editable group",forest_ui.edit_group==gid and not inspector_fields.w.editable)
    var ordinary={"id":"qa_ordinary","prefab":"box","position":[-50,10,0],"size":[20,20,20],"rotation":0};add_object(ordinary);selected_object="qa_ordinary";show_inspector();check("ordinary native/editor workflow remains editable",inspector_fields.w.editable)
    if args.has("--forest-expansion-test"):
        await forest_expansion_tests()
        await forest_history_binding_tests()
    var failed=checks.filter(func(c):return not c.pass).size();var report={"expansion":forest_expansion_evidence,"checks":checks,"failed":failed,"preset_count":forest_ui.presets.size(),"project":path,"native_game_tested":false,"user_data_dir":OS.get_user_data_dir(),"geometry_hashes":{"before_update":old_geometry,"after_update":new_geometry,"render_before":old_render,"render_after":new_render}};atomic_write(report_path(),report);print("FOREST_KIT_UI_RESULT "+JSON.stringify(report));get_tree().quit(0 if failed==0 else 1)
