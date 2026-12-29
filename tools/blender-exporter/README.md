# Rabbit Bridge 1.0.0 · Blender 地图导出工具

把自己做的 Blender 场景变成**可编辑地图工程**和**分目录的原生资源**。不用安装整个编辑器，不需要官方物件库。插件只生成文件，不启动游戏、不替换客户端文件、不改服务器的表。

**[下载安装包 · Windows x64 / Blender 4.3.2](https://github.com/Euricotalavan/bubblefighter-map-builder-community/releases/download/blender-exporter-v1.0.0/RabbitBridge-1.0.0-Blender43-Windows-x64.zip)** · [版本与校验码](https://github.com/Euricotalavan/bubblefighter-map-builder-community/releases/tag/blender-exporter-v1.0.0) · [工具源码](https://github.com/Euricotalavan/bubblefighter-map-builder-community/tree/main/tools/blender-exporter)

请选择上面的插件 ZIP，不是 GitHub 自动生成的 `Source code (zip)`。插件包带有适配 Python 3.11 的 Pillow，可以离线用。以下界面用简体中文。

## 先用练习场试一次

1. Blender 4.3.2 → **编辑 → 偏好设置 → 插件**，打开右上角菜单，选 **从磁盘安装**，直接选择下载的插件 ZIP，不用解压。搜索 **Rabbit Bridge** 并启用。
2. 把鼠标移到 3D 视图，按 **N** 展开侧栏，点 **泡泡地图 → 另存练习场**，存到一个可写目录。这个按钮不会切换或覆盖你当前的工程。先保存手头的工作，再从 **文件 → 打开** 打开刚存的 `Starter.blend`。
3. 在右边的 **泡泡地图** 面板保留测试编号 **900**，所有“可选”项先留空。按 **Ctrl+S**，再点 **导出已保存的地图**。可以继续使用 Blender，但这次导出只读取磁盘上保存的内容。
4. 等到显示成功，点 **打开本次输出**。默认在场景旁边的 `RabbitExport/BF_0900_时间戳/`。查看 `report.json`：练习场有 23 个网格、276 个三角面、红蓝各一个出生点、两组重生墙（6 个可见件、2 个不可见件）。没有封包器也能生成 45 个原生文件。
5. 移动中间橙色掩体，保存再导出。会生成另一份结果，上一份保持不变。建议同时保留自己的 `.blend` 和输出的 `project.bfmap.json`。

**900 只是演示编号，不表示目标服务器上有空位。** 不要直接把整个结果文件夹覆盖到游戏里。这个版本做离线结构验证，不代表已通过目标服进场、贴墙、翻越或开战消失实测。

## 从零做一张图

用物体模式。Blender 里 Z 朝上；按游戏单位直接建模，工具不会自动套用“米 → 游戏单位”的倍率。地面在 Z=0 时把 3D 游标放在地面，按钮会把出生点抬到 Z=20。

|想做什么|操作|
|---|---|
|地面、楼梯或斜面|选网格 → 地板或斜坡 → 应用到所选网格。角色站的是实际三角面，不是外框。|
|掩体、墙、造景|掩体带贴墙标记；实体墙不带该标记；装饰不挡人和子弹。空气墙只挡人；隐形实心碰撞也挡子弹。未标注的普通网格默认为装饰，请核对报告的 `default_art`。|
|出生点|Shift+右键把游标放在实体地面，选红队或蓝队，点 **放出生点**。每队 1～8 个。要改朝向，在空物体自定义属性改 `game_yaw`，单位度，默认红 90、蓝 −90。|
|重生墙|在每个出口底部放游标，选队伍、门法线方向及宽度，点 **放一组重生墙**。选自动生成的父物体移动整组。下三段可见，上面一个线框是不可见碰撞；不能只挪其中一段。门沿 X 或 Y 轴放置。|
|贴图|纯色材质，或每个材质使用一张颜色贴图并完成 UV 展开。建议 **文件 → 外部数据 → 打包资源**。多贴图材质、程序纹理、UDIM 先烘焙；节点里的复杂颜色运算、灯光、阴影不会被渲染。|
|天空和排除项|未指定天空会生成纯色天空。背景建筑标为装饰。隐藏不等于排除，工作用网格请选 **不导出**。文字、曲线、集合实例先转成实际网格。|

**建模提示**：可直接命名为 `floor__xxx`、`ramp__xxx`、`cover__xxx`、`border__xxx`、`art__xxx`，或用面板赋予 `bf_role`。优先级：手工角色 > 材质的 `collision` 属性 > 名称前缀。`skip__` 与 `bf_skip` 总是跳过。自定义 `id` 不能重复，普通网格无需手填 ID。导出的是当前场景在保存帧的求值网格，应用世界变换和负缩放绕序；不是任意 Blender 动画导出器。单张颜色图最大边长 4096，单场景限制 75 万输入三角面，复杂地图可能要几分钟。

## 交接给服主时，哪些文件有用？

|输出|用途|
|---|---|
|`project.bfmap.json`|内嵌网格和贴图的可编辑工程。可以配合原 `.blend` 修改，不是只有包好的地图。|
|`Maps/`、`Dds/`、`Images/`、`Mapbound/`|未封包的原生目录，包含模型及属性、贴图、战术图和地图边界。|
|`registration.json`、`MapBound-section.ini`|编号、资源键和边界登记参考；目标服的地图表和全局索引仍要单独确认。|
|`report.json`、`native-sha256.json`、`SHA256SUMS.txt`|读取统计、检查结果和逐文件校验值。`installed`、`server_tested`、`game_tested` 默认均为 false。|
|`Packed/`、`pack-check.json`|仅在明确提供匹配的外部封包器时生成四个单图包，并回解逐文件核对。|

**可选项什么时候才填？**

- **选图照片**：自备图片；不填则生成战术示意图。不会从游戏截图。
- **同版工程**：仅用于同一个未改动的 `.blend` 和配套 `.bfmap.json`。工具比对所有网格的三角面、UV、法线、材质像素、碰撞标记和出生点，匹配后用配套工程重编以保留原烘焙数据。不是把旧贴图硬贴到新地形上。常规创作、移动掩体或修改贴图以后请留空。
- **手绘图清单**：仅当原交接资料有 `07-QA/pack-check.json` 和同级 `03-NativeClient/` 时使用，配合同版工程。编号填原值，地图名和选图照片留空。除四张战术图外所有原生文件必须与清单相同；否则停下，不沿用旧图。
- **自备封包器**：可留空。不附下载、不自动寻找。只接受用户自备且可信的 `PKNPacker.Cli.exe`，SHA-256 为 `c8162a613ce10d3e99e908835640e0796f6241e1ae3d4dfb96f1daac0d7d7762`。只做独立打包和回读。

## 常见问题

- **没有“泡泡地图”**：确认安装的是发布附件，不是整个仓库；启用插件后在 3D 视图按 N。
- **保存后才允许导出**：这是为了让后台进程读取和你看到的相同版本。确认贴图也保存了。
- **提示出生点没有支撑**：检查地面不是装饰，游标不是悬在场外。把空物体放在实体地面上方 20 单位处。
- **找不到贴图、没有 UV**：先在 Blender 修复丢失的资源、打包并展开 UV。调试时也能先用纯色。
- **需要完整报错**：Windows 下看 Blender 的窗口菜单 → 切换系统控制台。不要把用户名、本机路径或私人地图发到公开问题区。

## 命令行和源码构建

以下命令从仓库的 `tools/blender-exporter` 目录执行，使用 Python 3.11+ 和 PowerShell。只需运行插件的用户不必执行。构建时用同一提交的 `../../backend`，不会修改它。请从 PyPI 取得 [Pillow 13.0.0](https://pypi.org/project/pillow/13.0.0/#files) 的指定 Windows wheel，脚本会校验摘要。插件依赖本机中文字体显示地图名。

```powershell
$blender = 'C:\Program Files\Blender Foundation\Blender 4.3\blender.exe'
python build_release.py --blender $blender --wheel .\pillow-13.0.0-cp311-cp311-win_amd64.whl --output .\Bridge.zip
python tests\smoke.py --blender $blender --zip .\Bridge.zip
Expand-Archive .\Bridge.zip -DestinationPath .\test-kit
$script = '.\test-kit\RabbitBridge\bridge\publish_mesh.py'
& $blender --background --factory-startup --disable-autoexec .\test-kit\RabbitBridge\Starter.blend --python-exit-code 7 --python $script -- --id 900 --out .\first-export
& $blender --background --factory-startup --disable-autoexec --python-exit-code 7 --python $script -- --scene .\first-export\project.bfmap.json --id 900 --out .\rebuilt
```

仅打开可信来源的工程。`--scene` 只重编本工具的自含工程及兼容的双队工程，不读物件库，不保证能转换任意旧版编辑器工程。所有输出路径必须是新目录。重编时如需原交接包的手绘战术图，请从 `.blend` 用同版模式导出。

[本工具许可](LICENSE) · [第三方与范围](THIRD-PARTY.md)
