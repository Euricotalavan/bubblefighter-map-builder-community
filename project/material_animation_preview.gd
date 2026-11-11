extends RefCounted
# Preview-only copies. Never changes source arrays, scene definitions, material cache or export.
var records=[]
var last_error=""
func clear():
    records.clear();last_error=""
func prepare(preview,decoded):
    clear()
    if preview.display_mode!=0:return false
    var by_name={}
    for row in decoded:
        var name=str(row.get("part",""))
        if by_name.has(name):last_error="材質part名稱重複，拒絕猜綁定";return false
        by_name[name]=row
    var count=0
    for mesh in preview.content.get_children():
        var name=str(mesh.get_meta("native_part_name",""))
        if not by_name.has(name):continue
        var row=by_name[name]
        if row.has("error") or not row.decoded.get("uv_render_supported",false):last_error="此材質曲線型別未支援";continue
        if not mesh.mesh is ArrayMesh or mesh.mesh.get_surface_count()!=1:last_error="UV預覽僅支援單surface原生part";continue
        var arrays=mesh.mesh.surface_get_arrays(0)
        if arrays[Mesh.ARRAY_TEX_UV]==null:continue
        count+=arrays[Mesh.ARRAY_TEX_UV].size()
        if count>50000:records.clear();last_error="單物件UV預覽上限50,000頂點";return false
        records.append({"node":mesh,"arrays":arrays,"decoded":row.decoded,"material":mesh.material_override.duplicate() if mesh.material_override!=null else StandardMaterial3D.new()})
    return not records.is_empty()
func curve(channel,tick):
    if not channel.supported:return NAN
    var keys=channel["keys"]
    if keys.is_empty():return float(channel.default)
    if keys.size()==1 or keys.back().time==keys[0].time:return float(keys.back().value)
    var t=int(tick);t=int(keys[0].time)+t%(int(keys.back().time)-int(keys[0].time))
    if t<=keys[0].time:return float(keys[0].value)
    for i in range(1,keys.size()):
        var a=keys[i-1];var b=keys[i]
        if t>b.time:continue
        if int(channel.key_type)==1:return float(a.value)
        if b.time==a.time:return float(b.value)
        var u=float(t-a.time)/float(b.time-a.time);var delta=float(b.value-a.value);var m0=float(a.outgoing);var m1=float(b.incoming)
        return (((m0+m1-2*delta)*u+3*delta-2*m0-m1)*u+m0)*u+float(a.value)
    return float(keys.back().value)
func matrix(v):
    var c=cos(v[5]);var s=sin(v[5]);var dx=-.5-v[1];var dy=-.5-v[2]
    return [c*v[3],s*v[3] if v[5]==0 else -s*v[3],-s*v[4],c*v[4] if v[5]==0 else -c*v[4],.5+dx*c*v[3]-dy*s*v[4],.5-dx*s*v[3]-dy*c*v[4]]
func sample(tick):
    if not is_finite(tick) or tick<0:return false
    var applied=0
    for row in records:
        if not is_instance_valid(row.node):continue
        var values=[]
        for channel in row.decoded.channels:values.append(curve(channel,tick))
        if not values.all(func(x):return is_finite(x)):continue
        if not row.decoded.channels[0]["keys"].is_empty():values[0]*=float(row.decoded.base_opacity)
        var m=matrix(values);var arrays=row.arrays.duplicate(true);var uv=PackedVector2Array()
        for p in row.arrays[Mesh.ARRAY_TEX_UV]:uv.append(Vector2(p.x*m[0]+p.y*m[2]+m[4],p.x*m[1]+p.y*m[3]+m[5]))
        arrays[Mesh.ARRAY_TEX_UV]=uv
        var changed=ArrayMesh.new();changed.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES,arrays);row.node.mesh=changed
        var mat=row.material.duplicate()
        if mat is StandardMaterial3D:
            mat.albedo_color.a=clampf(values[0],0,1)
            if values[0]<1:mat.transparency=BaseMaterial3D.TRANSPARENCY_ALPHA
        row.node.material_override=mat;applied+=1
    return applied>0
