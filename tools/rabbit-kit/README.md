# Rabbit Kit 1.0.0 · Blender 模型体检与独立地图导出

**如果模型太大、转镜头时卡，先用 01 → 02。** 不用把整张地图扔给减面器。先找面数最大的物体，再决定哪个要改、要保留多少。所有操作在副本中完成。

- **只想查面数、保留原材质和可调修改器**：[下载轻量版](https://github.com/Euricotalavan/bubblefighter-map-builder-community/releases/download/rabbit-kit-v1.0.0/RabbitKit-Artist-1.0.0.zip) · [两步说明](LITE.txt)。只有 01、02，直接调用你的 Blender，没有额外二进制依赖。非标准路径请先在脚本旁写好 blender.txt。
- **还要调整地图参数、处理贴图、输出原生文件**：[Windows x64 完整便携包](https://github.com/Euricotalavan/bubblefighter-map-builder-community/releases/download/rabbit-kit-v1.0.0/RabbitKit-1.0.0-Windows-x64.zip) · [第一次使用](START.txt) · [依赖和许可](THIRD-PARTY.md)

- **不是插件。** 解压后双击选择文件，也可以把文件拖到对应的 `.cmd`。不用安装 Map Builder 或系统 Python。不写客户端、服务器或原工程。
- 打开、提取、另存 `.blend` 需要自己的 Blender。验证环境：Windows x64、Blender 4.3.2。放在非标准位置时，可在工具旁新建 `blender.txt`，只填一行 `blender.exe` 的绝对路径；命令行也可传 `--blender` 或设 `BLENDER_EXE`。
- 已提取的工程可脱离 Blender 分析、调参、输出 OBJ 或原生地图资源。`00-demo.cmd` 可直接试跑自带的原创练习场。不要在 ZIP 内运行。建议使用较短的可写路径。
- 开源部分是独立脚本、编译核心、练习场生成器和测试。**运行不读编辑器目录**，不等于重新发明了地图格式。可另选输出兼容工程。不会要求提供任何帐号。

## 只想解决 Blender 面数太多

1. 把自己的 `.blend` 拖到 **01-scan.cmd**。查看 `report.html`，按求值后三角面数降序排列。比如一个 12,096 面的网格，在细分后可能变成 48,768 面。先检查修改器，降低没必要的细分往往比强制减面更自然。
2. 编辑报告旁的 **tune.toml**。在最重的一两件**纯装饰**上把 `keep_ratio = 1.0` 改为 `0.6`（尝试保留 60%）。没有标注的物体也需要你确认用途，默认一件都不改。不要把其他字段改掉。
3. 把 `tune.toml` 拖到 **02-preview.cmd**，打开另存的 **preview.blend**。选中物体 → 扳手 → **Rabbit · 可调减面**。可调整、关闭或删除。此路线保留原有材质节点、UV 层和修改器，不烘焙原工程；保留的是可调整的副本，因此 `.blend` 本身不一定变小。导出时要让你的导出器使用修改器求值结果。
4. 近看纹路、轮廓、接缝；远看建筑的剪影。用同一台机器、相同分辨率、相同路线和机位对比前后两版，尽量记录帧时间。**面数、磁盘字节、绘制调用、显存和 FPS 是不同指标。** 如果面数不高但仍卡，检查透明叠层、同屏物体和材质数量、大贴图及阴影。

`01` 读当前帧、当前场景的 Mesh（含隐藏对象），不额外展开实例、不按最终渲染等级求值。`02` 只处理手选的静态网格，跳过带保护标记、混合碰撞、链接库、绑定、动画、节点/模拟等不合适的对象。表面积变化超过 5%、UV 层数变化或没有有效减面时退回；未选对象的求值几何受间接影响则停止保存。它不是美术质量担保。未标注的碰撞无法靠名字可靠识别，请亲自确认。外链贴图请保留，原文件变化后要重新体检。

## 已经要做整张游戏地图

| 拖放入口 | 输入 | 结果 |
|---|---|---|
| 03-extract | .blend | 单独的工程目录：几何、图片、参数分开，可交给别人编辑 |
| 04-analyze | map.toml | 原始面数、用量排名、贴图尺寸和估算、警戒提示 |
| 05-optimize | map.toml | 只导出可见静态模型 OBJ / MTL / PNG、减面对比报告 |
| 06-static | map.toml | 同 05，额外生成 low.blend；含独立碰撞分件、出生点和内嵌图片 |
| 07-export | map.toml | Maps、Dds、Images、Mapbound、登记信息、校验清单及报告 |

**这是一条独立路线，不是必须依次跑完 01 到 07。** 建议从 `Starter.blend` 或已拆好的 `example/map.toml` 开始试。若已经拿 02 的副本去提取，后续请用 `--original` 或设置 `enabled = false`，避免二次减面。`low.blend` 是静态三角面副本，不保留骨架、修改器、原始节点或父子关系，不要当原工程使用。

### 调哪些参数

- **map.toml**：`title`、`id`、`scale`、`move_xyz`、`bounds_xy`、出生点、出口、减面和警戒预算。所有人工输入坐标均采用 Blender 的 XYZ，Z 向上。整体缩放后平移，出生点同时变换，显式边界用最终水平坐标。
- **objects.json**：按报告里的 ID 定位物体。每件都可设 `enabled`、`keep_ratio`、`mode`、`move_xyz`、`scale_xyz`、`rotate_z`（绕物件包围盒中心）。每个分件可改 `role`、`texture`、`uv_scale`、`uv_offset`、`glow`。-1 继承全局，1 不自动减面。不同分件可以分别是实体或装饰。
- **textures.json**：图片路径相对于工程目录；`long_edge` 为 -1 继承自动设置、0 保留、32~4096 为手动长边限制。自动缩图只针对纯装饰；共享图片的指定值会影响所有引用。重生墙图片不自动缩放。
- **surfaces.json**：调常规表面标志和 `alpha_ref`。若要改变是否有碰撞、是否渲染，请换对应分件的用途，不要强改基础属性。出口和天空不在这个文件里。
- **geometry/*.npy**：每行一个三角形、三个顶点，每点 `[X,Y,Z,U,V]`，NPY 1.0，连续小端 float32，不使用 pickle。`source.json` 记录源文件摘要。改几何用 Blender 重新提取，改参数不必重新提取。

```toml
[optimize]
enabled = true
mode = "balanced"       # strict / balanced / light
keep_ratio = 0.65       # 尝试保留 65%，不是保证值
max_error = 0.20        # 模型单位的误差参数，不是逐点实测位移
min_triangles = 128     # 材质分件低于此面数就跳过
uv_weight = 0.25        # 纹理坐标权重
texture_edge = 0        # 先单独试减面；贴图大再试 1024
allow_unmarked = false  # 全部未标注物体默认保护
triangle_budget = 0     # 0 不提示；自行设置面数警戒线
size_budget_mb = 0      # 原生四目录或 OBJ 及贴图的 MiB 警戒线
```

只简化 `art`。没有用途标签是 `unmarked`，默认不动；请核对后逐个改分类。`--allow-unmarked` 表示**你确认所有未标注网格都是装饰**，不要拿整张不明地图直接试。碰撞、重生墙、天空等不参与自动减面；报告比较的是手动变换之后、自动减面前后的受保护顶点和 UV，并非实机碰撞测试。

`strict` 使用原 UV，`balanced` 还会识别两像素边距内确为纯色的色块，`light` 进一步放宽对三角形形状的偏好。三种模式都锁定开口和分块的极值点，不启用任意跨接缝简化。对每块连接的网格检查重面、面积、UV 退化和外形范围；局部不合格时保留对应原网格。复杂的 UV 或大量小积木可能几乎不能再减，属于正常结果。没有自动 LOD、遮挡剔除或合并材质的保证。

### 把 Blender 标记转成地图功能

网格可使用自定义属性 `bf_role`，其次读材质自定义属性 `collision`，也可以用 `art__招牌` 等前缀。若同一件含碰撞和装饰，**不要在物体上设统一 bf_role**，应按材质或拆分网格标记。`bf_skip` 或 `skip__` 排除。碰撞明确分层，地面不是默认生成的。

| 用途 | 标记 |
|---|---|
| 纯装饰 / 独立天空 | art / sky |
| 可站地面、坡道、边墙 | floor、base、ramp、border |
| 掩体或贴墙面 / 不可见贴墙碰撞 | cover、attach / contact |
| 不可见实体 / 外边界 | volume / limit |
| 每个出生门的三件可见 + 一件全透明 | gate、gate、gate、cap |

红蓝队各 1~8 个空物体，命名 `spawn_red_1`、`spawn_blue_1` 等，可用 `game_yaw` 指定角度。正式导出检查可站面并展开到 16 个槽位。门可按示例建四个网格，ID `door_red_main_0` 到 `door_red_main_3`，同宽、同中心轴、由下至上连续；或取消 `map.toml` 末尾 `[[new_exit]]` 示例的注释来新增整组。`axis` 是门面法线，`origin` 是底部中心。要移动现有门，请改 `[[exit]]`，不要单独挪一片。没有门的普通模型仍可先体检。

地图提取支持当前帧真实网格、活动渲染 UV、一层颜色贴图或纯色。程序材质、多贴图着色、UDIM 等要先在副本烘焙成颜色图；集合实例先转真实物体。只想体检不必烘焙。单次提取最多 400 万三角面，正式导出最多 75 万三角面；输入图片长边不超过 8192，总像素不超过 33,554,432；大图建议先在副本缩小。资源输出和运行版本是否兼容还需自行在离线环境验证。

## 命令行与重建

解压后在工具目录的 PowerShell 运行。输出必须是**不存在的新目录**。没有指定时自动加时间。每次独立写出，不清理你的旧工程。

```powershell
.\rabbit.cmd scan "D:\作品\面包店.blend"
.\rabbit.cmd preview "D:\作品\Rabbit-scan-日期\tune.toml"
.\rabbit.cmd extract "D:\作品\面包店.blend" --out D:\测试\工程 --id 900
.\rabbit.cmd analyze .\example --triangle-budget 15000
.\rabbit.cmd optimize .\example --mode light --keep-ratio 0.6 --texture-edge 1024
.\rabbit.cmd optimize .\example --save-blend
.\rabbit.cmd export .\example --original --out D:\测试\原始
.\rabbit.cmd export .\example --out D:\测试\减面
```

对照两份报告时比较同一模型的同一种输出，不把解压包、OBJ、贴图占用和游戏 FPS 混在一起。`--original` 仅关闭本轮自动减面与缩图，不撤销你的手工变换。默认不写 `.bfmap.json`；有需要时加 `--project`。`--packer` 仅接受用户另备且校验值匹配的兼容工具；不提供游戏文件、封包器、自动安装或服务器改写。

只构建轻量版：在本目录运行 `python -B .\build_portable.py --lite --out .\RabbitKit-Artist-local.zip`，不下载任何依赖。

完整版独立源码构建：Windows x64、Python 3.11+、MinGW-w64 g++、Blender 4.3.2，在本目录运行：

```powershell
python -B .\build_portable.py --deps .\deps --fetch --blender "C:\Program Files\Blender Foundation\Blender 4.3\blender.exe" --out .\RabbitKit-local.zip
Expand-Archive -LiteralPath .\RabbitKit-local.zip -DestinationPath .\local-test
.\local-test\RabbitKit\runtime\python.exe -B .\tests\smoke.py --kit .\local-test\RabbitKit --blender "C:\Program Files\Blender Foundation\Blender 4.3\blender.exe"
```

仅构建器的 `--fetch` 下载并验证固定依赖；缓存齐全后去掉它可离线构建。运行工具不下载文件。只打开可信的工程；Blender 以后台、恢复出厂配置、禁用自动脚本方式运行。验证详情见 [测试代码](tests/smoke.py)。
