extends "res://editor.gd"

var home_job = {}
var home_pid = -1
var preview_session = {}
var last_preview_token = ""
var workflow_qa = false
var workflow_checks = []
var forced_sprint = false
var sprint_noclip = false
var last_safe_position = Vector3.ZERO
var safe_position_known = false
var picked_outline: MeshInstance3D
var outline_key = ""

func _ready():
    super._ready()
    DisplayServer.window_set_title("泡泡地圖建置工具 v1.0.0-alpha12｜角色預覽")
    workflow_qa = args.has("--workflow-test")
    if workflow_qa:testing=true  # QA must not capture the user's mouse/keyboard.
    if args.has("--creative-test") or args.has("--reader-test") or args.has("--usability-test") or args.has("--barrier-test"):testing=true
    picked_outline=MeshInstance3D.new()
    picked_outline.name="SelectedObject_EditorOnly_NoCollision"
    add_child(picked_outline)
    if args.has("--interaction-test"):
        testing=true
        interaction_tests.call_deferred()
    var controls=menu.get_parent().get_parent().find_child("GameControls",true,false)
    if controls!=null:controls.text+="\nShift 加速穿牆（鬆開恢復碰撞）\n中鍵選物件 / B關建造後左鍵選\nDel 刪選取；Ctrl Z 復原"
    if workflow_qa or (not testing and not smoke and not args.has("--sandbox")):
        start_home.call_deferred()

var presentation_return=false

func make_ui():
    super.make_ui()
    var box = menu.get_child(0).get_child(0)
    var button = Button.new()
    button.text = "回俯視編輯（同步目前工程）"
    button.pressed.connect(return_to_ortho)
    box.add_child(button)
    box.move_child(button,0)
    var images_button=Button.new()
    images_button.text="地圖圖示／清單照片（同步回共用編輯頁）"
    images_button.pressed.connect(func():presentation_return=true;return_to_ortho())
    box.add_child(images_button)
    box.move_child(images_button,1)

func start_home():
    # An explicit private authoring profile makes packaged, normal-UI QA possible
    # without replacing the user's autosave. The normal launcher keeps its profile.
    var shared_profile=ProjectSettings.globalize_path("user://V0State")
    for arg in args:
        if arg.begins_with("--editor-profile="):
            var requested_profile=arg.substr(17).simplify_path()
            if not requested_profile.is_absolute_path():toast("編輯器資料目錄須為絕對路徑，未開啟。");return
            shared_profile=requested_profile
    var folder="user://Jobs/ortho-"+str(Time.get_ticks_usec())+"-"+str(OS.get_process_id())
    DirAccess.make_dir_recursive_absolute(ProjectSettings.globalize_path(folder))
    var path=folder+"/project.bfmap.json"
    if not save_to(path):toast("無法建立俯視交接快照");return
    var explicit=false
    for arg in args:
        if arg.begins_with("--startup-project="):
            var requested=arg.substr(18)
            if not FileAccess.file_exists(requested):toast("指定工程不存在，未開啟："+requested);return
            path=requested;explicit=true
    if not explicit and not FileAccess.file_exists(shared_profile.path_join("legacy-settings/autosave.bfmap.json")):
        var bundled=OS.get_executable_path().get_base_dir().path_join("../Projects/原生功能示範.bfmap.json").simplify_path()
        if FileAccess.file_exists(bundled):path=bundled;explicit=true
    home_job={"action":"ortho-home","scene_path":ProjectSettings.globalize_path(path),"work":ProjectSettings.globalize_path(folder),"response":ProjectSettings.globalize_path(folder+"/response.json"),"shared_data":shared_profile,"host_pid":OS.get_process_id(),"qa_auto":workflow_qa}
    home_job["explicit_project"]=explicit
    if workflow_qa:home_job.shared_data=home_job.work+"/isolated-qa-state"
    var file=FileAccess.open(folder+"/request.json",FileAccess.WRITE)
    if file==null:home_job={};toast("無法建立俯視工作");return
    file.store_string(JSON.stringify(home_job));file.close()
    var helper=helper_path()
    home_pid=OS.create_process(helper,bridge_args(ProjectSettings.globalize_path(folder+"/request.json")),false) if helper!="" else -1
    if home_pid<0:home_job={};toast("無法開啟俯視編輯；可繼續使用沙盒");return
    set_menu(true)
    park_3d_window()

func park_3d_window():
    # Root Window.hide()/show() is not supported by Godot's main window.
    # Use an actual native minimize/restore transition, including in GPU QA.
    if DisplayServer.get_name()!="headless":DisplayServer.window_set_mode(DisplayServer.WINDOW_MODE_MINIMIZED)

func restore_3d_window():
    if DisplayServer.get_name()!="headless":
        DisplayServer.window_set_mode(DisplayServer.WINDOW_MODE_WINDOWED)
        if not testing:DisplayServer.window_move_to_foreground()

func _process(dt):
    super._process(dt)
    update_picked_outline()
    if sprint_noclip:hint.text="Shift 加速穿牆中；鬆開恢復碰撞。\n"+notice
    elif not edit_mode and get_selected()!=null:hint.text+="\n選取："+selected_object+" ｜Del 刪除，Ctrl+Z 復原"
    if home_job.is_empty():return
    var request_path=home_job.work+"/preview-request.json"
    if FileAccess.file_exists(request_path):
        var command=JSON.parse_string(FileAccess.get_file_as_string(request_path))
        if command is Dictionary and str(command.get("token",""))!=last_preview_token:
            last_preview_token=str(command.token)
            enter_preview(command)
    if FileAccess.file_exists(home_job.response):
        var result=JSON.parse_string(FileAccess.get_file_as_string(home_job.response))
        if workflow_qa:
            finish_workflow_qa(result)
        else:
            home_job={}
            get_tree().quit(0 if result is Dictionary and result.get("ok",false) else 1)
    elif home_pid>0 and not OS.is_process_running(home_pid):
        toast("俯視視窗意外結束；交接快照仍保留，沙盒未關閉。")
        home_job={}
        restore_3d_window()
        set_menu(true)
        if workflow_qa:get_tree().quit(2)

func enter_preview(command):
    presentation_return=false
    var packet=JSON.parse_string(FileAccess.get_file_as_string(command.packet))
    if not packet is Dictionary or not packet.has("scene"):
        atomic_write(command.return_file,{"token":command.token,"ok":false,"error":"3D資料無效；未改俯視工程"})
        return
    preview_session=command
    data.receive_packet(packet)
    replace_scene(packet.scene)
    populate_library()
    hidden_objects.clear()
    selected_object=""
    restore_3d_window()
    set_menu(false)
    toast("目前工程的角色預覽；WASD移動、F飛行。Esc → 回俯視編輯，會接回修改。")
    preview_entered(command)
    if workflow_qa:qa_preview.call_deferred()

func set_menu(open):
    # While 3D owns the snapshot it may run normal v0 bake jobs, never a second
    # compatibility editor. Existing pending-job guards still protect writes.
    super.set_menu(open)

func request_job(action,path="",parameters={}):
    if not home_job.is_empty() and action=="legacy":
        return_to_ortho()
        return
    super.request_job(action,path,parameters)

func atomic_write(path,value):
    var temp=path+".pending"
    var file=FileAccess.open(temp,FileAccess.WRITE)
    if file==null:return false
    file.store_string(JSON.stringify(value,"\t"));file.close()
    return DirAccess.rename_absolute(temp,path)==OK

func return_to_ortho():
    if preview_session.is_empty():
        toast("此視窗不是從俯視工程開啟；請由新版EXE的俯視頁進入。")
        return
    if not pending_job.is_empty():toast("請等目前物件處理完成，再回俯視編輯。");return
    stop_sprint_noclip()
    if not save_to(preview_session.return_scene):toast("交接儲存失敗；留在3D，未覆蓋俯視工程。");return
    if not atomic_write(preview_session.return_file,{"ok":true,"token":preview_session.token,"scene_path":preview_session.return_scene,"open_panel":"map_presentation" if presentation_return else ""}):
        toast("無法通知俯視視窗；交接存檔已保留。");return
    preview_session={}
    set_menu(true)
    park_3d_window()

func overlapping_world():
    var center=player.position+Vector3.UP*HEIGHT/2
    # Concave static meshes are surfaces, not solid volumes. Also reject the
    # interior of known closed box primitives (including a thick wall's middle).
    for obj in scene_data.get("objects",[]):
        if str(obj.prefab) not in ["box","wall","platform"] or not objects.has(str(obj.id)) or obj.get("bounds_only",false):continue
        var local=objects[str(obj.id)].to_local(center)
        var half=Vector3(float(obj.size[0]),float(obj.size[1]),float(obj.size[2]))*SCALE*.5
        if absf(local.x)<half.x and absf(local.y)<half.y and absf(local.z)<half.z:return true
    var query=PhysicsShapeQueryParameters3D.new()
    var inner=CapsuleShape3D.new()
    inner.height=HEIGHT-.06
    inner.radius=RADIUS-.02
    query.shape=inner  # Ignore the tiny legal floor-contact penetration.
    query.transform=Transform3D(Basis.IDENTITY,center)
    query.collision_mask=1
    query.exclude=[player.get_rid()]
    query.margin=0.0
    return not get_world_3d().direct_space_state.intersect_shape(query,1).is_empty()

func stop_sprint_noclip():
    if not is_instance_valid(player):return
    player.collision_mask=1
    if sprint_noclip and overlapping_world():
        if safe_position_known:player.position=last_safe_position
        else:respawn()
        player.velocity=Vector3.ZERO
        toast("鬆開 Shift 時位於物件內，已退回最後安全位置。")
    sprint_noclip=false

func _physics_process(dt):
    if not is_instance_valid(player):return
    var sprint=forced_sprint if testing else Input.is_physical_key_pressed(KEY_SHIFT)
    if paused or not sprint:
        stop_sprint_noclip()
        super._physics_process(dt)
        if not paused and not overlapping_world():last_safe_position=player.position;safe_position_known=true
        return
    if not sprint_noclip and not overlapping_world():last_safe_position=player.position;safe_position_known=true
    sprint_noclip=true
    player.collision_mask=0
    var input=input_direction()
    var direction=Basis(Vector3.UP,yaw)*Vector3(input.x,0,input.z)
    if flying:direction=pivot.global_basis*Vector3(input.x,0,input.z)+Vector3.UP*input.y
    player.velocity=Vector3.ZERO
    # Walk-sprint glides horizontally without gravity; flight-sprint also ascends.
    # This avoids falling through the floor while collision is intentionally off.
    player.position+=direction.limit_length(1)*(16.0 if flying else 9.6)*dt
    if not overlapping_world():last_safe_position=player.position;safe_position_known=true
    if player.position.y < -25:respawn();safe_position_known=false
    update_camera()
    update_preview()

func respawn():
    super.respawn()
    safe_position_known=false
    sprint_noclip=false
    if is_instance_valid(player):player.collision_mask=1

func _unhandled_input(event):
    if not testing and not smoke and not paused and not edit_mode and not dialog.visible:
        if event is InputEventMouseButton and event.pressed and (event.button_index==MOUSE_BUTTON_MIDDLE or (event.button_index==MOUSE_BUTTON_LEFT and not building)):
            pick_walk_object(get_viewport().get_visible_rect().size/2)
            return
        if event is InputEventKey and event.pressed and not event.echo and event.physical_keycode==KEY_DELETE:
            delete_walk_selection()
            return
    super._unhandled_input(event)

func pick_walk_object(screen):
    selected_object=""
    select_at(screen)
    if selected_object=="floor":selected_object=""
    show_inspector()
    update_picked_outline()
    toast("沒有選到物件；地板不可刪除。" if selected_object=="" else "已選取 "+selected_object+"；Del 刪除，Ctrl+Z 復原。")
    return selected_object!=""

func delete_walk_selection():
    if selected_object=="" or selected_object=="floor" or not pending_job.is_empty():return false
    var id=selected_object
    if get_selected()==null:return false
    delete_object()
    update_picked_outline()
    toast("已刪除 "+id+"；Ctrl+Z 可復原。")
    return true

func update_picked_outline():
    if not is_instance_valid(picked_outline):return
    var obj=get_selected()
    picked_outline.visible=obj!=null and selected_object!="floor" and not paused and not edit_mode
    if not picked_outline.visible:return
    var key=JSON.stringify([obj.id,obj.position,obj.size,obj.get("rotation",0)])
    if key==outline_key:return
    outline_key=key
    var half=Vector3(float(obj.size[0]),float(obj.size[1]),float(obj.size[2]))*SCALE*.5+Vector3.ONE*.015
    var vertices=[]
    for x in [-1,1]:
        for y in [-1,1]:
            for z in [-1,1]:vertices.append(Vector3(x,y,z)*half)
    var mesh=ImmediateMesh.new()
    var material=StandardMaterial3D.new()
    material.shading_mode=BaseMaterial3D.SHADING_MODE_UNSHADED
    material.albedo_color=Color(1,.8,.1)
    mesh.surface_begin(Mesh.PRIMITIVE_LINES,material)
    for i in range(8):
        for bit in [1,2,4]:
            var other=i^bit
            if i<other:mesh.surface_add_vertex(vertices[i]);mesh.surface_add_vertex(vertices[other])
    mesh.surface_end()
    picked_outline.mesh=mesh
    picked_outline.position=data.bf(obj.position)
    picked_outline.rotation.y=-deg_to_rad(float(obj.get("rotation",0)))

func quit_sandbox():
    if not preview_session.is_empty():return_to_ortho();return
    if not home_job.is_empty():toast("請由俯視視窗關閉編輯器。");return
    super.quit_sandbox()

func qa_preview():
    await wait_frames(12)
    if DisplayServer.get_name()!="headless" and int(preview_session.cycle)==1:
        for i in range(40):await RenderingServer.frame_post_draw
        for arg in args:
            if arg.begins_with("--screenshot="):get_viewport().get_texture().get_image().save_png(arg.substr(13))
    workflow_checks.append({"name":"Godot receives actual baked project cycle "+str(preview_session.cycle),"pass":scene_data.objects.size()>3 and objects.size()>3})
    workflow_checks.append({"name":"walking flying and ghost retained cycle "+str(preview_session.cycle),"pass":features.get("walk_enabled",false) and features.get("avatar_enabled",false) and features.get("ghost_preview_enabled",false) and not paused})
    if DisplayServer.get_name()!="headless":workflow_checks.append({"name":"native main window restored cycle "+str(preview_session.cycle),"pass":DisplayServer.window_get_mode()==DisplayServer.WINDOW_MODE_WINDOWED})
    if int(preview_session.cycle)==2:
        var last=scene_data.objects.back()
        last.position[0]=float(last.position[0])+7.0
        var node=objects[str(last.id)]
        node.position.x+=7.0*SCALE
    return_to_ortho()

func finish_workflow_qa(reply):
    var path=home_job.work+"/workflow-ui-tests.json"
    var report=JSON.parse_string(FileAccess.get_file_as_string(path)) if FileAccess.file_exists(path) else {}
    report["godot_checks"]=workflow_checks
    report["bridge_ok"]=reply is Dictionary and reply.get("ok",false)
    report["failed"]=int(report.get("failed",1))
    for item in workflow_checks:
        if not item.pass:report.failed+=1
    if not report.bridge_ok:report.failed+=1
    var out=""
    for arg in args:
        if arg.begins_with("--report="):out=arg.substr(9)
    if out!="":atomic_write(out,report)
    print("WORKFLOW_RESULT "+JSON.stringify(report))
    home_job={}
    get_tree().quit(0 if report.failed==0 else 1)

func interaction_tests():
    load_builtin("blank")  # Isolate target wall; demo_wall otherwise occludes it.
    var wall={"id":"qa_pick_wall","prefab":"box","position":[0,20,0],"size":[80,40,3],"rotation":0}
    add_object(wall)
    paused=false;building=false;flying=false;yaw=0;pitch=0
    player.position=Vector3(0,.05,3)
    forced_input=Vector3(0,0,-1)
    await wait_frames(80)
    print("NORMAL_STATE ",player.position," input=",forced_input," paused=",paused)
    check("normal movement still blocked by wall",player.position.z>.3)
    forced_sprint=true
    await wait_frames(35)
    print("SPRINT_STATE ",player.position," input=",forced_input," mask=",player.collision_mask," active=",sprint_noclip)
    check("Shift sprint crosses actual collision wall",player.position.z < -1 and player.collision_mask==0 and sprint_noclip)
    check("walk sprint does not fall through floor",absf(player.position.y)<.15)
    forced_input=Vector3.ZERO;forced_sprint=false
    await wait_frames(8)
    check("Shift release restores normal collision",player.collision_mask==1 and not sprint_noclip)
    player.position=Vector3(0,.05,0);sprint_noclip=true;last_safe_position=Vector3(0,.05,2);safe_position_known=true
    print("INSIDE_PRE ",overlapping_world())
    await wait_frames(4)
    print("INSIDE_POST ",player.position," overlap=",overlapping_world()," safe=",last_safe_position)
    check("release inside wall returns to safe position",player.position.z>1 and not overlapping_world())
    add_object({"id":"qa_thick","prefab":"box","position":[150,20,0],"size":[40,40,40],"rotation":0})
    player.position=Vector3(15,.05,0);sprint_noclip=true;last_safe_position=Vector3(12,.05,0);safe_position_known=true
    await wait_frames(4)
    check("release in thick closed block interior returns safely",player.position.x<13 and not overlapping_world())
    erase_object("qa_thick")
    first_person=true;player.position=Vector3(0,.05,3);yaw=0;pitch=0;update_camera()
    await wait_frames(3)
    pick_walk_object(get_viewport().get_visible_rect().size/2)
    print("PICK_STATE id=",selected_object," camera=",camera.global_position," forward=",-camera.global_basis.z," wall=",objects["qa_pick_wall"].position)
    check("3D ray picks intended visible wall",selected_object=="qa_pick_wall")
    check("selection outline is visual only",picked_outline.visible and picked_outline.get_class()=="MeshInstance3D")
    check("delete selected 3D object removes scene and collision",delete_walk_selection() and not objects.has("qa_pick_wall") and scene_data.objects.filter(func(o):return o.id=="qa_pick_wall").is_empty())
    undo_action()
    check("3D deletion supports undo",objects.has("qa_pick_wall"))
    redo_action()
    check("3D deletion supports redo",not objects.has("qa_pick_wall"))
    selected_object="floor"
    check("floor protected from 3D selection deletion",not delete_walk_selection() and objects.has("floor"))
    var out=""
    for arg in args:
        if arg.begins_with("--report="):out=arg.substr(9)
    var failed=checks.filter(func(c):return not c.pass).size()
    var report={"checks":checks,"failed":failed,"version":"1.0.0-alpha12"}
    if out!="":atomic_write(out,report)
    print("INTERACTION_RESULT "+JSON.stringify(report))
    get_tree().quit(0 if failed==0 else 1)

func preview_entered(_command):
    pass
