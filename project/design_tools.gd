extends RefCounted
var loadout_note:AcceptDialog
var loadout_button:Button
var loadout_movement:OptionButton
var loadout_pet:OptionButton
var loadout_profile={}
var last_loadout={}
var measure_refs=preload("res://measurement_refs.gd").new()
var host
var cutaway=preload("res://cutaway.gd").new()
var choice:OptionButton
var form:VBoxContainer
var fields={}
var points=[]
var points_list:ItemList
var result:TextEdit
var bookmarks:OptionButton
var issue_list:ItemList
var pending={}
var last_result={}
var completed_actions=0
var last_completed_tool=""
var last_completed_preset_serial=-1
var preset_apply_count=0
var run_button:Button
var add_point_button:Button
var previous_hidden={}
var isolated=false
var low:SpinBox
var high:SpinBox
var region_name:LineEdit
var last_notes=""
var tools=[
    {"id":"route","name":"路線尺度與無敵時間估算","fields":{"speed":0.0,"invincible":0.0},"hint":"加入至少兩點。speed為原生單位/秒；invincible為秒，0表示未知。可套用線上1304來源推導配裝，或自行量測修改；定速估算不含起跑、繞行與交戰。"},
    {"id":"sight","name":"靜態交戰視線","fields":{"mode":"visible"},"hint":"用前兩點檢查。mode可填visible、character、bullet；不模擬相機淡出與開戰狀態。選取可限制檢查範圍。"},
    {"id":"seams","name":"選取物件接縫候選","fields":{"tolerance":0.2},"hint":"至少選兩件。旋轉包圍盒初篩後，以實際三角面檢查共面／近距平行重疊與材質關係；最多128件及20萬面對。刻意接合也會列出，不自動認定卡人或閃爍。"},
    {"id":"boundary","name":"邊界斜坡跳風險","fields":{"margin":20.0},"hint":"margin是主地板邊緣距離。使用真實碰撞三角面，陡坡也會列出；不能據此宣稱跳不出去。"},
    {"id":"mirror","name":"紅藍鏡像選取","fields":{"axis":"x","offset":0.0,"duplicate":true},"hint":"axis=x或z、offset=鏡像中心。複製原生模型會建立私有反射幾何並修正面向，不覆蓋來源。受控組件須用專用整組工具。"},
    {"id":"difference","name":"比較另一版工程","fields":{"other_path":""},"hint":"填另一份.bfmap.json絕對路徑。只讀取，比較新增／刪除／移動／旋轉／材質等欄位。"},
    {"id":"bookmark","name":"保存問題位置書籤","fields":{"name":"問題位置","note":""},"hint":"保存目前視角、選取與量測點至本工程，可復原。"},
    {"id":"test-copy","name":"產生測試出生點副本","fields":{},"hint":"使用第一點下方的實際角色碰撞表面，新增高於表面20單位的紅隊測試點（替代副本內舊紅隊點）；無支撐或預檢不過會拒絕。只另存本版TestProjects，不安裝。"}]

func setup(h):
    host=h;cutaway.setup(h)
    tools.append_array([
        {"id":"rotate-symmetry","name":"紅藍180度旋轉對稱","fields":{"center_x":0.0,"center_z":0.0,"duplicate":true},"hint":"繞指定XZ中心半轉180度，交換紅藍隊；不鏡射幾何或負縮放。受控機關仍用專用整組工具。"},
        {"id":"workshop:terrain","name":"建立封閉高度網格","fields":{"width":200.0,"depth":200.0,"segments":12.0,"thickness":20.0,"texture_id":""},"hint":"首個量測點為原點；沒有點則原點0。格數2–32，生成封閉實體，不改原主地板。"},
        {"id":"workshop:sculpt","name":"局部地形筆刷","fields":{"radius":40.0,"amount":5.0,"mode":"raise","pin_edges":true,"protect_buildings":true},"hint":"只選一塊本版高度網格，首個量測點是世界筆刷中心。mode=raise/lower/smooth；邊緣與建築下方預設保護。"},
        {"id":"workshop:lightmap","name":"既有烘焙光影暗部對比","fields":{"strength":1.5},"hint":"只處理選取的既有baked_lightmap。255最亮處不變；不改幾何、碰撞或UV1。沒有烘焙資料會拒絕。"},
        {"id":"workshop:asset-info","name":"原生模型分件／材質資料","fields":{},"hint":"選一件原生物件，列分件索引、UV來源、材質屬性與動畫原始數據。"},
        {"id":"workshop:static-animation-copy","name":"明確轉為私有靜態副本","fields":{"confirmation":""},"hint":"只有確定不要原生材質／模型動畫時，填STATIC_COPY才套用。改成新的私有靜態asset，原始blob保留，可一次復原；不可用此繞過受控機關。"},
        {"id":"workshop:extract","name":"原生模型保留指定分件","fields":{"part_indices":"0"},"hint":"逗號分隔分件索引。建立私有靜態副本、重算緊密尺寸並保持世界位置；原來源不變，受控機關拒絕拆件。"},
        {"id":"workshop:material","name":"選取範圍批次換官方貼圖","fields":{"texture_id":"","part_indices":""},"hint":"先選材質再按『帶入選取材質』。空分件索引=全部；只改選取，不重算UV或原生旗標。"},
        {"id":"workshop:collision","name":"獨立角色碰撞盒","fields":{"width":20.0,"height":20.0,"depth":20.0,"offset_x":0.0,"offset_y":0.0,"offset_z":0.0,"disable_original":true,"shape":"box","rotation":0.0},"hint":"選一個原生物件。建立不可視角色碰撞（shape=box或ramp，rotation為世界Y旋轉）；可多次新增組合，可停用原模型角色碰撞，保留可視幾何與子彈屬性。請用碰撞線框與實機再驗。"},
        {"id":"workshop:ribbon","name":"沿量測點製作道路／河道","fields":{"width":40.0,"thickness":2.0,"texture_id":"","water":false,"uv_scale":30.0},"hint":"使用2–128點與官方貼圖；uv_scale=一格貼圖的原生長度，沿線連續UV；拒絕尖銳回頭。water=true為無角色碰撞水面，不模擬水流。"},
        {"id":"workshop:ribbon-update","name":"更新既有道路／河道控制線","fields":{"width":40.0,"thickness":2.0,"texture_id":"","water":false,"uv_scale":30.0},"hint":"選一件本版帶狀模型，以目前量測點完全替換控制線與參數；保留物件ID，可一次復原，原資源不覆寫。"},
        {"id":"workshop:material-usage","name":"反查材質使用實例","fields":{"texture_id":""},"hint":"帶入左側選取材質，列出整張工程使用此貼圖的物件ID與原生分件索引。只讀，不會直接替換。"},
        {"id":"workshop:arc-array","name":"沿弧線排列選取組","fields":{"count":6.0,"radius":100.0,"start":0.0,"sweep":180.0,"follow":true,"preview_only":true,"token":""},"hint":"首個量測點為弧線中心與群組中心高度；新增count組，保留原件。follow=true隨弧線轉向。先保留preview_only取得數值預覽與token，再取消勾選、貼token套用。整批可一次復原。"},
        {"id":"workshop:array","name":"選取物件矩形陣列","fields":{"rows":1.0,"columns":2.0,"dx":50.0,"dz":50.0,"rotation_step":0.0,"preview_only":true,"token":""},"hint":"保留原件，依原生單位重複放置；一次最多1000件。先保留preview_only取得數值預覽與token，再取消勾選、貼token套用；可一次復原。受控子件拒絕拆散。"},
        {"id":"workshop:merge-preview","name":"工程區域合併：先預覽衝突","fields":{"other_path":"","source_ids":"","dx":0.0,"dy":0.0,"dz":0.0},"hint":"source_ids可填逗號分隔來源ID，空白為全部靜態物件。跳過主地板及出生點，含受控機關會拒絕。先列同ID／素材衝突並提供確認token，不改場景。"},
        {"id":"workshop:merge","name":"工程區域合併：確認套用","fields":{"other_path":"","source_ids":"","dx":0.0,"dy":0.0,"dz":0.0,"token":""},"hint":"填剛預覽的相同來源、選取、位移與token。來源或目標改變就拒絕；衝突一律安全另命名，不覆蓋，可一次復原。"},
        {"id":"workshop:batch-preview","name":"受控資料批次：先預覽","fields":{"operations":"[]"},"hint":"只處理目前選取IDs。JSON陣列只允許move/rotate/delete/texture，不執行程式碼。預覽產生token。"},
        {"id":"workshop:batch-apply","name":"受控資料批次：確認套用","fields":{"operations":"[]","token":""},"hint":"貼上已預覽的相同JSON與token；工程或範圍改變即拒絕。整批一個復原紀錄。"},
        {"id":"workshop:review","name":"記錄原生物件可用性","fields":{"verdict":"unknown","note":""},"hint":"選一件原生物件；verdict=unknown/usable/problem。附來源雜湊，不改共用物件庫、不冒稱功能已驗收。"},
        {"id":"workshop:review-read","name":"讀取物件可用性紀錄","fields":{},"hint":"來源改變時會標記source_changed，不把舊審查自動套到新模型。"}])
    var scroll=ScrollContainer.new();scroll.name="設計檢查";host.workspace_inspector_tabs.add_child(scroll);scroll.horizontal_scroll_mode=ScrollContainer.SCROLL_MODE_DISABLED
    var box=VBoxContainer.new();box.size_flags_horizontal=Control.SIZE_EXPAND_FILL;scroll.add_child(box)
    choice=OptionButton.new();choice.fit_to_longest_item=false;choice.clip_text=true;box.add_child(choice)
    for tool in tools:choice.add_item(("[實驗性] " if tool.id=="route" else "")+tool.name)
    choice.item_selected.connect(func(_i):fill_form())
    var profile=JSON.parse_string(FileAccess.get_file_as_string("res://online_loadout.json"))
    if profile is Dictionary:loadout_profile=profile
    loadout_movement=OptionButton.new();loadout_movement.fit_to_longest_item=false;loadout_movement.clip_text=true;box.add_child(loadout_movement)
    for row in loadout_profile.get("movements",[]):loadout_movement.add_item(str(row.get("name","未知")))
    loadout_pet=OptionButton.new();loadout_pet.fit_to_longest_item=false;loadout_pet.clip_text=true;box.add_child(loadout_pet)
    for row in loadout_profile.get("pets",[]):loadout_pet.add_item(str(row.get("name","未知"))+"｜無敵"+str(row.get("invincible",0))+"秒")
    loadout_button=Button.new();loadout_button.text="套用藍妹妹＋L4HC＋英雄披風＋船長槌";loadout_button.autowrap_mode=TextServer.AUTOWRAP_WORD_SMART;box.add_child(loadout_button)
    loadout_button.tooltip_text="套用上方移動方式與指定滿級寵物至speed/invincible。普通1304來源推導，不是伺服器實測；不改工程或遊戲規則。"
    loadout_button.pressed.connect(apply_loadout_preset)
    var profile_note=Label.new();profile_note.text="[實驗性] 普通1304／原生單位每秒。寵物依品種，不假定滿級全相同；奔跑是穩態，不含起跑加速。";profile_note.autowrap_mode=TextServer.AUTOWRAP_WORD_SMART;box.add_child(profile_note)
    button(box,"查看配裝來源與適用限制",show_loadout_evidence)
    loadout_note=AcceptDialog.new();loadout_note.title="線上1304配裝｜來源推導／非實測";host.workspace_root.add_child(loadout_note)
    form=VBoxContainer.new();box.add_child(form)
    points_list=ItemList.new();points_list.custom_minimum_size.y=90;box.add_child(points_list)
    add_point_button=button(box,"加入主選物件位置",add_selected_point)
    button(box,"移除選取量測點",remove_selected_measurement_point)
    button(box,"清空量測點",clear_measurement_points)
    button(box,"帶入選取材質",func():
        var selected=host.textures_list.get_selected_items()
        if fields.has("texture_id") and not selected.is_empty():fields.texture_id.text=str(host.textures_list.get_item_metadata(selected[0]))
        else:host.toast("先切左側材質頁籤選材質，並選有texture_id欄位的工具。"))
    button(box,"選擇比較／合併工程…",choose_other_file)
    run_button=button(box,"執行設計檢查／操作",execute)
    result=TextEdit.new();result.editable=false;result.custom_minimum_size.y=170;result.wrap_mode=TextEdit.LINE_WRAPPING_BOUNDARY;box.add_child(result)
    issue_list=ItemList.new();issue_list.custom_minimum_size.y=80;box.add_child(issue_list);issue_list.item_activated.connect(func(i):focus_issue(str(issue_list.get_item_metadata(i))))
    button(box,"保存這次報告（覆寫本版固定檔）",save_report)
    var label=Label.new();label.text="樓層隔離（整件物件、僅編輯器）";box.add_child(label)
    low=spin(-50000);high=spin(50000);box.add_child(low);box.add_child(high)
    button(box,"只顯示此高度範圍",isolate)
    button(box,"恢復隔離前顯示",clear_isolation)
    button(box,"按高度剖切材質（診斷顯示）",func():cutaway.apply(low.value,high.value))
    button(box,"還原剖切前材質",cutaway.restore)
    var cut_note=Label.new();cut_note.text="剖切不改碰撞／匯出。保留標準材質的貼圖與顏色；自訂Shader不處理。切面不自動封口，精準選取用場景大綱。";cut_note.autowrap_mode=TextServer.AUTOWRAP_WORD_SMART;box.add_child(cut_note)
    region_name=LineEdit.new();region_name.placeholder_text="區域名稱";box.add_child(region_name)
    button(box,"把選取保存成區域",save_region)
    bookmarks=OptionButton.new();bookmarks.fit_to_longest_item=false;bookmarks.clip_text=true;box.add_child(bookmarks)
    button(box,"回到選取書籤",restore_bookmark)
    measure_refs.setup(host,self,box)
    fill_form();refresh_notes()

func button(parent,text,fn):
    var b=Button.new();b.text=text;parent.add_child(b);b.pressed.connect(fn);return b
func spin(value):
    var s=SpinBox.new();s.min_value=-50000;s.max_value=50000;s.step=.1;s.value=value;return s
func fill_form():
    for child in form.get_children():form.remove_child(child);child.queue_free()
    fields={};var tool=tools[choice.selected];var label=Label.new();label.text=tool.hint;label.autowrap_mode=TextServer.AUTOWRAP_WORD_SMART;form.add_child(label)
    for key in tool.fields:
        var row=VBoxContainer.new();form.add_child(row);var name=Label.new();name.text=key;row.add_child(name);var value=tool.fields[key];var input
        if value is bool:input=CheckBox.new();input.button_pressed=value
        elif value is float or value is int:input=spin(value)
        else:input=LineEdit.new();input.text=str(value)
        row.add_child(input);fields[key]=input
func parameters():
    var p={}
    for key in fields:
        var f=fields[key];p[key]=f.button_pressed if f is CheckBox else f.value if f is SpinBox else f.text
    return p
func add_selected_point():
    if points.size()>=256:return false
    var o=host.get_selected()
    measure_refs.drag={}
    points.append(host.data.to_bf(host.view_center) if o==null else o.position.duplicate())
    refresh_points(points.size()-1);return true
func remove_selected_measurement_point():
    var chosen=points_list.get_selected_items()
    if chosen.is_empty():return false
    measure_refs.drag={};points.remove_at(chosen[0])
    refresh_points(mini(chosen[0],points.size()-1));return true
func clear_measurement_points():
    measure_refs.drag={};points=[];refresh_points()
func refresh_points(select_index=-1):
    points_list.clear()
    for i in range(points.size()):points_list.add_item(str(i+1)+" · "+str(points[i]))
    measure_refs.select_point(select_index)
func execute():
    if not host.pending_job.is_empty():return false
    if host.productivity!=null and not host.productivity.can_save():return false
    var tool=tools[choice.selected];pending={"requested_tool":str(tool.id),"preset_serial":preset_apply_count,"scene":host.scene_data.duplicate(true),"mapping":host.data.object_keys.duplicate(true),"history":host.history.duplicate(),"future":host.future.duplicate(),"ids":host.editing_tools.ids.duplicate(),"primary":host.selected_object,"hidden":host.hidden_objects.duplicate(true),"phase":host.start_phase}
    var camera={"mode":host.workspace_mode,"center":host.data.to_bf(host.view_center),"span":host.view_span,"player":host.data.to_bf(host.player.position),"yaw":host.yaw,"pitch":host.pitch}
    host.request_job("workshop-tool" if str(tool.id).begins_with("workshop:") else "design-tool","",{"tool":str(tool.id).trim_prefix("workshop:"),"parameters":parameters(),"points":points.duplicate(true),"ids":host.editing_tools.ids.duplicate(),"camera":camera});return true
func bridge_result(r):
    last_completed_tool=str(pending.get("requested_tool",""))
    last_completed_preset_serial=int(pending.get("preset_serial",-1)) if last_completed_tool=="route" else -1
    completed_actions+=1
    last_result=r.duplicate(true)
    result.text=JSON.stringify(r.get("report",{}),"  ")+"\n"+str(r.get("disclaimer",""));issue_list.clear()
    for hit in r.get("report",{}).get("instances",[]):add_issue(str(hit.object))
    for hit in r.get("report",{}).get("hits",[]):add_issue(str(hit.object))
    for hit in r.get("report",{}).get("candidates",[]):
        if hit.has("object"):add_issue(str(hit.object))
        for id in hit.get("objects",[]):add_issue(str(id))
    for hit in r.get("report",{}).get("changed",[]):
        if hit is Dictionary and hit.has("object"):add_issue(str(hit.object))
    if r.has("packet") and not pending.is_empty():
        var after=host.scene_data.duplicate(true);var mapping=host.data.object_keys.duplicate(true)
        host.scene_data=pending.scene;host.data.object_keys=pending.mapping;host.history=pending.history;host.future=pending.future;host.editing_tools.ids=pending.ids;host.selected_object=pending.primary;host.hidden_objects=pending.hidden;host.start_phase=pending.phase
        host.editing_tools.commit(after,r.get("changed_ids",pending.ids),mapping)
    pending={};refresh_notes()
func add_issue(id):
    for i in range(issue_list.item_count):
        if str(issue_list.get_item_metadata(i))==id:return
    var at=issue_list.add_item(id);issue_list.set_item_metadata(at,id)
func focus_issue(id):
    if not host.objects.has(id):return
    host.editing_tools.set_selection([id],id);host.focus_object()
func save_report():
    var dir=host.workspace_write_root.path_join("Reports");DirAccess.make_dir_recursive_absolute(dir)
    var f=FileAccess.open(dir.path_join("current-design-report.txt"),FileAccess.WRITE)
    if f!=null:f.store_string(result.text);f.close();host.toast("已保存Reports/current-design-report.txt；沒有另堆新副本。")
func isolate():
    if low.value>high.value:host.toast("下限不能大於上限");return false
    if not isolated:previous_hidden=host.hidden_objects.duplicate(true)
    isolated=true;host.hidden_objects=previous_hidden.duplicate(true)
    for o in host.scene_data.objects:
        var box=host.editing_tools.bounds(o)
        if box.end.y<low.value or box.position.y>high.value:host.hidden_objects[str(o.id)]=true
    for id in host.objects:host.objects[id].visible=not host.hidden_objects.has(id);host.data.set_pick_enabled(host.objects[id],not host.hidden_objects.has(id))
    return true
func clear_isolation():
    if not isolated:return
    host.hidden_objects=previous_hidden.duplicate(true);isolated=false
    for id in host.objects:host.objects[id].visible=not host.hidden_objects.has(id);host.data.set_pick_enabled(host.objects[id],not host.hidden_objects.has(id))
    host.apply_start_phase()
func save_region():
    if host.editing_tools.ids.is_empty():host.toast("先選取區域物件。");return false
    var after=host.scene_data.duplicate(true)
    if not after.has("editor_design"):after.editor_design={}
    if not after.editor_design.has("regions"):after.editor_design.regions={}
    var name=region_name.text.strip_edges().left(80)
    if name=="":host.toast("請填區域名稱。");return false
    if after.editor_design.regions.size()>=100 and not after.editor_design.regions.has(name):return false
    after.editor_design.regions[name]={"ids":host.editing_tools.ids.duplicate(),"min_y":low.value,"max_y":high.value}
    return host.editing_tools.commit(after,host.editing_tools.ids)
func refresh_notes():
    bookmarks.clear()
    for row in host.scene_data.get("editor_design",{}).get("bookmarks",[]):
        var i=bookmarks.item_count;bookmarks.add_item(str(row.name));bookmarks.set_item_metadata(i,row)
func restore_bookmark():
    if bookmarks.selected<0:return false
    var row=bookmarks.get_item_metadata(bookmarks.selected);var camera=row.get("camera",{})
    host.workspace_set_mode(str(camera.get("mode","3D")));host.view_center=host.data.bf(camera.get("center",[0,0,0]));host.view_span=clampf(float(camera.get("span",45)),1,10000)
    if camera.has("player"):host.player.position=host.data.bf(camera.player);host.yaw=float(camera.get("yaw",0));host.pitch=float(camera.get("pitch",0))
    host.editing_tools.set_selection(row.get("object_ids",[]));measure_refs.drag={};points=row.get("points",[]).duplicate(true);refresh_points();host.update_camera();return true
func tick():
    cutaway.tick(host.get_process_delta_time())
    if isolated and not host.edit_mode:clear_isolation()
    var notes=JSON.stringify(host.scene_data.get("editor_design",{}))
    if notes!=last_notes:last_notes=notes;refresh_notes()

func choose_other_file():
    if not fields.has("other_path"):host.toast("先選擇版本差異或合併工具。");return
    var picker=FileDialog.new();picker.access=FileDialog.ACCESS_FILESYSTEM;picker.file_mode=FileDialog.FILE_MODE_OPEN_FILE;picker.filters=PackedStringArray(["*.json ; 地圖工程"]);host.add_child(picker)
    picker.file_selected.connect(func(path):if fields.has("other_path"):fields.other_path.text=path;picker.queue_free())
    picker.canceled.connect(func():picker.queue_free());picker.popup_centered_ratio(.7)

func loadout_values(profile,movement_index,pet_index):
    if not profile is Dictionary or profile.get("status","")!="SOURCE_DERIVED_1304_ORDINARY_PROFILE":return {}
    if profile.get("schema",0)!=2 or profile.get("source_client_version","")!="1304":return {}
    if profile.get("speed_unit","")!="native_world_units_per_second" or profile.get("invincible_unit","")!="seconds":return {}
    var modes=profile.get("movements",[]);var pets=profile.get("pets",[])
    if not modes is Array or not pets is Array:return {}
    if movement_index<0 or movement_index>=modes.size() or pet_index<0 or pet_index>=pets.size():return {}
    var movement=modes[movement_index];var pet=pets[pet_index]
    if not movement is Dictionary or not pet is Dictionary:return {}
    var speed_value=movement.get("speed");var invincible_value=pet.get("invincible")
    if not (speed_value is float or speed_value is int) or not (invincible_value is float or invincible_value is int):return {}
    if not is_finite(float(speed_value)) or not is_finite(float(invincible_value)):return {}
    if speed_value<=0 or speed_value>1000 or invincible_value<=0 or invincible_value>60:return {}
    return {"speed":float(speed_value),"invincible":float(invincible_value),"movement":str(movement.get("name","")),"pet":str(pet.get("name","")),"pet_id":pet.get("id"),"formula":str(movement.get("formula",""))}

func apply_loadout_preset():
    if not host.pending_job.is_empty():host.toast("請等目前操作完成再套用配裝。");return false
    var values=loadout_values(loadout_profile,loadout_movement.selected,loadout_pet.selected)
    if values.is_empty():host.toast("配裝來源或單位不完整，沒有更動speed/invincible。");return false
    if choice.selected!=0:choice.select(0);fill_form()
    fields.speed.step=.001;fields.invincible.step=.001
    fields.speed.value=values.speed;fields.invincible.value=values.invincible;last_loadout=values.duplicate(true);preset_apply_count+=1
    result.text="已套用普通1304來源推導配裝（非線上實測）\n"+values.movement+"："+str(values.speed)+" 原生單位/秒\n"+values.pet+"：普通重生無敵 "+str(values.invincible)+" 秒\n"+values.formula+"\n不含起跑加速、房間覆蓋、特殊模式與額外技能；不改工程／遊戲規則。"
    host.toast("配裝已帶入speed/invincible；可繼續自行修改。");return true

func show_loadout_evidence():
    loadout_note.dialog_text=str(loadout_profile.get("summary","來源尚未確認"))+"\n\n"+"\n".join(PackedStringArray(loadout_profile.get("limitations",[])))+"\n\n來源說明不會改動目前欄位；使用『套用』才帶入。"
    loadout_note.popup_centered(Vector2i(650,460))
