extends Node3D

const World = preload("res://world.gd")
const VERSION = "1.1.0-beta1-rc.1"
const SCALE = 0.1
const HEIGHT = 1.35
const RADIUS = 0.28
var data = World.new()
var scene_data = {}
var features = {}
var objects = {}
var world_root: Node3D
var player: CharacterBody3D
var avatar: Node3D
var pivot: Node3D
var camera: Camera3D
var ghost: MeshInstance3D
var ghost_material: StandardMaterial3D
var current = 0
var angle = 0.0
var size_factor = 1.0
var snapping = true
var building = true
var flying = false
var first_person = false
var paused = true
var yaw = -0.55
var pitch = -0.22
var candidate = {}
var placement_valid = false
var placement_reason = ""
var selection_id = ""
var history = []
var future = []
var serial = 0
var animation_time = 0.0
var notice = "第一階段：本機沙盒，不連線、不改遊戲。社群版使用中性角色尺標，不附遊戲貼圖。"
var notice_until = 0.0
var hud: Label
var hint: Label
var menu: PanelContainer
var bar_buttons = []
var dialog: FileDialog
var args = OS.get_cmdline_user_args()
var testing = false
var smoke = false
var forced_input = Vector3.ZERO
var checks = []
var save_root = "user://Projects"

func _ready():
    Engine.max_fps = 144
    get_tree().auto_accept_quit = false
    testing = args.has("--self-test") or args.has("--acceptance") or args.has("--migration-test")
    smoke = args.has("--smoke")
    features = JSON.parse_string(FileAccess.get_file_as_string("res://features.json"))
    if OS.get_environment("BFMAP_QA_DIR") != "":
        save_root = OS.get_environment("BFMAP_QA_DIR")
    data.load_assets()
    make_environment()
    world_root = Node3D.new()
    world_root.name = "MapObjects"
    add_child(world_root)
    make_player()
    make_ghost()
    make_ui()
    load_builtin("demo")
    if testing:
        paused = false
        run_tests.call_deferred()
    elif smoke:
        paused = false
        run_smoke.call_deferred()
    else:
        set_menu(true)

func make_environment():
    var environment = WorldEnvironment.new()
    var env = Environment.new()
    env.background_mode = Environment.BG_COLOR
    env.background_color = Color("91b8d2")
    env.ambient_light_source = Environment.AMBIENT_SOURCE_COLOR
    env.ambient_light_color = Color("dce7ee")
    env.ambient_light_energy = 0.45
    env.tonemap_mode = Environment.TONE_MAPPER_LINEAR
    environment.environment = env
    add_child(environment)
    var sun = DirectionalLight3D.new()
    sun.rotation_degrees = Vector3(-48,-35,0)
    sun.light_energy = 0.9
    sun.shadow_enabled = true
    add_child(sun)

func make_player():
    player = CharacterBody3D.new()
    player.name = "LocalSandboxPlayer"
    player.collision_layer = 2
    player.collision_mask = 1
    player.floor_snap_length = 0.22
    player.floor_max_angle = deg_to_rad(52)
    player.floor_constant_speed = true
    player.safe_margin = 0.005
    add_child(player)
    var shape = CapsuleShape3D.new()
    shape.height = HEIGHT
    shape.radius = RADIUS
    var collision = CollisionShape3D.new()
    collision.shape = shape
    collision.position.y = HEIGHT/2
    player.add_child(collision)
    avatar = data.make_avatar()
    avatar.visible = features.get("avatar_enabled",false)
    player.add_child(avatar)
    pivot = Node3D.new()
    pivot.name = "ViewPivot"
    add_child(pivot)
    camera = Camera3D.new()
    camera.fov = 70
    camera.near = 0.06
    camera.far = 1500
    camera.current = true
    pivot.add_child(camera)

func make_ghost():
    ghost = MeshInstance3D.new()
    ghost.name = "PlacementPreview_NotSaved_NoCollision"
    ghost.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
    ghost_material = StandardMaterial3D.new()
    ghost_material.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
    ghost_material.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
    ghost_material.cull_mode = BaseMaterial3D.CULL_DISABLED
    ghost.material_override = ghost_material
    add_child(ghost)
    refresh_slot()

func make_ui():
    var layer = CanvasLayer.new()
    add_child(layer)
    var font = SystemFont.new()
    font.font_names = PackedStringArray(["Microsoft JhengHei","Microsoft YaHei","Segoe UI"])
    var theme = Theme.new()
    theme.default_font = font
    theme.default_font_size = 16
    var root = Control.new()
    root.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
    root.mouse_filter = Control.MOUSE_FILTER_IGNORE
    root.theme = theme
    layer.add_child(root)
    var panel = PanelContainer.new()
    panel.position = Vector2(14,12)
    panel.custom_minimum_size = Vector2(650,90)
    panel.mouse_filter = Control.MOUSE_FILTER_IGNORE
    root.add_child(panel)
    hud = Label.new()
    hud.add_theme_constant_override("outline_size",2)
    hud.text = "BUBBLE SANDBOX | "+VERSION
    hud.mouse_filter = Control.MOUSE_FILTER_IGNORE
    panel.add_child(hud)
    var instructions = Label.new()
    instructions.name = "GameControls"
    instructions.text = "WASD 移動  Shift 加速\n空白 跳躍 / 飛行上升\nF 走路↔飛行  Q/E 升降\nV 第一/第三人稱  B 建造\n左鍵放置  右鍵拆除\nR 旋轉  [ / ] 尺寸  G 吸附\nCtrl Z/Y 復原/重做\nHome 回出生點  Esc 選單\nF5 儲存  F9 讀取最近工程"
    instructions.set_anchors_and_offsets_preset(Control.PRESET_TOP_RIGHT)
    instructions.position = Vector2(-250,16)
    instructions.custom_minimum_size = Vector2(235,220)
    instructions.add_theme_constant_override("outline_size",4)
    instructions.mouse_filter = Control.MOUSE_FILTER_IGNORE
    root.add_child(instructions)
    var crosshair = Label.new()
    crosshair.name = "GameCrosshair"
    crosshair.text = "+"
    crosshair.add_theme_font_size_override("font_size",26)
    crosshair.add_theme_constant_override("outline_size",4)
    crosshair.set_anchors_and_offsets_preset(Control.PRESET_CENTER)
    crosshair.position = Vector2(-8,-19)
    crosshair.mouse_filter = Control.MOUSE_FILTER_IGNORE
    root.add_child(crosshair)
    hint = Label.new()
    hint.set_anchors_and_offsets_preset(Control.PRESET_BOTTOM_LEFT)
    hint.position = Vector2(18,-125)
    hint.custom_minimum_size = Vector2(1240,50)
    hint.add_theme_constant_override("outline_size",4)
    hint.mouse_filter = Control.MOUSE_FILTER_IGNORE
    root.add_child(hint)
    var bottom = HBoxContainer.new()
    bottom.name = "GameHotbar"
    bottom.set_anchors_and_offsets_preset(Control.PRESET_CENTER_BOTTOM)
    bottom.position = Vector2(-535,-65)
    bottom.add_theme_constant_override("separation",4)
    root.add_child(bottom)
    for i in range(mini(10,data.templates.size())):
        var button = Button.new()
        button.custom_minimum_size = Vector2(103,48)
        button.text = str((i+1)%10)+" "+str(data.templates[i].name)
        button.pressed.connect(select_hotbar.bind(i))
        bottom.add_child(button)
        bar_buttons.append(button)
    var center = CenterContainer.new()
    center.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
    center.mouse_filter = Control.MOUSE_FILTER_IGNORE
    root.add_child(center)
    menu = PanelContainer.new()
    menu.custom_minimum_size = Vector2(540,510)
    center.add_child(menu)
    var box = VBoxContainer.new()
    box.add_theme_constant_override("separation",8)
    menu.add_child(box)
    var title = Label.new()
    title.text = "泡泡地圖沙盒  v"+VERSION
    title.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
    title.add_theme_font_size_override("font_size",26)
    box.add_child(title)
    var desc = Label.new()
    desc.text = "拉比妹妹能走能飛 · 放置前預覽 · 10種積木\n這是獨立本機試玩，不是修改遊戲客戶端。\n自由放置：重疊／懸空也可放；Esc 交還滑鼠。"
    desc.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
    box.add_child(desc)
    menu_button(box,"開始 / 繼續逛街",func():set_menu(false))
    menu_button(box,"走路 / 飛行  [F]",toggle_flight)
    menu_button(box,"空白地圖（未儲存內容會保留備份）",func():backup_then_load("blank"))
    menu_button(box,"範例廣場（未儲存內容會保留備份）",func():backup_then_load("demo"))
    menu_button(box,"儲存 .bfmap 工程  [F5]",save_project)
    menu_button(box,"讀取自己的工程…",func():dialog.popup_centered_ratio(0.75))
    menu_button(box,"恢復上次退出的工程",func():load_project(save_root+"/autosave-last-session.bfmap.json"))
    menu_button(box,"開啟存檔資料夾",open_save_folder)
    menu_button(box,"退出（自動備份工程）",quit_sandbox)
    dialog = FileDialog.new()
    dialog.access = FileDialog.ACCESS_FILESYSTEM
    dialog.file_mode = FileDialog.FILE_MODE_OPEN_FILE
    dialog.filters = PackedStringArray(["*.bfmap.json ; BF地圖工程"])
    dialog.file_selected.connect(load_project)
    root.add_child(dialog)
    refresh_slot()

func menu_button(parent,text,fn):
    var button = Button.new()
    button.text = text
    button.custom_minimum_size.y = 38
    button.pressed.connect(fn)
    parent.add_child(button)

func set_menu(open):
    paused = open
    menu.visible = open
    if not testing and not smoke:
        Input.mouse_mode = Input.MOUSE_MODE_VISIBLE if open else Input.MOUSE_MODE_CAPTURED
    if open:
        player.velocity = Vector3.ZERO
        ghost.visible = false

func _notification(what):
    if what == NOTIFICATION_APPLICATION_FOCUS_OUT and is_instance_valid(menu) and not testing and not smoke:
        set_menu(true)
    if what == NOTIFICATION_WM_CLOSE_REQUEST:
        quit_sandbox()

func _unhandled_input(event):
    if testing or smoke or dialog.visible:
        return
    if event is InputEventKey and event.pressed and not event.echo:
        var key = event.physical_keycode
        if key == KEY_ESCAPE:
            set_menu(not paused)
            return
        if paused:
            return
        if key >= KEY_1 and key <= KEY_9:
            select_hotbar(key-KEY_1)
        elif key == KEY_0:
            select_hotbar(9)
        elif key == KEY_F:
            toggle_flight()
        elif key == KEY_V:
            first_person = not first_person
        elif key == KEY_B:
            building = not building
        elif key == KEY_G:
            snapping = not snapping
        elif key == KEY_R:
            angle = fmod(angle+(15 if event.shift_pressed else 90),360)
        elif key == KEY_BRACKETLEFT:
            size_factor = maxf(0.25,size_factor-0.25)
        elif key == KEY_BRACKETRIGHT:
            size_factor = minf(4,size_factor+0.25)
        elif key == KEY_Z and event.ctrl_pressed:
            undo_action()
        elif key == KEY_Y and event.ctrl_pressed:
            redo_action()
        elif key == KEY_HOME:
            respawn()
        elif key == KEY_F5:
            save_project()
        elif key == KEY_F9:
            load_latest()
    if paused:
        return
    if event is InputEventMouseMotion and Input.mouse_mode == Input.MOUSE_MODE_CAPTURED:
        yaw -= event.relative.x*0.0025
        pitch = clampf(pitch-event.relative.y*0.0025,-1.25,1.15)
    if event is InputEventMouseButton and event.pressed:
        if event.button_index == MOUSE_BUTTON_LEFT:
            commit_placement()
        elif event.button_index == MOUSE_BUTTON_RIGHT:
            remove_selected()
        elif event.button_index == MOUSE_BUTTON_WHEEL_UP:
            select_slot((current+1)%10)
        elif event.button_index == MOUSE_BUTTON_WHEEL_DOWN:
            select_slot((current+9)%10)

func input_direction():
    if testing or smoke:
        return forced_input
    var x = float(Input.is_physical_key_pressed(KEY_D))-float(Input.is_physical_key_pressed(KEY_A))
    var z = float(Input.is_physical_key_pressed(KEY_S))-float(Input.is_physical_key_pressed(KEY_W))
    var y = float(Input.is_physical_key_pressed(KEY_E) or (flying and Input.is_physical_key_pressed(KEY_SPACE)))-float(Input.is_physical_key_pressed(KEY_Q))
    return Vector3(x,y,z)

func _physics_process(dt):
    if not is_instance_valid(player):
        return
    update_camera()
    if paused:
        return
    var input = input_direction()
    var turn = Basis(Vector3.UP,yaw)
    var direction = turn*Vector3(input.x,0,input.z)
    var speed = 4.8
    if flying:
        direction = pivot.global_basis*Vector3(input.x,0,input.z)+Vector3.UP*input.y
        speed = 8.0
    if not testing and Input.is_physical_key_pressed(KEY_SHIFT):
        speed *= 2
    direction = direction.limit_length(1)
    if not features.get("walk_enabled",false) and not flying:
        direction = Vector3.ZERO
    var target = direction*speed
    player.velocity.x = move_toward(player.velocity.x,target.x,32*dt)
    player.velocity.z = move_toward(player.velocity.z,target.z,32*dt)
    if flying:
        player.velocity.y = move_toward(player.velocity.y,target.y,32*dt)
    else:
        if player.is_on_floor() and player.velocity.y < 0:
            player.velocity.y = 0
        player.velocity.y -= 18*dt
        if not testing and Input.is_physical_key_pressed(KEY_SPACE) and player.is_on_floor() and features.get("walk_enabled",false):
            player.velocity.y = 6
        step_up(direction*speed*dt)
    player.move_and_slide()
    if player.position.y < -25:
        respawn()
        toast("已跌出地圖，返回出生點。")
    if Vector2(direction.x,direction.z).length()>0.1:
        avatar.rotation.y = lerp_angle(avatar.rotation.y,atan2(-direction.x,-direction.z),minf(1,dt*12))
        animation_time += dt*10
        avatar.position.y = abs(sin(animation_time))*0.025 if not flying else sin(animation_time*.5)*.02
    else:
        avatar.position.y = 0
    var swing = sin(animation_time)*(.4 if direction.length()>.1 and not flying else .08 if flying else 0)
    avatar.get_node("RigLegL").rotation.x = swing
    avatar.get_node("RigLegR").rotation.x = -swing
    avatar.get_node("RigArmL").rotation.x = -swing*.6
    avatar.get_node("RigArmR").rotation.x = swing*.6
    avatar.visible = features.get("avatar_enabled",false) and not first_person
    update_camera()
    update_preview()

func step_up(motion):
    if not player.is_on_floor() or motion.length()<0.001:
        return
    if not player.test_move(player.global_transform,motion):
        return
    var raised = player.global_transform
    var probe = player.position+motion.normalized()*(RADIUS+0.08)+Vector3.UP*0.38
    var query = PhysicsRayQueryParameters3D.create(probe,probe-Vector3.UP*0.42,1,[player.get_rid()])
    var surface = get_world_3d().direct_space_state.intersect_ray(query)
    if surface.is_empty() or surface.normal.y<cos(player.floor_max_angle):
        return
    var rise = surface.position.y-player.position.y
    if rise<=0.015 or rise>0.365:
        return
    if player.test_move(raised,Vector3.UP*(rise+0.008)):
        return
    raised.origin.y += rise+0.008
    if player.test_move(raised,motion):
        return
    player.position.y += rise+0.008
    player.velocity.y = 0

func update_camera():
    pivot.position = player.position+Vector3(0,1.08,0)
    pivot.rotation = Vector3(pitch,yaw,0)
    camera.position = Vector3.ZERO
    if not first_person:
        var desired = pivot.to_global(Vector3(0,0,3.8))
        var query = PhysicsRayQueryParameters3D.create(pivot.global_position,desired,1,[player.get_rid()])
        var hit = get_world_3d().direct_space_state.intersect_ray(query)
        var distance = 3.8 if hit.is_empty() else maxf(0.18,pivot.global_position.distance_to(hit.position)-0.15)
        camera.position.z = distance

func toggle_flight():
    flying = not flying
    player.velocity = Vector3.ZERO
    toast("飛行：Q/E 或空白升降，仍會撞牆。" if flying else "行走：重力、跳躍與碰撞已啟用。")

func select_hotbar(index):
    select_slot(index)

func select_slot(index):
    current = index
    refresh_slot()

func refresh_slot():
    if not is_instance_valid(ghost):
        return
    ghost.mesh = data.meshes[data.templates[current].kind]
    for i in range(bar_buttons.size()):
        bar_buttons[i].modulate = Color("fff09c") if i==current else Color.WHITE

func update_preview():
    ghost.visible = building and features.get("ghost_preview_enabled",false) and not paused
    candidate = {}
    selection_id = ""
    if not ghost.visible:
        return
    var screen = get_viewport().get_visible_rect().size/2
    var origin = camera.project_ray_origin(screen)
    var dir = camera.project_ray_normal(screen)
    var query = PhysicsRayQueryParameters3D.create(origin,origin+dir*22,1,[player.get_rid()])
    var hit = get_world_3d().direct_space_state.intersect_ray(query)
    if hit.is_empty():
        ghost.visible = false
        placement_valid = false
        placement_reason = "準星需要指向22公尺內的地面或物件"
        return
    selection_id = str(hit.collider.get_meta("object_id",""))
    var t = data.templates[current]
    var size = Vector3(float(t.size[0]),float(t.size[1]),float(t.size[2]))*SCALE*size_factor
    var normal = hit.normal
    if normal.dot(dir)>0:
        normal = -normal
    var basis = Basis(Vector3.UP,-deg_to_rad(angle))
    var extent = abs(normal.dot(basis.x))*size.x/2+abs(normal.dot(basis.y))*size.y/2+abs(normal.dot(basis.z))*size.z/2
    var center = hit.position+normal*(extent+0.005)
    if snapping:
        center.x = snappedf(center.x,0.5)
        center.z = snappedf(center.z,0.5)
    candidate = {"id":"pending", "prefab":t.kind,"position":data.to_bf(center),"size":[float(t.size[0])*size_factor,float(t.size[1])*size_factor,float(t.size[2])*size_factor],"rotation":angle,"steps":16 if t.kind in ["curved_ramp","cylinder","arch_wall"] else 4}
    ghost.position = center
    ghost.rotation.y = -deg_to_rad(angle)
    ghost.scale = Vector3.ONE*size_factor
    placement_reason = validate_candidate(candidate)
    placement_valid = placement_reason == ""
    ghost_material.albedo_color = Color(0.28,1,0.55,.38) if placement_valid else Color(1,.24,.25,.42)

func validate_candidate(o):
    if not features.get("ghost_preview_enabled",false):
        return "預覽未啟用"
    if scene_data.objects.size()>=1000:
        return "工程已達1000物件上限"
    var size = Vector3(float(o.size[0]),float(o.size[1]),float(o.size[2]))*SCALE
    var center = data.bf(o.position)
    var floor_data = scene_data.objects[0]
    var floor_center = data.bf(floor_data.position)
    var half_x = float(floor_data.size[0])*SCALE/2
    var half_z = float(floor_data.size[2])*SCALE/2
    var basis = Basis(Vector3.UP,-deg_to_rad(float(o.rotation)))
    var ex = abs(basis.x.x)*size.x/2+abs(basis.z.x)*size.z/2
    var ez = abs(basis.x.z)*size.x/2+abs(basis.z.z)*size.z/2
    if abs(center.x-floor_center.x)+ex>half_x or abs(center.z-floor_center.z)+ez>half_z:
        return "超出地圖主地板"
    # Triangle-mesh queries alone miss a box fully contained inside another
    # closed mesh. Test conservative oriented bounds as well (touching is OK).
    for other in scene_data.objects:
        if str(other.id)!="floor" and str(other.prefab)!="spawn" and bounds_overlap(o,other):
            return "與既有物件外框重疊"
    var shape = BoxShape3D.new()
    shape.size = (size-Vector3.ONE*0.02).max(Vector3.ONE*0.01)
    var query = PhysicsShapeQueryParameters3D.new()
    query.shape = shape
    query.transform = Transform3D(basis,center)
    query.collision_mask = 3
    query.margin = 0.001
    if not get_world_3d().direct_space_state.intersect_shape(query,1).is_empty():
        return "與物件或角色重疊（弧形／拱門採保守外框檢查）"
    var bottom = center-Vector3.UP*size.y/2
    var support_query = PhysicsRayQueryParameters3D.create(bottom+Vector3.UP*.12,bottom-Vector3.UP*.12,1)
    var support = get_world_3d().direct_space_state.intersect_ray(support_query)
    if support.is_empty() or abs(support.normal.y)<0.5:
        return "底部沒有支撐，不能懸空"
    return ""

func bounds_overlap(a,b):
    var ca = data.bf(a.position)
    var cb = data.bf(b.position)
    var sa = Vector3(float(a.size[0]),float(a.size[1]),float(a.size[2]))*SCALE/2
    var sb = Vector3(float(b.size[0]),float(b.size[1]),float(b.size[2]))*SCALE/2
    if abs(ca.y-cb.y)>=sa.y+sb.y-0.012:
        return false
    var ba = Basis(Vector3.UP,-deg_to_rad(float(a.get("rotation",0))))
    var bb = Basis(Vector3.UP,-deg_to_rad(float(b.get("rotation",0))))
    for axis in [ba.x,ba.z,bb.x,bb.z]:
        var radius_a = abs(axis.dot(ba.x))*sa.x+abs(axis.dot(ba.z))*sa.z
        var radius_b = abs(axis.dot(bb.x))*sb.x+abs(axis.dot(bb.z))*sb.z
        if abs((ca-cb).dot(axis))>=radius_a+radius_b-0.012:
            return false
    return true

func commit_placement():
    if not building or not features.get("ghost_preview_enabled",false) or candidate.is_empty():
        return false
    var reason = validate_candidate(candidate)
    if reason != "":
        toast(reason)
        return false
    serial += 1
    var o = candidate.duplicate(true)
    o.id = "sb_"+str(Time.get_ticks_usec())+"_"+str(serial)
    add_object(o)
    history.append({"kind":"add","object":o.duplicate(true)})
    future.clear()
    toast("已放置 "+str(data.template(o.prefab).name)+"；Ctrl+Z 可復原")
    candidate = {}
    return true

func add_object(o):
    scene_data.objects.append(o)
    var node = data.make_object(o)
    if node != null:
        world_root.add_child(node)
        objects[str(o.id)] = node

func erase_object(id):
    if id == "floor" or not objects.has(id):
        return null
    var saved = null
    for i in range(scene_data.objects.size()):
        if str(scene_data.objects[i].id)==id:
            saved = scene_data.objects[i].duplicate(true)
            scene_data.objects.remove_at(i)
            break
    var node = objects[id]
    world_root.remove_child(node)
    node.queue_free()
    objects.erase(id)
    return saved

func remove_selected():
    if not building:
        return
    var saved = erase_object(selection_id)
    if saved != null:
        history.append({"kind":"remove","object":saved})
        future.clear()

func undo_action():
    if history.is_empty():
        return
    var op = history.pop_back()
    if op.kind=="add":
        erase_object(str(op.object.id))
    else:
        add_object(op.object.duplicate(true))
    future.append(op)

func redo_action():
    if future.is_empty():
        return
    var op = future.pop_back()
    if op.kind=="add":
        add_object(op.object.duplicate(true))
    else:
        erase_object(str(op.object.id))
    history.append(op)

func load_builtin(which):
    replace_scene(JSON.parse_string(FileAccess.get_file_as_string("res://assets/"+which+".bfmap.json")))

func replace_scene(value):
    for node in objects.values():
        world_root.remove_child(node)
        node.queue_free()
    objects.clear()
    scene_data = value.duplicate(true)
    for o in scene_data.objects:
        if str(o.prefab)=="spawn":
            continue
        var node = data.make_object(o)
        world_root.add_child(node)
        objects[str(o.id)] = node
    var floor_mesh = objects["floor"].get_child(0)
    var shader = Shader.new()
    shader.code = "shader_type spatial; varying vec3 wp; void vertex(){wp=(MODEL_MATRIX*vec4(VERTEX,1.0)).xyz;} void fragment(){float c=mod(floor(wp.x/2.0)+floor(wp.z/2.0),2.0); ALBEDO=mix(vec3(0.36,0.48,0.36),vec3(0.43,0.55,0.42),c); ROUGHNESS=1.0;}"
    var ground_material = ShaderMaterial.new()
    ground_material.shader = shader
    floor_mesh.material_override = ground_material
    history.clear()
    future.clear()
    respawn()

func respawn():
    var spawn = Vector3(0,0,10)
    for o in scene_data.get("objects",[]):
        if str(o.prefab)=="spawn" and str(o.get("team",""))=="red":
            spawn = data.bf(o.position)-Vector3.UP*2
            break
    player.position = spawn+Vector3.UP*.04
    player.velocity = Vector3.ZERO
    forced_input = Vector3.ZERO
    update_camera()

func toast(text):
    notice = text
    notice_until = Time.get_ticks_msec()/1000.0+6

func _process(_dt):
    if not is_instance_valid(hud):
        return
    var p = data.to_bf(player.position)
    hud.text = "  BUBBLE SANDBOX  v"+VERSION+"  |  "+("飛行" if flying else "行走")+"  "+("第一人稱" if first_person else "第三人稱")+"  |  "+str(Engine.get_frames_per_second())+" FPS\n  "+str(scene_data.get("title",""))+"  ·  "+str(scene_data.get("objects",[]).size())+"個物件  ·  X %.1f  Y %.1f  Z %.1f"%[p[0],p[1],p[2]]+"\n  "+str(data.templates[current].name)+"  尺寸×%.2f  角度%.0f°  "%[size_factor,angle]+("網格吸附" if snapping else "自由位置")
    var build_status = "建造已關閉 [B]" if not building else ("綠色：左鍵放置" if placement_valid else "紅色："+placement_reason)
    hint.text = build_status+"\n"+notice

func folder_ready():
    return DirAccess.make_dir_recursive_absolute(ProjectSettings.globalize_path(save_root)) in [OK,ERR_ALREADY_EXISTS]

func save_to(path):
    var output = scene_data.duplicate(true)
    output.schemaVersion = 1
    output.editorVersion = VERSION
    # Godot JSON parses all numbers as doubles. Keep the installed map ID an
    # integer so v0's ownership check matches "188", not "188.0" (which would
    # allocate a new map instead of updating the user's existing one).
    if output.get("installation",null) is Dictionary and output.installation.has("id"):
        var id=output.installation.id
        if not (id is int or id is float) or not is_finite(float(id)) or float(id)!=floor(float(id)):
            return false
        output.installation.id=int(id)
    for o in output.objects:
        if o.has("steps"):
            o.steps = int(o.steps)
    var f = FileAccess.open(path,FileAccess.WRITE)
    if f == null:
        return false
    # Preserve source double precision across walk-only preview roundtrips.
    f.store_string(JSON.stringify(output,"\t",true,true))
    f.close()
    return true

func save_project():
    if not folder_ready():
        toast("無法建立存檔資料夾")
        return
    var stamp = Time.get_datetime_string_from_system().replace(":","-").replace("T","_")
    var path = save_root+"/bfmap-"+stamp+".bfmap.json"
    if save_to(path):
        toast("已儲存："+ProjectSettings.globalize_path(path))
    else:
        toast("儲存失敗，請檢查可用空間與權限")

func validate_scene(s):
    if not s is Dictionary or int(s.get("schemaVersion",0))!=1 or str(s.get("coordinateSystem",""))!="game-left-handed-y-up":
        return "不是支援的BF工程格式"
    if not s.get("objects",null) is Array or s.objects.size()<3 or s.objects.size()>1000:
        return "物件數需3至1000"
    var ids = {}
    var floor_found = false
    var red = 0
    var blue = 0
    for o in s.objects:
        if not o is Dictionary:
            return "物件格式錯誤"
        var id = str(o.get("id",""))
        if id=="" or ids.has(id):
            return "物件ID重複或缺少"
        ids[id] = true
        var kind = str(o.get("prefab",""))
        if kind!="spawn" and data.template(kind)==null:
            return "Alpha1只支援10種積木，尚不支援這個原生物件："+kind
        if o.has("texture_id"):
            return "Alpha1尚未支援舊工程自選貼圖；請先用純色積木工程測試"
        if kind=="stairs" and int(o.get("steps",4))!=4:
            return "Alpha1階梯固定4階，尚不支援這個階數"
        if kind in ["curved_ramp","cylinder","arch_wall"] and int(o.get("steps",16))!=16:
            return "Alpha1曲面固定16細分"
        if o.has("arc") and abs(float(o.arc)-90)>0.001:
            return "Alpha1尚未支援自選弧度"
        if o.has("thickness"):
            return "Alpha1尚未支援自選牆厚"
        for field in ["position","size"]:
            if not o.get(field,null) is Array or o[field].size()!=3:
                return "座標／尺寸錯誤"
            for n in o[field]:
                if not (n is float or n is int) or not is_finite(float(n)) or abs(float(n))>100000:
                    return "非有限或超範圍的數值"
                if field=="size" and float(n)<=0:
                    return "尺寸必須大於0"
        var rot = o.get("rotation",0)
        if not (rot is float or rot is int) or not is_finite(float(rot)):
            return "旋轉角度錯誤"
        if id=="floor":
            floor_found = kind=="platform" and fmod(float(rot),360)==0
        if kind=="spawn":
            red += int(str(o.get("team",""))=="red")
            blue += int(str(o.get("team",""))=="blue")
    if not floor_found or red==0 or blue==0:
        return "需要主地板與紅藍出生點"
    return ""

func load_project(path):
    if not FileAccess.file_exists(path):
        toast("找不到存檔："+path)
        return false
    var value = JSON.parse_string(FileAccess.get_file_as_string(path))
    var reason = validate_scene(value)
    if reason!="":
        toast("未載入："+reason+"；目前工程保持原狀")
        return false
    # Our internal floor lookup is explicit, not dependent on incoming file order.
    var floor_index = 0
    for i in range(value.objects.size()):
        if str(value.objects[i].id)=="floor":
            floor_index = i
            break
    var floor_item = value.objects.pop_at(floor_index)
    value.objects.push_front(floor_item)
    if not testing:
        backup_current()
    replace_scene(value)
    toast("已載入："+path)
    return true

func load_latest():
    if not folder_ready():
        return
    var files = DirAccess.get_files_at(save_root)
    files.sort()
    files.reverse()
    for file in files:
        if file.begins_with("bfmap-") and file.ends_with(".bfmap.json"):
            load_project(save_root+"/"+file)
            return
    toast("尚無手動存檔，可先按 F5")

func backup_current():
    if folder_ready():
        var stamp = Time.get_datetime_string_from_system().replace(":","-").replace("T","_")
        save_to(save_root+"/backup-before-change-"+stamp+"-"+str(Time.get_ticks_msec())+".bfmap.json")

func backup_then_load(which):
    backup_current()
    load_builtin(which)
    toast("已開啟範本；原工程已另存為 backup-before-change 備份，不會被退出存檔覆蓋。")

func open_save_folder():
    if folder_ready():
        OS.shell_open(ProjectSettings.globalize_path(save_root))

func quit_sandbox():
    if not testing and not smoke:
        if folder_ready():
            save_to(save_root+"/autosave-last-session.bfmap.json")
    Input.mouse_mode = Input.MOUSE_MODE_VISIBLE
    get_tree().quit()

func wait_frames(count):
    for i in range(count):
        await get_tree().physics_frame

func check(name,value):
    checks.append({"name":name,"pass":bool(value)})
    if not value:
        push_error("FAIL "+name)

func report_path():
    for a in args:
        if a.begins_with("--report="):
            return a.substr(9)
    return "user://QA-result.json"

func run_tests():
    load_builtin("blank")
    yaw = 0
    pitch = -0.22
    player.position = Vector3(0,.05,10)
    await wait_frames(40)
    check("floor supports walking actor",player.is_on_floor() and abs(player.position.y)<.1)
    var start = player.position
    forced_input = Vector3(0,0,-1)
    await wait_frames(90)
    forced_input = Vector3.ZERO
    var walk_delta = start.distance_to(player.position)
    check("walking feature branch",walk_delta>2 if features.get("walk_enabled",false) else walk_delta<.1)
    check("avatar feature branch",avatar.visible==features.get("avatar_enabled",false))
    building = true
    update_preview()
    check("preview feature branch",ghost.visible if features.get("ghost_preview_enabled",false) else not ghost.visible)
    if args.has("--self-test"):
        await detailed_tests()
    var failed = checks.filter(func(c):return not c.pass).size()
    var result = {"version":VERSION,"features":features,"checks":checks,"failed":failed,"walk_delta":walk_delta,"objects":scene_data.objects.size(),"game_client_modified":false,"original_game_movement_calibrated":false}
    var file = FileAccess.open(report_path(),FileAccess.WRITE)
    if file!=null:
        file.store_string(JSON.stringify(result,"\t"))
        file.close()
    print("SANDBOX_ACCEPTANCE "+JSON.stringify(result))
    get_tree().quit(0 if failed==0 else 1)

func detailed_tests():
    var wall = {"id":"test_wall","prefab":"wall","position":[0,7.5,60],"size":[60,15,6],"rotation":0,"steps":4}
    add_object(wall)
    player.position = Vector3(0,.04,0)
    player.velocity = Vector3.ZERO
    forced_input = Vector3(0,0,-1)
    await wait_frames(240)
    forced_input = Vector3.ZERO
    check("wall blocks player",player.position.z>-5.5 and player.position.z<-4)
    erase_object("test_wall")
    player.position = Vector3(10,0,0)
    player.velocity = Vector3.ZERO
    flying = true
    forced_input = Vector3(0,1,0)
    await wait_frames(90)
    forced_input = Vector3.ZERO
    check("flight ascends",player.position.y>4)
    flying = false
    await wait_frames(180)
    check("return from flight lands",player.is_on_floor() and abs(player.position.y)<.1)
    var ramp = {"id":"test_ramp","prefab":"ramp","position":[0,7.5,40],"size":[60,15,80],"rotation":0,"steps":4}
    add_object(ramp)
    player.position = Vector3(0,.04,1)
    player.velocity = Vector3.ZERO
    forced_input = Vector3(0,0,-1)
    var highest = 0.0
    for i in range(200):
        await get_tree().physics_frame
        highest = maxf(highest,player.position.y)
    forced_input = Vector3.ZERO
    check("ramp supports ascent",highest>1.0)
    erase_object("test_ramp")
    var stairs = {"id":"test_stairs","prefab":"stairs","position":[0,6,30],"size":[40,12,60],"rotation":0,"steps":4}
    add_object(stairs)
    player.position = Vector3(0,.04,1)
    player.velocity = Vector3.ZERO
    forced_input = Vector3(0,0,-1)
    highest = 0
    for i in range(200):
        await get_tree().physics_frame
        highest = maxf(highest,player.position.y)
    forced_input = Vector3.ZERO
    check("stairs support ascent",highest>.9)
    erase_object("test_stairs")
    player.position = Vector3(10,.04,10)
    player.velocity = Vector3.ZERO
    await wait_frames(10)
    var count = scene_data.objects.size()
    candidate = {"id":"pending","prefab":"box","position":[0,10.05,0],"size":[25,20,25],"rotation":0,"steps":4}
    check("supported empty placement valid",validate_candidate(candidate)=="")
    check("ghost is not a collision body",ghost is MeshInstance3D and ghost.get_child_count()==0)
    check("preview does not alter scene",scene_data.objects.size()==count)
    check("commit supported object",commit_placement() and scene_data.objects.size()==count+1)
    await wait_frames(3)
    candidate = {"id":"pending","prefab":"box","position":[0,10.05,0],"size":[25,20,25],"rotation":0,"steps":4}
    check("overlap placement follows configured policy",(validate_candidate(candidate)=="")==features.get("free_placement_enabled",false))
    candidate.position = [0,100,0]
    check("floating placement follows configured policy",(validate_candidate(candidate)=="")==features.get("free_placement_enabled",false))
    candidate.position = [1000,10,0]
    check("outside floor placement follows configured policy",(validate_candidate(candidate)=="")==features.get("free_placement_enabled",false))
    undo_action()
    check("undo removes placed object",scene_data.objects.size()==count)
    redo_action()
    check("redo restores placed object",scene_data.objects.size()==count+1)
    var saved = scene_data.duplicate(true)
    var ids = scene_data.objects.map(func(o):return str(o.id))
    check("avatar and preview not serialized",not ids.has("Lavi_EditorOnly") and not ids.has("pending") and not ids.has("PlacementPreview_NotSaved_NoCollision"))
    folder_ready()
    var path = save_root+"/QA-roundtrip.bfmap.json"
    check("save succeeds",save_to(path))
    check("load/save compatible project",load_project(path) and same_objects(scene_data.objects,saved.objects))
    scene_data.installation={"id":188.0,"key":"rel_BFEditor_0188","game_root":"QA_ONLY"}
    var owner_path=save_root+"/QA-installed-id.bfmap.json"
    var owner_saved=save_to(owner_path)
    check("installed map ID remains integer for update ownership",owner_saved and FileAccess.get_file_as_string(owner_path).contains("\"id\": 188,"))
    scene_data.erase("installation")
    var invalid = scene_data.duplicate(true)
    invalid.objects.append({"id":"native_test","prefab":"native","position":[0,0,0],"size":[1,1,1]})
    check("unsupported native import rejected",validate_scene(invalid)!="")
    var count_before_batch = scene_data.objects.size()
    var placed = 0
    for x in range(10):
        for z in range(10):
            candidate = {"id":"pending","prefab":"box","position":[-120+x*10,2.55,30+z*10],"size":[5,5,5],"rotation":0,"steps":4}
            if commit_placement():
                placed += 1
    await wait_frames(3)
    check("100 consecutive placements",placed==100 and scene_data.objects.size()==count_before_batch+100)
    for i in range(100):
        undo_action()
    await wait_frames(3)
    check("100 undos remove map and collision objects",scene_data.objects.size()==count_before_batch and objects.size()==count_before_batch)
    var previous_flying = flying
    var previous_angle = angle
    testing = false
    var event = InputEventKey.new()
    event.pressed = true
    event.physical_keycode = KEY_F
    _unhandled_input(event)
    var toggled = flying!=previous_flying
    event.physical_keycode = KEY_R
    _unhandled_input(event)
    testing = true
    check("F and R key handlers route to flight and rotation",toggled and angle!=previous_angle)
    flying = previous_flying
    angle = previous_angle
    set_menu(true)
    var p = player.position
    forced_input = Vector3(1,0,0)
    await wait_frames(10)
    check("menu stops movement and hides ghost",player.position==p and not ghost.visible)
    forced_input = Vector3.ZERO
    set_menu(false)

func run_smoke():
    set_menu(false)
    if args.has("--front"):
        yaw = PI
    await wait_frames(20)
    for i in range(240):
        await RenderingServer.frame_post_draw
    var image = get_viewport().get_texture().get_image()
    for a in args:
        if a.begins_with("--screenshot="):
            image.save_png(a.substr(13))
    print("SMOKE_RENDER "+str(image.get_size()))
    print("SMOKE_FPS "+str(Engine.get_frames_per_second())+" CAMERA "+str(camera.global_position)+" PLAYER "+str(player.position))
    for id in objects:
        print("OBJECT "+str(id)+" "+str(objects[id].global_position))
    get_tree().quit()

func same_objects(a,b):
    if a.size()!=b.size():
        return false
    for i in range(a.size()):
        if str(a[i].id)!=str(b[i].id) or str(a[i].prefab)!=str(b[i].prefab):
            return false
        for field in ["position","size"]:
            for k in range(3):
                if abs(float(a[i][field][k])-float(b[i][field][k]))>0.000001:
                    return false
        if abs(float(a[i].get("rotation",0))-float(b[i].get("rotation",0)))>0.000001 or int(a[i].get("steps",4))!=int(b[i].get("steps",4)):
            return false
    return true
