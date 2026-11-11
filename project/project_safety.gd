extends RefCounted
var host
var status:Label
var recoveries:OptionButton
var autosave:CheckBox
var elapsed=0.0
var snapshot_stamp=""
var pending_action=Callable()
var bypass=false
var last_result={}
var confirm:ConfirmationDialog
var autosave_interval=90.0

func setup(h):
    host=h;host.get_tree().auto_accept_quit=false
    var scroll=ScrollContainer.new();scroll.name="工程安全";host.workspace_inspector_tabs.add_child(scroll);scroll.horizontal_scroll_mode=ScrollContainer.SCROLL_MODE_DISABLED
    var box=VBoxContainer.new();box.size_flags_horizontal=Control.SIZE_EXPAND_FILL;scroll.add_child(box)
    autosave=CheckBox.new();autosave.text="每90秒保存變更恢復副本";autosave.button_pressed=true;box.add_child(autosave)
    var note=Label.new();note.text="恢復副本每工程最多3份、總共12份，\n合計最多256MiB；不覆蓋工程。\n只清理由本版登錄且雜湊一致的副本。";note.autowrap_mode=TextServer.AUTOWRAP_WORD_SMART;box.add_child(note)
    button(box,"立即建立恢復副本",snapshot)
    button(box,"重新整理恢復清單",func():if host.pending_job.is_empty():host.request_job("safety-list"))
    recoveries=OptionButton.new();recoveries.fit_to_longest_item=false;recoveries.clip_text=true;recoveries.add_item("先重新整理恢復清單");box.add_child(recoveries)
    button(box,"開啟選取恢復副本（另存新檔）",recover)
    button(box,"檢查目前工程模型／貼圖依賴",func():if host.pending_job.is_empty():host.request_job("safety-dependencies"))
    status=Label.new();status.autowrap_mode=TextServer.AUTOWRAP_WORD_SMART;box.add_child(status);status.text="尚未建立本版恢復副本。"
    confirm=ConfirmationDialog.new();confirm.title="目前有未保存修改";confirm.dialog_text="先保存、放棄這次修改，或取消。恢復副本不代替正式保存。";confirm.ok_button_text="保存後繼續";confirm.add_button("放棄修改並繼續",false,"discard");host.add_child(confirm)
    confirm.confirmed.connect(func():host.workspace_save_project())
    confirm.canceled.connect(func():pending_action=Callable())
    confirm.custom_action.connect(func(action):if action=="discard":confirm.hide();perform_pending())

func button(parent,text,fn):
    var b=Button.new();b.text=text;parent.add_child(b);b.pressed.connect(fn)

func guard(fn):
    if bypass or host.testing or host.workspace_content_stamp()==host.workspace_saved_stamp:return false
    pending_action=fn;confirm.popup_centered(Vector2i(490,180));return true

func perform_pending():
    if not pending_action.is_valid():return
    var fn=pending_action;pending_action=Callable();bypass=true;fn.call();bypass=false

func after_saved():perform_pending()

func output_scene():
    var out=host.scene_data.duplicate(true);out.schemaVersion=1;out.editorVersion=host.VERSION
    if out.get("installation",null) is Dictionary and out.installation.has("id"):out.installation.id=int(out.installation.id)
    for o in out.objects:
        if o.has("steps"):o.steps=int(o.steps)
    return out

func sync_job(action,parameters={}):
    var folder=ProjectSettings.globalize_path("user://SafeSave");DirAccess.make_dir_recursive_absolute(folder)
    var scene_path=folder.path_join("scene.json");var response=folder.path_join("response.json")
    var f=FileAccess.open(scene_path,FileAccess.WRITE)
    if f==null:return {"ok":false,"error":"安全保存輸入無法建立"}
    f.store_string(JSON.stringify(output_scene(),"",true,true));f.close()
    if FileAccess.file_exists(response):DirAccess.remove_absolute(response)
    var r={"action":action,"scene_path":scene_path,"work":folder,"response":response};r.merge(parameters,true)
    var request=folder.path_join("request.json");f=FileAccess.open(request,FileAccess.WRITE)
    if f==null:return {"ok":false,"error":"安全保存請求無法建立"}
    f.store_string(JSON.stringify(r));f.close()
    var stdout=[];var code=OS.execute(host.helper_path(),host.bridge_args(request),stdout,true)
    var result=JSON.parse_string(FileAccess.get_file_as_string(response)) if FileAccess.file_exists(response) else null
    if code!=0 or not result is Dictionary:return {"ok":false,"error":"保存後端失敗，原檔保留；exit="+str(code)}
    last_result=result
    return result

func save_verified(path):
    var r=sync_job("safety-save",{"target":ProjectSettings.globalize_path(path)})
    if is_instance_valid(status):status.text="已原子保存並回讀驗證。" if r.get("ok",false) else str(r.get("error","保存失敗"))
    if not r.get("ok",false):host.toast(str(r.get("error","保存失敗；原檔保留")))
    return r.get("ok",false)

func snapshot():
    if not host.pending_job.is_empty():return false
    host.request_job("safety-snapshot","",{"document":host.workspace_save_path if host.workspace_save_path!="" else "unsaved"});return true

func recover():
    if not host.pending_job.is_empty() or recoveries.selected<0:return
    var file=recoveries.get_item_metadata(recoveries.selected)
    if not file is String:return
    if guard(recover):return
    host.request_job("safety-recover","",{"file":file})

func result(action,r):
    if action=="safety-snapshot":snapshot_stamp=host.workspace_content_stamp();status.text="恢復副本已保存；重複內容不增加副本。";host.request_job.call_deferred("safety-list")
    elif action=="safety-list":
        recoveries.clear()
        for row in r.records:
            var at=recoveries.item_count;recoveries.add_item(str(row.title)+" · "+str(int(row.bytes/1024))+"KiB · "+str(row.file));recoveries.set_item_metadata(at,str(row.file))
        status.text="已登錄恢復副本："+str(r.records.size())+"；最多12份。"
    elif action=="safety-recover":host.workspace_save_path="";host.workspace_saved_stamp="";status.text="已開啟恢復副本；請另存，不覆蓋原工程。"
    elif action=="safety-dependencies":status.text="依賴完整（不代表遊戲驗收）。" if r.complete else "缺失依賴：\n"+JSON.stringify(r.missing,"  ")

func tick(dt):
    if not is_instance_valid(autosave) or not autosave.button_pressed or host.testing:return
    elapsed+=dt
    if elapsed<autosave_interval:return
    if not host.pending_job.is_empty():return
    elapsed=0.0
    if host.workspace_content_stamp()!=snapshot_stamp:snapshot()
