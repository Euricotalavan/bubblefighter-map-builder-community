# Map Builder 1.1 · Beta 1 社群候選版 · RC2

## Blender 匯出太大，想自己調面數？

**Rabbit Kit 1.0.0** 是獨立腳本，不用裝外掛，也不用啟動編輯器。把 `.blend` 拖到 `01-scan.cmd`，找出面數最多的物件；修改 `tune.toml` 後拖到 `02-preview.cmd`，取得可繼續調整的副本。原檔不變。

- [輕量版：只做模型體檢與減面](https://github.com/Euricotalavan/bubblefighter-map-builder-community/releases/download/rabbit-kit-v1.0.0/RabbitKit-Artist-1.0.0.zip) · [兩步說明](tools/rabbit-kit/LITE.txt)
- [完整版：另含貼圖與地圖參數、離線原生匯出](https://github.com/Euricotalavan/bubblefighter-map-builder-community/releases/download/rabbit-kit-v1.0.0/RabbitKit-1.0.0-Windows-x64.zip) · [原始碼與操作](tools/rabbit-kit/) · [校驗碼](https://github.com/Euricotalavan/bubblefighter-map-builder-community/releases/tag/rabbit-kit-v1.0.0)

Windows x64、Blender 4.3.2。三角面與輸出體積是離線數據，不代表實機幀率。

## 想從 Blender 匯出泡泡地圖？

**[下載 Rabbit Bridge 1.0.0 外掛 ZIP](https://github.com/Euricotalavan/bubblefighter-map-builder-community/releases/download/blender-exporter-v1.0.0/RabbitBridge-1.0.0-Blender43-Windows-x64.zip)** · [安裝教學與原始碼](tools/blender-exporter/) · [發行說明與校驗碼](https://github.com/Euricotalavan/bubblefighter-map-builder-community/releases/tag/blender-exporter-v1.0.0)

Windows x64、Blender 4.3.2。安裝後在 3D 視圖按 **N → 泡泡地图 → 另存练习场**。可離線匯出可編輯工程、原生資源與小地圖。工具不附遊戲素材和封包器，不改客戶端；不必另外安裝下方的編輯器。

## 社群版編輯器

這是公開測試的社群版原始碼，不是遊戲或含官方素材的編輯器安裝包。
需要 Godot 4.5.1、Python 3.12、Pillow。在專用虛擬環境執行 `python -m pip install -r requirements.txt`，然後執行 `python run.py "你的 Godot 執行檔完整路徑"`。
基本積木由程式產生，角色尺標是膠囊體。請另存至使用者目錄下的 BFMapBuilderCommunity/Projects。可用 BFMB_HOME 指定自己的專用資料目錄。

不附官方模型、貼圖、原生全庫、商用遊戲包、匯出封包器、官方動畫或舊 Git 歷史。不要將遊戲安裝目錄指定為資料目錄。與原生讀取／匯出有關的功能在沒有相容輸入或工具時不視為可用。本候選不代表以上功能已完成公共發行驗收。

## 第一次導入原生地圖庫？

先按 **建圖教學 → 課前｜導入原生地圖庫**，或看[完整步驟：接入物件庫／從遊戲讀取一張圖](docs/native-library.md)。已有相容庫可直接在編輯器選資料夾，不必設環境變數。

如已有可使用的 Map Builder 離線物件庫，將 BFMB_LIBRARY 指向同時含 catalogue.sqlite、models/、textures/ 的資料夾，再啟動。索引唯讀開啟，不會把整庫複製到社群版或上傳。這個選項不是從遊戲包產生索引的工具。
進階教學的逐出口重生牆另需自備相容版本的來源材料：將 BFMB_NATIVE_ASSETS 指向含 native_exit_source.json.gz 與 native/library.json 的來源資料夾。它與 Projects 分開；不會下載或隨此程式散布。

## 版本與快照

[更新紀錄與編輯器實際畫面](https://euricotalavan.github.io/bubblefighter-map-builder/#snapshots) · [固定版本 v1.1.0-beta1-rc.2](https://github.com/Euricotalavan/bubblefighter-map-builder-community/tree/v1.1.0-beta1-rc.2)

這是預發行版，不是遊戲安裝程式。編輯器本體未指定整體開源授權。[Rabbit Bridge 工具的授權](tools/blender-exporter/LICENSE)與[授權範圍](tools/blender-exporter/THIRD-PARTY.md)另見其目錄；第三方項目依各自聲明。
