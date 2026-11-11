extends "res://world_alpha1.gd"

var library = {}
var runtime_defs = {}
var object_keys = {}
var runtime_textures = {}
var geometry_cache = {}
var texture_cache = {}
var native_flag_cache = {}
const LocalGeometry=preload("res://local_geometry.gd")
var local_base_colors={}
var local_geometry_builds=0

func load_assets():
    super.load_assets()
    library = JSON.parse_string(FileAccess.get_file_as_string("res://assets/v0_library.json"))
    for t in library.templates:
        t["legacy_unreviewed"]=true # Kept for old-project compatibility, hidden from the reviewed catalogue.
        templates.append(t)
        runtime_defs[t.kind] = t
    if FileAccess.file_exists("res://assets/alpha15_catalog.json"):
        var catalogue=JSON.parse_string(FileAccess.get_file_as_string("res://assets/alpha15_catalog.json"))
        library["catalogue_groups"]=catalogue.get("groups",{})
        for t in catalogue.get("templates",[]):
            templates.append(t);runtime_defs[t.kind]=t
            if not library.families.has(t.family):library.families.append(t.family)

func receive_packet(packet):
    object_keys = packet.get("object_definitions",{})
    runtime_textures.merge(packet.get("textures",{}),true)
    for key in packet.get("definitions",{}):
        var t = packet.definitions[key]
        t.kind = key
        t.color = "#d1c8b9"
        runtime_defs[key] = t

func template(kind):
    if runtime_defs.has(kind):
        return runtime_defs[kind]
    return super.template(kind)

func key_for(o):
    if object_keys.has(str(o.id)):
        return object_keys[str(o.id)]
    if str(o.prefab)=="native":
        return "native:"+str(o.asset_id)
    return str(o.prefab)

func texture_file(tid):
    if runtime_textures.has(tid):
        return runtime_textures[tid]
    for t in library.textures:
        if str(t.id)==str(tid):
            return t.file
    return ""

func material_for(file,color=Color.WHITE):
    var key = str(file)+str(color)
    if materials.has(key):
        return materials[key]
    var m = StandardMaterial3D.new()
    m.albedo_color = color
    m.roughness = .9
    m.cull_mode = BaseMaterial3D.CULL_DISABLED
    if file!="":
        if not texture_cache.has(file):
            var image = Image.load_from_file(file)
            if image!=null:
                texture_cache[file] = ImageTexture.create_from_image(image)
        if texture_cache.has(file):
            m.albedo_texture = texture_cache[file]
            m.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA_SCISSOR
            m.alpha_scissor_threshold = .5
    materials[key] = m
    return m

func mesh_for(part,factor=Vector3.ONE):
    var vs = PackedVector3Array()
    var ns = PackedVector3Array()
    var uvs = PackedVector2Array()
    for f in part.faces:
        var a = bf(part.vertices[int(f[0])])*factor
        var b = bf(part.vertices[int(f[1])])*factor
        var c = bf(part.vertices[int(f[2])])*factor
        var n = -(b-a).cross(c-a).normalized()
        for index in f:
            vs.append(bf(part.vertices[int(index)])*factor)
            ns.append(n)
            var coords = part.get("uv",[])
            var uv = coords[int(index)] if int(index)<coords.size() else [0,0]
            uvs.append(Vector2(float(uv[0]),float(uv[1])))
    var ar = []
    ar.resize(Mesh.ARRAY_MAX)
    ar[Mesh.ARRAY_VERTEX] = vs
    ar[Mesh.ARRAY_NORMAL] = ns
    ar[Mesh.ARRAY_TEX_UV] = uvs
    var mesh = ArrayMesh.new()
    if not vs.is_empty():
        mesh.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES,ar)
    return {"mesh":mesh,"vertices":vs}

func ensure_preview(key):
    if meshes.has(key):
        return
    var t = template(key)
    var all = {"vertices":[],"faces":[],"uv":[]}
    for p in t.parts:
        var offset = all.vertices.size()
        all.vertices.append_array(p.vertices)
        all.uv.append_array(p.uv)
        for f in p.faces:
            all.faces.append([int(f[0])+offset,int(f[1])+offset,int(f[2])+offset])
    meshes[key] = mesh_for(all).mesh

func make_object(o):
    if str(o.prefab) in ["spawn","reference"]:
        return marker_object(o)
    if str(o.id)=="floor":
        if o.get("bounds_only",false):
            var empty = Node3D.new()
            empty.name = "FloorBoundsOnly"
            empty.set_meta("object_id","floor")
            return empty
        var floor_body = super.make_object(o)
        floor_body.collision_layer = 5
        if o.has("texture_id"):
            floor_body.get_child(0).material_override = material_for(texture_file(o.texture_id))
        return floor_body
    if str(o.prefab) in LocalGeometry.KINDS:prepare_local_object(o)
    var key = key_for(o)
    if not runtime_defs.has(key):
        var body = super.make_object(o)
        if body!=null:
            body.collision_layer = 5
        return body
    var t = runtime_defs[key]
    var factor = Vector3.ONE
    for i in range(3):
        factor[i] = float(o.size[i])/float(t.size[i]) if abs(float(t.size[i]))>0.000001 else 1
    var body = StaticBody3D.new()
    body.name = str(o.id)
    body.position = bf(o.position)
    body.rotation.y = -deg_to_rad(float(o.get("rotation",0)))
    body.set_meta("object_id",str(o.id))
    body.collision_layer = 5
    body.collision_mask = 0
    var pick_body = StaticBody3D.new()
    pick_body.name="EditorPickOnly"
    pick_body.collision_layer=4;pick_body.collision_mask=0
    pick_body.set_meta("object_id",str(o.id))
    # Attach edit-only body after render children to keep existing mesh lookup stable.
    for part in t.parts:
        var packed = mesh_for(part,factor)
        var mesh = MeshInstance3D.new()
        mesh.mesh = packed.mesh
        mesh.material_override = material_for(part.get("texture",""),Color(str(part.get("color","#ffffff"))))
        mesh.visible = not part.get("ignore_render",false)
        body.add_child(mesh)
        var physical = native_character_collision(part,t,o)
        if physical or mesh.visible:
            var shape = ConcavePolygonShape3D.new()
            shape.set_faces(packed.vertices)
            shape.backface_collision = true
            var collision = CollisionShape3D.new()
            collision.shape = shape
            if physical:body.add_child(collision)
            else:pick_body.add_child(collision)
    body.add_child(pick_body)
    return body

func marker_object(o):
    var body = StaticBody3D.new()
    body.name = str(o.id)
    body.set_meta("object_id",str(o.id))
    body.position = bf(o.position)
    body.rotation.y = -deg_to_rad(float(o.get("rotation",0)))
    body.collision_layer = 4
    body.collision_mask = 0
    var mesh = MeshInstance3D.new()
    var shape = BoxShape3D.new()
    if str(o.prefab)=="reference":
        mesh.free()
        var actor = make_avatar()
        actor.position.y = -float(o.size[1])*SCALE/2
        body.add_child(actor)
        shape.size = Vector3(float(o.size[0]),float(o.size[1]),float(o.size[2]))*SCALE
    else:
        body.position.y -= 2
        var cylinder = CylinderMesh.new()
        cylinder.top_radius = .42
        cylinder.bottom_radius = .42
        cylinder.height = .08
        mesh.mesh = cylinder
        mesh.material_override = material_for("",Color("e76c72") if str(o.get("team","red"))=="red" else Color("6baae8"))
        body.add_child(mesh)
        shape.size = Vector3(.8,.15,.8)
    var collision = CollisionShape3D.new()
    collision.shape = shape
    body.add_child(collision)
    return body

func native_character_collision(part,t,o={}):
    if o.get("template_background",false):return false
    if str(t.get("source_prefab","native" if str(t.get("kind","")).begins_with("native:") else "box"))!="native":return part.get("collision",true)
    var property=str(part.get("property",""))+str(part.get("surface_property",""))
    if not native_flag_cache.has(property):
        var ground=RegEx.new();ground.compile("<\\s*ground(?:\\s|/|>)")
        var ignore=RegEx.new();ignore.compile("<\\s*ignoreCollision(?:\\s|/|>)")
        native_flag_cache[property]=ground.search(property)!=null and ignore.search(property)==null
    return native_flag_cache[property]

func set_pick_enabled(body,enabled):
    if body is CollisionObject3D:
        if enabled:body.collision_layer|=4
        else:body.collision_layer&=~4
    for child in body.get_children():
        if child is CollisionObject3D:set_pick_enabled(child,enabled)

func prepare_local_object(obj):
    var id=str(obj.id);var old=key_for(obj)
    if not local_base_colors.has(id):
        if runtime_defs.has(old):local_base_colors[id]=str(runtime_defs[old].parts[0].get("color","#ffffff"))
        else:
            var base=template(str(obj.prefab));local_base_colors[id]=str(base.get("color","#ffffff")) if base!=null else "#ffffff"
    var key="local:"+id
    runtime_defs[key]=LocalGeometry.definition(obj,texture_file(str(obj.get("texture_id",""))),local_base_colors[id])
    object_keys[id]=key;local_geometry_builds+=1

func refresh_local_material(obj):
    var id=str(obj.id);var key=key_for(obj);var file=texture_file(str(obj.get("texture_id","")))
    if key.begins_with("local:") and runtime_defs.has(key):
        for part in runtime_defs[key].parts:
            part.texture=file;part.color="#ffffff" if file!="" else local_base_colors.get(id,"#ffffff")
    return material_for(file,Color("#ffffff" if file!="" else local_base_colors.get(id,"#829a80" if id=="floor" else "#ffffff")))

func forget_local_object(id):
    var key="local:"+str(id);runtime_defs.erase(key)
    if str(object_keys.get(str(id),"")).begins_with("local:"):object_keys.erase(str(id))

func clear_local_edits():
    for key in runtime_defs.keys():
        if str(key).begins_with("local:"):runtime_defs.erase(key)
    for id in object_keys.keys():
        if str(object_keys[id]).begins_with("local:"):object_keys.erase(id)
    local_base_colors.clear()
