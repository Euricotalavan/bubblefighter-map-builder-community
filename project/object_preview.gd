extends SubViewportContainer

var view: SubViewport
var content: Node3D
var camera: Camera3D
var orbit=0.55
var elevation=0.32
var radius=1.0
var zoom=1.0
var redraws=0
var shown_parts=0
var shown_label=""
var display_mode=0
var generation=0
var last_definition={}
var last_data
var collision_parts=0

func setup():
    custom_minimum_size=Vector2(260,170)
    stretch=true
    mouse_filter=Control.MOUSE_FILTER_STOP
    tooltip_text="拖曳旋轉預覽，滾輪縮放；不影響地圖／不產生碰撞"
    view=SubViewport.new();view.size=Vector2i(520,340)
    view.own_world_3d=true;view.render_target_update_mode=SubViewport.UPDATE_DISABLED
    add_child(view)
    var environment=WorldEnvironment.new()
    var env=Environment.new();env.background_mode=Environment.BG_COLOR;env.background_color=Color("18212e")
    env.ambient_light_source=Environment.AMBIENT_SOURCE_COLOR;env.ambient_light_color=Color.WHITE;env.ambient_light_energy=.75
    environment.environment=env;view.add_child(environment)
    var light=DirectionalLight3D.new();light.rotation_degrees=Vector3(-40,-35,0);light.light_energy=.9;view.add_child(light)
    content=Node3D.new();view.add_child(content)
    camera=Camera3D.new();camera.current=true;camera.fov=45;view.add_child(camera)

func show_definition(definition,data):
    generation+=1
    last_definition=definition;last_data=data;collision_parts=0
    for child in content.get_children():content.remove_child(child);child.free()
    shown_label=str(definition.get("name","物件"));shown_parts=0
    var bounds=AABB();var first=true
    for part in definition.get("parts",[]):
        var physical=data.native_character_collision(part,definition)
        var rendered=not part.get("ignore_render",false)
        if part.get("faces",[]).is_empty() or (display_mode==0 and not rendered) or (display_mode==1 and not physical):continue
        var packed=data.mesh_for(part)
        if packed.vertices.is_empty():continue
        var mesh=MeshInstance3D.new();mesh.mesh=packed.mesh
        var texture=str(part.get("texture",""));var missing=texture!="" and not FileAccess.file_exists(texture)
        mesh.material_override=data.material_for("" if missing else texture,Color("d264c0") if missing else Color("9cbcd5") if definition.get("proxy",false) else Color(str(definition.get("color","#ffffff"))))
        if display_mode==1 or not rendered:
            var diagnostic=StandardMaterial3D.new();diagnostic.albedo_color=Color("eea544") if physical else Color("58bddc");diagnostic.shading_mode=BaseMaterial3D.SHADING_MODE_UNSHADED;diagnostic.cull_mode=BaseMaterial3D.CULL_DISABLED
            mesh.material_override=diagnostic
        mesh.set_meta("native_part_name",str(part.get("name","")))
        content.add_child(mesh);shown_parts+=1
        if physical:collision_parts+=1
        var box=mesh.mesh.get_aabb()
        bounds=box if first else bounds.merge(box);first=false
    content.position=-bounds.get_center()
    radius=maxf(bounds.size.length()/2,.02)
    orbit=.55;elevation=.32;zoom=1.0
    camera.near=maxf(.0001,radius/10000);camera.far=maxf(100,radius*30)
    update_camera()

func update_camera():
    var aspect=float(view.size.x)/maxf(1,view.size.y)
    var vfov=deg_to_rad(camera.fov)/2
    var half=minf(vfov,atan(tan(vfov)*aspect))
    var distance=radius/maxf(.02,sin(half))*1.12*zoom
    camera.position=Vector3(sin(orbit)*cos(elevation),sin(elevation),cos(orbit)*cos(elevation))*distance
    camera.look_at(Vector3.ZERO,Vector3.UP)
    view.render_target_update_mode=SubViewport.UPDATE_ONCE;redraws+=1

func _gui_input(event):
    if event is InputEventMouseMotion and event.button_mask&MOUSE_BUTTON_MASK_LEFT:
        orbit-=event.relative.x*.012;elevation=clampf(elevation+event.relative.y*.01,-1.4,1.4);update_camera();accept_event()
    elif event is InputEventMouseButton and event.pressed:
        if event.button_index in [MOUSE_BUTTON_WHEEL_UP,MOUSE_BUTTON_WHEEL_DOWN]:
            zoom=clampf(zoom*(.85 if event.button_index==MOUSE_BUTTON_WHEEL_UP else 1.18),.35,4);update_camera();accept_event()

func set_display_mode(mode):
    display_mode=clampi(int(mode),0,2)
    if last_data!=null and not last_definition.is_empty():show_definition(last_definition,last_data)
