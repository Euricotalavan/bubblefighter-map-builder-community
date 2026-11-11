extends RefCounted

const SHAPES=preload("res://local_geometry.gd")
const CURVES=["curved_wall","curved_ramp","cylinder","arch_wall"]
const THICK=["l_wall","u_wall","curved_wall","arch_wall"]

static func fields(obj):
    var keys=["x","y","z","rotation"]
    if str(obj.prefab) not in ["spawn","reference"]:keys.append_array(["w","h","d"])
    if str(obj.prefab)=="stairs" or str(obj.prefab) in CURVES:keys.append("steps")
    if str(obj.prefab) in THICK:keys.append("thickness")
    if str(obj.prefab)=="curved_wall":keys.append("arc")
    return keys

static func validate(obj,data):
    var kind=str(obj.prefab)
    if kind not in SHAPES.KINDS and kind not in ["native","spawn","reference"]:return "不支援的物件種類"
    for key in ["position","size"]:
        if not obj.get(key,null) is Array or obj[key].size()!=3:return "座標／尺寸格式錯誤"
        for value in obj[key]:
            if not (value is int or value is float) or not is_finite(float(value)) or absf(float(value))>100000:return "座標／尺寸須為有限數字，範圍 ±100000"
    if not is_finite(float(obj.get("rotation",0))):return "角度須為有限數字"
    if str(obj.id)=="floor" and fposmod(float(obj.get("rotation",0)),360.0)!=0:return "主地板目前不可旋轉"
    if kind=="native":
        var t=data.template(data.key_for(obj))
        if t==null:return "原生網格尚未載入"
        for i in range(3):
            if float(t.size[i])<=.000001:
                if absf(float(obj.size[i])-float(t.size[i]))>.000001:return "零厚度原生平面不能以縮放增加厚度"
            elif float(obj.size[i])<=0:return "原生物件的非零尺寸必須大於0"
    elif kind not in ["spawn","reference"]:
        for value in obj.size:
            if float(value)<1:return "實體尺寸不可小於1"
    if kind=="stairs" or kind in CURVES:
        var steps=float(obj.get("steps",4 if kind=="stairs" else 16))
        if not is_finite(steps) or steps!=floor(steps):return "階數／細分須為整數"
        if kind=="stairs" and (steps<1 or steps>24):return "階梯須為1～24階"
        if kind in CURVES and (steps<6 or steps>48):return "曲面細分須為6～48"
    if kind in THICK:
        var t=float(obj.get("thickness",minf(float(obj.size[0]),float(obj.size[2]))*.12))
        var limit=minf(float(obj.size[0])/2,float(obj.size[1]) if kind=="arch_wall" else float(obj.size[2]))
        if not is_finite(t) or t<=0 or t>=limit:return "牆厚超出此構件的有效範圍"
    if kind=="curved_wall":
        var arc=float(obj.get("arc",90))
        if not is_finite(arc) or arc<90 or arc>180:return "弧形牆角度須為90～180度"
    return ""

static func shape_key(obj):
    var kind=str(obj.prefab);var value={"prefab":kind,"size":obj.size}
    if kind=="native":value.asset_id=str(obj.asset_id)
    if kind=="stairs" or kind in CURVES:value.steps=int(obj.get("steps",4 if kind=="stairs" else 16))
    if kind in THICK:value.thickness=float(obj.get("thickness",minf(float(obj.size[0]),float(obj.size[2]))*.12))
    if kind=="curved_wall":value.arc=float(obj.get("arc",90))
    return JSON.stringify(value,"",true,true)
