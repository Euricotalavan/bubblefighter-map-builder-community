extends RefCounted
var host
var design_ref:WeakRef
var design:
    get:return design_ref.get_ref() if design_ref!=null else null
var root:Node3D
var selected=-1
var coords=[]
var signature=""
var updating=false
var drag={}
var drag_count=0
var move_serial=0
var last_moved_index=-1
var marker_bounds=[]
func setup(h,d,box):
    host=h;design_ref=weakref(d);root=Node3D.new();root.name="EditorOnlyBlueMeasurementRefs";host.add_child(root)
    var note=Label.new();note.text="量測點會顯示藍色拉比；可在場景拖曳XZ，\n或選清單後改XYZ。僅編輯器，不匯出、不碰撞。";note.autowrap_mode=TextServer.AUTOWRAP_WORD_SMART;box.add_child(note)
    var grid=GridContainer.new();grid.columns=2;box.add_child(grid)
    for axis in ["量測X","量測Y","量測Z"]:
        var l=Label.new();l.text=axis;grid.add_child(l);var f=SpinBox.new();f.min_value=-50000;f.max_value=50000;f.step=.1;grid.add_child(f);coords.append(f);f.value_changed.connect(apply_axis.bind(coords.size()-1))
    design.points_list.item_selected.connect(select_point)
    select_point(-1)
func select_point(index):
    selected=index if index>=0 and index<design.points.size() else -1
    updating=true
    if selected<0:design.points_list.deselect_all()
    else:design.points_list.select(selected)
    for j in range(coords.size()):
        coords[j].editable=selected>=0
        coords[j].value=float(design.points[selected][j]) if selected>=0 else 0.0
    updating=false
func apply_axis(value,axis):
    if updating or selected<0 or selected>=design.points.size():return
    # Only the edited axis uses the spinner's precision; keep original values on other axes.
    if float(design.points[selected][axis])==float(value):return
    design.points[selected][axis]=value;move_serial+=1;last_moved_index=selected
    design.refresh_points(selected);signature=""
func tick():
    root.visible=host.edit_mode and host.workspace_mode!="角色"
    var next=JSON.stringify(design.points)
    if next==signature:return
    signature=next
    # Coordinate changes only translate existing editor meshes;never rebuild every Labi on every mouse move.
    if root.get_child_count()==design.points.size() and marker_bounds.size()==design.points.size():
        for i in range(design.points.size()):
            var marker=root.get_child(i);var position=host.data.bf(design.points[i]);var delta=position-marker.position
            marker.position=position;marker_bounds[i].position+=delta
        return
    marker_bounds=[]
    for child in root.get_children():root.remove_child(child);child.queue_free()
    for i in range(design.points.size()):
        var marker=Node3D.new();marker.name="Measurement_"+str(i+1);marker.position=host.data.bf(design.points[i]);root.add_child(marker)
        var actor=host.data.make_avatar();marker.add_child(actor)
        var bounds=blue_bounds(actor,Transform3D.IDENTITY)
        actor.position=Vector3(-bounds.get_center().x,-bounds.position.y,-bounds.get_center().z)
        var b=AABB(bounds.position+actor.position+marker.position,bounds.size);marker_bounds.append(b)
        var label=Label3D.new();label.text="量測點 "+str(i+1);label.billboard=BaseMaterial3D.BILLBOARD_ENABLED;label.position=Vector3(0,bounds.size.y+.3,0);label.font_size=32;marker.add_child(label)
func blue_bounds(node,transform):
    var pose=transform*node.transform;var bound=AABB();var first=true
    if node is MeshInstance3D and node.mesh!=null:
        var mat=StandardMaterial3D.new();mat.albedo_color=Color("289fff");mat.shading_mode=BaseMaterial3D.SHADING_MODE_UNSHADED;mat.cull_mode=BaseMaterial3D.CULL_DISABLED;node.material_override=mat
        var a=node.mesh.get_aabb()
        for k in range(8):
            var point=pose*a.get_endpoint(k)
            if first:bound=AABB(point,Vector3.ZERO);first=false
            else:bound=bound.expand(point)
    for child in node.get_children():
        if not child is Node3D:continue
        var b=blue_bounds(child,pose)
        if b.size==Vector3.ZERO:continue
        bound=b if first else bound.merge(b);first=false
    return bound

func handle(event):
    if not root.visible:return false
    if event is InputEventMouseButton and event.button_index==MOUSE_BUTTON_LEFT:
        if not event.pressed:
            if drag.is_empty():return false
            if drag.get("moved",false) and drag.index>=0 and drag.index<design.points.size() and design.points[drag.index]!=drag.point:
                drag_count+=1;move_serial+=1;last_moved_index=int(drag.index)
            drag={};return true
        tick() # Pick against the current list, even when a point was removed before the next frame.
        var origin=host.camera.project_ray_origin(event.position);var ray=host.camera.project_ray_normal(event.position);var best=-1;var distance=INF
        for i in range(marker_bounds.size()):
            var hit=marker_bounds[i].intersects_ray(origin,ray)
            if hit!=null and origin.distance_to(hit)<distance:best=i;distance=origin.distance_to(hit)
        if best<0:return false
        select_point(best);var plane=Plane(Vector3.UP,float(design.points[best][1])*host.SCALE);var hit=plane.intersects_ray(origin,ray)
        if hit==null:return true
        drag={"index":best,"point":design.points[best].duplicate(),"start":hit,"y":float(design.points[best][1])*host.SCALE,"moved":false};return true
    if event is InputEventMouseMotion and not drag.is_empty():
        var hit=Plane(Vector3.UP,drag.y).intersects_ray(host.camera.project_ray_origin(event.position),host.camera.project_ray_normal(event.position))
        if hit==null:return true
        var delta=host.data.to_bf(hit-drag.start);var point=drag.point.duplicate()
        for j in [0,2]:point[j]=clampf(point[j]+delta[j],-50000,50000)
        design.points[drag.index]=point;drag.moved=point!=drag.point;design.refresh_points(drag.index);return true
    if event is InputEventKey and event.pressed and event.physical_keycode==KEY_ESCAPE and not drag.is_empty():
        var index=int(drag.index);design.points[index]=drag.point;drag={};design.refresh_points(index);return true
    return false
