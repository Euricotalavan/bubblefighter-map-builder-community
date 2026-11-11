extends RefCounted

const SCALE = 0.1
var templates = []
var meshes = {}
var shapes = {}
var materials = {}
var avatar_data = {}

func load_assets():
    templates = JSON.parse_string(FileAccess.get_file_as_string("res://assets/prefabs.json"))
    avatar_data = JSON.parse_string(FileAccess.get_file_as_string("res://assets/lavi.json"))
    for t in templates:
        var vertices = PackedVector3Array()
        var normals = PackedVector3Array()
        for part in t.parts:
            for face in part.faces:
                var a = bf(part.vertices[int(face[0])])
                var b = bf(part.vertices[int(face[1])])
                var c = bf(part.vertices[int(face[2])])
                var n = -(b-a).cross(c-a).normalized()
                for v in [a,b,c]:
                    vertices.append(v)
                    normals.append(n)
        var arrays = []
        arrays.resize(Mesh.ARRAY_MAX)
        arrays[Mesh.ARRAY_VERTEX] = vertices
        arrays[Mesh.ARRAY_NORMAL] = normals
        var mesh = ArrayMesh.new()
        mesh.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, arrays)
        meshes[t.kind] = mesh
        var shape = ConcavePolygonShape3D.new()
        shape.set_faces(vertices)
        shape.backface_collision = true
        shapes[t.kind] = shape
        var mat = StandardMaterial3D.new()
        mat.albedo_color = Color(t.color)
        mat.roughness = 0.85
        mat.cull_mode = BaseMaterial3D.CULL_DISABLED
        materials[t.kind] = mat

func bf(a):
    return Vector3(float(a[0]),float(a[1]),-float(a[2])) * SCALE

func to_bf(v):
    return [v.x/SCALE,v.y/SCALE,-v.z/SCALE]

func template(kind):
    for t in templates:
        if t.kind == kind:
            return t
    return null

func make_object(o):
    var body = StaticBody3D.new()
    body.name = str(o.id)
    body.collision_layer = 1
    body.collision_mask = 0
    body.set_meta("object_id",str(o.id))
    body.position = bf(o.position)
    body.rotation.y = -deg_to_rad(float(o.get("rotation",0)))
    var mesh = MeshInstance3D.new()
    var collision = CollisionShape3D.new()
    if str(o.id) == "floor":
        var m = BoxMesh.new()
        m.size = Vector3(float(o.size[0]),float(o.size[1]),float(o.size[2]))*SCALE
        mesh.mesh = m
        var b = BoxShape3D.new()
        b.size = m.size
        collision.shape = b
        var mat = StandardMaterial3D.new()
        mat.albedo_color = Color("829a80")
        mat.roughness = 1
        mesh.material_override = mat
    else:
        var t = template(o.prefab)
        if t == null:
            body.free()
            return null
        var factor = Vector3(float(o.size[0])/float(t.size[0]),float(o.size[1])/float(t.size[1]),float(o.size[2])/float(t.size[2]))
        mesh.mesh = meshes[o.prefab]
        mesh.scale = factor
        mesh.material_override = materials[o.prefab]
        # Bake scaling into a fresh collision shape; no non-uniform physics-node scaling.
        var base = shapes[o.prefab].get_faces()
        var vertices = PackedVector3Array()
        for v in base:
            vertices.append(v*factor)
        var s = ConcavePolygonShape3D.new()
        s.set_faces(vertices)
        s.backface_collision = true
        collision.shape = s
    body.add_child(mesh)
    body.add_child(collision)
    return body

func make_avatar():
    var root = Node3D.new()
    root.name = "Lavi_EditorOnly"
    var height = float(avatar_data.size[1])*SCALE
    var rigs = {}
    for key in ["ArmL","ArmR","LegL","LegR"]:
        var rig = Node3D.new()
        rig.name = "Rig"+key
        var left = key.ends_with("L")
        rig.position = Vector3(-.12 if left else .12,.58 if key.begins_with("Arm") else .30,0)
        if key.begins_with("Arm"):
            rig.rotation.z = .8 if left else -.8
        root.add_child(rig)
        rigs[key] = rig
    if avatar_data.parts.is_empty():
        var marker=MeshInstance3D.new();var capsule=CapsuleMesh.new()
        capsule.radius=.27;capsule.height=1.6;marker.mesh=capsule;marker.position.y=.8
        var material=StandardMaterial3D.new();material.albedo_color=Color("#829fb4");marker.material_override=material;root.add_child(marker)
    for p in avatar_data.parts:
        if p.name in ["Legs","Feet"]:
            for side in ["L","R"]:
                var faces = []
                for f in p.faces:
                    var x = float(p.vertices[int(f[0])][0])+float(p.vertices[int(f[1])][0])+float(p.vertices[int(f[2])][0])
                    if (x<=0 and side=="L") or (x>0 and side=="R"):
                        faces.append(f)
                avatar_part(p,faces,rigs["Leg"+side],height)
        else:
            var parent = rigs["ArmL"] if p.name in ["ArmL","HandL"] else rigs["ArmR"] if p.name in ["ArmR","HandR"] else root
            avatar_part(p,p.faces,parent,height)
    return root

func avatar_part(p,faces,parent,height):
        var vs = PackedVector3Array()
        var ns = PackedVector3Array()
        var uvs = PackedVector2Array()
        for f in faces:
            var a = bf(p.vertices[int(f[0])])
            var b = bf(p.vertices[int(f[1])])
            var c = bf(p.vertices[int(f[2])])
            var normal = -(b-a).cross(c-a).normalized()
            for idx in f:
                var offset = parent.position if parent.name!="Lavi_EditorOnly" else Vector3.ZERO
                vs.append(bf(p.vertices[int(idx)]) + Vector3(0,height/2,0)-offset)
                ns.append(normal)
                var uv = p.uv[int(idx)]
                uvs.append(Vector2(float(uv[0]),float(uv[1])))
        var ar = []
        ar.resize(Mesh.ARRAY_MAX)
        ar[Mesh.ARRAY_VERTEX] = vs
        ar[Mesh.ARRAY_NORMAL] = ns
        ar[Mesh.ARRAY_TEX_UV] = uvs
        var mesh = ArrayMesh.new()
        mesh.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES,ar)
        var mi = MeshInstance3D.new()
        mi.name = p.name
        mi.mesh = mesh
        var mat = StandardMaterial3D.new()
        mat.albedo_color = Color.WHITE
        mat.roughness = 0.9
        mat.cull_mode = BaseMaterial3D.CULL_DISABLED
        var image = Image.load_from_file("res://assets/"+p.texture)
        if image != null:
            mat.albedo_texture = ImageTexture.create_from_image(image)
            mat.transparency = BaseMaterial3D.TRANSPARENCY_DISABLED
            mat.alpha_scissor_threshold = 0.4
        mi.material_override = mat
        parent.add_child(mi)
