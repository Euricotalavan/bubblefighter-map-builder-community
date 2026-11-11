extends Button
var host
var slot = 0
func _can_drop_data(_pos,value):
    return value is Dictionary and value.get("bf_library",false) and value.get("mode","")=="assets"
func _drop_data(_pos,value):
    host.assign_hotbar(slot,int(value.value))
