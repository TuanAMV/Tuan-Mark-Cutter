# Tuan Mark Cutter 0.8.1

Tuan Mark Cutter 是 Windows 版 PotPlayer 的书签剪辑插件。在播放窗口用两个书签指定起点和终点，即可在插件页面命名并导出片段，时间精确到毫秒。

[下载 Windows 安装包（0.8.1）](https://github.com/TuanAMV/Tuan-Mark-Cutter/releases/download/v0.8.1/Tuan-Mark-Cutter-0.8.1-Setup.exe) · [查看所有版本](https://github.com/TuanAMV/Tuan-Mark-Cutter/releases)

移动项目时，请连同隐藏的 `.git`、`vendor/` 和 `dist/` 一起移动整个项目目录。`dist/` 下的安装包可直接使用。`build/` 仅存放临时构建文件，迁移时可以跳过。本地构建已包含六声道 AAC 布局无法识别时的精确导出修复。

## 安装和使用

1. 退出 PotPlayer，运行 `Tuan-Mark-Cutter-0.8.1-Setup.exe`。安装器会检测播放器位置，也可以粘贴安装目录或 `PotPlayerMini.exe`、`PotPlayerMini64.exe` 的完整路径。
2. 在 PotPlayer 中播放本地视频，按 **P** 添加书签。按 **Ctrl+Alt+M** 或在右键菜单的「章节/书签」中打开 **Tuan Mark Cutter**。也可以先打开页面再打书签，列表会自动更新。
3. 选择起点和终点，填写命名信息并选择输出目录。恰好有两个时间不同的书签时，插件会自动选好区间。
4. 选择导出模式和格式，点击「导出片段」。预设保存导出模式、格式、视频和 GIF 参数以及输出目录。标签 1 和标签 2 只用于片段命名，切换预设时会保留页面上手动填写的内容。升级后首次打开插件页面时，旧预设中的两个标签会自动清除。「清空当前书签」会在确认后清除当前视频的全部书签。

点击窗口左下角的「书签列表」可在同一窗口使用 PotPlayer 原生书签编辑器。点同一位置的「返回剪辑」或按 **Ctrl+Alt+M** 回到剪辑页，已填的标签和导出参数会保留。在播放窗口按 **H** 可以直接查看章节和书签并跳转。

两个页面共用 PotPlayer 原生标题栏。拖动标题栏可以移动窗口，右上角的「×」关闭窗口。旁边的图钉控制「总在主窗口的最前端」，首次安装默认开启。点一下即可取消，PotPlayer 会记住选择。这个开关控制剪辑窗口和播放器之间的层级，其他应用可以正常切到前台。

「清空全部书签」会调用 PotPlayer 的确认框，确认后清除播放器书签库里所有视频的记录。若启用了「将书签保存在视频文件夹内」，已有的独立 `.pbf` 文件仍可在下次播放时被重新载入。

| 导出模式 | 可选格式 | 参数和用途 |
| --- | --- | --- |
| Copy | 跟随源文件、MP4、MKV、MOV、TS | 直接复制音视频流，起点可能提前到关键帧。容器需要支持源编码。 |
| 精确 · 视频 | MP4、MKV、MOV | 先复制书签附近的区间，再按时间差裁切、编码。可选 H.264 / H.265、CRF 0–51、编码速度和 AAC 音频码率 32–512 kbps。CRF 越小，通常画质越高、体积越大。 |
| 精确 · GIF | GIF | 可设宽、高和 1–60 fps。只填一边时自动保持比例，两边均留空时使用源尺寸。 |

安装包自带后台剪辑程序、FFmpeg 和 ffprobe，使用插件时无需单独安装 Python。导出临时视频随任务清理。预设保存在当前 Windows 用户的注册表项 `HKCU\Software\Tuan Mark Cutter`。

## 源码索引

| 文件 | 作用 |
| --- | --- |
| [PlaybackStatistics - BookmarkCut.as](<PlaybackStatistics - BookmarkCut.as>) | PotPlayer 扩展入口，按播放器位数加载原生 DLL。 |
| [panel.cpp](panel.cpp)、[panel.rc](panel.rc) | 原生插件页面、控件排版、快捷键、书签同步与清理。 |
| [12.ico](12.ico) | 剪辑页文件名旁的图标，也是插件窗口、安装器和后台程序使用的图标。 |
| [presets.inc](presets.inc) | 参数界面切换、输入校验、预设保存和读取。 |
| [worker.py](worker.py) | 接收页面任务，解析视频名称、生成输出路径并调用导出逻辑。 |
| [render.py](render.py) | FFmpeg 命令、关键帧处理、精确裁切、视频与 GIF 编码、临时文件清理。 |
| [naming.py](naming.py) | 作品名、集数解析、标签和文件命名规则。 |
| [potplayer_bookmarks.py](potplayer_bookmarks.py) | 导出前向 PotPlayer 确认正在播放的文件。 |
| [Setup.cs](Setup.cs) | Windows 安装器、播放器路径检测、安装目录输入和菜单名称更新。 |
| [build.cmd](build.cmd)、[build.py](build.py)、[requirements-build.txt](requirements-build.txt) | 创建构建环境，编译 x86 / x64 DLL，打包后台程序并生成安装包。 |

## 从源码构建

在 64 位 Windows 上准备以下工具。Python 依赖的版本记录在 `requirements-build.txt`。

- 64 位 Python 3.11，包含标准库 `venv`。可使用 `py -3.11` 或 `python` 启动。
- Visual Studio 2022 或其 Build Tools，安装「使用 C++ 的桌面开发」、MSVC x86 / x64 工具链和 Windows SDK。构建脚本使用开发者终端的 `VSINSTALLDIR` 或 Visual Studio Installer 的 `vswhere` 查找工具链，支持自定义安装位置。
- .NET Framework 4.x 的 64 位 C# 编译器，脚本使用 `%SystemRoot%\Microsoft.NET\Framework64\v4.0.30319\csc.exe`。
- 本地目录的 `vendor/ffmpeg/` 包含 FFmpeg、ffprobe 及所需 DLL，`vendor/wheels/` 包含离线 Python 构建依赖。两者随本地目录移动，不在 Git 中。若只克隆了源码，请把配套的 FFmpeg 和 ffprobe 放入 `vendor/ffmpeg/` 或加入 `PATH`，并联网安装 Python 依赖。

打包插件直接使用 FFmpeg 可执行文件，无需下载第三方源码包。如需自行编译 FFmpeg，见[第三方组件与许可证](THIRD_PARTY_LICENSES.md)。

在本目录打开 PowerShell，执行：

```powershell
.\build.cmd
```

构建结束后，使用 `dist\Tuan-Mark-Cutter-0.8.1-Setup.exe` 安装或分发。构建脚本从扩展入口的 `GetVersion()` 读取版本号。`build\PotPlayerPlugin\Extension\` 是打包前的插件文件。

## 版权与许可

Copyright 2026 @TuanAMV。项目原创代码采用 [Apache License 2.0](LICENSE)。第三方组件保留各自的版权和许可证，详见 [NOTICE](NOTICE) 和 [第三方许可清单](THIRD_PARTY_LICENSES.md)。
