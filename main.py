#!/usr/bin/python3
"""拾流 launcher. CLI processing and GUI workers share the same engine."""

import json
import os
import sys
from pathlib import Path

os.environ["PATH"] = os.environ.get("PATH", "") + os.pathsep + str(Path.home() / ".local/bin")
from common import FORMATS, QUALITIES, ROOT, VERSION, engine, job, stage
from media import preview, run, text_error
from transfer import install


def emit(**data):
    print(json.dumps(data, ensure_ascii=False), flush=True)


def main():
    if len(sys.argv) == 1:
        from gui import launch

        return launch()
    if sys.argv[1] == "_worker":
        os.setsid()
        msg = json.loads(sys.stdin.readline())
        mode = msg["action"]
        if mode == "get":
            result = run(msg["job"], emit)
        elif mode == "info":
            result = preview(msg["src"], msg.get("playlist", False))
        elif mode == "install":
            result = install(emit)
        else:
            raise ValueError("无效的任务")
        emit(result=result)
        return 0
    import argparse
    import shutil

    ap = argparse.ArgumentParser(prog="shiliu", description="拾流 · 公开音视频下载与本地转换")
    ap.add_argument("--version", action="version", version=VERSION)
    commands = ap.add_subparsers(dest="action", required=True)
    get = commands.add_parser("get", help="下载或处理一个或多个文件，输出 JSON 行")
    get.add_argument("urls", nargs="+")
    get.add_argument("-o", "--output", default=".")
    get.add_argument("-f", "--format", choices=FORMATS, default="mp4")
    get.add_argument("-q", "--height", type=int, choices=QUALITIES, default=0)
    get.add_argument("--start", default="0")
    get.add_argument("--end", default="0")
    info = commands.add_parser("info", help="预览单个链接或播放列表")
    info.add_argument("src")
    info.add_argument("--playlist", action="store_true")
    commands.add_parser("install-engine", help="从 GitHub 安装或更新当前用户的 yt-dlp")
    commands.add_parser("doctor", help="查看依赖")
    opt = ap.parse_args()
    if opt.action == "get":
        errors = 0
        for s in opt.urls:
            j = None
            try:
                if not s.lower().startswith(("http://", "https://")) and Path(s).is_file():
                    s = str(Path(s).absolute())
                j = job(s, opt.output, opt.format, opt.height, opt.start, opt.end)
                j["thumbnail"] = False
                emit(result=run(j, emit))
            except Exception as err:
                errors += 1
                emit(error=text_error(err))
            finally:
                if j:
                    shutil.rmtree(stage(j), ignore_errors=True)
        return int(bool(errors))
    elif opt.action == "info":
        s = opt.src
        if not s.lower().startswith(("http://", "https://")) and Path(s).is_file():
            s = str(Path(s).absolute())
        emit(result=preview(s, opt.playlist))
    elif opt.action == "install-engine":
        emit(result=install(emit))
    else:
        emit(
            version=VERSION,
            ffmpeg=shutil.which("ffmpeg"),
            ffprobe=shutil.which("ffprobe"),
            yt_dlp=engine(),
            node=shutil.which("node"),
            data=str(ROOT),
        )
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as e:
        emit(error=text_error(e))
        sys.exit(1)
