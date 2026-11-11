extends RefCounted
var host
var choice:OptionButton
var entry:LineEdit
var note:Label
var action_counts={}
var restore_hidden_serial=0
var last_restored_ids=[]
var bindings={}
var actions={}
const PREF="user://shortcuts.json"
const DEFAULT={"儲存工程":"Ctrl+S","開啟工程":"Ctrl+O","另存工程":"Ctrl+Shift+S","復原":"Ctrl+Z","重做":"Ctrl+Y","複製選取":"Ctrl+D","刪除選取":"Delete","聚焦選取":"F","隱藏選取":"H","全部顯示":"Shift+H","2D俯視":"Ctrl+1","3D編輯":"Ctrl+2","角色預覽":"Ctrl+3","場景搜尋":"F3"}
func setup(h):
    host=h;bindings=DEFAULT.duplicate();actions={"儲存工程":host.workspace_save_project,"開啟工程":func():host.dialog.popup_centered_ratio(.75),"另存工程":func():host.workspace_save.popup_centered_ratio(.7),"復原":host.undo_action,"重做":host.redo_action,"複製選取":host.duplicate_object,"刪除選取":host.delete_object,"聚焦選取":host.focus_object,"隱藏選取":host.hide_object,"全部顯示":host.show_all_objects,"2D俯視":host.workspace_set_mode.bind("2D"),"3D編輯":host.workspace_set_mode.bind("3D"),"角色預覽":host.workspace_set_mode.bind("角色"),"場景搜尋":func():host.productivity.show_tab(1);host.productivity.search.grab_focus()}
    if FileAccess.file_exists(PREF):
        var saved=JSON.parse_string(FileAccess.get_file_as_string(PREF))
        if saved is Dictionary:
            var proposed=DEFAULT.duplicate();var valid=true;var used=[]
            for name in DEFAULT:
                var key=saved.get(name,DEFAULT[name])
                if not key is String or normalize(key)=="" or used.has(normalize(key)):valid=false;break
                proposed[name]=normalize(key);used.append(proposed[name])
            if valid:bindings=proposed
    var scroll=ScrollContainer.new();scroll.name="快捷鍵";scroll.horizontal_scroll_mode=ScrollContainer.SCROLL_MODE_DISABLED;host.workspace_inspector_tabs.add_child(scroll)
    var box=VBoxContainer.new();box.size_flags_horizontal=Control.SIZE_EXPAND_FILL;scroll.add_child(box)
    note=Label.new();note.autowrap_mode=TextServer.AUTOWRAP_WORD_SMART;box.add_child(note)
    choice=OptionButton.new();choice.fit_to_longest_item=false;choice.clip_text=true;box.add_child(choice)
    for name in DEFAULT:choice.add_item(name)
    choice.item_selected.connect(func(_i):refresh())
    entry=LineEdit.new();entry.placeholder_text="例如 Ctrl+Shift+F6";box.add_child(entry)
    button(box,"套用快捷鍵（拒絕衝突）",func():assign(choice.get_item_text(choice.selected),entry.text))
    button(box,"恢復全部預設",func():bindings=DEFAULT.duplicate();save();refresh())
    refresh()
func button(parent,text,fn):
    var b=Button.new();b.text=text;parent.add_child(b);b.pressed.connect(fn)
func normalize(raw):
    if not raw is String:return ""
    var parts=raw.replace(" ","").split("+",false);var ctrl=false;var shift=false;var alt=false;var key=""
    for token in parts:
        match token.to_upper():
            "CTRL":
                if ctrl:return ""
                ctrl=true
            "SHIFT":
                if shift:return ""
                shift=true
            "ALT":
                if alt:return ""
                alt=true
            _:
                if key!="":return ""
                key=token.to_upper()
    var code=OS.find_keycode_from_string(key)
    if code==0 or key in ["TAB","ESCAPE","ENTER","SPACE","K","P"] or (not ctrl and not alt and key in ["W","A","S","D","Q","E","R"]):return ""
    if key.length()>1 and key!="DELETE" and not (key.begins_with("F") and key.substr(1).is_valid_int() and int(key.substr(1))>=1 and int(key.substr(1))<=12):return ""
    if key=="DELETE":key="Delete"
    return ("Ctrl+" if ctrl else "")+("Shift+" if shift else "")+("Alt+" if alt else "")+key
func assign(name,raw):
    var key=normalize(raw)
    if not DEFAULT.has(name) or key=="":note.text="按鍵無效或是保留鍵；Ctrl+K/P命令面板、Tab/Esc與角色移動鍵保留。";return false
    for other in bindings:
        if other!=name and bindings[other]==key:note.text="衝突："+key+" 已用於「"+other+"」，未套用。";return false
    bindings[name]=key;save();refresh();return true
func refresh():
    update_button_hints(host.workspace_root)
    if choice.selected>=0:entry.text=bindings[choice.get_item_text(choice.selected)]
    note.text="按鍵立即生效且獨立於Alpha16。文字輸入中不攔截文字編輯快捷鍵。
Ctrl+K/P固定開命令面板；不修改遊戲控制。
"+"
".join(bindings.keys().map(func(n):return n+"："+bindings[n]))
func save():
    var f=FileAccess.open(PREF,FileAccess.WRITE)
    if f!=null:f.store_string(JSON.stringify(bindings));f.close()
func signature(event):
    var key=event.physical_keycode if event.physical_keycode else event.keycode
    return ("Ctrl+" if event.ctrl_pressed else "")+("Shift+" if event.shift_pressed else "")+("Alt+" if event.alt_pressed else "")+OS.get_keycode_string(key)
func handle(event):
    var key=signature(event)
    for name in bindings:
        if key==bindings[name]:
            if not host.pending_job.is_empty():host.toast("後端工作進行中，快捷命令暫停。");return true
            if not host.edit_mode and name not in ["2D俯視","3D編輯","角色預覽"]:return false
            action_counts[name]=int(action_counts.get(name,0))+1
            if name=="全部顯示":
                var before=[]
                for id in host.hidden_objects:
                    if host.objects.has(id) and not host.objects[id].visible:before.append(str(id))
                actions[name].call()
                var restored=before.filter(func(id):return host.objects.has(id) and host.objects[id].visible and not host.hidden_objects.has(id))
                if not restored.is_empty():
                    restore_hidden_serial+=1;last_restored_ids=restored
            else:actions[name].call()
            return true
    return key in DEFAULT.values()
func action_label(name):
    var aliases={"儲存工程 Ctrl+S":"儲存工程","另存工程 Ctrl+Shift+S":"另存工程","復原 Ctrl+Z":"復原","重做 Ctrl+Y":"重做","2D俯視 Ctrl+1":"2D俯視","3D編輯 Ctrl+2":"3D編輯","角色預覽 Ctrl+3":"角色預覽","開啟工程":"開啟工程","聚焦選取":"聚焦選取"}
    var base=aliases.get(name,name)
    return base+" · "+str(bindings[base]) if bindings.has(base) else name

func update_button_hints(node):
    if node is Button and (node.text.begins_with("全部顯示") or node.text.begins_with("顯示所有物件")):
        node.text="全部顯示 · "+str(bindings["全部顯示"]);node.tooltip_text="顯示被隱藏的場景物件；快捷鍵可在右側快捷鍵分區修改。"
    for child in node.get_children():update_button_hints(child)
