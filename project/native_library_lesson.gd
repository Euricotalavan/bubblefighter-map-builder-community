extends RefCounted
# Optional pre-lesson, deliberately outside the nine scored practice missions.
var host
var dialog:AcceptDialog
var picker:FileDialog
var report:Label
var select:Button
var current:Button
func setup(h):
    host=h
    dialog=AcceptDialog.new();dialog.title="課前｜導入原生地圖庫";dialog.exclusive=true
    dialog.dialog_text="";dialog.get_ok_button().text="回到編輯器";host.workspace_root.add_child(dialog)
    var scroll=ScrollContainer.new();scroll.custom_minimum_size=Vector2(260,190);scroll.horizontal_scroll_mode=ScrollContainer.SCROLL_MODE_DISABLED;dialog.add_child(scroll)
    var pad=MarginContainer.new();pad.size_flags_horizontal=Control.SIZE_EXPAND_FILL;scroll.add_child(pad)
    for edge in ["left","right","top","bottom"]:pad.add_theme_constant_override("margin_"+edge,12)
    var col=VBoxContainer.new();col.add_theme_constant_override("separation",7);pad.add_child(col)
    paragraph(col,"你手上是哪一種資料？這兩條路用途不同。",18)
    paragraph(col,"A　已有 Map Builder 離線物件庫 → 接到左欄「原生全庫」",16)
    paragraph(col,"① 選同時看得到 catalogue.sqlite、models/、textures/ 的那一層。只記住位置，不複製素材、不改目前工程。")
    select=Button.new();select.text="選擇離線物件庫並記住位置…";col.add_child(select);select.pressed.connect(open_picker)
    current=Button.new();current.text="檢查這次啟動使用的庫";col.add_child(current);current.pressed.connect(check_current)
    report=paragraph(col,"",14);report.add_theme_color_override("font_color",Color("aee6e5"))
    paragraph(col,"② 第一次選庫後，先保存工程，正常關閉並用 run.py 重開。打開左欄「原生全庫（含未分類）」，清空篩選，搜尋檢查結果的範例 ID。③ 點該筆：右欄應出現模型；只有名稱、不見模型不算成功。")
    col.add_child(HSeparator.new())
    paragraph(col,"B　只有遊戲資料夾 → 唯讀擷取一張圖或其中的物件",16)
    paragraph(col,"這不是全庫索引。若另有可信且相容的讀包工具，可在啟動前設定 BFMB_PACK_READER。回到一般工程，在左欄底部按「從線上 / 單機地圖擷取…」→「選擇素材來源（唯讀）…」，選含 Packs/Maps*.pkn 的遊戲資料夾或 Packs 本身，再按「讀取所有原生地圖清單」。")
    paragraph(col,"選地圖 → 圖層（例如 track）→ 點選物件看預覽；要一件就雙擊，再點場景放下。整圖請先保存手上的工程，載入後檢查讀取報告並另存。這不會產生 A 的全庫，也不安裝地圖。若只有遊戲、沒有相容工具，社群版不能直接讀包。")
    var reader=Button.new();reader.text="開啟唯讀地圖擷取…";col.add_child(reader);reader.pressed.connect(open_reader)
    paragraph(col,"手上兩種資料都沒有？仍可在「基礎物件」用 13 種積木練習；原生庫任務可略過，不算通過。逐出口重生牆需要的 BFMB_NATIVE_ASSETS 是另一份資料。")
    picker=FileDialog.new();picker.title="選擇含 catalogue.sqlite 的物件庫資料夾";picker.file_mode=FileDialog.FILE_MODE_OPEN_DIR;picker.access=FileDialog.ACCESS_FILESYSTEM;picker.exclusive=true;dialog.add_child(picker);picker.dir_selected.connect(remember)
func paragraph(box,value,px=14):
    var l=Label.new();l.text=value;l.autowrap_mode=TextServer.AUTOWRAP_WORD_SMART;l.add_theme_font_size_override("font_size",px);box.add_child(l);return l
func open():
    if report.text=="":report.text="還沒檢查。已設過庫的使用者可先按「檢查這次啟動使用的庫」。"
    dialog.popup_centered_clamped(Vector2i(620,620),0.86)
func open_picker():
    picker.popup_centered_clamped(Vector2i(680,480),0.88)
func remember(path):request("library-remember",path)
func check_current():request("library-inspect",OS.get_environment("BF_OBJECT_LIBRARY"))
func request(action,path):
    if not host.pending_job.is_empty():report.text="編輯器正在讀取；請稍後再按一次。";return
    select.disabled=true;current.disabled=true;report.text="正在唯讀檢查索引與範例模型的位置…"
    host.request_job(action,"",{"library_path":path})
func result(action,r):
    select.disabled=false;current.disabled=false
    if action=="library-remember":
        report.text="已記住位置；保存工程並重新啟動後生效。範例 ID："+str(r.sample)
        if OS.get_environment("BFMB_LIBRARY").strip_edges()!="":report.text+="\n你已設定 BFMB_LIBRARY；它優先於這個選擇。若要改用此庫，請先取消該環境變數再重開。"
    else:report.text="本次索引與一個模型檔已找到。到「原生全庫」搜尋 "+str(r.sample)+"，點選並確認模型預覽。\n本次位置："+str(r.library)
func failed(msg):
    select.disabled=false;current.disabled=false;report.text="沒有變更庫設定："+str(msg)

func open_reader():
    if host.workbench.practice_active():
        report.text="請先保存練習並返回原工程，再開地圖擷取。現在沒有更換工程。";return
    if not host.pending_job.is_empty():report.text="編輯器正在讀取；請稍後再開啟。";return
    dialog.hide();host.workspace_source.popup_centered()
