# Rabbit Bridge · 范围与第三方声明

本目录的 MIT 许可只适用于 Rabbit Bridge 的自有代码、说明、原创练习场，以及项目作者在本工具发行包中提供的自有离线编译模块。不会改变父仓库其他目录的授权状态，也不授予任何游戏、商标、其他创作者作品或第三方软件的权利。

- **Pillow 13.0.0**：Windows x64 发行包使用 Python 3.11 官方 PyPI wheel 的 PIL 模块及其依赖；本项目没有修改这些模块。原始声明、许可证和组件说明保留在 `bridge/vendor/pillow-13.0.0.dist-info/licenses/LICENSE` 与 `METADATA`。源码构建时请自行取得 [对应发行文件](https://pypi.org/project/pillow/13.0.0/#files)，构建器校验固定的 SHA-256。
- **Blender 4.3.2**、其内置 Python 和 NumPy 由用户单独安装，不包含在本包中。地图名图片使用本机可用字体，不附字体文件。
- 这是一套独立的社区制作工具，不代表游戏官方或 Blender 项目。没有附客户端、官方素材、现成游戏地图、服主交接资料、封包器或服务器配置。请只处理自己制作或有权处理的文件。
