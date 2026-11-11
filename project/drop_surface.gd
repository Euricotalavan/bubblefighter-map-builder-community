extends Control
var host
func _can_drop_data(pos,value):
    if not value is Dictionary or not value.has("bf_library") or not host.edit_mode:
        return false
    if pos.x<320 or pos.x>get_viewport_rect().size.x-300:
        return false
    if value.mode=="assets":
        host.update_preview_at(pos,true)
    return true
func _drop_data(pos,value):
    if value.mode=="assets":
        host.update_preview_at(pos,true)
        host.commit_placement()
    else:
        host.select_at(pos)
        host.apply_texture(str(value.value))
