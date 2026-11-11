extends RefCounted
var host
var report:TextEdit
var map_id:SpinBox
var idle=0.0
var request_stamp=""
var last_preflight_stamp=""
var last_preflight_ready=false
var preflight_success_serial=0
var request_save_serial=-1
var last_preflight_save_serial=-1
var preflight_button:Button
var last_package_stamp=""
var last_pruned_requests=0
func setup(h):
    host=h;var scroll=ScrollContainer.new();scroll.name="交付與空間";host.workspace_inspector_tabs.add_child(scroll);scroll.horizontal_scroll_mode=ScrollContainer.SCROLL_MODE_DISABLED
    var box=VBoxContainer.new();box.size_flags_horizontal=Control.SIZE_EXPAND_FILL;scroll.add_child(box)
    var note=Label.new();note.text="匯出前先檢查依賴與原生出口結構。\n可編輯交接包不等於服主環境已驗證。\n只寫本版Deliveries，不碰既有服主包。";note.autowrap_mode=TextServer.AUTOWRAP_WORD_SMART;box.add_child(note)
    preflight_button=button(box,"執行匯出預檢",func():request("delivery-preflight"))
    map_id=SpinBox.new();map_id.min_value=1;map_id.max_value=9999;map_id.step=1;map_id.value=201;box.add_child(map_id)
    button(box,"建立可編輯服主交接ZIP",func():request("delivery-package",{"map_id":int(map_id.value)}))
    button(box,"計算本版各資料區用量",func():request("storage-report"))
    button(box,"清理已封存、無引用的中間工作",clean_jobs)
    button(box,"清理可重建縮圖快取",func():
        if not host.library_browser.pending.is_empty():host.toast("縮圖工作中，稍後再清理；不會強制結束。");return
        request("storage-clear-thumbnails",{"cache_root":ProjectSettings.globalize_path("user://Thumbnails")}))
    report=TextEdit.new();report.editable=false;report.wrap_mode=TextEdit.LINE_WRAPPING_BOUNDARY;report.custom_minimum_size.y=300;box.add_child(report)
func button(parent,text,fn):
    var b=Button.new();b.text=text;parent.add_child(b);b.pressed.connect(fn);return b
func request(action,params={}):
    if not host.pending_job.is_empty():return false
    request_stamp=host.workspace_content_stamp()
    request_save_serial=host.workspace_save_serial if action=="delivery-preflight" else -1
    host.request_job(action,"",params);return true
func gather(value,pins):
    if value is String:
        var p=value.replace("\\","/")
        if p.contains("/Jobs/") and p.is_absolute_path() and not pins.has(value):pins.append(value)
    elif value is Dictionary:
        for v in value.values():gather(v,pins)
    elif value is Array:
        for v in value:gather(v,pins)
func pins():
    var p=[];gather(host.data.runtime_defs,p);gather(host.data.runtime_textures,p);gather(host.preview_cache,p);gather(host.object_preview.last_definition,p)
    for property in host.get_property_list():
        if str(property.name).begins_with("forest_preview"):gather(host.get(property.name),p)
    return p
func clean_jobs():
    if not host.library_browser.pending.is_empty() or not host.preview_pending.is_empty():host.toast("預覽工作中，不清理任何工作目錄。");return false
    return request("storage-clean-jobs",{"jobs_root":ProjectSettings.globalize_path("user://Jobs"),"pins":pins()})
func result(action,value):
    if action=="delivery-preflight":
        last_preflight_stamp=request_stamp;last_preflight_ready=value.get("ready",false);last_preflight_save_serial=request_save_serial
        if last_preflight_ready and request_stamp!="" and request_stamp==host.workspace_content_stamp():preflight_success_serial+=1
    if action=="delivery-package":last_package_stamp=request_stamp
    report.text=action+"\n"+JSON.stringify(value,"  ")
    if action=="storage-report":report.text+="\nlogical_bytes是邏輯大小，硬連結與共用資源不能當成重複占用空間。"
    if action=="delivery-package":report.text+="\n包含可編輯工程、OBJ/MTL/PNG與原生鬆散資源；未寫遊戲包、未安裝、未冒稱服主相容。"
func tick(dt):
    if host.testing:return
    idle+=dt
    if idle<300 or host.backend_requests_started-last_pruned_requests<12:return
    if not host.pending_job.is_empty() or not host.library_browser.pending.is_empty():return
    idle=0;last_pruned_requests=host.backend_requests_started;clean_jobs()
