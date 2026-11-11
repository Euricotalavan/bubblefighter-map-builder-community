extends Control
# Each mission checks a change in the editor. Text, visits and old reports are never completion events.
var host
var active=false
var index=0
var outcomes={}
var snapshot={}
var finished_summary=""
var ended=false
var target:Control
var card:PanelContainer
var title:Label
var instructions:Label
var setup_button:Button
var status:Label
var next_button:Button
var back_button:Button
var hint_button:Button
var detail:Label
var progress:ProgressBar
var layout_box:VBoxContainer
var portal:ReferenceRect
var target_area=Rect2()
var drag_targets:Array[Rect2]=[]
var stage_key=""
var show_hint=false
var last_asset=""
var cache_buttons={}
var last_target=0
var elapsed=0.0
var steps=[
    {"title":"在全庫找到一件掩體","target":"library","why":"先找得到物件，才有東西能放。試搜「掩體」，也可以搜系列名或原始 ID。沒有結果時，縮短搜尋詞並把系列改成全部。"},
    {"title":"建立自己的用途分類","target":"categories","why":"把剛找到的物件收進一個新類別，例如「中路掩體」。分類只整理索引，不會複製模型。一件物件可以收進多類。"},
    {"title":"放出兩件可編輯積木","target":"library","why":"用兩件普通積木搭一段掩體，稍後會把它們當一組搬動。出生點、參照角色和受控機關不算。"},
    {"title":"一起移動，不拆散隊形","target":"multi","why":"群組拖曳會固定目前選取，移動時保持相對位置。Esc 可取消正在進行的拖曳；完成的整組移動只需復原一次。"},
    {"title":"找回被隱藏的物件","target":"show","why":"隱藏是編輯視圖操作，不是刪除。先真的藏一件，再用『全部顯示』快捷鍵找回來。"},
    {"title":"做一組出口重生牆","target":"group","why":"每個出口獨立三件可視加一件不可視。這裡要學的是從任一子件搬動整組，不是用一般多選拆開改。"},
    {"title":"把量測點放到要量的位置","target":"measure","why":"藍色拉比只是尺標：不碰撞、不匯出。選中它後可以拖動，也可以只改一軸，保留另外兩個座標。"},
    {"title":"量出路程，讀懂無敵估算","target":"design","why":"用兩個不同位置比較路程和無敵時間。配裝是 1304 普通規則的定速估算，不是從靜止起跑或伺服器實測。"},
    {"title":"另存練習並預檢","target":"delivery","why":"用好辨認的新檔名另存練習，再檢查這份工程。正式交付時，『建立可編輯服主交接ZIP』才會另做交接包；教學不會安裝地圖。"}
]
func setup(h):
    host=h;set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT);mouse_filter=Control.MOUSE_FILTER_IGNORE;z_index=100;hide()
    card=PanelContainer.new();card.name="TutorialCard";card.mouse_filter=Control.MOUSE_FILTER_STOP;add_child(card)
    var style=StyleBoxFlat.new();style.bg_color=Color("#162738");style.border_color=Color("#6fc8da");style.set_border_width_all(1);style.set_corner_radius_all(7)
    style.content_margin_left=12;style.content_margin_right=12;style.content_margin_top=9;style.content_margin_bottom=8;card.add_theme_stylebox_override("panel",style)
    layout_box=VBoxContainer.new();card.add_child(layout_box)
    title=make_label(17,Color("#f8f5e8"));progress=ProgressBar.new();progress.max_value=steps.size();progress.show_percentage=false;progress.custom_minimum_size.y=4;progress.mouse_filter=Control.MOUSE_FILTER_IGNORE;layout_box.add_child(progress)
    instructions=make_label(15,Color.WHITE);status=make_label(13,Color("#a1e2e9"));detail=make_label(13,Color("#d5dce2"));detail.hide()
    var row=HFlowContainer.new();layout_box.add_child(row)
    back_button=button(row,"上一步",back);next_button=button(row,"下一步",advance);hint_button=button(row,"卡住了？",toggle_hint);button(row,"略過",skip);button(row,"暫停",stop)
    setup_button=button(row,"如何導入原生庫？",func():host.workbench.onboarding.open());setup_button.hide()
    portal=ReferenceRect.new();portal.editor_only=false;portal.border_color=Color("#ffd563");portal.border_width=3;portal.mouse_filter=Control.MOUSE_FILTER_IGNORE;portal.hide();add_child(portal)
func make_label(px,col):
    var l=Label.new();l.add_theme_font_size_override("font_size",px);l.add_theme_color_override("font_color",col);l.autowrap_mode=TextServer.AUTOWRAP_WORD_SMART;l.mouse_filter=Control.MOUSE_FILTER_IGNORE;layout_box.add_child(l);return l
func button(row,t,fn):
    var b=Button.new();b.text=t;row.add_child(b);b.pressed.connect(fn);return b
func start():
    active=true;ended=false;index=0;outcomes={};snapshot={};finished_summary="";last_asset="";cache_buttons.clear();show();enter_step()
func resume_guide():
    if ended or snapshot.is_empty():start();return
    active=true;show();stage_key="";tick()
func stop():
    active=false;hide();target=null;target_area=Rect2()
    if is_instance_valid(portal):
        portal.hide()
        if portal.get_parent()!=self:portal.reparent(self,false)
    finished_summary=summary_text();queue_redraw()
func summary_text():
    var ok=0;var missed=[];var unvisited=[]
    for i in range(steps.size()):
        if outcomes.get(i,"")=="已操作":ok+=1
        elif outcomes.has(i):missed.append(steps[i].title)
        else:unvisited.append(steps[i].title)
    var s=("練習結算：" if ended else "進度：")+"已操作 %d / %d"%[ok,steps.size()]
    if not missed.is_empty():s+="\n略過（不算通過）："+"、".join(missed)
    if not unvisited.is_empty():s+="\n未完成："+"、".join(unvisited)
    return s
func back():
    if not active or index<=0:return
    index-=1;enter_step()
func skip():
    if not active:return
    if outcomes.get(index,"")!="已操作":outcomes[index]="略過（未完成）"
    move_next()
func advance():
    if not active or not completed():return
    outcomes[index]="已操作";move_next()
func move_next():
    if index==steps.size()-1:
        ended=true;stop();host.toast(finished_summary);return
    index+=1;enter_step()
func toggle_hint():
    show_hint=not show_hint;detail.visible=show_hint;hint_button.text="收起提示" if show_hint else "卡住了？";tick()
func object_ids():
    var r={}
    for o in host.scene_data.get("objects",[]):r[str(o.id)]=true
    return r
func ordinary(o):
    return str(o.id)!="floor" and str(o.get("prefab","")) not in ["native","spawn","reference",""] and str(o.get("runtime_role",""))==""
func new_pieces():
    var r=[]
    for o in host.scene_data.get("objects",[]):
        if ordinary(o) and not snapshot.ids.has(str(o.id)):r.append(o.id)
    return r
func category_ids():
    var r={}
    for g in host.library_browser.categories_model.groups:r[g.id]=true
    return r
func gate_ids():
    var r={}
    for g in host.scene_data.get("start_barrier_profile",{}).get("groups",[]):r[str(g.id)]=true
    return r
func new_gates():
    var r=[]
    for g in host.scene_data.get("start_barrier_profile",{}).get("groups",[]):
        var gid=str(g.id)
        if snapshot.gates.has(gid) or g.get("bindings",[]).size()!=4:continue
        var ids={}
        for o in host.scene_data.objects:
            if str(o.get("runtime_role",""))=="per_exit_start_boundary" and str(o.get("gate_group",""))==gid and str(o.id) in g.bindings:ids[str(o.id)]=true
        if ids.size()==4:r.append(gid)
    return r
func enter_step():
    var l=host.library_browser;var d=host.design_tools;var m=d.measure_refs
    snapshot={"selected":l.native_pick_serial,"cats":category_ids(),"ids":object_ids(),"gates":gate_ids(),"asset":(last_asset if last_asset!="" else l.current_id),"drag":host.editing_tools.group_drag_commits,"restored":host.productivity.shortcuts.restore_hidden_serial,"hide":host.tutorial_hide_serial,"group":host.group_tools.apply_count,"npoints":d.points.size(),"moved":m.move_serial,"design":d.completed_actions,"preset":d.preset_apply_count,"save":host.workspace_save_serial,"preflight":host.delivery_storage.preflight_success_serial}
    stage_key="";last_target=0;show_hint=false;detail.hide();hint_button.text="卡住了？";detail.text=steps[index].why
    title.text="建圖練習  %02d / %02d  ·  %s"%[index+1,steps.size(),steps[index].title];back_button.disabled=index==0;next_button.text="看結算" if index==steps.size()-1 else "下一步"
    progress.value=index;reveal();tick()
func reveal():
    host.productivity.left_on=true;host.productivity.right_on=true
func category_ok():
    if str(snapshot.asset)=="" and host.library_browser.current_id!="":snapshot.asset=host.library_browser.current_id
    for g in host.library_browser.categories_model.groups:
        if not snapshot.cats.has(g.id) and str(snapshot.asset)!="" and g.members.has(snapshot.asset):return true
    return false
func route_ok():
    var d=host.design_tools;var report=d.last_result.get("report",{})
    if d.last_completed_tool!="route" or d.completed_actions<=snapshot.design or d.preset_apply_count<=snapshot.preset or d.last_completed_preset_serial!=d.preset_apply_count or not report is Dictionary:return false
    var sl=d.last_loadout
    if not report.get("assumed_speed") is float and not report.get("assumed_speed") is int:return false
    if not report.get("assumed_invincible_seconds") is float and not report.get("assumed_invincible_seconds") is int:return false
    return float(report.get("distance_3d",0))>0 and absf(float(report.assumed_speed)-float(sl.get("speed",-1)))<0.0011 and absf(float(report.assumed_invincible_seconds)-float(sl.get("invincible",-1)))<0.0011
func completed():
    if not active or snapshot.is_empty():return false
    if outcomes.get(index,"")=="已操作":return true
    var l=host.library_browser;var d=host.design_tools;var m=d.measure_refs
    match index:
        0:
            var q=host.query_field.text.strip_edges()
            var ok=l.native_pick_serial>snapshot.selected and host.workspace_catalogue_filter.get_selected_id()==4 and q!="" and l.native_pick_query==q and str(l.native_pick_id).begins_with("UL") and l.native_pick_id==l.current_id
            if ok:last_asset=l.native_pick_id
            return ok
        1:return category_ok() and not (is_instance_valid(l.category_window) and l.category_window.visible)
        2:return new_pieces().size()>=2
        3:return host.editing_tools.group_drag_commits>snapshot.drag
        4:
            var k=host.productivity.shortcuts
            return host.tutorial_hide_serial>snapshot.hide and k.restore_hidden_serial>snapshot.restored and k.last_restored_ids.has(host.tutorial_last_hidden) and not host.hidden_objects.has(host.tutorial_last_hidden)
        5:return host.group_tools.apply_count>snapshot.group and new_gates().has(host.group_tools.last_applied_group)
        6:return d.points.size()>snapshot.npoints and m.move_serial>snapshot.moved and m.last_moved_index>=snapshot.npoints and m.last_moved_index<d.points.size()
        7:return route_ok()
        8:
            if host.workspace_save_serial<=snapshot.save or host.delivery_storage.preflight_success_serial<=snapshot.preflight or host.workspace_save_path=="":return false
            var stamp=host.workspace_content_stamp()
            return host.workspace_saved_stamp==stamp and host.delivery_storage.last_preflight_ready and host.delivery_storage.last_preflight_stamp==stamp and host.delivery_storage.last_preflight_save_serial==host.workspace_save_serial
    return false
func find_button(prefix):
    if is_instance_valid(cache_buttons.get(prefix)) and cache_buttons[prefix].is_visible_in_tree():return cache_buttons[prefix]
    for b in host.workspace_root.find_children("*","Button",true,false):
        if str(b.text).begins_with(prefix) and b.is_visible_in_tree():cache_buttons[prefix]=b;return b
    return null
func prompt(msg,control=null,pane="",scene=false):
    return [msg,control,pane,scene]
func instruction():
    if index in [0,1] and not FileAccess.file_exists(OS.get_environment("BF_OBJECT_LIBRARY").path_join("catalogue.sqlite")):
        return prompt("先按「如何導入原生庫？」選擇自己的庫。沒有素材也可以略過；不會算作完成。",setup_button)
    if index==5 and not FileAccess.file_exists(OS.get_environment("BFMB_NATIVE_ASSETS").path_join("native_exit_source.json.gz")):
        return prompt("這關需要自備逐出口原生材料（BFMB_NATIVE_ASSETS）。可以按「略過」繼續量測，這關不算通過。",find_button("略過"))
    var l=host.library_browser;var d=host.design_tools;var edit=host.editing_tools
    match index:
        0:
            if host.workspace_catalogue_filter.get_selected_id()!=4:return prompt("左欄切到「原生全庫（含未分類）」。",host.workspace_catalogue_filter)
            if host.query_field.text.strip_edges()=="":return prompt("在搜尋欄輸入「掩體」或一個原始 ID。",host.query_field)
            return prompt("在搜尋結果點選一件物件；看右欄的模型，這就是下一關要收錄的物件。",host.assets_list)
        1:
            if not (is_instance_valid(l.category_window) and l.category_window.visible):
                if str(snapshot.asset)=="" or l.current_id!=snapshot.asset:return prompt("先選回剛才的物件；沒有選過就點選一件，再開「分類…」。",host.assets_list)
                return prompt("按「分類…」。接下來建立的練習分類不會改到你的個人分類。",l.favorite)
            if category_ok():return prompt("分類已收錄指定物件。關閉分類視窗，回到練習。",l.category_choice)
            if l.category_name.text.strip_edges()=="":return prompt("輸入一個未用過的名稱，例如「中路掩體」。",l.category_name)
            return prompt("按「新增分類」把選取物件一起收進去。只重新命名或刪除分類不算。",find_button("新增分類（"))
        2:
            if host.query_field.text!="":return prompt("清空上一關的搜尋詞，以免積木被篩掉。",host.query_field)
            if host.workspace_catalogue_filter.get_selected_id()!=0:return prompt("左欄改選「基礎物件」。",host.workspace_catalogue_filter)
            if host.family_filter.selected>0:return prompt("系列改選「全部系列」，再挑普通積木。",host.family_filter)
            return prompt("從左欄拖普通牆或箱到中央空地，分兩個位置放下。已放 %d / 2。"%mini(2,new_pieces().size()),host.assets_list)
        3:
            if edit.group_drag_toggle.button_pressed and edit.group_drag_ids.size()<2:return prompt("目前只鎖住一件。先取消「群組拖曳」，再從清單補選另一件。",edit.group_drag_toggle,"多選工具")
            if edit.ids.is_empty():return prompt("在右邊場景清單點第一件普通積木。這一下不用按 Ctrl；別選 floor。",host.object_list,"場景")
            if edit.ids.size()==1:return prompt("已選 1 件。按住 Ctrl，只點另一件尚未反白的積木；再點原本那列會取消選取。",host.object_list,"場景")
            if not edit.group_drag_toggle.button_pressed:return prompt("勾「群組拖曳」，固定目前兩件積木。",edit.group_drag_toggle,"多選工具")
            return prompt("在黃框內按住一件積木本體，往旁邊拖過一格再放開。拖空地不會移動。",null,"",true)
        4:
            if edit.group_drag_toggle.button_pressed:return prompt("先取消「群組拖曳」，回到單件選取。",edit.group_drag_toggle,"多選工具")
            if host.tutorial_hide_serial<=snapshot.hide or host.hidden_objects.is_empty():return prompt("選一件可見積木，按隱藏（%s）；讓它真的從畫面消失。"%host.productivity.shortcuts.bindings.get("隱藏選取","H"),find_button("隱藏"),"屬性")
            return prompt("點一下場景讓輸入欄失焦，再按 %s 讓剛才的物件現身。"%host.productivity.shortcuts.bindings.get("全部顯示","Shift+H"),find_button("全部顯示"),"屬性")
        5:
            if host.workspace_exit.visible:return prompt("位置用預設即可。按「建立獨立四件組」。",host.workspace_exit_submit)
            if new_gates().is_empty():return prompt("按「新增逐出口重生牆」。這次只建一個出口，不要把四個子件分開放。",host.group_tools.add_button,"整組設定")
            var o=host.get_selected()
            if o==null or not new_gates().has(str(o.get("gate_group",""))):return prompt("從場景清單選新出口的任一子件。",host.object_list,"場景")
            var f=host.group_tools.fields
            if f.all(func(v):return is_zero_approx(v.value)):return prompt("在整組 ΔX 填 10，準備搬動四件。",f[0],"整組設定")
            return prompt("按「套用整組平移」，不是一般物件的套用。",host.group_tools.apply_button,"整組設定")
        6:
            if d.points.size()<=snapshot.npoints:return prompt("按「加入主選物件位置」，放下新的藍色量測角色。",d.add_point_button,"設計檢查")
            if d.measure_refs.selected<snapshot.npoints:return prompt("從量測點清單點剛新增的那一點。",d.points_list,"設計檢查")
            return prompt("拖動新的藍色角色，或在量測 X 改一個不同數值並按 Enter。",d.measure_refs.coords[0],"設計檢查")
        7:
            if d.points.size()<2:return prompt("按「加入主選物件位置」，湊足兩個量測點。",d.add_point_button,"設計檢查")
            if d.points.all(func(p):return p==d.points[0]):return prompt("兩點重疊了。選第二點，把量測 X 加 100。",d.measure_refs.coords[0],"設計檢查")
            if d.preset_apply_count<=snapshot.preset or d.choice.selected!=0:return prompt("按「套用藍妹妹＋L4HC＋英雄披風＋船長槌」。可先選滿級寵物；按鈕會切到路線估算。",d.loadout_button,"設計檢查")
            return prompt("按「執行設計檢查／操作」。看路程、估計秒數和終點剩餘無敵；其他工具的報告不算。",d.run_button,"設計檢查")
        8:
            if host.workspace_save_serial<=snapshot.save or host.workspace_save_path=="" or host.workspace_saved_stamp!=host.workspace_content_stamp():return prompt("按頂欄「另存」，用新名字保存練習工程。取消、舊存檔或另存後又改圖，都不算這一步。",find_button("另存"))
            return prompt("按「執行匯出預檢」。若未通過，讀下方報告，修正後再保存、重做預檢。",host.delivery_storage.preflight_button,"交付與空間")
    return prompt("")
func reveal_pane(name):
    if name=="":return
    for i in range(host.workspace_inspector_tabs.get_tab_count()):
        if host.workspace_inspector_tabs.get_tab_title(i)==name:host.productivity.show_tab(i);return
func tick():
    if not active:return
    setup_button.visible=index in [0,1]
    var done=completed();var guide=instruction();var key=str(index)+"|"+str(guide[0])
    if key!=stage_key:
        stage_key=key;reveal_pane(str(guide[2]));guide=instruction();last_target=0
    instructions.text=str(guide[0]) if not done else ("已經做過這個任務，可直接往下。" if outcomes.get(index,"")=="已操作" else "這一步完成了。看一下結果，再按「下一步」。")
    if done and index==7:
        var r=host.design_tools.last_result.get("report",{})
        if r.get("estimated_seconds")!=null:instructions.text="這條路約 %.1f 單位、%.2f 秒。終點剩餘無敵 %.2f 秒；換條路就能比較。"%[float(r.get("distance_3d",0)),float(r.estimated_seconds),float(r.get("invincible_remaining_at_end",0))]
    if done and index==8:instructions.text="這個已儲存版本通過匯出預檢。尚未安裝，也不是遊戲實測。按「看結算」。"
    next_button.disabled=not done;status.text=("✓ 已操作，可前進" if done else "等待你操作　·　略過不計入完成")
    set_target(guide[1] if not done else null,bool(guide[3]) and not done)
    arrange();queue_redraw()
func set_target(control,scene):
    target=control as Control;target_area=Rect2();drag_targets.clear();portal.hide()
    if scene:
        if index==3:
            var inv=get_global_transform_with_canvas().affine_inverse()
            var l=inv*host.workspace_left.get_global_rect()
            var r=inv*host.workspace_right.get_global_rect()
            var canvas=Rect2(l.end.x,l.position.y,maxf(0,r.position.x-l.end.x),l.size.y).intersection(Rect2(Vector2.ZERO,size))
            for id in host.editing_tools.group_drag_ids:
                var o=host.editing_tools.object_for(id)
                if o==null or host.hidden_objects.has(id):continue
                var b=host.editing_tools.bounds(o);var projected=Rect2();var first=true
                for i in range(8):
                    var c=b.get_endpoint(i);var world=host.data.bf([c.x,c.y,c.z])
                    if host.camera.is_position_behind(world):continue
                    var p=inv*host.camera.unproject_position(world)
                    if first:projected=Rect2(p,Vector2.ZERO);first=false
                    else:projected=projected.expand(p)
                if first or not projected.intersection(canvas).has_area():continue
                drag_targets.append(projected.grow(3).intersection(canvas))
                if drag_targets.size()==8:break
            if drag_targets.is_empty():instructions.text="畫面裡看不到已選積木。請在「屬性」按「聚焦選取」；如果積木被隱藏，先顯示它再拖。"
            return
        var left=host.workspace_left.get_global_rect().end.x if host.workspace_left.visible else 0.0
        var right=host.workspace_right.get_global_rect().position.x if host.workspace_right.visible else size.x
        target_area=Rect2(left+8,130,maxf(0,right-left-16),maxf(0,size.y-190));return
    if not is_instance_valid(target) or not target.is_visible_in_tree():return
    var id=target.get_instance_id()
    if id!=last_target:
        last_target=id;var p=target.get_parent()
        while p!=null and not p is Window:
            if p is ScrollContainer:p.ensure_control_visible(target);break
            p=p.get_parent()
    if target.get_window()!=get_window():
        if portal.get_parent()!=target.get_window():portal.reparent(target.get_window(),false)
        portal.position=target.get_global_rect().position-Vector2(2,2);portal.size=target.size+Vector2(4,4);portal.show()
    else:target_area=get_global_transform().affine_inverse()*target.get_global_rect().grow(3)
func arrange():
    var w=clampf(size.x*0.39,minf(size.x-12,270.0),minf(size.x-12,390.0))
    layout_box.custom_minimum_size.x=maxf(120,w-24);card.size=Vector2(w,0);card.reset_size()
    var actual=card.size;var x=clampf((size.x-actual.x)/2.0,4,maxf(4,size.x-actual.x-4))
    var lower=Vector2(x,maxf(4,size.y-actual.y-12));var upper=Vector2(x,minf(112,maxf(4,size.y-actual.y-4)))
    if not drag_targets.is_empty():
        # Prefer the usual dock when it is clear; keep the mouse surface and the
        # tutorial buttons separate rather than letting clicks pass through them.
        var choices=[lower,upper,Vector2(4,lower.y),Vector2(maxf(4,size.x-actual.x-4),lower.y),Vector2(4,upper.y),Vector2(maxf(4,size.x-actual.x-4),upper.y)]
        var best=INF
        for anchor in choices:
            var panel=Rect2(anchor,actual).grow(5);var cost=0.0
            for item in drag_targets:cost+=panel.intersection(item).get_area()/maxf(1,item.get_area())
            if cost<best:best=cost;card.position=anchor
            if is_zero_approx(cost):break
        for item in drag_targets:target_area=item if not target_area.has_area() else target_area.merge(item)
        return
    card.position=upper if Rect2(lower,actual).intersects(target_area) and not Rect2(upper,actual).intersects(target_area) else lower
func _process(dt):
    if not active:return
    elapsed+=dt
    if elapsed>=0.13:elapsed=0;tick()
func _draw():
    if not active or target_area.size.x<=0 or target_area.size.y<=0:return
    var r=target_area.intersection(Rect2(Vector2.ZERO,size))
    if not r.has_area():return
    for strip in [Rect2(0,0,size.x,r.position.y),Rect2(0,r.end.y,size.x,size.y-r.end.y),Rect2(0,r.position.y,r.position.x,r.size.y),Rect2(r.end.x,r.position.y,size.x-r.end.x,r.size.y)]:
        if strip.has_area():draw_rect(strip,Color(0.025,0.055,0.08,.48))
    if drag_targets.is_empty():draw_rect(r,Color("#ffd563"),false,3)
    else:
        for item in drag_targets:draw_rect(item,Color("#ffd563"),false,3)
