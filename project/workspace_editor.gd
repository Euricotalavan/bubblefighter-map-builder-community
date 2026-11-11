extends "res://creative.gd"

# One scene, one catalogue, one inspector. Legacy widgets stay alive solely for
# backend callbacks; their layout and launcher are not used by this workspace.
var group_tools=preload("res://group_tools.gd").new()
var workbench=preload("res://workbench.gd").new()
var animation_viewer=preload("res://animation_viewer.gd").new()
var productivity=preload("res://productivity.gd").new()
var delivery_storage=preload("res://delivery_storage.gd").new()
var design_tools=preload("res://design_tools.gd").new()
var project_safety=preload("res://project_safety.gd").new()
var preview_states=preload("res://preview_states.gd").new()
var editing_tools=preload("res://editing_tools.gd").new()
var library_browser=preload("res://library_experience.gd").new()
var workspace_root: Control
var workspace_left: PanelContainer
var workspace_right: PanelContainer
var workspace_status: Label
var workspace_title: Label
var workspace_save: FileDialog
var workspace_tools: Window
var workspace_source: Window
var workspace_exit: Window
var workspace_exit_fields={}
var workspace_exit_submit:Button
var workspace_catalogue_bundles={}
var workspace_catalogue_pending=-1
var workspace_catalogue_requested=-1
var workspace_catalogue_filter:OptionButton
var workspace_variant_choice:OptionButton
var workspace_catalogue_selection={}
var workspace_save_path=""
var workspace_saved_history=-1
var workspace_save_serial=0
var tutorial_hide_serial=0
var tutorial_last_hidden=""
var workspace_mode="2D"
var workspace_buttons=[]
var workspace_last_status=""
var workspace_check_rows=[]
var workspace_write_root=""
var workspace_inspector_tabs: TabContainer
var workspace_library_ready=false
var workspace_saved_stamp=""
var workspace_dirty=true
var workspace_tick=0.0
var workspace_pending_open=""
var workspace_pending_scene={}
const EXIT_ENTRY=-100001
const FULL_SLOT_BASE=1000000
var workspace_full_rows=[]
var workspace_full_page=0
var workspace_full_pages=1
var workspace_full_token=0
var workspace_full_dirty=false
var workspace_full_inflight=false
var workspace_full_delay=0.0
var workspace_full_category:OptionButton
var workspace_volume_sort:OptionButton
var workspace_full_info:Label
var workspace_full_prev:Button
var workspace_full_next:Button

func start_home():
    # Deliberately no second editor process, minimize, or snapshot hand-off.
    pass

func helper_path():
    return OS.get_environment("BFMB_PYTHON")

func _ready():
    super._ready()
    workspace_write_root=OS.get_environment("BFMB_HOME") if not OS.get_environment("BFMB_HOME").is_empty() else ProjectSettings.globalize_path("user://")
    DirAccess.make_dir_recursive_absolute(workspace_write_root.path_join("Projects"))
    save_root=workspace_write_root.path_join("Projects")
    DisplayServer.window_set_title("泡泡戰士 MAP BUILDER · v1.1 beta1 RC2（開發中）")
    workspace_layout()
    workspace_set_mode("2D")
    workspace_fit()
    for arg in args:
        if arg.begins_with("--startup-project="):
            load_project(arg.substr(18))
    if args.has("--alpha15-test"):workspace_tests.call_deferred()
    elif not args.has("--self-test") and not args.has("--smoke"):workspace_load_catalog.call_deferred()

func workspace_load_catalog():
    if not FileAccess.file_exists(ProjectSettings.globalize_path("res://../backend/assets/forest_kit_catalog.json")):return
    while not pending_job.is_empty():await get_tree().process_frame
    if forest_ui.presets.is_empty():forest_request_catalog()

func workspace_label(parent,text,size=14):
    var label=Label.new();label.text=text
    label.add_theme_font_size_override("font_size",size)
    parent.add_child(label)
    return label

func workspace_button(parent,text,action):
    var b=Button.new();b.text=text;b.custom_minimum_size.y=32
    b.focus_mode=Control.FOCUS_NONE;b.pressed.connect(action)
    parent.add_child(b);workspace_buttons.append(b)
    return b

func workspace_panel(parent,rect):
    var panel=PanelContainer.new();parent.add_child(panel)
    panel.set_anchors_and_offsets_preset(rect)
    var margin=MarginContainer.new();panel.add_child(margin)
    for side in ["left","right","top","bottom"]:margin.add_theme_constant_override("margin_"+side,10)
    var col=VBoxContainer.new();margin.add_child(col)
    col.add_theme_constant_override("separation",8)
    return [panel,col]

func workspace_layout():
    var old_root=menu.get_parent().get_parent()
    workspace_root=Control.new();workspace_root.name="Alpha16UnifiedWorkspace"
    workspace_root.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
    workspace_root.mouse_filter=Control.MOUSE_FILTER_IGNORE
    old_root.add_child(workspace_root)
    var theme=Theme.new();theme.default_font_size=14
    for type in ["PanelContainer","Window"]:
        var box=StyleBoxFlat.new();box.bg_color=Color("18222e")
        box.border_color=Color("344658");box.set_border_width_all(1)
        box.set_corner_radius_all(6);theme.set_stylebox("panel",type,box)
    for state in ["normal","hover","pressed","disabled"]:
        var box=StyleBoxFlat.new();box.bg_color=Color("26384b") if state=="normal" else Color("355771")
        box.set_corner_radius_all(4);box.content_margin_left=10;box.content_margin_right=10
        theme.set_stylebox(state,"Button",box)
    workspace_root.theme=theme
    var top=workspace_panel(workspace_root,Control.PRESET_TOP_WIDE)
    top[0].offset_left=8;top[0].offset_right=-8;top[0].offset_top=8
    var branding=HBoxContainer.new();top[1].add_child(branding)
    workspace_label(branding,"MAP BUILDER",20)
    workspace_label(branding,"  v1.1 beta1 RC2  /  整版開發中",13).modulate=Color("83c9eb")
    workspace_title=workspace_label(branding,"",13);workspace_title.size_flags_horizontal=Control.SIZE_EXPAND_FILL
    workspace_title.horizontal_alignment=HORIZONTAL_ALIGNMENT_RIGHT;workspace_title.clip_text=true
    workbench.entry_button=Button.new();workbench.entry_button.text="建圖教學";branding.add_child(workbench.entry_button);workbench.entry_button.pressed.connect(workbench.open_lesson);workbench.entry_button.name="TutorialEntry";workbench.entry_button.tooltip_text="進入教學頁；不直接更換你的工程。"
    var toolbar=HBoxContainer.new();top[1].add_child(toolbar)
    workspace_button(toolbar,"新建",func():workspace_new())
    workspace_button(toolbar,"開啟",func():dialog.popup_centered_ratio(.75))
    workspace_button(toolbar,"儲存",workspace_save_project)
    workspace_button(toolbar,"另存",func():workspace_save.popup_centered_ratio(.7))
    workspace_button(toolbar,"復原",undo_action);workspace_button(toolbar,"重做",redo_action)
    var spacer=Control.new();spacer.size_flags_horizontal=Control.SIZE_EXPAND_FILL;toolbar.add_child(spacer)
    for mode in ["2D","3D","角色"]:workspace_button(toolbar,mode,workspace_set_mode.bind(mode))
    workspace_button(toolbar,"適合視窗",workspace_fit)
    workspace_button(toolbar,"工具 / 匯出",func():workspace_tools.popup_centered(Vector2i(620,490)))
    var l=workspace_panel(workspace_root,Control.PRESET_LEFT_WIDE);workspace_left=l[0]
    workspace_left.offset_left=8;workspace_left.offset_right=342;workspace_left.offset_top=112;workspace_left.offset_bottom=-44
    workspace_label(l[1],"物件庫",18)
    family_filter.reparent(l[1]);query_field.reparent(l[1])
    workspace_catalogue_filter=OptionButton.new();workspace_catalogue_filter.fit_to_longest_item=false
    for row in [["基礎物件",0],["核心建圖元件（自訂分類）",5],["原生全庫（含未分類）",4]]:workspace_catalogue_filter.add_item(row[0],row[1])
    l[1].add_child(workspace_catalogue_filter);workspace_catalogue_filter.item_selected.connect(workspace_change_catalogue_filter)
    workspace_select_catalogue(4)
    workspace_catalogue_filter.tooltip_text="目前85184筆索引是track靜態層；其他圖層（含track_ani）請用原生讀取器。不冒稱全部原生動畫都已進入物件庫。"
    workspace_full_category=OptionButton.new();workspace_full_category.fit_to_longest_item=false;workspace_full_category.clip_text=true
    workspace_full_category.add_item("全部類別");l[1].add_child(workspace_full_category)
    workspace_full_category.item_selected.connect(func(_i):populate_library())
    workspace_volume_sort=OptionButton.new();workspace_volume_sort.name="ObjectVolumeSort"
    workspace_volume_sort.fit_to_longest_item=false;workspace_volume_sort.clip_text=true
    for label in ["原始順序","體積：由小到大","體積：由大到小"]:workspace_volume_sort.add_item(label)
    workspace_volume_sort.tooltip_text="依原生長×寬×高的包圍盒體積；先排完整篩選結果再分頁。相同體積保留來源順序，未知尺寸置後。"
    l[1].add_child(workspace_volume_sort);workspace_volume_sort.item_selected.connect(func(_i):populate_library())
    l[1].add_theme_constant_override("separation",3)

    var pager=HBoxContainer.new();l[1].add_child(pager)
    workspace_full_prev=Button.new();workspace_full_prev.text="上一頁";pager.add_child(workspace_full_prev)
    workspace_full_prev.pressed.connect(func():workspace_full_page=maxi(0,workspace_full_page-1);workspace_full_schedule())
    workspace_full_next=Button.new();workspace_full_next.text="下一頁";pager.add_child(workspace_full_next)
    workspace_full_next.pressed.connect(func():workspace_full_page+=1;workspace_full_schedule())
    workspace_full_info=Label.new();workspace_full_info.text="全量索引待載入";workspace_full_info.autowrap_mode=TextServer.AUTOWRAP_WORD_SMART;l[1].add_child(workspace_full_info)
    library_browser.setup(self,l[1])
    for connection in assets_list.item_activated.get_connections():assets_list.item_activated.disconnect(connection.callable)
    assets_list.item_activated.connect(workspace_activate_asset)
    family_filter.fit_to_longest_item=false;family_filter.clip_text=true
    family_filter.custom_minimum_size=Vector2.ZERO
    query_field.placeholder_text="搜尋名稱、來源地圖或原始 ID…"
    map_tabs.reparent(l[1]);map_tabs.custom_minimum_size=Vector2(0,160)
    map_tabs.size_flags_vertical=Control.SIZE_EXPAND_FILL;map_tabs.clip_tabs=true
    map_tabs.set_tab_title(0,"物件");map_tabs.set_tab_title(1,"材質")
    # Native map extraction is a deliberate drawer, not a fourth nested library.
    var source_page=map_tabs.get_tab_control(2)
    source_page.reparent(workspace_root)
    workspace_source=Window.new();workspace_source.title="原生素材讀取器 · 唯讀來源"
    workspace_source.size=Vector2i(580,650);workspace_source.min_size=Vector2i(450,400)
    workspace_source.close_requested.connect(func():workspace_source.hide());workspace_root.add_child(workspace_source);workspace_source.hide()
    var sc=ScrollContainer.new();sc.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT);workspace_source.add_child(sc)
    source_page.reparent(sc);source_page.size_flags_horizontal=Control.SIZE_EXPAND_FILL
    source_page.name="NativeSourceContent";source_page.show() # Reparenting a hidden TabContainer page does not show it.
    for child in source_page.get_children():
        if child is Button and child.text=="選擇單機路徑…":child.text="選擇素材來源（唯讀）…"
    forest_ui.reparent(workspace_root)
    var forest_library=VBoxContainer.new();forest_library.name="森林系列";map_tabs.add_child(forest_library)
    forest_page_index=map_tabs.get_tab_count()-1
    for child in [forest_ui.family,forest_ui.result_count,forest_ui.choices,forest_ui.description]:child.reparent(forest_library)
    forest_ui.choices.size_flags_vertical=Control.SIZE_EXPAND_FILL
    forest_ui.choices.custom_minimum_size=Vector2(0,120)
    forest_ui.description.custom_minimum_size.x=0
    forest_ui.description.max_lines_visible=4
    query_field.text_changed.connect(func(text):forest_ui.search.text=text;forest_ui.fill_choices())
    workspace_button(l[1],"從線上 / 單機地圖擷取…",func():workspace_source.popup_centered();if map_rows.is_empty():request_map("map-index"))
    workspace_label(l[1],"拖曳物件到場景；雙擊材質套用",12).modulate=Color("8faabc")
    var r=workspace_panel(workspace_root,Control.PRESET_RIGHT_WIDE);workspace_right=r[0]
    workspace_right.offset_left=-294;workspace_right.offset_right=-8;workspace_right.offset_top=112;workspace_right.offset_bottom=-44
    var tabs=TabContainer.new();workspace_inspector_tabs=tabs;tabs.clip_tabs=true;tabs.size_flags_vertical=Control.SIZE_EXPAND_FILL;r[1].add_child(tabs)
    var prop_scroll=ScrollContainer.new();prop_scroll.name="屬性";tabs.add_child(prop_scroll)
    prop_scroll.horizontal_scroll_mode=ScrollContainer.SCROLL_MODE_DISABLED
    var props=inspector_title.get_parent();props.reparent(prop_scroll)
    props.size_flags_horizontal=Control.SIZE_EXPAND_FILL;inspector_title.custom_minimum_size.x=240
    for child in props.get_children():
        if child is Control:child.custom_minimum_size.x=minf(child.custom_minimum_size.x,240)
    var grid=inspector_fields.x.get_parent();grid.columns=2
    for key in inspector_fields:inspector_fields[key].custom_minimum_size.x=130
    keep_ratio.text="原生物件保持比例"
    object_preview.custom_minimum_size=Vector2(230,150)
    workspace_variant_choice=OptionButton.new();workspace_variant_choice.fit_to_longest_item=false;workspace_variant_choice.clip_text=true
    workspace_variant_choice.tooltip_text="同族保留原生尺寸／色彩／曲率差異；只選下一次放置款，不替換已放物件。"
    props.add_child(workspace_variant_choice);props.move_child(workspace_variant_choice,object_preview.get_index()+1);workspace_variant_choice.hide()
    workspace_variant_choice.item_selected.connect(workspace_choose_variant)
    var scene_col=VBoxContainer.new();scene_col.name="場景";tabs.add_child(scene_col)
    object_list.reparent(scene_col);object_list.size_flags_vertical=Control.SIZE_EXPAND_FILL
    object_list.custom_minimum_size=Vector2.ZERO
    workspace_button(scene_col,"聚焦選取",focus_object)
    workspace_button(scene_col,"顯示所有物件",show_all_objects)
    var forest_scroll=ScrollContainer.new();forest_scroll.name="整組設定";tabs.add_child(forest_scroll)
    forest_scroll.horizontal_scroll_mode=ScrollContainer.SCROLL_MODE_DISABLED
    forest_ui.reparent(forest_scroll);forest_ui.custom_minimum_size=Vector2.ZERO
    forest_ui.search.hide()
    for child in forest_ui.get_children():
        if child is Control:child.custom_minimum_size.x=0
        if child is HBoxContainer:
            var grid_row=GridContainer.new();grid_row.columns=2
            forest_ui.add_child(grid_row);forest_ui.move_child(grid_row,child.get_index())
            for button in child.get_children():
                button.reparent(grid_row)
                if button is Button:button.clip_text=true;button.size_flags_horizontal=Control.SIZE_EXPAND_FILL
            child.hide()
    map_tabs.tab_changed.connect(func(i):family_filter.visible=i!=forest_page_index;workspace_inspector_tabs.current_tab=2 if i==forest_page_index else 0)
    map_tabs.set_tab_hidden(forest_page_index,true)
    family_filter.clear();family_filter.add_item("全部系列");family_filter.add_item("基本物件");family_filter.add_item("森林系列")
    for family in data.library.families:
        if not str(family).contains("森林") and not str(family).to_lower().contains("forest") and str(family) not in ["積木","基本物件"]:family_filter.add_item(str(family))
    family_filter.item_selected.connect(func(i):
        if family_filter.get_item_text(i)=="森林系列" and workspace_catalogue_filter.get_selected_id()==3 and forest_ui.presets.is_empty() and pending_job.is_empty():forest_request_catalog()
        populate_library())
    var bottom=workspace_panel(workspace_root,Control.PRESET_BOTTOM_WIDE)
    bottom[0].offset_left=8;bottom[0].offset_right=-8;bottom[0].offset_top=-38;bottom[0].offset_bottom=-6
    workspace_status=workspace_label(bottom[1],"",12);workspace_status.clip_text=true
    workspace_tools=Window.new();workspace_tools.title="工具 / 交付";workspace_tools.size=Vector2i(620,490)
    workspace_tools.close_requested.connect(func():workspace_tools.hide());workspace_root.add_child(workspace_tools);workspace_tools.hide()
    var toolcol=VBoxContainer.new();toolcol.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
    toolcol.offset_left=20;toolcol.offset_top=20;toolcol.offset_right=-20;toolcol.offset_bottom=-20
    var toolbg=PanelContainer.new();toolbg.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT);toolbg.theme=theme
    workspace_tools.add_child(toolbg)
    var toolmargin=MarginContainer.new();toolbg.add_child(toolmargin)
    for side in ["left","right","top","bottom"]:toolmargin.add_theme_constant_override("margin_"+side,20)
    toolmargin.add_child(toolcol)
    workspace_label(toolcol,"工程與交付",20)
    workspace_label(toolcol,"來源讀取、編輯、角色預覽共用同一份工程。\n這一版不會自動啟動或更新遊戲。",14)
    workspace_button(toolcol,"匯出遊戲原生檔（保存到本版 Exports）",func():workspace_tools.hide();request_job("export","",{"output":workspace_write_root.path_join("Exports")}))
    workspace_button(toolcol,"紅隊出生點",func():add_marker("spawn","red"))
    workspace_button(toolcol,"藍隊出生點",func():add_marker("spawn","blue"))
    workspace_button(toolcol,"新增逐出口重生牆（3可視＋1不可視）",workspace_open_exit_setup)
    workspace_button(toolcol,"重生牆等待 / 開戰預覽（非遊戲驗證）",toggle_start_phase)
    workspace_button(toolcol,"原生讀取報告",show_map_report)
    workspace_label(toolcol,"舊版進階功能仍保留相容入口；不會與主工作區同時編輯。",12)
    workspace_button(toolcol,"進階相容工具（小地圖 / 原生功能 / 安裝）…",func():workspace_tools.hide();request_job("legacy"))
    workspace_make_exit_setup(theme)
    workspace_save=FileDialog.new();workspace_save.access=FileDialog.ACCESS_FILESYSTEM
    workspace_save.file_mode=FileDialog.FILE_MODE_SAVE_FILE;workspace_save.filters=PackedStringArray(["*.bfmap.json ; BF 地圖工程"])
    workspace_save.current_dir=save_root;workspace_save.current_file="新地圖.bfmap.json"
    workspace_save.canceled.connect(func():project_safety.pending_action=Callable())
    workspace_save.file_selected.connect(workspace_save_as);workspace_root.add_child(workspace_save)
    dialog.file_selected.disconnect(load_project);dialog.file_selected.connect(workspace_open)
    dialog.current_dir=save_root
    menu.hide();edit_panel.hide();forest_toolbar.hide()
    hud.hide();hud.get_parent().hide();hint.hide()
    # Main split is now the only visible editor chrome.
    workspace_root.move_to_front()
    group_tools.setup(self)
    editing_tools.setup(self)
    preview_states.setup(self)
    project_safety.setup(self)
    design_tools.setup(self)
    delivery_storage.setup(self)
    animation_viewer.setup(self)
    workbench.setup(self)
    productivity.setup(self)
    workspace_library_ready=true;populate_library()

func workspace_change_catalogue_filter(index):
    if index==3 and forest_ui.presets.is_empty() and pending_job.is_empty():forest_request_catalog()
    populate_library()

func populate_library():
    if not workspace_library_ready:return super.populate_library()
    if workspace_catalogue_filter.get_selected_id() in [4,5]:
        workspace_full_page=0;workspace_full_schedule();return
    workspace_full_dirty=false;workspace_full_token+=1
    workspace_full_category.hide();workspace_full_prev.hide();workspace_full_next.hide();workspace_full_info.hide()
    assets_list.clear();textures_list.clear()
    var family=family_filter.get_item_text(family_filter.selected)
    var query=query_field.text.to_lower()
    var presented_groups={}
    for i in range(data.templates.size()):
        var t=data.templates[i]
        if t.get("full_library",false):continue
        if t.get("source_prefab",t.kind) in ["native","spawn"] or t.get("catalogue_reviewed",false) or t.get("legacy_unreviewed",false):continue
        if t.get("legacy_unreviewed",false) or workspace_catalogue_filter.get_selected_id()==3:continue
        if not library_browser.accepts_slot(i):continue
        var f=str(t.get("family","積木"))
        var reviewed=t.get("catalogue_reviewed",false)
        if reviewed:
            var tier=str(t.get("tier","core"));var mode=workspace_catalogue_filter.get_selected_id()
            if mode==0 and tier not in ["core","core-variant"]:continue
            if mode==1 and tier in ["core","core-variant"]:continue
        elif workspace_catalogue_filter.get_selected_id()==1:continue
        var matches=family=="全部系列" or (family=="基本物件" and f in ["積木","基本物件"]) or (family=="森林系列" and (f.contains("森林") or f.to_lower().contains("forest"))) or family==f
        var text=f+" | "+str(t.name)
        if matches and (query=="" or (text+" "+str(t.get("keywords",""))).to_lower().contains(query)):
            if reviewed:
                var group=str(t.family_group);var count=data.library.get("catalogue_groups",{}).get(group,{}).get("asset_ids",[]).size()
                var shown=str(t.name)+("（"+str(count)+"變體）" if count>1 else "")
                var wanted=str(workspace_catalogue_selection.get(group,t.get("group_default_asset",t.asset_id)))
                if presented_groups.has(group):
                    if str(t.asset_id)==wanted:
                        var existing=int(presented_groups[group]);assets_list.set_item_text(existing,shown);assets_list.set_item_metadata(existing,i);assets_list.set_item_tooltip(existing,str(t.hint))
                    continue
                var index=assets_list.add_item(shown);presented_groups[group]=index;assets_list.set_item_metadata(index,i);assets_list.set_item_tooltip(index,str(t.hint))
            else:
                var index=assets_list.add_item(text);assets_list.set_item_metadata(index,i);assets_list.set_item_tooltip(index,str(t.get("hint",text)))
    if false and family in ["全部系列","基本物件"] and (query=="" or ("重生牆 出口 原生 四件 startingboundary").contains(query)):
        var index=assets_list.add_item("基本功能 | 逐出口重生牆（3可視＋1不可視）");assets_list.set_item_metadata(index,EXIT_ENTRY)
    if workspace_catalogue_filter.get_selected_id()==3 and family in ["全部系列","森林系列"]:
        for i in range(forest_ui.presets.size()):
            var preset=forest_ui.presets[i]
            if query!="" and not forest_ui.searchable_text(preset).contains(query):continue
            var index=assets_list.add_item("舊工坊／未覆審 | "+str(preset.get("label",preset.id)));assets_list.set_item_metadata(index,-i-1)
    workspace_sort_curated_items()
    library_browser.decorate()
    for t in data.library.textures:
        var f=str(t.family);var matches=family=="全部系列" or (family=="森林系列" and (f.contains("森林") or f.to_lower().contains("forest"))) or family==f
        var text=f+" | "+str(t.name)
        if matches and (query=="" or text.to_lower().contains(query)):
            var index=textures_list.add_item(text);textures_list.set_item_metadata(index,t.id)


func workspace_sort_key():
    if not is_instance_valid(workspace_volume_sort):return "source"
    return ["source","volume_asc","volume_desc"][workspace_volume_sort.selected]

func workspace_size_volume(dimensions):
    if not dimensions is Array or dimensions.size()!=3:return -1.0
    var volume=absf(float(dimensions[0])*float(dimensions[1])*float(dimensions[2]))
    return volume if is_finite(volume) else -1.0

func workspace_slot_volume(slot):
    if slot==EXIT_ENTRY:return -1.0
    if slot>=0 and slot<data.templates.size():return workspace_size_volume(data.templates[slot].get("size",[]))
    if slot<0:
        var index=-slot-1
        if index<forest_ui.presets.size():return workspace_size_volume(forest_ui.presets[index].get("size",[]))
    return -1.0

func workspace_sort_curated_items():
    if workspace_sort_key()=="source":return
    var rows=[]
    for i in range(assets_list.item_count):
        var slot=int(assets_list.get_item_metadata(i))
        rows.append({"text":assets_list.get_item_text(i),"slot":slot,"hint":assets_list.get_item_tooltip(i),"volume":workspace_slot_volume(slot),"original":i})
    var ascending=workspace_sort_key()=="volume_asc"
    rows.sort_custom(func(a,b):
        if a.volume<0 and b.volume>=0:return false
        if b.volume<0 and a.volume>=0:return true
        if a.volume==b.volume:return a.original<b.original
        return a.volume<b.volume if ascending else a.volume>b.volume)
    assets_list.clear()
    for row in rows:
        var item=assets_list.add_item(row.text);assets_list.set_item_metadata(item,row.slot);assets_list.set_item_tooltip(item,row.hint)

func select_slot(index):
    index=workspace_resolve_slot(index)
    selected_object=""
    if editing_tools.ready:editing_tools.ids=[];editing_tools.sync_list()
    preview_states.selection_key=""
    if is_instance_valid(workspace_root):inspector_fields.x.get_parent().hide();keep_ratio.hide()
    library_browser.selected_template(index)
    workspace_catalogue_requested=index
    if index==EXIT_ENTRY:
        inspector_title.text="逐出口原生重生牆：雙擊新增獨立四件組；不會合併成整圈。";return
    if index<0:
        var n=-index-1
        if n>=forest_ui.presets.size():return
        var id=str(forest_ui.presets[n].id)
        forest_ui.fill_choices()
        for i in range(forest_ui.filtered.size()):
            if str(forest_ui.filtered[i].id)==id:
                forest_session_active=true;forest_ui.select_preset(i);workspace_inspector_tabs.current_tab=2;return
        return
    workspace_catalogue_requested=index
    if index>=0 and index<data.templates.size() and data.templates[index].get("lazy",false):
        workspace_load_catalogue_asset(index);return
    super.select_slot(index)
    workspace_sync_variants(index)
    if is_instance_valid(workspace_inspector_tabs):workspace_inspector_tabs.current_tab=0

func workspace_sync_variants(index):
    if not is_instance_valid(workspace_variant_choice):return
    workspace_variant_choice.clear();workspace_variant_choice.hide()
    if index<0 or index>=data.templates.size():return
    var t=data.templates[index]
    if not t.get("catalogue_reviewed",false):return
    var group=str(t.family_group);var selected=0
    for i in range(data.templates.size()):
        var v=data.templates[i]
        if str(v.get("family_group",""))!=group:continue
        var at=workspace_variant_choice.item_count
        workspace_variant_choice.add_item(str(v.variant_label)+"｜"+str(v.name));workspace_variant_choice.set_item_metadata(at,i)
        if i==index:selected=at
    workspace_variant_choice.select(selected);workspace_variant_choice.visible=workspace_variant_choice.item_count>1

func workspace_choose_variant(at):
    var index=int(workspace_variant_choice.get_item_metadata(at));var t=data.templates[index]
    workspace_catalogue_selection[str(t.family_group)]=str(t.asset_id)
    query_field.text="";select_slot(index);populate_library()

func workspace_template_ready(index):
    index=workspace_resolve_slot(index)
    return index>=0 and index<data.templates.size() and not data.templates[index].get("lazy",false)

func workspace_load_catalogue_asset(index):
    if not pending_job.is_empty():toast("首次原生材質載入中，完成後再拖入場景。");return
    workspace_catalogue_pending=index
    var t=data.templates[index]
    inspector_title.text=str(t.name)+"｜載入原生模型與貼圖…"
    ghost.visible=false
    request_job("catalogue-asset","",{"asset_id":str(t.asset_id),"game_root":map_root.text.strip_edges()})

func template_in_project(template):
    if workspace_catalogue_bundles.has(str(template.get("asset_id",""))):return true
    return super.template_in_project(template)

func commit_placement():
    if candidate.is_empty() or validate_candidate(candidate)!="":return false
    var aid=str(candidate.get("asset_id",""))
    if workspace_catalogue_bundles.has(aid):
        var bundle=workspace_catalogue_bundles[aid]
        if not scene_data.has("map_assets"):scene_data.map_assets={}
        if not scene_data.has("map_textures"):scene_data.map_textures={}
        scene_data.map_assets[aid]=bundle.asset;scene_data.map_textures.merge(bundle.textures,true)
    return super.commit_placement()

func workspace_activate_asset(index):
    var slot=int(assets_list.get_item_metadata(index));select_slot(slot)
    if slot==EXIT_ENTRY:workspace_open_exit_setup()
    elif slot<0:forest_begin_placement()
    else:toast("已選素材；拖曳到中央場景放置。")

func workspace_content_stamp():
    var asset_keys=scene_data.get("map_assets",{}).keys();asset_keys.sort()
    var texture_keys=scene_data.get("map_textures",{}).keys();texture_keys.sort()
    return JSON.stringify([scene_data.get("title",""),scene_data.get("objects",[]),asset_keys,texture_keys,scene_data.get("native_features",[]),scene_data.get("editor_hotbar",[]),scene_data.get("editor_design",{})]).sha256_text()

func workspace_make_exit_setup(theme):
    workspace_exit=Window.new();workspace_exit.title="新增逐出口重生牆";workspace_exit.size=Vector2i(460,410)
    workspace_root.add_child(workspace_exit);workspace_exit.close_requested.connect(func():workspace_exit.hide());workspace_exit.hide()
    var bg=PanelContainer.new();bg.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT);bg.theme=theme;workspace_exit.add_child(bg)
    var margin=MarginContainer.new();bg.add_child(margin)
    for side in ["left","right","top","bottom"]:margin.add_theme_constant_override("margin_"+side,16)
    var col=VBoxContainer.new();col.add_theme_constant_override("separation",8);margin.add_child(col)
    workspace_label(col,"一個出口一組，獨立 3 可視＋1 不可視。",16)
    workspace_label(col,"座標為出口底部中心；不會合成整圈。",13)
    var grid=GridContainer.new();grid.columns=2;col.add_child(grid)
    for key in ["隊伍","方向","寬度","高度","X","Y（底部）","Z"]:
        workspace_label(grid,key)
        if key in ["隊伍","方向"]:
            var option=OptionButton.new();grid.add_child(option);option.size_flags_horizontal=Control.SIZE_EXPAND_FILL
            for text in (["紅隊","藍隊"] if key=="隊伍" else ["橫向 X（法線 Z）","縱向 Z（法線 X）"]):option.add_item(text)
            workspace_exit_fields[key]=option
        else:
            var spin=SpinBox.new();spin.min_value=-50000;spin.max_value=50000;spin.step=.1;spin.size_flags_horizontal=Control.SIZE_EXPAND_FILL;grid.add_child(spin)
            if key=="寬度":spin.min_value=10;spin.max_value=1000;spin.value=80
            if key=="高度":spin.min_value=34;spin.max_value=200;spin.value=42
            workspace_exit_fields[key]=spin
    workspace_exit_submit=workspace_button(col,"建立獨立四件組",func():
        var f=workspace_exit_fields
        workspace_create_exit({"snap_to_surface":false,"team":"red" if f["隊伍"].selected==0 else "blue","normal_axis":2 if f["方向"].selected==0 else 0,"width":f["寬度"].value,"height":f["高度"].value,"anchor":[f["X"].value,f["Y（底部）"].value,f["Z"].value]}))

func workspace_open_exit_setup():
    if not pending_job.is_empty():return
    workspace_tools.hide()
    var anchor=data.to_bf(view_center)
    for i in range(3):workspace_exit_fields[["X","Y（底部）","Z"][i]].value=anchor[i]
    workspace_exit.popup_centered()

func workspace_create_exit(config={}):
    if not pending_job.is_empty():return
    workspace_tools.hide();workspace_exit.hide()
    workspace_pending_scene={"before":scene_data.duplicate(true),"mapping_before":data.object_keys.duplicate(true),"history":history.duplicate(),"future":future.duplicate()}
    var params={"anchor":data.to_bf(view_center),"team":"red","width":80,"height":42,"normal_axis":2}
    params.merge(config,true)
    request_job("exit-wall-create","",params)

func bridge_result(action,result):
    if action in ["library-inspect","library-remember"]:workbench.onboarding.result(action,result);return
    if action=="catalogue-search":
        workspace_full_inflight=false;workspace_full_apply(result);return
    super.bridge_result(action,result)
    if action.begins_with("component-"):editing_tools.bridge_result(action,result)
    if action.begins_with("safety-"):project_safety.result(action,result)
    if action in ["design-tool","workshop-tool"]:design_tools.bridge_result(result)
    if action=="animation-inspect":animation_viewer.receive(result)
    if action.begins_with("delivery-") or action.begins_with("storage-"):delivery_storage.result(action,result)
    if action=="catalogue-asset":
        var index=workspace_catalogue_pending;workspace_catalogue_pending=-1
        var aid=str(result.asset_id);workspace_catalogue_bundles[aid]=result.bundle
        var kind="native:"+aid
        data.receive_packet({"definitions":{kind:result.definition},"textures":result.textures,"object_definitions":data.object_keys.duplicate()})
        if index>=0 and index<data.templates.size():data.templates[index]=data.runtime_defs[kind]
        if workspace_catalogue_requested==index:select_slot(index)
        elif workspace_catalogue_requested>=0 and workspace_catalogue_requested<data.templates.size() and data.templates[workspace_catalogue_requested].get("lazy",false):workspace_load_catalogue_asset(workspace_catalogue_requested)
        return
    if not workspace_library_ready:return
    if action=="forest-catalog":populate_library()
    if action=="prepare" and workspace_pending_open!="":
        workspace_save_path="" if workspace_path_is_baseline(workspace_pending_open) else workspace_pending_open;workspace_pending_open="";workspace_saved_stamp=workspace_content_stamp();workspace_fit()
    if action=="map-open":workspace_save_path="";workspace_saved_stamp=""
    if action=="legacy":workspace_saved_stamp=""
    if action=="exit-wall-create" and not workspace_pending_scene.is_empty():
        var op=workspace_pending_scene;history=op.history;future=[]
        history.append({"kind":"workspace_scene","before":op.before,"after":scene_data.duplicate(true),"mapping_before":op.mapping_before,"mapping_after":data.object_keys.duplicate(true)})
        workspace_pending_scene={}
        for o in scene_data.objects:
            if str(o.get("gate_group",""))==str(result.get("exit_wall_group","")):selected_object=str(o.id);break
        rebuild_object_list();show_inspector()

func bridge_error(action,message):
    if action in ["library-inspect","library-remember"]:workbench.onboarding.failed(message);return
    if action in ["design-tool","workshop-tool"]:design_tools.pending={}
    if action.begins_with("component-"):editing_tools.component_pending={}
    if action=="catalogue-search":
        workspace_full_inflight=false;workspace_full_info.text="全庫索引讀取失敗："+str(message)
    super.bridge_error(action,message)
    if action=="prepare":workspace_pending_open=""
    if action=="catalogue-asset":workspace_catalogue_pending=-1
    if action=="exit-wall-create":workspace_pending_scene={}

func workspace_restore_operation(op,forward):
    var h=history.duplicate();var f=future.duplicate();var centre=view_center;var span=view_span
    data.object_keys=op.mapping_after.duplicate(true) if forward else op.mapping_before.duplicate(true)
    replace_scene(op.after if forward else op.before)
    history=h;future=f;view_center=centre;view_span=span
    if op.has("batch_selection_before"):editing_tools.restore_ui(op,forward)
    rebuild_object_list();show_inspector()

func undo_action():
    if not history.is_empty() and history.back().kind=="workspace_scene":
        var op=history.pop_back();future.append(op);workspace_restore_operation(op,false);return
    super.undo_action()

func redo_action():
    if not future.is_empty() and future.back().kind=="workspace_scene":
        var op=future.pop_back();history.append(op);workspace_restore_operation(op,true);return
    super.redo_action()

func duplicate_object():
    if productivity.ready and productivity.locked(selected_object):toast("物件已鎖定；先解鎖再複製。");return
    if editing_tools.ready and editing_tools.ids.size()>1:editing_tools.duplicate_selection([10,0,10]);return
    var o=get_selected()
    if o!=null and o.get("runtime_role","")=="per_exit_start_boundary":
        workspace_open_exit_setup();toast("請建立另一個完整出口，不複製單一子件。");return
    super.duplicate_object()

func delete_object():
    if productivity.ready and productivity.locked(selected_object):toast("物件已鎖定；不刪除。");return
    if editing_tools.ready and editing_tools.ids.size()>1:editing_tools.delete_selection();return
    var o=get_selected()
    if o==null or o.get("runtime_role","")!="per_exit_start_boundary":return super.delete_object()
    var before=scene_data.duplicate(true);var gid=str(o.get("gate_group",""))
    var after=scene_data.duplicate(true)
    after.objects=after.objects.filter(func(member):return str(member.get("gate_group",""))!=gid)
    after.native_features=after.native_features.filter(func(feature):return str(feature.id)!=gid)
    after.start_barrier_profile.groups=after.start_barrier_profile.groups.filter(func(group):return str(group.id)!=gid)
    if after.start_barrier_profile.groups.is_empty():after.erase("start_barrier_profile")
    else:after.start_barrier_profile.components=after.start_barrier_profile.groups.size()*4
    var op={"kind":"workspace_scene","before":before,"after":after,"mapping_before":data.object_keys.duplicate(true),"mapping_after":data.object_keys.duplicate(true)}
    history.append(op);future.clear();workspace_restore_operation(op,true);selected_object="";show_inspector()
    toast("已整組刪除出口四件與控制器；可一次復原。")

func apply_properties():
    if productivity.ready and productivity.locked(selected_object):toast("物件已鎖定；先在場景解鎖。");return
    var o=get_selected()
    if o==null or o.get("runtime_role","")!="per_exit_start_boundary":return super.apply_properties()
    for key in ["x","y","z"]:
        if not str(inspector_fields[key].text).is_valid_float():toast("座標須為有限數值。");return
    var target=[float(inspector_fields.x.text),float(inspector_fields.y.text),float(inspector_fields.z.text)]
    for value in target:
        if not is_finite(value) or abs(value)>50000:toast("座標超出安全範圍。");return
    var delta=[]
    for j in range(3):delta.append(target[j]-float(o.position[j]))
    if delta.all(func(v):return abs(v)<.000001):return
    var before=scene_data.duplicate(true);var gid=str(o.get("gate_group",""))
    for member in scene_data.objects:
        if str(member.get("gate_group",""))!=gid:continue
        for j in range(3):member.position[j]=float(member.position[j])+delta[j]
        if objects.has(str(member.id)):objects[str(member.id)].position=data.bf(member.position)
    for feature in scene_data.get("native_features",[]):
        if str(feature.id)==gid:
            for j in range(3):feature.position[j]=float(feature.position[j])+delta[j]
    for group in scene_data.get("start_barrier_profile",{}).get("groups",[]):
        if str(group.id)==gid:
            for j in range(3):group.centre[j]=float(group.centre[j])+delta[j]
            group.base_y=float(group.base_y)+delta[1];group.top_y=float(group.top_y)+delta[1]
    history.append({"kind":"workspace_scene","before":before,"after":scene_data.duplicate(true),"mapping_before":data.object_keys.duplicate(true),"mapping_after":data.object_keys.duplicate(true)})
    future.clear();show_inspector();toast("已整組平移四件；可一次復原，沒有拆散或合併出口。")

func workspace_open(path):
    if workbench.practice_active():toast("請先返回原工程，再開啟其他工程。");return
    if project_safety.guard(workspace_open.bind(path)):return
    if not pending_job.is_empty():return
    if not backup_current():toast("恢復副本建立失敗，未開啟新工程。");return
    workspace_pending_open=path;request_job("prepare",path)

func workspace_new():
    if workbench.practice_active():toast("請先返回原工程，再新建其他工程。");return
    if project_safety.guard(workspace_new):return
    if not pending_job.is_empty():return
    if not backup_current():toast("恢復副本建立失敗，未新建工程。");return
    load_builtin("blank");workspace_save_path="";workspace_saved_stamp="";workspace_saved_history=-1;workspace_set_mode("2D");workspace_fit()

func workspace_path_is_baseline(path):
    var normalized=str(path).replace("\\","/").simplify_path().to_lower()
    var stable=workspace_write_root.get_base_dir().path_join("v1.0.0-alpha16").replace("\\","/").to_lower()
    return normalized==stable or normalized.begins_with(stable+"/")

func workspace_save_as(path):
    if not workbench.allowed_practice_save(path):return
    if not pending_job.is_empty():return
    if workspace_path_is_baseline(path):
        toast("Alpha16為保留基線；請另存到本版Projects，不可覆蓋舊版。");return
    var normalized=path.replace("\\","/").simplify_path()
    var boundary=workspace_write_root.path_join("Projects").replace("\\","/")
    if not normalized.to_lower().begins_with(boundary.to_lower()+"/"):
        toast("社群候選：請儲存至本版資料目錄的 Projects 子目錄。");return
    if project_safety.save_verified(path):workspace_save_serial+=1;workspace_save_path=path;workspace_saved_history=history.size();workspace_saved_stamp=workspace_content_stamp();toast("已儲存："+path);project_safety.after_saved()
    else:toast("儲存失敗；目前工程仍保留。")

func workspace_save_project():
    if productivity.ready and not productivity.can_save():return
    if workspace_save_path=="":workspace_save.popup_centered_ratio(.7)
    else:workspace_save_as(workspace_save_path)

func save_project():
    workspace_save_project()

func workspace_set_mode(mode):
    if not pending_job.is_empty():return
    if forest_placing:forest_cancel_placement()
    workspace_mode=mode;edit_mode=mode!="角色";overview=edit_mode;overview_top=mode=="2D"
    paused=edit_mode;menu.visible=false;edit_panel.visible=false;building=false;ghost.visible=false
    Input.mouse_mode=Input.MOUSE_MODE_VISIBLE if edit_mode or testing else Input.MOUSE_MODE_CAPTURED
    rebuild_object_list();show_inspector();update_camera()

func workspace_fit():
    var floor_obj=null
    for o in scene_data.get("objects",[]):
        if str(o.id)=="floor":floor_obj=o;break
    if floor_obj!=null:
        view_center=data.bf(floor_obj.position)
        # Compensate for sidebars, not the whole native window width.
        var width=get_viewport().get_visible_rect().size.x
        var height=get_viewport().get_visible_rect().size.y
        var visible_ratio=maxf(.2,(width-610)/maxf(1,height))
        view_span=maxf(float(floor_obj.size[2])*SCALE*1.2,float(floor_obj.size[0])*SCALE*1.2/visible_ratio)
    update_camera()

func set_menu(_open):
    if not is_instance_valid(workspace_root):return super.set_menu(_open)
    if not pending_job.is_empty():return
    if forest_placing:
        menu.hide();edit_panel.hide();edit_mode=true;paused=true;overview=true
        Input.mouse_mode=Input.MOUSE_MODE_VISIBLE
        return
    workspace_set_mode("2D" if workspace_mode=="角色" else workspace_mode)

func toggle_editor():
    workspace_set_mode("3D" if workspace_mode=="角色" else "角色")

func update_preview_at(screen,force):
    var old=building
    if force:building=true
    super.update_preview_at(screen,force)
    building=old

func show_inspector():
    super.show_inspector()
    if not is_instance_valid(workspace_root):return
    var selected=get_selected()!=null
    if selected:preview_states.show_scene_object(get_selected())
    inspector_fields.x.get_parent().visible=selected
    keep_ratio.visible=selected
    var gate=selected and get_selected().get("runtime_role","")=="per_exit_start_boundary"
    for key in inspector_fields:inspector_fields[key].editable=not gate or key in ["x","y","z"]
    if gate:inspector_title.text=str(get_selected().get("gate_group",""))+"｜四件整組平移；尺寸與方向由出口型參數建立"
    for child in inspector_title.get_parent().get_children():
        if child is Button and child.text.begins_with("立即套用屬性"):child.visible=selected

func forest_open_panel():
    if not pending_job.is_empty():return
    workspace_set_mode("2D")
    forest_session_active=true;map_tabs.current_tab=0;family_filter.select(2);family_filter.item_selected.emit(2)
    workspace_inspector_tabs.current_tab=2
    if forest_ui.presets.is_empty():forest_request_catalog()

func finish_whole_map():
    current=0;refresh_slot();workspace_set_mode("2D");workspace_fit()
    workspace_source.hide();toast("已讀入原生地圖；請先檢查來源讀取報告。")

func finish_map_import():
    workspace_source.hide();workspace_set_mode("3D")
    toast("素材已加入共用物件庫；請從庫拖曳到場景放置。")

func _input(event):
    if not is_instance_valid(workspace_root):return
    if is_instance_valid(design_tools.measure_refs.root) and not design_tools.measure_refs.drag.is_empty() and design_tools.measure_refs.handle(event):get_viewport().set_input_as_handled();return
    if editing_tools.ready and not editing_tools.group_drag.is_empty() and editing_tools.group_input(event):get_viewport().set_input_as_handled();return
    if event is InputEventKey and editing_tools.ready and editing_tools.group_input(event):get_viewport().set_input_as_handled();return
    if productivity.handle_key(event):get_viewport().set_input_as_handled();return
    if event is InputEventKey and event.pressed and not event.echo:
        var focus=get_viewport().gui_get_focus_owner()
        if is_instance_valid(focus) and (focus is LineEdit or focus is TextEdit):return
        var key=event.physical_keycode if event.physical_keycode else event.keycode
        if event.ctrl_pressed and key==KEY_S:workspace_save_project();get_viewport().set_input_as_handled()
        elif event.ctrl_pressed and key==KEY_O:dialog.popup_centered_ratio(.75);get_viewport().set_input_as_handled()
        elif key==KEY_ESCAPE:workspace_set_mode("3D" if workspace_mode=="角色" else workspace_mode);get_viewport().set_input_as_handled()

func _process(dt):
    super._process(dt)
    library_browser.tick(dt)
    group_tools.refresh()
    design_tools.measure_refs.tick()
    editing_tools.tick()
    preview_states.tick(dt)
    project_safety.tick(dt)
    design_tools.tick()
    delivery_storage.tick(dt)
    animation_viewer.tick(dt)
    workbench.tick(dt)
    if not is_instance_valid(workspace_root):return
    edit_panel.hide();menu.hide();forest_toolbar.hide();hud.hide();hud.get_parent().hide();hint.hide()
    var ui=menu.get_parent().get_parent()
    for name in ["GameControls","GameHotbar"]:
        var node=ui.find_child(name,true,false)
        if node!=null:node.hide()
    workspace_left.visible=workspace_mode!="角色";workspace_right.visible=workspace_mode!="角色"
    if workspace_full_dirty and not workspace_full_inflight and pending_job.is_empty():
        workspace_full_delay-=dt
        if workspace_full_delay<=0 and workspace_catalogue_filter.get_selected_id() in [4,5]:
            workspace_full_dirty=false;workspace_full_inflight=true
            var family=family_filter.get_item_text(family_filter.selected)
            request_job("catalogue-search","",{"query":query_field.text,"family":family,"category":workspace_full_category.get_item_text(workspace_full_category.selected),"page":workspace_full_page,"limit":60,"sort":workspace_sort_key(),"request_token":workspace_full_token,"asset_ids":library_browser.filter_ids(),"personal_order":library_browser.scope_id()=="recent","collection_mode":workspace_catalogue_filter.get_selected_id()==5,"personal_templates":library_browser.template_rows() if workspace_catalogue_filter.get_selected_id()==5 else [],"exclude_asset_ids":library_browser.query_options().exclude_asset_ids})
    var busy=not pending_job.is_empty()
    if is_instance_valid(workspace_full_prev):
        workspace_full_prev.disabled=busy or workspace_full_page<=0
        workspace_full_next.disabled=busy or workspace_full_page>=workspace_full_pages-1
    for b in workspace_buttons:b.disabled=busy
    var status=("處理中："+str(pending_job.get("action","")) if busy else workspace_mode+"  |  "+str(scene_data.get("objects",[]).size())+" 個物件")+"  ·  "+notice
    if status!=workspace_last_status:workspace_status.text=status;workspace_last_status=status
    workspace_tick+=dt
    if workspace_tick>=.3:
        workspace_tick=0;workspace_dirty=workspace_content_stamp()!=workspace_saved_stamp
    workspace_title.text=str(scene_data.get("title","未命名工程"))+("  ● 未儲存" if workspace_dirty else "  已儲存")
    productivity.tick()

func workspace_check(name,ok):
    workspace_check_rows.append({"name":name,"ok":bool(ok)})
    print("ALPHA15_CHECK "+name+" "+str(ok))

func workspace_tests():
    testing=true
    workspace_catalogue_filter.select(0);workspace_full_dirty=false;populate_library()
    get_tree().create_timer(240).timeout.connect(func():print("ALPHA15_TEST_TIMEOUT");get_tree().quit(3))
    await wait_frames(4)
    workspace_check("single_workspace",get_tree().get_nodes_in_group("unused").size()==0 and home_job.is_empty() and not menu.visible and not edit_panel.visible)
    workspace_check("shared_library",assets_list.get_parent()==map_tabs and textures_list.get_parent()==map_tabs and map_tabs.get_tab_count()==3)
    var library_id=assets_list.get_instance_id();var initial=scene_data.objects.size()
    workspace_set_mode("3D");workspace_check("same_library_3d",assets_list.get_instance_id()==library_id and edit_mode and not overview_top)
    workspace_set_mode("2D");workspace_check("same_library_2d",assets_list.get_instance_id()==library_id and overview_top)
    select_slot(0)
    update_preview_at(get_viewport().get_visible_rect().size/2,true)
    workspace_check("drag_preview_with_build_off",not building and not candidate.is_empty() and placement_valid)
    workspace_check("drag_drop_commit",commit_placement() and scene_data.objects.size()==initial+1)
    undo_action();workspace_check("drag_drop_undo",scene_data.objects.size()==initial)
    query_field.text="斜坡";populate_library();workspace_check("library_search",assets_list.item_count>0 and assets_list.item_count<data.templates.size())
    query_field.text="";populate_library()
    add_marker("spawn","red");workspace_check("add",scene_data.objects.size()==initial+1)
    undo_action();workspace_check("undo",scene_data.objects.size()==initial)
    redo_action();workspace_check("redo",scene_data.objects.size()==initial+1)
    var path=save_root.path_join("alpha15-ui-roundtrip.bfmap.json")
    workspace_save_as(path);var saved=JSON.parse_string(FileAccess.get_file_as_string(path))
    workspace_check("save_json",saved is Dictionary and saved.objects.size()==initial+1)
    var expected=scene_data.objects.duplicate(true)
    replace_scene(saved)
    var same=scene_data.objects.size()==expected.size()
    for i in range(expected.size()):
        var a=expected[i];var b=scene_data.objects[i]
        same=same and str(a.id)==str(b.id) and str(a.prefab)==str(b.prefab)
        for key in ["position","size"]:
            for axis in range(3):same=same and is_equal_approx(float(a[key][axis]),float(b[key][axis]))
        same=same and is_equal_approx(float(a.get("rotation",0)),float(b.get("rotation",0)))
    workspace_check("reopen_preserves_objects",same)
    workspace_set_mode("角色");workspace_check("walk_shared_scene",scene_data.objects.size()==initial+1 and not edit_mode)
    workspace_set_mode("2D");workspace_fit();workspace_check("exit_walk_keeps_scene",scene_data.objects.size()==initial+1 and edit_mode)
    workspace_check("helper_external",FileAccess.file_exists(helper_path()) and not FileAccess.file_exists("res://backend/BFMapBridge.exe"))
    workspace_check("portable_profile",ProjectSettings.globalize_path("user://").replace("\\","/").to_lower().begins_with(workspace_write_root.replace("\\","/").to_lower()+"/"))
    await wait_frames(4)
    var controls_ok=true
    for panel in [workspace_left,workspace_right]:
        var rect=panel.get_global_rect();controls_ok=controls_ok and rect.size.x>=260 and rect.size.y>=350 and rect.end.y<=get_viewport().get_visible_rect().size.y
    workspace_check("sidebar_layout",controls_ok)
    workspace_check("drawers_closed_at_start",not workspace_source.visible and not workspace_tools.visible and not workspace_save.visible)
    for arg in args:
        if arg.begins_with("--alpha15-project-test="):
            var native_path=arg.trim_prefix("--alpha15-project-test=")
            var source=JSON.parse_string(FileAccess.get_file_as_string(native_path))
            request_job("prepare",native_path);await wait_job()
            workspace_check("waterstation_prepare",scene_data.objects.size()==source.objects.size() and scene_data.has("map_assets"))
            workspace_check("waterstation_library",data.runtime_defs.size()>0)
            workspace_set_mode("3D");workspace_fit()
            if DisplayServer.get_name()!="headless":
                await wait_frames(8)
                await RenderingServer.frame_post_draw
                get_viewport().get_texture().get_image().save_png(workspace_write_root.path_join("Verification/ALPHA15-NATIVE-SOURCE.png"))
    forest_request_catalog();await wait_job()
    workspace_check("forest_catalog",forest_ui.presets.size()==52)
    workspace_catalogue_filter.select(3);workspace_change_catalogue_filter(3)
    family_filter.select(2);family_filter.item_selected.emit(2)
    await wait_frames(3)
    workspace_check("one_forest_catalogue",map_tabs.is_tab_hidden(forest_page_index) and assets_list.item_count>0 and family_filter.get_item_text(2)=="森林系列")
    var recipes=0
    for i in range(assets_list.item_count):
        if int(assets_list.get_item_metadata(i))<0:recipes+=1
    workspace_check("forest_recipes_in_shared_list",recipes==52)
    workspace_check("forest_settings_separate",forest_ui.get_parent().name=="整組設定" and forest_ui.choices.get_parent().name=="森林系列")
    workspace_check("forest_sidebar_not_overflow",get_viewport().get_visible_rect().encloses(workspace_left.get_global_rect()) and workspace_left.get_global_rect().size.x<=get_viewport().get_visible_rect().size.x*.3)
    forest_ui.select_preset(0)
    forest_request_preview(forest_ui.configuration())
    for i in range(3600):
        if forest_preview_job.is_empty() and forest_preview_key==forest_config_key(forest_ui.configuration()):break
        await get_tree().process_frame
    workspace_check("forest_native_preview",forest_preview_key==forest_config_key(forest_ui.configuration()))
    workspace_check("forest_enter_placement",forest_begin_placement() and forest_placing)
    workspace_check("forest_placement_stays_in_editor",forest_placing and edit_mode and overview)
    forest_cancel_placement();workspace_check("forest_cancel",not forest_placing)
    workspace_catalogue_filter.select(0);workspace_change_catalogue_filter(0)
    map_tabs.current_tab=0
    family_filter.select(1);family_filter.item_selected.emit(1)
    var before_wall=scene_data.objects.size();workspace_create_exit();await wait_job()
    workspace_check("default_exit_four",scene_data.objects.size()==before_wall+4 and start_barrier_ids.size()==4)
    var before_move=scene_data.duplicate(true);var gate=get_selected()
    workspace_check("gate_selected",gate!=null and gate.get("runtime_role","")=="per_exit_start_boundary")
    if gate!=null:
        inspector_fields.x.text=str(float(gate.position[0])+13);apply_properties()
        var shifted=0
        for member in scene_data.objects:
            for old in before_move.objects:
                if member.id==old.id and member.get("runtime_role","")=="per_exit_start_boundary" and is_equal_approx(float(member.position[0]),float(old.position[0])+13):shifted+=1
        workspace_check("gate_move_all_four",shifted==4)
        undo_action();workspace_check("gate_move_undo",JSON.stringify(scene_data.objects)==JSON.stringify(before_move.objects))
        redo_action();workspace_check("gate_move_redo",history.back().kind=="workspace_scene")
        undo_action();undo_action();workspace_check("gate_create_undo",scene_data.objects.size()==before_wall)
        redo_action();workspace_check("gate_create_redo",scene_data.objects.size()==before_wall+4)
    workspace_check("exit_setup_parameters",workspace_exit_fields.size()==7 and workspace_exit_fields["隊伍"].item_count==2 and workspace_exit_fields["方向"].item_count==2)
    var gate_id=selected_object
    delete_object();workspace_check("gate_delete_all_four",scene_data.objects.size()==before_wall and not scene_data.has("start_barrier_profile"))
    undo_action();workspace_check("gate_delete_undo",scene_data.objects.size()==before_wall+4 and scene_data.native_features.size()==1)
    selected_object=gate_id
    workspace_open_exit_setup()
    var ef=workspace_exit_fields;ef["隊伍"].select(1);ef["方向"].select(1)
    ef["寬度"].value=96;ef["高度"].value=50;ef["X"].value=100;ef["Y（底部）"].value=88;ef["Z"].value=30
    workspace_exit_submit.pressed.emit();await wait_job()
    var new_gate=scene_data.start_barrier_profile.groups.back()
    workspace_check("exit_explicit_parameters",new_gate.team=="blue" and new_gate.normal_axis==0 and is_equal_approx(float(new_gate.base_y),88) and is_equal_approx(float(new_gate.width),96))
    workspace_check("second_exit_independent",scene_data.start_barrier_profile.groups.size()==2 and scene_data.objects.size()==before_wall+8)
    workspace_check("exit_dialog_closed",not workspace_exit.visible)
    if scene_data.get("start_barrier_profile",{}).get("groups",[]).size()==2:
        undo_action();workspace_check("second_exit_undo",scene_data.get("start_barrier_profile",{}).get("groups",[]).size()==1 and scene_data.objects.size()==before_wall+4)
    else:workspace_check("second_exit_undo",false)
    var saved_stamp=workspace_content_stamp();workspace_saved_stamp=saved_stamp
    add_marker("spawn","blue");workspace_check("dirty_content_not_history_count",workspace_content_stamp()!=saved_stamp)
    undo_action();workspace_check("saved_state_return",workspace_content_stamp()==saved_stamp)
    if DisplayServer.get_name()!="headless":
        await RenderingServer.frame_post_draw
        get_viewport().get_texture().get_image().save_png(workspace_write_root.path_join("Verification/ALPHA15-WORKSPACE.png"))
    var result={"checks":workspace_check_rows,"user_data":ProjectSettings.globalize_path("user://"),"library_count":assets_list.item_count,"scene_count":scene_data.objects.size()}
    atomic_write(workspace_write_root.path_join("Verification/UI-TEST.json"),result)
    var ok=true
    for row in workspace_check_rows:ok=ok and row.ok
    print("ALPHA15_RESULT "+str(ok));get_tree().quit(0 if ok else 2)

func workspace_full_schedule():
    workspace_full_token+=1;workspace_full_dirty=true;workspace_full_delay=.2
    workspace_full_category.show();workspace_full_prev.show();workspace_full_next.show();workspace_full_info.show()

func workspace_full_apply(result):
    if workspace_catalogue_filter.get_selected_id() not in [4,5] or int(result.get("request_token",-1))!=workspace_full_token:return
    workspace_full_rows=result.templates;workspace_full_page=int(result.page);workspace_full_pages=int(result.pages)
    assets_list.clear();textures_list.clear()
    for i in range(workspace_full_rows.size()):
        var t=workspace_full_rows[i]
        var needs_source=not t.available and not workspace_catalogue_bundles.has(str(t.asset_id))
        var n=assets_list.add_item(str(t.name)+( " [需補讀來源]" if needs_source else ""))
        assets_list.set_item_metadata(n,FULL_SLOT_BASE+i);assets_list.set_item_tooltip(n,str(t.hint))
    workspace_full_info.text="共 "+str(int(result.total))+" 筆｜第 "+str(workspace_full_page+1)+" / "+str(workspace_full_pages)+" 頁｜每頁60"
    for family in result.families:
        var exists=false
        for j in range(family_filter.item_count):
            if family_filter.get_item_text(j)==str(family):exists=true;break
        if not exists:family_filter.add_item(str(family))
    if workspace_full_category.item_count==1:
        for category in result.categories:workspace_full_category.add_item(str(category))
    library_browser.decorate()
    library_browser.after_catalogue()

func workspace_resolve_slot(index):
    if index<FULL_SLOT_BASE:return index
    var at=index-FULL_SLOT_BASE
    if at<0 or at>=workspace_full_rows.size():return -1
    var row=workspace_full_rows[at]
    if row.get("slot_hint",0)==EXIT_ENTRY:return EXIT_ENTRY
    for i in range(data.templates.size()):
        if str(data.templates[i].kind)==str(row.kind):return i
    data.templates.append(row.duplicate(true));return data.templates.size()-1

func rebuild_object_list():
    super.rebuild_object_list()
    if productivity.ready:productivity.filter_outline()
    if editing_tools.ready:editing_tools.sync_list()

func select_at(screen):
    if productivity.ready and Input.is_key_pressed(KEY_ALT):productivity.cycle_at(screen);return
    var previous=editing_tools.ids.duplicate()
    super.select_at(screen)
    if not editing_tools.ready:return
    if Input.is_key_pressed(KEY_CTRL):
        if previous.has(selected_object):previous.erase(selected_object)
        elif selected_object!="" and selected_object!="floor":previous.append(selected_object)
        editing_tools.set_selection(previous,selected_object)
    else:editing_tools.set_selection([selected_object],selected_object)

func edit_snap_step():
    return editing_tools.grid.value*SCALE if editing_tools.ready else .5

func hide_object():
    var id=selected_object;var newly_hidden=objects.has(id) and not hidden_objects.has(id)
    super.hide_object()
    if newly_hidden and hidden_objects.has(id):tutorial_hide_serial+=1;tutorial_last_hidden=id

func request_job(action,path="",parameters={}):
    if workbench.practice_active() and action in ["legacy","prepare","map-open","safety-recover","install","uninstall"]:
        toast("獨立教學不更換工程或安裝遊戲內容；請先返回原工程。");return
    super.request_job(action,path,parameters)

func quit_sandbox():
    if workbench.practice_active():
        workbench.return_to_original();return
    if project_safety.host!=null and project_safety.guard(quit_sandbox):return
    # Flush the latest view before the base close path quits the scene tree.
    if is_instance_valid(library_browser):library_browser.capture_view_now()
    super.quit_sandbox()

func show_object_preview(definition,detail):
    super.show_object_preview(definition,detail)
    preview_states.show_definition(definition)

func backup_current():
    if project_safety.host!=null:return project_safety.sync_job("safety-snapshot",{"document":workspace_save_path if workspace_save_path!="" else "unsaved"}).get("ok",false)
    return false

func save_to(path):
    # Internal job snapshots also use temp+reopen+atomic rename; never truncate a good file.
    var absolute=ProjectSettings.globalize_path(path)
    var folder=absolute.get_base_dir();DirAccess.make_dir_recursive_absolute(folder)
    var temp=absolute+".pending"
    if not super.save_to(temp):return false
    var raw=FileAccess.get_file_as_string(temp)
    if validate_scene(JSON.parse_string(raw))!="":DirAccess.remove_absolute(temp);return false
    var status=DirAccess.rename_absolute(temp,absolute)
    if status!=OK:return false
    return FileAccess.get_file_as_string(absolute)==raw

func commit_local_edit(before,after):
    if productivity.ready and productivity.locked(str(before.id)):toast("物件已鎖定；未套用修改。");return false
    return super.commit_local_edit(before,after)

func editing_locked(id):return productivity.ready and productivity.locked(id)

func workspace_select_catalogue(id):
    for i in range(workspace_catalogue_filter.item_count):
        if workspace_catalogue_filter.get_item_id(i)==id:workspace_catalogue_filter.select(i);return
    workspace_catalogue_filter.select(2)

func _unhandled_input(event):
    if is_instance_valid(design_tools.measure_refs.root) and design_tools.measure_refs.handle(event):get_viewport().set_input_as_handled();return
    if editing_tools.ready and editing_tools.group_input(event):get_viewport().set_input_as_handled();return
    super._unhandled_input(event)
