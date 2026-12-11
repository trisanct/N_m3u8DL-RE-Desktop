# RE Stream Desk

**v1.3 · N_m3u8DL-RE 的非官方本地桌面 GUI**

基于 Python 3.10+、PySide6（Qt 6），附 Tkinter 兼容界面。调用用户自行安装的 N_m3u8DL-RE 和 FFmpeg，无需在线 FFmpeg 服务。

## 功能

- 解析 Master M3U8，显示清单提供的分辨率、码率、编码、语言、轨道组等信息。
- 手动选择视频及多个音轨、字幕，支持规则选择和独立保存。
- 本地 FFmpeg 混流为 MKV / MP4，保留独立轨道可选。
- 本地已有 TS / VTT 文件混流，无需重新下载。
- 多线程、代理、HTTP 请求头、实时日志和取消任务。
- UTF-8 / GB18030 / CP932 / 系统编码选项、混流失败识别、FFmpeg 启动自检。

## 快速开始

1. 安装 Python 3.10+（推荐 3.11 或 3.12）。
2. 从 [N_m3u8DL-RE Releases](https://github.com/nilaoda/N_m3u8DL-RE/releases/latest) 和 [FFmpeg Downloads](https://ffmpeg.org/download.html) 获取对应平台程序。放在 `bin/`，或在工具设置中指定路径。Windows 建议 FFmpeg 静态构建。
3. Windows 双击 `start_windows.bat`；macOS / Linux 执行 `sh start_macos_linux.sh`。首次 Qt 启动安装依赖。也可运行 `python re_gui_tk.py` 使用 Tkinter 兼容版。
4. 检测工具版本，粘贴 Master M3U8，解析轨道、勾选所需资源，开始下载。

详细操作、常见错误与打包说明：[中文使用说明](使用说明.md)。

## 开发与测试

```sh
python -m pip install -r requirements.txt
python re_gui.py
python -m unittest discover -v
```

真实混流测试需要 FFmpeg 和 ffprobe。Linux 本地测试记录见 [TEST-RESULTS.txt](TEST-RESULTS.txt)。真实 RE 网络下载、Windows 实机及 Qt 界面尚待验证。GitHub Actions 配置用于自动测试和 Windows 目录式 EXE 打包，云端运行结果以 Actions 实际结果为准。

Windows 也可运行 `build_windows.bat` 本地打包。

## English overview

RE Stream Desk is an unofficial local desktop frontend for N_m3u8DL-RE and FFmpeg. It supports HLS master playlist inspection, manual video/audio/subtitle selection, local MKV/MP4 muxing, existing-file muxing, configurable log decoding, and failure detection. It uses PySide6 with a Tkinter fallback. Install the upstream executables separately; no downloader or FFmpeg binary is bundled. Windows builds can be created using `build_windows.bat` or the included GitHub Actions workflow. Please refer to the Chinese guide for detailed usage and limitations.

## Upstream / 第三方项目

- [N_m3u8DL-RE](https://github.com/nilaoda/N_m3u8DL-RE)
- [FFmpeg](https://ffmpeg.org/)
- [PySide6](https://doc.qt.io/qtforpython-6/)
- [Cat Catch / 猫抓](https://github.com/xifangczy/cat-catch)（可选，手动复制清单链接）

本仓库不包含上游可执行文件；各第三方项目遵循各自许可证。GUI 项目自身的开源许可证尚未选定，请以仓库所有者最终决定为准。仅处理你有权下载的内容。不提供 DRM 绕过。请勿将带 Cookie、签名 URL、代理凭证或私人媒体的日志和配置提交至 GitHub。
