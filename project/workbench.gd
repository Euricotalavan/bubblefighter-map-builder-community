extends RefCounted
var host
var ambient:SpinBox
var sunlight:SpinBox
var elevation:SpinBox
var azimuth:SpinBox
var color:ColorPickerButton
var environment_node:WorldEnvironment
var sun:DirectionalLight3D
var defaults={}
var last_environment=""
var tutorial_checks=[]
var guide=preload("res://tutorial_spotlight.gd").new()
var tutorial_status:Label
var practice_origin={}
var entry_button:Button
var previous_summary=""
var elapsed=0.0
func setup(h):
    host=h
    for child in host.get_children():
        if child is WorldEnvironment:environment_node=child
        elif child is DirectionalLight3D:sun=child
    defaults={"ambient":environment_node.environment.ambient_light_energy,"sunlight":sun.light_energy,"elevation":sun.rotation_degrees.x,"azimuth":sun.rotation_degrees.y,"color":"#"+environment_node.environment.ambient_light_color.to_html(false)}
    var box=page("光影工作台");var label=Label.new();label.text="以下是編輯器即時照明，不冒稱遊戲匯出。\n已有原生烘焙圖，可從設計檢查調整暗部；\n其UV1與輸出仍需原生回讀及實機確認。";label.autowrap_mode=TextServer.AUTOWRAP_WORD_SMART;box.add_child(label)
    ambient=field(box,"環境光",defaults.ambient,0,4);sunlight=field(box,"主光強度",defaults.sunlight,0,8);elevation=field(box,"主光仰角",defaults.elevation,-89,89);azimuth=field(box,"主光方向",defaults.azimuth,-180,180);color=ColorPickerButton.new();color.color=Color(defaults.color);box.add_child(color)
    button(box,"保存本工程的預覽照明",save_environment);button(box,"重設預覽照明",reset_environment)
    box=page("任務教學");label=Label.new();label.text="先進入獨立練習，再跟著聚光燈實際建圖。練習的個人分類和最近使用不會寫回物件庫。想保留成果，請將練習另存新檔。";label.autowrap_mode=TextServer.AUTOWRAP_WORD_SMART;box.add_child(label)
    button(box,"建立獨立練習並開始教學",create_practice)
    button(box,"繼續目前練習的引導",resume_practice)
    button(box,"結束練習並返回原工程",return_to_original)
    tutorial_status=Label.new();tutorial_status.text="可以暫停、返回上一步或略過；略過不算完成。";tutorial_status.autowrap_mode=TextServer.AUTOWRAP_WORD_SMART;box.add_child(tutorial_status)
    host.workspace_root.add_child(guide);guide.setup(host)

func page(name):
    var sc=ScrollContainer.new();sc.name=name;host.workspace_inspector_tabs.add_child(sc);sc.horizontal_scroll_mode=ScrollContainer.SCROLL_MODE_DISABLED
    var box=VBoxContainer.new();box.size_flags_horizontal=Control.SIZE_EXPAND_FILL;sc.add_child(box);return box
func button(box,text,fn):
    var b=Button.new();b.text=text;box.add_child(b);b.pressed.connect(fn)
func field(box,name,value,lo,hi):
    var l=Label.new();l.text=name;box.add_child(l);var s=SpinBox.new();s.min_value=lo;s.max_value=hi;s.step=.01;s.value=value;box.add_child(s);return s
func tab(name):
    host.productivity.right_on=true
    for i in range(host.workspace_inspector_tabs.get_tab_count()):
        if host.workspace_inspector_tabs.get_tab_title(i)==name:host.workspace_inspector_tabs.current_tab=i
func save_environment():
    if host.productivity.ready and not host.productivity.can_save():return false
    var after=host.scene_data.duplicate(true)
    if not after.has("editor_design"):after.editor_design={}
    after.editor_design.environment={"ambient":ambient.value,"sunlight":sunlight.value,"elevation":elevation.value,"azimuth":azimuth.value,"color":"#"+color.color.to_html(false),"preview_only":true}
    return host.editing_tools.commit(after,host.editing_tools.ids)
func reset_environment():
    if host.productivity.ready and not host.productivity.can_save():return false
    var after=host.scene_data.duplicate(true)
    if after.get("editor_design",{}).has("environment"):after.editor_design.erase("environment");host.editing_tools.commit(after,host.editing_tools.ids)
    else:apply_environment(defaults)
func apply_environment(p):
    environment_node.environment.ambient_light_energy=clampf(float(p.get("ambient",defaults.ambient)),0,4);environment_node.environment.ambient_light_color=Color(str(p.get("color",defaults.color)));sun.light_energy=clampf(float(p.get("sunlight",defaults.sunlight)),0,8);sun.rotation_degrees=Vector3(clampf(float(p.get("elevation",defaults.elevation)),-89,89),clampf(float(p.get("azimuth",defaults.azimuth)),-180,180),0)
func practice_active():
    return not practice_origin.is_empty()

func open_lesson():
    if practice_active():return_to_original();return
    if not host.edit_mode:host.workspace_set_mode("2D")
    tab("任務教學")

func resume_practice():
    if not practice_active():
        host.toast("請先建立獨立練習；不會在你的工程上執行任務。");return false
    guide.resume_guide();return true

func capture_origin():
    var h=host;var t=h.design_tools;var e=h.editing_tools;var u=h.delivery_storage
    # Keep heavyweight native definitions by reference.  Practice receives separate dictionaries.
    return {"scene":h.scene_data,"defs":h.data.runtime_defs,"mapping":h.data.object_keys,"textures":h.data.runtime_textures,"colors":h.data.local_base_colors,
        "history":h.history.duplicate(),"future":h.future.duplicate(),"path":h.workspace_save_path,"stamp":h.workspace_saved_stamp,"saved_history":h.workspace_saved_history,
        "selection":e.ids.duplicate(),"primary":h.selected_object,"hidden":h.hidden_objects.duplicate(),"phase":h.start_phase,"locked_group":e.group_drag_toggle.button_pressed,
        "mode":h.workspace_mode,"center":h.view_center,"span":h.view_span,"position":h.player.position,"yaw":h.yaw,"pitch":h.pitch,"flying":h.flying,
        "points":t.points.duplicate(true),"point":t.measure_refs.selected,"analysis":t.last_result.duplicate(true),"result_text":t.result.text,"isolated":t.isolated,"previous_hidden":t.previous_hidden.duplicate(),
        "preflight":[u.last_preflight_stamp,u.last_preflight_ready,u.report.text],"safety":[h.project_safety.snapshot_stamp,h.project_safety.elapsed,h.project_safety.autosave.button_pressed],
        "save_file":h.workspace_save.current_path,"left":h.productivity.left_on,"right":h.productivity.right_on,"tab":h.workspace_inspector_tabs.current_tab}

func create_practice():
    if practice_active():host.toast("已經在練習；請繼續引導或返回原工程。");return false
    if not host.pending_job.is_empty():host.toast("請等待目前工作完成，再開始練習。");return false
    if host.project_safety.guard(create_practice):return false
    if not host.backup_current():host.toast("恢復副本建立失敗，未更換工程。");return false
    var practice=JSON.parse_string(FileAccess.get_file_as_string("res://assets/blank.bfmap.json"))
    if not practice is Dictionary or not practice.get("objects") is Array:host.toast("練習樣板無法讀取，原工程保持不變。");return false
    practice.objects=practice.objects.filter(func(o):return o.id=="floor" or o.prefab in ["spawn","reference"]);practice.title="建圖練習工程";practice.editor_design={"tutorial":"first-map-v2"}
    var h=host;var e=h.editing_tools;var t=h.design_tools
    practice_origin=capture_origin()
    e.group_drag_toggle.button_pressed=false
    h.library_browser.begin_practice_preferences()
    h.data.runtime_defs=h.data.runtime_defs.duplicate();h.data.object_keys={};h.data.runtime_textures=h.data.runtime_textures.duplicate();h.data.local_base_colors={}
    h.project_safety.autosave.set_pressed_no_signal(false)
    h.replace_scene(practice);e.set_selection([]);t.clear_measurement_points();t.last_result={};t.result.text="";t.isolated=false;t.previous_hidden={};t.issue_list.clear();t.refresh_notes()
    h.delivery_storage.last_preflight_ready=false;h.delivery_storage.last_preflight_stamp="";h.delivery_storage.report.text=""
    h.workspace_save_path="";h.workspace_saved_stamp="";h.workspace_saved_history=-1;h.workspace_save.current_dir=h.save_root;h.workspace_save.current_file="教學練習-"+str(int(Time.get_unix_time_from_system()))+".bfmap.json"
    h.workspace_set_mode("2D");h.workspace_fit()
    entry_button.text="返回原工程";entry_button.tooltip_text="離開獨立教學；未保存的練習會先詢問要不要另存。"
    previous_summary="";tutorial_status.text="正在獨立練習；頂部「返回原工程」可回到原來的工程。";guide.start();return true

func return_to_original():
    if not practice_active():host.toast("目前沒有可返回的教學工作階段。");return false
    if not host.pending_job.is_empty():host.toast("請等待目前工作完成，再返回原工程。");return false
    if host.project_safety.guard(return_to_original):return false
    var o=practice_origin;var h=host;var e=h.editing_tools;var t=h.design_tools;var u=h.delivery_storage
    guide.stop();e.group_drag_toggle.button_pressed=false
    h.data.runtime_defs=o.defs;h.data.object_keys=o.mapping;h.data.runtime_textures=o.textures;h.data.local_base_colors=o.colors
    # replace_scene normally discards local geometry when changing documents. Our saved dictionaries
    # belong to the exact scene being restored (including uncommitted UV/geometry recipes).
    h.set_meta("practice_restoring_saved_definitions",true);h.replace_scene(o.scene);h.remove_meta("practice_restoring_saved_definitions")
    h.history=o.history;h.future=o.future;h.hidden_objects=o.hidden;h.start_phase=o.phase
    for id in h.objects:
        var node=h.objects[id];node.visible=not h.hidden_objects.has(id);h.data.set_pick_enabled(node,node.visible)
    e.set_selection(o.selection,o.primary);e.group_drag_toggle.button_pressed=o.locked_group;h.apply_start_phase()
    h.workspace_mode=o.mode;h.workspace_set_mode(o.mode);h.view_center=o.center;h.view_span=o.span;h.player.position=o.position;h.yaw=o.yaw;h.pitch=o.pitch;h.flying=o.flying;h.update_camera()
    h.workspace_save_path=o.path;h.workspace_saved_stamp=o.stamp;h.workspace_saved_history=o.saved_history;h.workspace_dirty=h.workspace_content_stamp()!=o.stamp;h.workspace_save.current_path=o.save_file
    t.measure_refs.drag={};t.points=o.points;t.refresh_points(o.point);t.last_result=o.analysis;t.result.text=o.result_text;t.isolated=o.isolated;t.previous_hidden=o.previous_hidden;t.issue_list.clear();t.refresh_notes()
    u.last_preflight_stamp=o.preflight[0];u.last_preflight_ready=o.preflight[1];u.report.text=o.preflight[2]
    h.project_safety.snapshot_stamp=o.safety[0];h.project_safety.elapsed=o.safety[1];h.project_safety.autosave.set_pressed_no_signal(o.safety[2])
    h.library_browser.end_practice_preferences()
    h.workspace_inspector_tabs.current_tab=o.tab;h.productivity.left_on=o.left;h.productivity.right_on=o.right
    practice_origin={};entry_button.text="建圖教學";entry_button.tooltip_text="進入教學頁；不直接更換你的工程。"
    refresh_summary();h.toast("已返回原工程；原有修改與復原紀錄仍保留。");return true

func allowed_practice_save(path):
    if not practice_active():return true
    var normalized=ProjectSettings.globalize_path(str(path)).replace("\\","/").simplify_path().to_lower()
    var prior=ProjectSettings.globalize_path(str(practice_origin.path)).replace("\\","/").simplify_path().to_lower() if practice_origin.path!="" else ""
    if normalized==prior or (FileAccess.file_exists(path) and normalized!=ProjectSettings.globalize_path(host.workspace_save_path).replace("\\","/").simplify_path().to_lower()):
        host.toast("練習不可覆蓋原工程或其他既有檔案；請另存為新檔名。");return false
    return true

func refresh_summary():
    if guide.finished_summary!="" and previous_summary!=guide.finished_summary:
        previous_summary=guide.finished_summary;tutorial_status.text=previous_summary

func tick(dt):
    if not is_instance_valid(ambient):return
    var p=host.scene_data.get("editor_design",{}).get("environment",defaults);var key=JSON.stringify(p)
    if key!=last_environment:last_environment=key;apply_environment(p)
    elapsed+=dt
    if elapsed<.5:return
    elapsed=0
    guide.tick();refresh_summary()
