# Shiliu · 拾流

[简体中文](README.md) · [Releases](https://github.com/hahahaff/shiliu/releases) · [Tests](https://github.com/hahahaff/shiliu/actions/workflows/verify.yml)

A Chinese-language desktop app for Ubuntu. Download public media, clip a recording or extract an audio track. The command line uses the same processing engine and prints JSON Lines.

![Shiliu desktop window with a link field, format controls and a searchable task list](screenshot.png)

## Run from source

~~~bash
sudo apt update
sudo apt install git python3-pyqt5 python3-pyqt5.qtsvg ffmpeg fonts-noto-cjk ca-certificates
git clone https://github.com/hahahaff/shiliu.git
cd shiliu
bash run.sh
~~~

On Ubuntu 22.04 or 24.04, you can also install the DEB with **sudo apt install ./shiliu_1.0.1_all.deb** or run **/usr/bin/python3 Shiliu-1.0.1.pyz** with the packages above installed. The desktop interface is in Simplified Chinese.

## Your first clip

Drag in a local video or paste an authorized HTTP(S) link. Select MP4, open **截取片段** (trim), enter a start and end time and press **开始下载** (start). Remote clips download in full before trimming. The source is preserved. Existing names get a numeric suffix.

| Control | Purpose |
| --- | --- |
| 解析预览 | Inspect the title, entries and available quality information |
| 站点解析器 | Install or update the optional official yt-dlp executable after checksum verification |
| 批量添加 | Paste one URL per line or inspect up to 200 playlist entries |
| 本地转换 | Select local files and enqueue them immediately using the current settings |
| 偏好设置 | Choose an output directory and one to six concurrent jobs |
| 已完成 | Find a completed file and open it or its folder |

## Command line

~~~bash
shiliu doctor
shiliu get --end 1 -o ./clips https://developer.mozilla.org/shared-assets/videos/flower.mp4
shiliu get -f mp3 --start 00:30 --end 01:15 -o ./audio ./recording.mp4
shiliu info ./recording.mp4
shiliu install-engine
~~~

From source, replace **shiliu** with **bash run.sh**. Output formats include MP4, MKV, MP3, M4A, FLAC and WAV. The CLI runs jobs sequentially, writes into the current directory by default and returns a nonzero status on any failure. Use the GUI for a persistent queue and resumable transfers.

## Scope and privacy

Direct links, static media tags and simple unencrypted MPEG-TS HLS video on demand work without yt-dlp. Complex streams and platform pages depend on the optional extractor and sometimes a [JavaScript runtime](https://github.com/yt-dlp/yt-dlp/wiki/EJS). Support may vary by platform, network and access rights. No live recording, DRM downloads, embedded browser, subtitle or multi-track preservation. Saved history can contain full source URLs. Keep your local application data private.

[Development](CONTRIBUTING.md) · [Security](SECURITY.md) · [GPL-3.0-only](LICENSE). Use only media you have the right to download and process.
