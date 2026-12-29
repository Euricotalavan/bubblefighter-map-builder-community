# Rabbit Kit · 授权范围与组件

本目录的 LICENSE 仅涵盖项目作者在本目录提供的自有源代码、说明和原创练习场。离线编译核心从本社区项目的 Rabbit Bridge 编译流程整理并独立存放。此许可不改变上级仓库其余文件的授权状态，也不授予第三方软件、商标、游戏、用户工程或美术资产的任何权利。

便携版仅面向 Windows x64。build_portable.py 固定输入的 SHA-256。软件包中：

- [CPython 3.11.9 Windows embeddable](https://www.python.org/downloads/release/python-3119/) 的许可和第三方声明见 runtime/LICENSE.txt。嵌入环境只服务于本工具，不写系统 Python。
- [NumPy 1.26.4](https://pypi.org/project/numpy/1.26.4/) 采用官方 Windows wheel，未带测试、基准目录；NumPy、OpenBLAS 和附属组件声明见 runtime/numpy-1.26.4.dist-info/LICENSE.txt 及包内许可证。
- [Pillow 13.0.0](https://pypi.org/project/pillow/13.0.0/) 使用官方 Python 3.11 Windows wheel。许可和组件声明见 vendor/pillow-13.0.0.dist-info/licenses/LICENSE 与 METADATA。
- [meshoptimizer 0.25](https://github.com/zeux/meshoptimizer/tree/6daea4695c48338363b08022d2fb15deaef6ac09) 的 simplifier.cpp 由 MinGW-w64 编译为 lib/mesh-reduce.dll。未修改上游实现。MIT 声明见 lib/meshoptimizer-LICENSE.md。构建使用 GCC 的运行库例外条款，参见 [GCC Runtime Library Exception](https://www.gnu.org/licenses/gcc-exception-3.1.html)。

Blender 及其自带组件由使用者另备。安装包不包含 Blender、第三方游戏资源、客户端、封包器、服务器配置、私有地图或字体。仅处理自己创作或获授权的文件。本工具是社区项目，不代表 Blender 项目或任何游戏官方。
