extends RefCounted
var host
var enabled=false
var lower=-50000.0
var upper=50000.0
var records={}
var elapsed=0.0
var shader:Shader
var applied=0
var skipped=0
func setup(h):
    host=h;shader=Shader.new();shader.code="shader_type spatial; render_mode cull_disabled; uniform sampler2D source_texture : source_color, filter_linear_mipmap, repeat_enable; uniform bool textured=false; uniform vec4 base_color : source_color=vec4(1.0); uniform float cut_min=-2500.0; uniform float cut_max=2500.0; uniform float alpha_cut=0.0; varying float world_y; void vertex(){world_y=(MODEL_MATRIX*vec4(VERTEX,1.0)).y;} void fragment(){if(world_y<cut_min||world_y>cut_max)discard; vec4 c=base_color;if(textured)c*=texture(source_texture,UV);if(c.a<alpha_cut)discard;ALBEDO=c.rgb;ROUGHNESS=0.9;}"
func apply(low,high):
    if not is_finite(low) or not is_finite(high) or low>high:host.toast("剖切高度範圍無效。");return false
    lower=low;upper=high;enabled=true;refresh();host.toast("僅編輯器材質剖切；不改碰撞與匯出。精準選取請用場景大綱。");return true
func refresh():
    applied=0;skipped=0
    for key in records.keys():
        if records[key].ref.get_ref()==null:records.erase(key)
    for object in host.objects.values():visit(object)
func visit(node):
    if node is MeshInstance3D:
        var key=node.get_instance_id();var original=node.material_override
        if records.has(key) and original==records[key].cut:original=records[key].original
        elif records.has(key):records.erase(key)
        if original is StandardMaterial3D:
            if not records.has(key):
                var material=ShaderMaterial.new();material.shader=shader;material.set_shader_parameter("base_color",original.albedo_color);material.set_shader_parameter("textured",original.albedo_texture!=null)
                if original.albedo_texture!=null:material.set_shader_parameter("source_texture",original.albedo_texture)
                material.set_shader_parameter("alpha_cut",original.alpha_scissor_threshold if original.transparency==BaseMaterial3D.TRANSPARENCY_ALPHA_SCISSOR else 0.01)
                records[key]={"ref":weakref(node),"original":original,"cut":material}
            var material=records[key].cut;material.set_shader_parameter("cut_min",lower*host.SCALE);material.set_shader_parameter("cut_max",upper*host.SCALE);node.material_override=material;applied+=1
        else:skipped+=1
    for child in node.get_children():visit(child)
func restore():
    for row in records.values():
        var node=row.ref.get_ref()
        if node!=null and node.material_override==row.cut:node.material_override=row.original
    records.clear();enabled=false
func tick(dt):
    if not enabled:return
    if not host.edit_mode:restore();return
    elapsed+=dt
    if elapsed>.2:elapsed=0;refresh()
