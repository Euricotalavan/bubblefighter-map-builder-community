extends ItemList
var host
var mode = "assets"
func _get_drag_data(pos):
    var index = get_item_at_position(pos,true)
    if index<0:
        return null
    var slot=int(get_item_metadata(index)) if mode=="assets" else 0
    if mode=="assets" and host.has_method("workspace_resolve_slot"):slot=host.workspace_resolve_slot(slot)
    if mode=="assets" and slot<0:
        host.toast("參數組件請選取後設定、雙擊拿起；功能物件雙擊建立獨立整組。")
        return null
    if mode=="assets" and host.has_method("workspace_template_ready") and not host.workspace_template_ready(slot):
        host.select_slot(slot)
        host.toast("首次載入原生模型／貼圖，完成後再拖曳；不會誤放上一件物件。")
        return null
    var label = Label.new()
    label.text = get_item_text(index)
    set_drag_preview(label)
    if mode=="assets":
        host.select_slot(slot)
    return {"bf_library":true,"mode":mode,"value":slot if mode=="assets" else get_item_metadata(index)}
