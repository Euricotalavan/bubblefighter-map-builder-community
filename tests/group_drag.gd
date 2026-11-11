extends SceneTree
var h;var g;var e;var result={};var last=Vector2.ZERO
func _init():run.call_deferred()
func frames(n=4):
    for i in range(n):await process_frame
func xy(label,p):
    var ctrl=root.gui_get_hovered_control()
    print("HIT ",label," ",p," ",ctrl.get_path() if ctrl else "-")
func motion(p,held=false,ctr=false):
    var ev=InputEventMouseMotion.new();ev.position=p;ev.global_position=p;ev.relative=p-last;last=p;ev.button_mask=MOUSE_BUTTON_MASK_LEFT if held else 0;ev.ctrl_pressed=ctr;root.push_input(ev,true)
func mouse(p,down,ctr=false):
    var ev=InputEventMouseButton.new();ev.position=p;ev.global_position=p;ev.button_index=MOUSE_BUTTON_LEFT;ev.pressed=down;ev.button_mask=MOUSE_BUTTON_MASK_LEFT if down else 0;ev.ctrl_pressed=ctr;root.push_input(ev,true)
func click(p,ctr=false):
    motion(p,false,ctr);await frames(1);xy("click",p);mouse(p,true,ctr);await frames(1);mouse(p,false,ctr);await frames(2)
func click_row(id,ctr):
    var l=h.object_list
    for i in range(l.item_count):
        if str(l.get_item_metadata(i))==id:
            var r=l.get_item_rect(i);var pt=l.get_global_transform_with_canvas()*r.get_center()
            print("ROW ",id," rect=",r," global=",pt," under=",l.get_item_at_position(r.get_center(),true)," visible=",l.is_visible_in_tree())
            await click(pt,ctr);return
    print("MISSING ",id)
func button(n,label):
    if n is Button and n.text==label:return n
    for c in n.get_children():
        var b=button(c,label)
        if b:return b
    return null
func button_click(b):
    if not b or not b.is_visible_in_tree():return false
    await click(b.get_global_transform_with_canvas()*(b.size/2));return true
func positions():
    var r={}
    for o in h.scene_data.objects:r[o.id]=vec(o)
    return r
func frozen_except(before,ids):
    for id in before:
        if not id in ids and (e.object_for(id)==null or not vec(e.object_for(id)).is_equal_approx(before[id])):return false
    return true
func vec(o):
    var p=o.position;return Vector3(p[0],p[1],p[2])
func state(k):
    print(k," ids=",e.ids," lock=",e.group_drag_toggle.button_pressed," commits=",e.group_drag_commits," step=",g.instructions.text," selected=",h.selected_object," tab=",h.workspace_inspector_tabs.get_tab_title(h.workspace_inspector_tabs.current_tab)," notice=",h.notice)
func run():
    create_timer(18).timeout.connect(func():print("QA_TIMEOUT");quit(30))
    h=load("res://main.tscn").instantiate();h.testing=true;root.add_child(h);await frames(4)
    h.workspace_saved_stamp=h.workspace_content_stamp();var ok=h.workbench.create_practice()
    e=h.editing_tools;g=h.workbench.guide;await frames(3)
    var scene=h.scene_data.duplicate(true);var ctr=h.data.to_bf(h.view_center);var variant=OS.get_environment("BF_T4_VARIANT")
    for i in range(2):scene.objects.append({"id":"qa"+str(i),"prefab":"box","position":[ctr[0]+(-60 if i==0 else 60),18,ctr[2]+(-250 if variant=="under_card" else 0)],"size":[40,36,40],"rotation":0})
    h.replace_scene(scene);h.workspace_fit();await frames(5)
    g.index=3;g.enter_step();g.tick();await frames(10)
    print("SCOPE ",root.get_visible_rect()," practice=",ok," card=",g.card.get_global_rect()," tabrect=",h.workspace_inspector_tabs.get_global_rect()," guide=",g.get_global_rect()," rows=",h.object_list.get_global_rect()," scene_count=",scene.objects.size());state("INITIAL")
    for i in range(h.object_list.item_count):
        print("ROW_ENTRY ",i," ",h.object_list.get_item_metadata(i)," ",h.object_list.get_item_rect(i))
    if variant=="one_only":
        await click_row("qa0",false);g.tick();await frames(3)
        for i in range(h.workspace_inspector_tabs.get_tab_count()):
            if h.workspace_inspector_tabs.get_tab_title(i)=="多選工具":h.productivity.show_tab(i);break
        await frames(3);await button_click(e.group_drag_toggle);await frames(2)
        var orig=positions();var p0=h.camera.unproject_position(h.objects.qa0.global_position);var p1=p0+Vector2(54,38)
        motion(p0);mouse(p0,true);await frames(1);motion(p1,true);await frames(1);mouse(p1,false);await frames(2);g.tick();state("SOLO_RELEASED")
        var aside=not vec(e.object_for("qa0")).is_equal_approx(orig.qa0);var keep=frozen_except(orig,["qa0"]);var no_solo_pass=not g.completed()
        await button_click(e.group_drag_toggle)
        for i in range(h.workspace_inspector_tabs.get_tab_count()):
            if h.workspace_inspector_tabs.get_tab_title(i)=="場景":h.productivity.show_tab(i);break
        await frames(3);await click_row("qa1",true);g.tick();await frames(3);await button_click(e.group_drag_toggle);g.tick();await frames(3);state("PAIR_ARMED_NO_MOVE")
        var no_retroactive_pass=not g.completed();print("SOLO_RESULT ",JSON.stringify({"solo_moved":aside,"others_unchanged":keep,"no_solo_pass":no_solo_pass,"pair_armed":e.group_drag_ids.size()==2,"no_retroactive_pass":no_retroactive_pass}))
        h.queue_free();await frames(3);quit(0 if no_solo_pass and no_retroactive_pass else 2);return
    if variant=="preselected":
        await click_row("qa0",false);g.tick();await frames(4);state("ALREADY_SELECTED")
    if variant in ["preselected_follow","wrong_lock"]:
        await click_row("qa0",false);g.tick();await frames(4);state("PRESELECT_HINT")
        result["correct_preselected_hint"]=g.instructions.text.contains("Ctrl") and g.instructions.text.contains("另一")
        if variant=="wrong_lock":
            for i in range(h.workspace_inspector_tabs.get_tab_count()):
                if h.workspace_inspector_tabs.get_tab_title(i)=="多選工具":h.productivity.show_tab(i);break
            await frames(3);await button_click(e.group_drag_toggle);g.tick();await frames(3);state("WRONG_LOCK")
            result["wrong_lock_hint"]=(g.instructions.text.contains("取消") or g.instructions.text.contains("解鎖") or g.instructions.text.contains("解除")) and e.group_drag_toggle.is_visible_in_tree()
            await button_click(e.group_drag_toggle);g.tick();await frames(3);state("RECOVERED")
    else:
        await click_row("qa0",true);g.tick();await frames(4);state("SELECT1")
    await click_row("qa1",true);g.tick();await frames(4);state("SELECT2")
    result["selection"]=e.ids.has("qa0") and e.ids.has("qa1") and e.ids.size()==2
    if not result.selection:
        print("QA_RESULT ",JSON.stringify(result));h.queue_free();await frames(3);quit(2);return
    var t=e.group_drag_toggle;var p=t.get_global_transform_with_canvas()*(t.size/2);print("TOGGLE ",t.is_visible_in_tree()," ",p);await click(p);g.tick();await frames(4);state("ARM")
    result["armed"]=t.button_pressed and e.group_drag_ids.size()==2
    var p0=h.camera.unproject_position(h.objects.qa0.global_position);var p1=p0+Vector2(54,38)
    var a=vec(e.object_for("qa0"));var b=vec(e.object_for("qa1"));var hist=h.history.size();var cm=e.group_drag_commits;var orig=positions()
    motion(p0);await frames(1);xy("object",p0);print("BOUNDS ",a," ",b," hit=",e.group_hit(p0)," card=",g.card.get_global_rect()," guidearea=",g.target_area)
    mouse(p0,true);await frames(2);result["started"]=not e.group_drag.is_empty();state("PRESS")
    motion(p1,true);await frames(2);var ad=vec(e.object_for("qa0"))-a;var bd=vec(e.object_for("qa1"))-b
    mouse(p1,false);await frames(3);g.tick();state("RELEASE")
    result["same_delta"]=ad.length()>0 and ad.is_equal_approx(bd);result["released"]=e.group_drag_commits==cm+1 and e.group_drag.is_empty() and h.history.size()==hist+1;result["tutorial_pass"]=g.completed() and not g.next_button.disabled
    print("DELTA ",ad," ",bd," history ",hist," -> ",h.history.size())

    result["unselected_frozen"]=frozen_except(orig,["qa0","qa1"])
    if result.released:
        var after=positions();var cur=e.group_drag_commits
        await button_click(button(h.workspace_root,"復原"))
        result["undo_one"]=positions()==orig and h.history.size()==hist
        await button_click(button(h.workspace_root,"重做"))
        result["redo_one"]=positions()==after and h.history.size()==hist+1
        var n0=h.camera.unproject_position(h.objects.qa0.global_position);motion(n0);await frames(1);mouse(n0,true);await frames(1);motion(n0+Vector2(-30,-14),true);await frames(1)
        var k=InputEventKey.new();k.keycode=KEY_ESCAPE;k.physical_keycode=KEY_ESCAPE;k.pressed=true;root.push_input(k,true);k.pressed=false;root.push_input(k,true);mouse(n0+Vector2(-30,-14),false);await frames(3)
        result["esc_no_new_commit"]=e.group_drag_commits==cur and positions()==after and e.group_drag.is_empty()
        var pause_b=button(g.card,"暫停");await button_click(pause_b);await frames(3);var paused=not g.active and not g.visible
        for i in range(h.workspace_inspector_tabs.get_tab_count()):
            if h.workspace_inspector_tabs.get_tab_title(i)=="任務教學":h.productivity.show_tab(i);break
        await frames(3);await button_click(button(h.workspace_root,"繼續目前練習的引導"));await frames(3);g.tick()
        result["pause_resume"]=paused and g.active and g.visible and g.index==3 and g.completed()
    print("QA_RESULT ",JSON.stringify(result));var passed=result.values().all(func(v):return v)
    h.queue_free();await frames(3);quit(0 if passed else 2)




