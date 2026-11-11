extends RefCounted
# X format mathematical playback, NOT certified710 runtime interpolation.
# Evidence: Verification/NativePose/PRIMARY-SOURCES.json, pinned Assimp X parser/importer.
func matrix(values,unit):
    var v=values
    if v.size()==4 and v[0] is Array:v=v[0]+v[1]+v[2]+v[3]
    if v.size()!=16:return Transform3D.IDENTITY
    return Transform3D(Basis(Vector3(v[0],v[1],-v[2]),Vector3(v[4],v[5],-v[6]),Vector3(-v[8],-v[9],v[10])),Vector3(v[12],v[13],-v[14])*unit)
func bracket(keys,time):
    if keys.is_empty():return []
    if time<=float(keys[0].time):return [keys[0].value,keys[0].value,0.0]
    for i in range(1,keys.size()):
        if time<=float(keys[i].time):return [keys[i-1].value,keys[i].value,(time-float(keys[i-1].time))/maxf(.000001,float(keys[i].time)-float(keys[i-1].time))]
    return [keys.back().value,keys.back().value,0.0]
func quaternion(v,order=0):
    var x=float(v[1] if order==0 else v[0]);var y=float(v[2] if order==0 else v[1]);var z=float(v[3] if order==0 else v[2]);var w=float(v[0] if order==0 else v[3])
    # X key inverse followed by handedness conversion. Not just reordering API fields.
    return Quaternion(x,y,-z,w)
func failure(message):return {"ok":false,"error":message}
func evaluate(animation,set_index,time,unit,order=0,allow_type4=false):
    if not is_finite(time) or time<0:return failure("動畫時間無效")
    if not animation.get("binding_ready",false) or set_index<0 or set_index>=animation.sets.size():return failure("Frame綁定未證明")
    var total=Transform3D.IDENTITY
    for name in animation.frame_chain:
        if not animation.frames.has(name):return failure("Frame不存在："+str(name))
        var local=matrix(animation.frames[name],unit);var channels={}
        for track in animation.sets[set_index].tracks:
            if not track.binding_unambiguous or not track.targets.has(name):continue
            for channel in track.channels:
                if not channel.supported_shape:return failure("未支援的Frame Key形狀")
                var kind=int(channel.kind)
                if channels.has(kind):return failure("同一Frame重複動畫通道，拒絕猜優先序")
                channels[kind]=channel
        if channels.has(3) or channels.has(4):
            if channels.size()!=1:return failure("矩陣與TRS混用，拒絕猜優先序")
            var kind=3 if channels.has(3) else 4
            if kind==4 and not allow_type4:return failure("此來源的矩陣Key4尚未啟用")
            var key=bracket(channels[kind].keys,time)
            if not key.is_empty():local=matrix(key[0],unit).interpolate_with(matrix(key[1],unit),key[2])
        elif not channels.is_empty():
            var scale=local.basis.get_scale();var rotation=local.basis.orthonormalized().get_rotation_quaternion();var position=local.origin
            if channels.has(0):
                var key=bracket(channels[0].keys,time)
                if not key.is_empty():
                    var a=quaternion(key[0],order);var b=quaternion(key[1],order)
                    if a.length_squared()<.000001 or b.length_squared()<.000001:return failure("零長Quaternion不是合法旋轉")
                    rotation=a.normalized().slerp(b.normalized(),key[2])
            if channels.has(1):
                var key=bracket(channels[1].keys,time)
                if not key.is_empty():scale=Vector3(key[0][0],key[0][1],key[0][2]).lerp(Vector3(key[1][0],key[1][1],key[1][2]),key[2])
            if channels.has(2):
                var key=bracket(channels[2].keys,time)
                if not key.is_empty():position=Vector3(key[0][0],key[0][1],-key[0][2]).lerp(Vector3(key[1][0],key[1][1],-key[1][2]),key[2])*unit
            if channels.has(0) or channels.has(1):
                if absf(local.basis.x.normalized().dot(local.basis.y.normalized()))>.0001 or absf(local.basis.x.normalized().dot(local.basis.z.normalized()))>.0001 or absf(local.basis.y.normalized().dot(local.basis.z.normalized()))>.0001:return failure("剪切Frame的TRS分解未支援")
                local.basis=Basis(rotation).scaled_local(scale)
            local.origin=position
        total=local*total
    var original=matrix(animation.default_matrix,unit)
    if absf(original.basis.determinant())<.000001:return failure("靜態Frame矩陣不可逆")
    var center=(Vector3(animation.original_bounds[0][0],animation.original_bounds[0][1],-animation.original_bounds[0][2])+Vector3(animation.original_bounds[1][0],animation.original_bounds[1][1],-animation.original_bounds[1][2]))*.5*unit
    var delta=Transform3D(Basis.IDENTITY,-center)*total*original.affine_inverse()*Transform3D(Basis.IDENTITY,center)
    return {"ok":true,"transform":delta,"source_world_transform":total,"evidence":"X format reference mathematics;not710 live parity"}
