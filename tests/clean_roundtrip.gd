extends SceneTree
var h;var r={}
func _init():call_deferred("run")
func settle():
    for i in range(1500):
        await process_frame
        if h.pending_job.is_empty():return
func run():
    create_timer(35).timeout.connect(func():print("BETA_TIMEOUT ",JSON.stringify(r));quit(91))
    h=load("res://main.tscn").instantiate();root.add_child(h)
    for i in range(8):await process_frame
    await settle()
    r.boot=is_instance_valid(h.workspace_root) and h.workspace_root.is_visible_in_tree() and h.data.templates.size()==13
    h.workspace_saved_stamp=h.workspace_content_stamp()
    h.workspace_new();await settle()
    r.new=h.scene_data.get("objects",[]).size()==3 and h.workspace_mode=="2D"
    var one={"id":"rc_wall","prefab":"wall","position":[50,7.5,0],"size":[60,15,6],"rotation":0}
    var two={"id":"rc_box","prefab":"box","position":[-45,10,0],"size":[25,20,25],"rotation":0}
    var scene=h.scene_data.duplicate(true);scene.objects.append(one);scene.objects.append(two);h.replace_scene(scene)
    h.editing_tools.set_selection(["rc_wall","rc_box"],"rc_wall")
    r.edit=h.editing_tools.move_selection([12,0,-6])
    var target=h.save_root.path_join("clean-roundtrip.bfmap.json")
    h.workspace_save_as(target);await settle()
    r.save=h.workspace_save_path==target and FileAccess.file_exists(target)
    if r.save:
        var saved=JSON.parse_string(FileAccess.get_file_as_string(target))
        r.disk=saved is Dictionary and saved.objects.size()==5
        h.workspace_new();await settle();r.cleared=not h.objects.has("rc_wall")
        print("PRE_OPEN dirty=",h.workspace_content_stamp()!=h.workspace_saved_stamp," pending=",h.pending_job," dialog=",h.project_safety.confirm.visible)
        h.workspace_open(target)
        r.unsaved_guard=h.project_safety.confirm.visible
        if h.project_safety.confirm.visible:h.project_safety.confirm.custom_action.emit("discard")
        await settle()
        r.reopen=h.objects.has("rc_wall") and h.objects.has("rc_box") and h.workspace_save_path==target
        if r.reopen:print("XYZ box=",h.editing_tools.object_for("rc_box").position," wall=",h.editing_tools.object_for("rc_wall").position)
        r.coordinates=r.reopen and h.data.bf(h.editing_tools.object_for("rc_box").position).is_equal_approx(h.data.bf([-33,10,-6])) and h.data.bf(h.editing_tools.object_for("rc_wall").position).is_equal_approx(h.data.bf([62,7.5,-6]))
    print("BETA_CLEAN ",JSON.stringify(r)," notice=",h.notice," last=",JSON.stringify(h.project_safety.last_result))
    var ok=r.values().all(func(v):return v);h.queue_free()
    for i in range(5):await process_frame
    quit(0 if ok else 2)
