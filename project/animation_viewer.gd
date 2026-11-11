extends RefCounted
var host
var source_x:LineEdit
var sets:OptionButton
var ticks:SpinBox
var rate:SpinBox
var play:CheckBox
var quaternion_order:OptionButton
var allow_type4:CheckBox
var follow:CheckBox
var text:TextEdit
var animation={}
var elapsed=0.0
var material_preview=preload("res://material_animation_preview.gd").new()
var material_enabled:CheckBox
var pose_sampler=preload("res://frame_animation_sampler.gd").new()
var requested_object_id=""
var requested_asset_id=""
var preview_generation=-1
var pose_status:Label
func setup(h):
    host=h;var sc=ScrollContainer.new();sc.name="原生動畫";host.workspace_inspector_tabs.add_child(sc);sc.horizontal_scroll_mode=ScrollContainer.SCROLL_MODE_DISABLED
    var box=VBoxContainer.new();box.size_flags_horizontal=Control.SIZE_EXPAND_FILL;sc.add_child(box)
    var note=Label.new();note.text="只讀原生X，核對與選取模型來源雜湊。\n只影響右側完整預覽，不動場景或匯出。\nWB六通道、曲線及UV矩陣已追溯來源。\n可預覽材質UV/透明度，非遊戲逐幀驗證。";note.autowrap_mode=TextServer.AUTOWRAP_WORD_SMART;box.add_child(note)
    source_x=LineEdit.new();source_x.placeholder_text="可留空追溯原生來源；或填正確X絕對路徑";box.add_child(source_x)
    var b=Button.new();b.text="讀取選取原生物件動畫";box.add_child(b);b.pressed.connect(load_selected)
    sets=OptionButton.new();sets.fit_to_longest_item=false;box.add_child(sets);sets.item_selected.connect(func(_i):update_duration();ticks.value=0;sample())
    rate=SpinBox.new();rate.min_value=0;rate.max_value=100000;rate.step=1;rate.tooltip_text="每秒ticks；來源未提供則需自己指定，不猜遊戲速度";box.add_child(rate)
    ticks=SpinBox.new();ticks.min_value=0;ticks.max_value=1000000;ticks.step=.1;box.add_child(ticks);ticks.value_changed.connect(func(_v):sample())
    material_enabled=CheckBox.new();material_enabled.text="預覽WB材質UV／透明度（不改工程）";material_enabled.button_pressed=true;box.add_child(material_enabled);material_enabled.toggled.connect(func(_v):reset_materials())
    play=CheckBox.new();play.text="循環播放（編輯器插值，非遊戲驗證）";box.add_child(play);play.toggled.connect(play_changed)
    quaternion_order=OptionButton.new();quaternion_order.add_item("X格式：w,x,y,z（來源可追溯）");quaternion_order.add_item("非標準來源：x,y,z,w（手動）");quaternion_order.fit_to_longest_item=false;box.add_child(quaternion_order);quaternion_order.item_selected.connect(func(_i):sample())
    follow=CheckBox.new();follow.text="預覽相機跟隨模型中心（取消觀察位移）";follow.button_pressed=true;box.add_child(follow)
    allow_type4=CheckBox.new();allow_type4.text="手動把16值key_type4視作矩陣";box.add_child(allow_type4);allow_type4.toggled.connect(func(_v):sample())
    var reset=Button.new();reset.text="停止並還原靜態姿勢";box.add_child(reset);reset.pressed.connect(reset_pose)
    pose_status=Label.new();pose_status.text="尚未讀取動畫";pose_status.autowrap_mode=TextServer.AUTOWRAP_WORD_SMART;box.add_child(pose_status)
    text=TextEdit.new();text.editable=false;text.wrap_mode=TextEdit.LINE_WRAPPING_BOUNDARY;text.custom_minimum_size.y=220;box.add_child(text)
func load_selected():
    var o=host.get_selected()
    if o==null or o.prefab!="native" or not host.pending_job.is_empty():host.toast("先選一件原生模型。");return false
    animation={};reset_pose();host.show_object_preview(host.data.template(host.data.key_for(o)),"原生動畫靜態對照")
    requested_object_id=str(o.id);requested_asset_id=str(o.asset_id);preview_generation=host.object_preview.generation
    host.request_job("animation-inspect","",{"ids":[o.id],"source_x":source_x.text.strip_edges()});return true
func receive(r):
    if not requested_object_id.is_empty():
        var selected=host.get_selected()
        if selected==null or str(selected.id)!=requested_object_id or str(selected.get("asset_id",""))!=requested_asset_id or host.object_preview.generation!=preview_generation:
            play.button_pressed=false;material_preview.clear();animation={};text.text="選取／預覽已切換，已丟棄舊動畫結果。請重新讀取。";return
    reset_pose();animation=r;sets.clear()
    for a in r.sets:sets.add_item(str(a.name))
    rate.value=float(r.get("ticks_per_second",0)) if r.get("ticks_per_second")!=null else 0
    if not r.sets.is_empty():sets.select(0)
    update_duration()
    material_preview.prepare(host.object_preview,r.get("decoded_material_curves",[]))
    sample()
    text.text="來源SHA256："+str(r.source_sha256)+"\n來源匹配："+str(r.source_matches_asset)+"\nFrame鏈："+str(r.frame_chain)+"\n"+str(r.uv_warning)+"\n"+JSON.stringify(r.get("material_channels",[]),"  ").left(120000)
    text.text+="\n已解碼材質曲線（含原生來源證據）：\n"+JSON.stringify(r.get("decoded_material_curves",[]),"  ").left(120000)
    if r.get("asset_animation_limit")!=null:text.text+="\n"+str(r.asset_animation_limit)
    if not r.binding_ready:text.text+="\n沒有可證明的Frame綁定，不移動預覽。"
func play_changed(active):
    if not active or animation.is_empty():return
    if preview_generation!=host.object_preview.generation:sample();return
    if material_preview.records.is_empty():material_preview.prepare(host.object_preview,animation.get("decoded_material_curves",[]))
    sample()
func update_duration():
    var duration=1.0
    if sets.selected>=0:duration=maxf(1,float(animation.sets[sets.selected].duration_ticks))
    for row in animation.get("decoded_material_curves",[]):
        if not row.has("decoded"):continue
        for channel in row.decoded.channels:
            for key in channel["keys"]:duration=maxf(duration,float(key.time))
    ticks.max_value=duration
func sample_materials():
    if not material_enabled.button_pressed:return false
    var applied=material_preview.sample(ticks.value)
    if applied:host.object_preview.view.render_target_update_mode=SubViewport.UPDATE_ONCE
    return applied
func reset_materials():
    if animation.is_empty():return
    var was_playing=play.button_pressed
    reset_pose()
    if animation.is_empty():return
    material_preview.prepare(host.object_preview,animation.get("decoded_material_curves",[]));sample();play.button_pressed=was_playing
func reset_pose():
    if is_instance_valid(host) and is_instance_valid(host.object_preview) and preview_generation>=0 and preview_generation!=host.object_preview.generation:
        animation={};requested_object_id="";requested_asset_id=""
    material_preview.clear()
    if is_instance_valid(play):play.button_pressed=false
    if is_instance_valid(host) and is_instance_valid(host.object_preview):
        var preview=host.object_preview
        if preview.last_data!=null and not preview.last_definition.is_empty():
            preview.show_definition(preview.last_definition,preview.last_data)
            preview_generation=preview.generation
func matrix(values):return pose_sampler.matrix(values,host.SCALE)
func bracket(keys,time):return pose_sampler.bracket(keys,time)
func quat(values):return pose_sampler.quaternion(values,quaternion_order.selected)
func sample():
    if preview_generation>=0 and host.object_preview.generation!=preview_generation:
        play.button_pressed=false;material_preview.clear();animation={};pose_status.text="預覽已變更，請重新讀取動畫";return false
    var material_applied=sample_materials()
    if animation.is_empty() or not animation.get("binding_ready",false) or sets.selected<0:
        pose_status.text="WB材質預覽／原生時間單位" if material_applied else "無可證明的Frame綁定／尚未播放"
        return material_applied
    var pose=pose_sampler.evaluate(animation,sets.selected,ticks.value,host.SCALE,quaternion_order.selected,allow_type4.button_pressed)
    if not pose.ok:
        pose_status.text=str(pose.error);return material_applied
    pose_status.text="X格式姿勢預覽／非710實機一致性驗證"
    var delta=pose.transform
    var first=true;var bounds=AABB()
    for mesh in host.object_preview.content.get_children():
        mesh.transform=delta
        var box=delta*mesh.mesh.get_aabb();bounds=box if first else bounds.merge(box);first=false
    if follow.button_pressed and not first:
        host.object_preview.content.position=-bounds.get_center();host.object_preview.radius=maxf(.02,bounds.size.length()/2);host.object_preview.camera.far=maxf(100,host.object_preview.radius*30);host.object_preview.update_camera()
    host.object_preview.view.render_target_update_mode=SubViewport.UPDATE_ONCE;return true
func tick(dt):
    if not is_instance_valid(play) or not play.button_pressed:return
    if rate.value<=0 or (sets.selected<0 and material_preview.records.is_empty()):play.button_pressed=false;host.toast("來源沒有ticks/秒，請先自行指定；不猜遊戲速度。");return
    ticks.value=fposmod(ticks.value+dt*rate.value,maxf(1,ticks.max_value))
