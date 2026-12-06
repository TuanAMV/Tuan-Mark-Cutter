# 第三方组件与许可证

Tuan Mark Cutter 的原创部分采用 Apache-2.0。下列组件由各自作者发布。安装后可在 PotPlayer 的 `Extension/BookmarkCut/` 目录查看本文、项目声明和 `licenses/` 下的原始许可。

| 组件 | 用途、许可及来源 |
| --- | --- |
| FFmpeg / ffprobe | 独立运行的视频处理及探测程序。插件通过命令行调用。带有 GPL 编码器的构建适用 [GPLv3](licenses/GPL-3.0.txt)，包括 H.264 / H.265 所用的 x264 / x265。获取方式与版本见对应 Release。[FFmpeg](https://ffmpeg.org/) |
| CPython 3.11.2 | 后台程序的 Python 运行时。[Python 及其内置组件的版权和许可](licenses/CPython.txt) · [对应源码](https://www.python.org/downloads/release/python-3112/) |
| PyInstaller 6.22.3 | 后台程序的启动器，按 [PyInstaller 许可及其分发例外](licenses/PyInstaller.txt) 提供。[上游项目](https://pyinstaller.org/) |
| GuessIt 4.5.5 | 解析文件名，采用 [LGPL-3.0-or-later](licenses/GuessIt-LGPL-3.0.txt)，与 [GPLv3 正文](licenses/GPL-3.0.txt) 一起阅读。[对应源码](https://pypi.org/project/guessit/4.5.5/#files) · [附带测试数据声明](licenses/GuessIt-test-NOTICE.md) |
| Babelfish 0.6.1、Rebulk 6.0.3 | 文件名解析依赖。[Babelfish 许可](licenses/Babelfish.txt) · [Rebulk 许可](licenses/Rebulk.txt) |
| python-dateutil 4.0.0、tzdata 2026.6 | 日期与时区数据。[dateutil 许可](licenses/dateutil.txt) · [tzdata 声明](licenses/tzdata.txt) · [tzdata 许可](licenses/tzdata-Apache-2.0.txt) |
| pywin32 312 | Windows 接口和 COM 支持。[Win32 许可](licenses/pywin32-win32.txt) · [COM 许可](licenses/pywin32-com.txt) |
| Tcl/Tk 8.6.12、tkinterdnd2 0.7.0、TkDND | 后台程序打包的 Tk 依赖。[Tcl](licenses/Tcl.txt) · [Tk](licenses/Tk.txt) · [tkinterdnd2](licenses/tkinterdnd2.txt) · [TkDND](licenses/tkdnd.txt) |
| Microsoft Visual C++ Runtime | CPython 运行所需的 Microsoft 可再发行组件，由 Microsoft 提供。[Visual C++ Redistributable](https://learn.microsoft.com/cpp/windows/latest-supported-vc-redist) |

0.8.1 的 Windows 安装包附带 FFmpeg 8.1.4 的 `win64-gpl-shared` 构建。FFmpeg、ffprobe 及其 DLL 来自同一个[上游二进制包](https://github.com/FFmpeg-Builds/FFmpeg-Builds/releases/tag/autobuild-2026-12-02-15-56)，该 ZIP 的 SHA-256 是 `6475df1ecddce19fe6da86b0f69e4ae9623e5403ba6919daa229929338b9dd58`。完整上游构建脚本和补丁固定在 [451e14d](https://github.com/FFmpeg-Builds/FFmpeg-Builds/tree/451e14d68f79cb7aa7916ff7f50961fc306ffb1f)。[本项目 0.8.1 Release](https://github.com/TuanAMV/Tuan-Mark-Cutter/releases/tag/v0.8.1) 提供 FFmpeg 源码、构建脚本及依赖源码，与安装包一同下载。

重建该 FFmpeg 时，解压 `ffmpeg-build-recipes-451e14d.tar.gz`，再把所有 `ffmpeg-8.1.4-deps-*.zip` 解压到同一个脚本根目录，得到 `.cache/downloads/`。这些 ZIP 各自可以独立打开。归档保留了[上游构建任务](https://github.com/FFmpeg-Builds/FFmpeg-Builds/actions/runs/46878723714)使用的依赖源码和缓存文件名。FFmpeg 主程序源码为 `ffmpeg-8.1.4.tar.xz`，对应 Git 标签 `n8.1.4`。按脚本内 README 准备 Docker，选择 `win64 gpl-shared 8.1`，以 `GIT_BRANCH_OVERRIDE=n8.1.4` 固定主程序版本。[依赖版权声明](licenses/FFmpeg-dependencies.txt)

要使用自行修改的 GuessIt，在本项目构建用的 Python 环境安装修改后的包，再依照 README 运行 `build.py`。对应版本 Release 同时提供 GuessIt 的上游源码包。PotPlayer 是单独安装的宿主播放器。
