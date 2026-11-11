extends RefCounted
# Phase1 is isolated from the legacy scene/editor callbacks.
var host
var mode:OptionButton
var scope:OptionButton
var size_choice:OptionButton
var favorite:Button
var cards={}
var preferences={"schema":1,"favorites":[],"recent":[],"mode":0,"size":1}
var current_id=""
var category_actions=0
var selection_actions=0
# These are explicit library UI events, not deferred model-preview callbacks.
var native_pick_serial=0
var native_pick_id=""
var native_pick_query=""
var displayed_query=""
var displayed_token=-1
var practice_preferences_active=false
var before_practice={}
var categories_model=preload("res://personal_categories.gd").new()
var category_window:Window
var category_choice:OptionButton
var category_name:LineEdit
var category_members:VBoxContainer
var category_delete:ConfirmationDialog
var delete_category_id=""
var pending={}
var pid=-1
var token=0
var restore_done=false
var wait=.4
var startup_view={}
var view_delay=0.0
var last_view={}
const PREF="user://library-preferences.json"

func setup(h,parent):
    host=h
    var loaded={}
    if FileAccess.file_exists(PREF):
        loaded=JSON.parse_string(FileAccess.get_file_as_string(PREF))
        if loaded is Dictionary and int(loaded.get("schema",0)) in [1,2]:
            if loaded.get("view",{}) is Dictionary:startup_view=loaded.get("view",{}).duplicate(true)
            for key in ["mode","size"]:preferences[key]=safe_index(loaded.get(key,0),0,0,2)
            for key in ["favorites","recent"]:
                preferences[key]=[]
                var ids=loaded.get(key,[])
                if not ids is Array:continue
                for id in ids:
                    if valid_personal_key(id) and not preferences[key].has(id):preferences[key].append(id)
                preferences[key]=preferences[key].slice(0,128 if key=="favorites" else 32)
    if not loaded is Dictionary:loaded={}
    categories_model.load_data(loaded.get("categories",null),preferences.favorites)
    if not loaded.has("categories") and not startup_view.is_empty():startup_view.personal_scope_id=(categories_model.groups[0].id if startup_view.get("scope",0)==1 and not categories_model.groups.is_empty() else "recent" if startup_view.get("scope",0)==2 else "all")
    var row=HBoxContainer.new();parent.add_child(row)
    mode=OptionButton.new();mode.name="LibraryDisplayMode";mode.add_item("清單");mode.add_item("縮圖");mode.select(mini(1,int(preferences.mode)));row.add_child(mode)
    size_choice=OptionButton.new();size_choice.name="LibraryCardSize"
    for text in ["小圖","中圖","大圖"]:size_choice.add_item(text)
    size_choice.select(int(preferences.size));row.add_child(size_choice)
    scope=OptionButton.new();scope.name="LibraryPersonalScope"
    rebuild_scopes("all")
    row.add_child(scope)
    favorite=Button.new();favorite.name="LibraryFavoriteToggle";favorite.text="分類…";row.add_child(favorite)
    favorite.tooltip_text="建立自己的功能分類；一件物件可加入多個分類，不改原生分類或地圖工程。"
    mode.item_selected.connect(func(i):preferences.mode=i;save();decorate())
    size_choice.item_selected.connect(func(i):preferences.size=i;save();decorate())
    scope.item_selected.connect(func(_i):host.populate_library())
    favorite.pressed.connect(open_categories)
    host.assets_list.item_selected.connect(record_native_pick)
    host.assets_list.item_clicked.connect(func(i,_position,button_index):if button_index==MOUSE_BUTTON_LEFT:record_native_pick(i))
    restore_done=startup_view.is_empty()
    host.tree_exiting.connect(capture_view_now)

func record_native_pick(i):
    if host.workspace_catalogue_filter.get_selected_id()!=4 or host.map_tabs.current_tab!=0:return
    if host.workspace_full_dirty or host.workspace_full_inflight or displayed_token!=host.workspace_full_token:return
    var query=host.query_field.text.strip_edges()
    if query=="" or query!=displayed_query or i<0 or i>=host.assets_list.item_count:return
    var idx=int(host.assets_list.get_item_metadata(i))-host.FULL_SLOT_BASE
    if idx<0 or idx>=host.workspace_full_rows.size():return
    var id=str(host.workspace_full_rows[idx].get("asset_id",""))
    if not id.begins_with("UL") or not valid_personal_key(id):return
    native_pick_serial+=1;native_pick_id=id;native_pick_query=query

func begin_practice_preferences():
    if practice_preferences_active:return false
    before_practice={"prefs":preferences.duplicate(true),"groups":categories_model.groups.duplicate(true),"current":current_id,"view":current_view().duplicate(true),"startup":startup_view.duplicate(true),"restore_done":restore_done,"last_view":last_view.duplicate(true),"delay":view_delay}
    practice_preferences_active=true;restore_done=true;startup_view={}
    if is_instance_valid(category_delete):category_delete.hide()
    if is_instance_valid(category_window):category_window.hide()
    delete_category_id=""
    categories_model.load_data([]);preferences={"schema":2,"favorites":[],"recent":[],"mode":0,"size":1}
    current_id="";native_pick_id="";native_pick_query="";displayed_token=-1
    mode.select(0);size_choice.select(1);rebuild_scopes("all")
    host.workspace_select_catalogue(4);host.family_filter.select(0);host.workspace_full_category.select(0)
    host.workspace_volume_sort.select(0);host.query_field.text="";host.map_tabs.current_tab=0
    host.populate_library();refresh_button();return true

func end_practice_preferences():
    if not practice_preferences_active:return false
    if is_instance_valid(category_delete):category_delete.hide()
    if is_instance_valid(category_window):category_window.hide()
    delete_category_id=""
    preferences=before_practice.prefs.duplicate(true);categories_model.load_data(before_practice.groups)
    current_id=str(before_practice.current);mode.select(mini(1,int(preferences.mode)));size_choice.select(int(preferences.size))
    var v=before_practice.view
    restore_done=bool(before_practice.restore_done);startup_view=before_practice.startup.duplicate(true)
    if restore_done and not v.is_empty():apply_saved_view(v)
    else:rebuild_scopes("all");host.populate_library()
    last_view=before_practice.last_view.duplicate(true);view_delay=float(before_practice.delay)
    before_practice={};practice_preferences_active=false;refresh_button();return true

func save():
    if practice_preferences_active:return
    preferences.schema=2;preferences.categories=categories_model.groups.duplicate(true)
    var f=FileAccess.open(PREF+".pending",FileAccess.WRITE)
    if f==null:host.toast("收藏偏好無法保存；原工程未變更");return
    f.store_string(JSON.stringify(preferences));f.close()
    var status=DirAccess.rename_absolute(ProjectSettings.globalize_path(PREF+".pending"),ProjectSettings.globalize_path(PREF))
    if status!=OK:host.toast("收藏偏好保存失敗；原工程未變更")

func scope_id():return str(scope.get_selected_metadata()) if is_instance_valid(scope) and scope.selected>=0 else "all"
func is_full():return host.workspace_catalogue_filter.get_selected_id() in [4,5]
func filter_ids():
    var id=scope_id()
    if host.workspace_catalogue_filter.get_selected_id()==5:
        var ids=categories_model.all_members()
        if id=="recent":return preferences.recent.filter(func(key):return ids.has(key))
        if id=="unfiled":return []
        return ids if id=="all" else personal_ids()
    if id in ["all","unfiled"]:return null
    return personal_ids().filter(func(key):return key.begins_with("UL"))
func query_options():
    var core=host.workspace_catalogue_filter.get_selected_id()==5
    return {"asset_ids":filter_ids(),"personal_order":scope_id()=="recent","collection_mode":core,"personal_templates":template_rows() if core else [],"exclude_asset_ids":categories_model.all_members().filter(func(key):return key.begins_with("UL")) if scope_id()=="unfiled" and not core else []}
func template_rows():
    var result=[]
    for t in host.data.templates:
        if t.get("full_library",false):continue
        result.append({"kind":str(t.kind),"asset_id":"template:"+str(t.kind),"name":str(t.name),"family":str(t.get("family","基礎物件")),"category":str(t.get("category","基礎物件")),"size":t.get("size",[1,1,1]),"source_prefab":str(t.get("source_prefab",t.kind))})
        if result.size()>=500:break
    result.append({"kind":"exit:per_exit","asset_id":"exit:per_exit","name":"逐出口重生牆","family":"基本物件","category":"功能物件","size":[1,1,1],"source_prefab":"wall"})
    return result

func selected_template(index):
    selection_actions+=1
    current_id=key_for_slot(index)
    if current_id!="":
        preferences.recent.erase(current_id);preferences.recent.push_front(current_id);preferences.recent=preferences.recent.slice(0,32);save()
    refresh_button()

func refresh_button():
    if not is_instance_valid(favorite):return
    favorite.disabled=false;favorite.text="分類…"
    favorite.tooltip_text=("目前選取："+current_id+"\n" if current_id!="" else "可先建立分類，再選物件收錄\n")+"自訂分類只保存在本版本；刪除分類不刪物件。"
# Compatibility API for old preferences/tests;new UI uses named categories.
func toggle_favorite():
    if current_id=="":return
    var id=categories_model.find_name("原收藏")
    if id=="":id=categories_model.create("原收藏")
    var row=categories_model.by_id(id);categories_model.set_member(id,current_id,not row.members.has(current_id));preferences.favorites=row.members.duplicate();save();refresh_button();host.populate_library()

func label_for(t):
    var starred="▣ " if categories_model.contains(str(t.asset_id)) else ""
    var size=t.get("size",[0,0,0])
    return starred+str(t.family)+"｜"+str(t.category)+"\n長%.2f × 寬%.2f × 高%.2f" % [float(size[2]),float(size[0]),float(size[1])]

func decorate():
    if not is_instance_valid(mode):return
    var full=is_full()
    mode.disabled=false;size_choice.disabled=false;scope.disabled=false;refresh_button()
    var list=host.assets_list
    var grid=mode.selected==1
    list.max_columns=2 if grid else 1;list.fixed_column_width=144 if grid else 0
    list.icon_mode=ItemList.ICON_MODE_TOP if grid else ItemList.ICON_MODE_LEFT
    list.max_text_lines=4 if grid else 3
    var pixels=[72,96,120][size_choice.selected]
    list.fixed_icon_size=Vector2i(pixels,int(pixels*.75)) if grid else Vector2i(40,30)
    list.add_theme_font_size_override("font_size",11 if grid else 13)
    if not full:decorate_curated();return
    for i in range(mini(list.item_count,host.workspace_full_rows.size())):
        var row=host.workspace_full_rows[i];var id=str(row.asset_id)
        var text=label_for(row);var card=cards.get(id,{})
        var status=str(card.get("state","pending"))
        var recovered=host.workspace_catalogue_bundles.has(id)
        if not row.available and not recovered:status="needs_source";text="[需補讀來源]\n"+text
        elif status=="needs_source" and recovered:status="loaded_source"
        var notes={"pending":"縮圖待載入","needs_source":"需補讀來源","loaded_source":"已補讀來源：點選完整預覽","native_invisible":"原生不可視","heavy":"大型模型：點選完整預覽","renderer_unavailable":"縮圖引擎未就緒","missing_texture":"縮圖缺貼圖：點選查看詳情","no_visible_pixels":"此機位無可視面","error":"縮圖失敗：點選完整預覽","unknown":"來源ID不存在"}
        if status=="ready" and FileAccess.file_exists(str(card.get("path",""))):
            var image=Image.load_from_file(card.path)
            if image!=null:list.set_item_icon(i,ImageTexture.create_from_image(image))
        else:
            list.set_item_icon(i,null)
            if grid and status!="needs_source":text+="\n"+str(notes.get(status,"點選查看"))
        list.set_item_text(i,text);list.set_item_tooltip(i,str(row.name)+"\n"+str(row.hint)+"\n原始尺寸 "+str(row.size)+"\n"+str(notes.get(status,"原生材質縮圖；不是遊戲驗收")))

func tick(dt):
    if not is_instance_valid(mode):return
    tick_view(dt)
    if not pending.is_empty():
        if FileAccess.file_exists(pending.response):
            var result=JSON.parse_string(FileAccess.get_file_as_string(pending.response))
            if result is Dictionary and result.get("ok",false):
                for card in result.result.cards:cards[str(card.asset_id)]=card
            else:
                for id in pending.ids:cards[id]={"asset_id":id,"state":"error"}
            pending={};decorate()
            return
        if pid>0 and not OS.is_process_running(pid):
            for id in pending.ids:cards[id]={"asset_id":id,"state":"error"}
            pending={};wait=2.0;decorate()
        return
    if mode.selected!=1 or not host.pending_job.is_empty() or host.workspace_full_dirty:return
    wait-=dt
    if wait>0:return
    var ids=[];var template_items={}
    if is_full():
        for row in host.workspace_full_rows:
            var id=str(row.asset_id)
            if cards.has(id) and cards[id].get("state","")=="ready" and not FileAccess.file_exists(str(cards[id].get("path",""))):cards.erase(id)
            if not cards.has(id):
                ids.append(id)
                if not id.begins_with("UL"):
                    for t in host.data.templates:
                        if str(t.kind)==str(row.kind):template_items[id]={"kind":str(t.get("source_prefab",t.kind)),"size":t.get("size",[1,1,1]),"color":str(t.get("color","#e1e1e1")),"asset_id":t.get("asset_id",null)};break
            if ids.size()==12:break
    else:
        for i in range(host.assets_list.item_count):
            var slot=int(host.assets_list.get_item_metadata(i));var id=key_for_slot(slot)
            if slot<0:cards[id]={"state":"requires_group_preview"};continue
            if cards.has(id) and cards[id].get("state","")=="ready" and not FileAccess.file_exists(str(cards[id].get("path",""))):cards.erase(id)
            if not cards.has(id) and slot<host.data.templates.size():
                var t=host.data.templates[slot];ids.append(id);template_items[id]={"kind":str(t.get("source_prefab",t.kind)),"size":t.get("size",[1,1,1]),"color":str(t.get("color","#e1e1e1")),"asset_id":t.get("asset_id",null)}
            if ids.size()==12:break
    if ids.is_empty():return
    token+=1
    var directory=ProjectSettings.globalize_path("user://CardJob");DirAccess.make_dir_recursive_absolute(directory)
    var request=directory.path_join("request.json");var response=directory.path_join("response.json")
    if FileAccess.file_exists(response):DirAccess.remove_absolute(response)
    var f=FileAccess.open(request,FileAccess.WRITE)
    f.store_string(JSON.stringify({"action":"catalogue-cards","work":directory,"shared_data":ProjectSettings.globalize_path("user://"),"response":response,"asset_ids":ids,"template_items":template_items,"request_token":token}));f.close()
    pid=OS.create_process(host.helper_path(),host.bridge_args(request))
    if pid<0:
        for id in ids:cards[id]={"asset_id":id,"state":"error"}
        decorate();return
    pending={"response":response,"ids":ids};wait=.15

# Restore by stable labels, never by transient option indices from another catalogue.
func select_label(control,text):
    control.select(0)
    for i in range(control.item_count):
        if control.get_item_text(i)==str(text):control.select(i);return true
    return false

func after_catalogue():
    displayed_query=host.query_field.text.strip_edges();displayed_token=host.workspace_full_token
    if restore_done:return
    restore_done=true;apply_saved_view(startup_view);startup_view={};last_view={}

func apply_saved_view(v):
    host.workspace_select_catalogue(safe_index(v.get("catalogue",4),4,0,5))
    select_label(host.family_filter,safe_text(v.get("family","全部系列"),"全部系列",100))
    select_label(host.workspace_full_category,safe_text(v.get("category","全部類別"),"全部類別",100))
    host.workspace_volume_sort.select(safe_index(v.get("sort",0),0,0,2))
    rebuild_scopes(str(v.get("personal_scope_id","all")))
    host.query_field.text=safe_text(v.get("query",""),"",200)
    host.map_tabs.current_tab=safe_index(v.get("tab",0),0,0,1)
    host.populate_library()
    if is_full():
        host.workspace_full_page=safe_index(v.get("page",0),0,0,2000)
        host.workspace_full_schedule()

func current_view():
    if not host.workspace_library_ready:return {}
    return {"catalogue":host.workspace_catalogue_filter.get_selected_id(),"family":host.family_filter.get_item_text(host.family_filter.selected),"category":host.workspace_full_category.get_item_text(host.workspace_full_category.selected),"query":host.query_field.text.left(200),"sort":host.workspace_volume_sort.selected,"scope":scope.selected,"personal_scope_id":scope_id(),"page":host.workspace_full_page if is_full() else 0,"tab":mini(1,host.map_tabs.current_tab)}

func capture_view_now():
    if practice_preferences_active or not restore_done or not is_instance_valid(host) or not is_instance_valid(host.workspace_catalogue_filter):return
    var v=current_view()
    if v.is_empty():return
    preferences.view=v;last_view=v.duplicate(true);save()

func tick_view(dt):
    if practice_preferences_active or not restore_done or not host.workspace_library_ready:return
    # Never persist stale page/category values from an in-flight query.
    if not host.pending_job.is_empty() or host.workspace_full_dirty or host.workspace_full_inflight:return
    var v=current_view()
    if v!=last_view:
        last_view=v.duplicate(true);view_delay=.35
    elif view_delay>0:
        view_delay-=dt
        if view_delay<=0:preferences.view=v;save()

func safe_index(value,fallback,lo,hi):
    if not (value is int or value is float) or not is_finite(float(value)):return fallback
    return clampi(int(value),lo,hi)

func safe_text(value,fallback,limit):
    return value.left(limit) if value is String else fallback

func valid_personal_key(value):
    return value is String and value.length()<=200 and ((value.begins_with("UL") and value.length()==9) or value.begins_with("template:") or value.begins_with("forest:") or value=="exit:per_exit")

func key_for_slot(slot):
    if slot==host.EXIT_ENTRY:return "exit:per_exit"
    if slot<0:
        var at=-slot-1
        return "forest:"+str(host.forest_ui.presets[at].id) if at<host.forest_ui.presets.size() else ""
    if slot>=host.data.templates.size():return ""
    var t=host.data.templates[slot]
    return str(t.asset_id) if t.get("full_library",false) else "template:"+str(t.kind)

func personal_ids():
    if scope_id()=="recent":return preferences.recent
    var row=categories_model.by_id(scope_id());return row.members if row!=null else []
func accepts_slot(slot):
    var key=key_for_slot(slot)
    return true if scope_id()=="all" else not categories_model.contains(key) if scope_id()=="unfiled" else personal_ids().has(key)

func decorate_curated():
    var list=host.assets_list;var rows=[]
    for i in range(list.item_count):
        var slot=int(list.get_item_metadata(i));var key=key_for_slot(slot)
        if not accepts_slot(slot):continue
        var text=list.get_item_text(i).trim_prefix("★ ")
        if categories_model.contains(key):text="▣ "+text
        rows.append({"text":text,"slot":slot,"key":key,"hint":list.get_item_tooltip(i)})
    if scope_id()=="recent" and host.workspace_sort_key()=="source":
        rows.sort_custom(func(a,b):return preferences.recent.find(a.key)<preferences.recent.find(b.key))
    list.clear()
    for row in rows:
        var at=list.add_item(row.text);list.set_item_metadata(at,row.slot)
        var card=cards.get(row.key,{})
        if card.get("state","")=="ready" and FileAccess.file_exists(str(card.get("path",""))):
            var im=Image.load_from_file(card.path)
            if im!=null:list.set_item_icon(at,ImageTexture.create_from_image(im))
        if row.key==current_id:list.select(at)
        list.set_item_tooltip(at,row.hint+"\n分類識別："+row.key+"\n此入口點選右側完整模型預覽；沒有縮圖時不冒用其他模型圖片。")

func rebuild_scopes(wanted=""):
    if not is_instance_valid(scope):return
    var id=scope_id() if wanted=="" else wanted
    scope.clear()
    for row in [["全部物件","all"],["最近使用","recent"],["未分類","unfiled"]]:
        scope.add_item(row[0]);scope.set_item_metadata(scope.item_count-1,row[1])
    for row in categories_model.groups:
        scope.add_item("我的分類｜"+row.name);scope.set_item_metadata(scope.item_count-1,row.id)
    scope.select(0)
    for i in range(scope.item_count):
        if str(scope.get_item_metadata(i))==id:scope.select(i);break
func open_categories():
    if not is_instance_valid(category_window):
        category_window=Window.new();category_window.title="核心建圖元件｜自訂分類";category_window.size=Vector2i(440,540);host.workspace_root.add_child(category_window);category_window.close_requested.connect(category_window.hide)
        var scroll=ScrollContainer.new();scroll.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT);scroll.horizontal_scroll_mode=ScrollContainer.SCROLL_MODE_DISABLED;category_window.add_child(scroll)
        var box=VBoxContainer.new();box.size_flags_horizontal=Control.SIZE_EXPAND_FILL;scroll.add_child(box)
        var note=Label.new();note.text="勾選可讓同一物件收錄在多個分類。\n只改你的分類；不刪原生資源或地圖物件。";note.autowrap_mode=TextServer.AUTOWRAP_WORD_SMART;box.add_child(note)
        category_members=VBoxContainer.new();box.add_child(category_members)
        category_name=LineEdit.new();category_name.placeholder_text="分類名稱（1–60字）";box.add_child(category_name)
        var b=Button.new();b.text="新增分類（可同時收錄選取物件）";box.add_child(b);b.pressed.connect(func():create_category(category_name.text))
        category_choice=OptionButton.new();category_choice.fit_to_longest_item=false;box.add_child(category_choice);category_choice.item_selected.connect(func(i):category_name.text=str(categories_model.by_id(str(category_choice.get_item_metadata(i))).name))
        b=Button.new();b.text="重新命名選取分類";box.add_child(b);b.pressed.connect(func():if category_choice.selected>=0:rename_category(str(category_choice.get_item_metadata(category_choice.selected)),category_name.text))
        b=Button.new();b.text="刪除選取分類…（不刪物件）";box.add_child(b);b.pressed.connect(func():
            if category_choice.selected<0:return
            delete_category_id=str(category_choice.get_item_metadata(category_choice.selected));category_delete.dialog_text="只刪除此自訂分類與收錄關係；物件與工程不受影響。";category_delete.popup_centered())
        category_delete=ConfirmationDialog.new();category_delete.title="確認刪除分類";host.workspace_root.add_child(category_delete);category_delete.confirmed.connect(func():delete_category(delete_category_id))
    category_window.title="練習用分類（離開後不保留）" if practice_preferences_active else "核心建圖元件｜自訂分類"
    refresh_categories();category_window.popup_centered()
func refresh_categories():
    rebuild_scopes()
    if not is_instance_valid(category_members):return
    for child in category_members.get_children():category_members.remove_child(child);child.queue_free()
    category_choice.clear()
    var selected=Label.new();selected.text="選取："+(current_id if current_id!="" else "無；可先建立空分類");selected.autowrap_mode=TextServer.AUTOWRAP_WORD_SMART;category_members.add_child(selected)
    for row in categories_model.groups:
        var b=CheckBox.new();b.text=row.name+"（"+str(row.members.size())+"件）";b.button_pressed=row.members.has(current_id);b.disabled=current_id=="";category_members.add_child(b)
        var id=str(row.id);b.toggled.connect(func(on):assign_category(id,current_id,on))
        category_choice.add_item(row.name);category_choice.set_item_metadata(category_choice.item_count-1,id)
func create_category(name):
    var id=categories_model.create(name)
    if id=="":host.toast("分類名不可空白／重複或超過60字（最多64類）。");return ""
    if current_id!="":categories_model.set_member(id,current_id,true)
    category_actions+=1;save();refresh_categories();host.populate_library();return id
func rename_category(id,name):
    if not categories_model.rename(id,name):host.toast("分類名無效或已存在。");return false
    save();refresh_categories();host.populate_library();return true
func delete_category(id):
    if not categories_model.remove(id):return false
    save();refresh_categories();host.populate_library();return true
func assign_category(id,key,on):
    if not categories_model.set_member(id,key,on):host.toast("分類清單無效或已達4096件上限。");return false
    category_actions+=1;save();refresh_button();host.populate_library();return true
