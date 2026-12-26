<div align="center">

# 拾流 · Shiliu

**在 Ubuntu 上下载视频、提取音频、截取片段。**

[![Verify](https://github.com/hahahaff/shiliu/actions/workflows/verify.yml/badge.svg)](https://github.com/hahahaff/shiliu/actions/workflows/verify.yml)
[![Python](https://img.shields.io/badge/Python-3.10%2B-3776ab)](https://www.python.org/)
[![License](https://img.shields.io/badge/License-GPL--3.0--only-6254d6)](LICENSE)

[安装](#安装) · [第一次使用](#第一次使用) · [命令行](#命令行) · [常见问题](#常见问题) · [English](README.en.md)

<img src="screenshot.png" alt="拾流中文桌面界面。顶部可选择格式、画质和片段，左侧可筛选下载状态和媒体类型。" width="940">

</div>

把公开演示视频保存到电脑，或从两小时的本地录像里导出一段 45 秒的操作示范。拾流用同一套界面处理链接和本地文件，支持批量排队、搜索和收藏。需要重复处理时，也可以直接调用命令行。

## 功能

| 想做什么 | 操作方式 |
| --- | --- |
| 保存单个视频 | 粘贴 HTTP(S) 链接，选择最佳画质或 360p 至 2160p 的高度上限 |
| 找到网页里的视频 | 点击“解析预览”，检查标题和可用条目。可识别静态网页标签，复杂站点可安装 yt-dlp |
| 批量保存 | 每行一条链接，或从播放列表前 200 项中勾选。桌面队列默认并发 2 个任务，可调整至 1–6 个 |
| 导出片段 | 填写开始和结束时间，输出 MP4 或 MKV。剪辑会重新编码视频，网络素材先完整下载 |
| 只保留音频 | 选择 M4A、MP3、WAV 或 FLAC，可处理带音轨的视频或音频文件 |
| 恢复任务 | 暂停后保留临时数据，重启后手动继续。已下载的直链数据能否复用取决于服务器 |
| 整理结果 | 搜索标题、来源或格式，按类型筛选，收藏常用任务，打开文件或所在目录 |

## 安装

目标平台为 Ubuntu 22.04 和 24.04 桌面。使用系统 Python 3.10+、PyQt5、Qt SVG 和 FFmpeg。请从下列三种方式中选择一种。

### 从源码运行

```bash
sudo apt update
sudo apt install git python3-pyqt5 python3-pyqt5.qtsvg ffmpeg fonts-noto-cjk ca-certificates
git clone https://github.com/hahahaff/shiliu.git
cd shiliu
bash run.sh
```

启动脚本使用系统 Python。若你使用 Conda，直接执行上述脚本即可。

### 安装到应用菜单

从 [Releases](https://github.com/hahahaff/shiliu/releases) 下载对应版本的 DEB 包。在下载目录中执行下列命令，随后可以在应用菜单搜索“拾流”。

```bash
sudo apt install ./shiliu_1.0.1_all.deb
shiliu
```

### 便携版

系统已有前述依赖时，从 [Releases](https://github.com/hahahaff/shiliu/releases) 下载 PYZ 文件即可运行。它包含应用源码，使用系统提供的 Qt 和媒体处理组件。

```bash
/usr/bin/python3 Shiliu-1.0.1.pyz
```

## 第一次使用

**试一次本地剪辑。** 将自己的视频拖入主窗口，选择 MP4，点“截取片段”，将起点设为 00:30，终点设为 01:15，再点“开始下载”。对长度足够的源文件，这会生成一段约 45 秒的视频。原文件保留，遇到重名会自动加序号。

**试一次网络下载。** 复制 [MDN 的花朵示例视频](https://developer.mozilla.org/shared-assets/videos/flower.mp4)，粘贴到顶部输入框，点击“开始下载”。此直链无需站点解析器。默认输出位置是系统下载目录下的“拾流”文件夹。

**处理平台网页。** 点击左下角“站点解析器”安装或更新 [yt-dlp](https://github.com/yt-dlp/yt-dlp)，然后粘贴有权下载的页面地址。安装器从官方 GitHub Releases 获取 Linux 程序，校验官方 SHA-256 清单后再替换。内置安装器支持 x86_64 和 aarch64。也可把近期版本的 yt-dlp 放入 PATH。部分站点需要额外的 [JavaScript 运行时](https://github.com/yt-dlp/yt-dlp/wiki/EJS)。

**批量处理。** 先设置格式、画质和截取时间，再选“批量添加”或“本地转换”。本地文件选择完成即入队。截取范围只对下一批生效。播放列表需要单独勾选解析选项。普通网页含多个视频时建议先预览，直接提交默认取首个媒体链接。

| 快捷键 | 功能 | 快捷键 | 功能 |
| --- | --- | --- | --- |
| Ctrl+L | 聚焦链接栏 | Ctrl+F | 搜索任务 |
| Ctrl+B | 批量添加 | Ctrl+O | 选择本地文件 |

## 命令行

以下示例使用 DEB 版。源码版将 `shiliu` 换成 `bash run.sh`，便携版换成 `/usr/bin/python3 Shiliu-1.0.1.pyz`。

```bash
# 检查依赖
shiliu doctor

# 下载公开示例的前一秒，输出到 clips 目录
shiliu get --end 1 -o ./clips https://developer.mozilla.org/shared-assets/videos/flower.mp4

# 从自己的录像中提取一段音频
shiliu get -f mp3 --start 00:30 --end 01:15 -o ./audio ./recording.mp4

# 一次处理多个文件，限制输出高度为 720 像素
shiliu get -f mp4 -q 720 -o ./exports ./left.mov ./right.mov

# 查看元数据或安装站点解析器
shiliu info ./recording.mp4
shiliu install-engine
```

命令行按输入顺序处理，每行输出一个 JSON 对象。进度事件包含 `progress` 和 `detail`，完成事件包含 `result`，失败事件包含 `error`。任一任务失败时退出码非零。默认保存到当前目录。CLI 独立于桌面队列，常规失败时会清理临时文件。需要跨启动恢复请使用桌面版。

## 常见问题

<details>
<summary>为什么有的链接可以播放，却无法下载？</summary>

直链和静态 HTML 中的媒体标签可直接识别。简单的未加密 HLS 点播支持 MPEG-TS 分片。独立音轨、复杂 HLS、DASH 或平台网页依赖外部解析器及站点实际支持情况。页面结构变化、地区限制、登录要求和过期链接都可能导致失败。先检查来源和网络，再更新解析器。当前不提供嵌入式浏览器、直播录制、自动订阅或 DRM 下载。

</details>

<details>
<summary>为什么继续后又从头开始？</summary>

HTTP 续传需要服务器支持 Range，并且有稳定的 ETag 或 Last-Modified。若文件或范围发生变化，拾流会放弃旧片段。HLS 以完整分片为恢复单位。转码步骤需要重新执行。分离的音视频轨道可能分别报告进度。

</details>

<details>
<summary>文件存在哪里？删除记录会删除视频吗？</summary>

底部“更改目录”影响后续任务。移除已完成记录会保留输出文件。移除未完成任务会清理对应的隐藏临时目录。剪辑需要同时容纳原始素材与输出文件，请留足空间。默认只保留首个有效视频轨道和首个音频轨道，不保留多音轨、字幕和全部元数据。

</details>

<details>
<summary>如何保护个人信息或卸载？</summary>

历史记录包含完整来源 URL、文件路径和封面，默认位于 `~/.local/share/shiliu`，遵循 `XDG_DATA_HOME`。可通过 `SHILIU_HOME` 指定独立目录。带临时参数的链接也可能写入记录，请勿公开队列文件。软件不会自动读取浏览器 Cookie。卸载 DEB 版用 `sudo apt remove shiliu`，便携版删除 PYZ 即可。个人记录和媒体不会随卸载自动删除。

</details>

## 参与开发

[构建、测试和贡献](CONTRIBUTING.md) · [版本记录](CHANGELOG.md) · [安全问题](SECURITY.md) · [反馈问题](https://github.com/hahahaff/shiliu/issues)

拾流为独立实现，交互思路参考 [Downbit](https://downbit.app/zh)。感谢 [FFmpeg](https://ffmpeg.org/)、[yt-dlp](https://github.com/yt-dlp/yt-dlp) 与 [PyQt](https://www.riverbankcomputing.com/software/pyqt/)，示例视频来自 [MDN](https://developer.mozilla.org/en-US/docs/Web/HTML/Reference/Elements/video)。源码采用 [GPL-3.0-only](LICENSE)，外部依赖各自遵循其许可。请仅处理你有权保存和使用的内容。
