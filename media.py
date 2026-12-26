"""Site adapter and FFmpeg pipeline. All external programs receive argv, never shell text."""

import json
import re
import shutil
import subprocess as sp
from pathlib import Path

from common import AUDIO, EXTS, ROOT, clean, engine, http, origin, publish, source, stage, title_for
from transfer import ComplexStream, ext, fetch, hls, inspect_url

ALLOWED = "mov,mp4,m4a,3gp,3g2,mj2,matroska,webm,mp3,aac,flac,wav,avi,mpegts,mpeg,mpegvideo,ogg,asf,flv,aiff,ac3,opus,h264,hevc"
SAFE_INPUT = ["-protocol_whitelist", "file,pipe", "-format_whitelist", ALLOWED]
SITES = (
    "bilibili.com",
    "b23.tv",
    "youtube.com",
    "youtu.be",
    "vimeo.com",
    "douyin.com",
    "tiktok.com",
    "instagram.com",
    "x.com",
    "twitter.com",
    "xiaohongshu.com",
    "weibo.com",
    "facebook.com",
    "kuaishou.com",
    "twitch.tv",
)
NEED = "此链接需要 yt-dlp。请点左下角「站点解析器」安装，完成后重试。"


def text_error(msg):
    msg = re.sub(r"https?://\S+", "[链接]", str(msg))
    if (
        "Name or service" in msg
        or "Temporary failure in name resolution" in msg
        or "getaddrinfo" in msg
    ):
        return "域名解析失败，请检查网络或系统代理。"
    if "HTTP Error 403" in msg:
        return "站点拒绝了请求。请确认链接公开可用且未过期。"
    if "HTTP Error 404" in msg:
        return "找不到文件，请检查链接是否有效。"
    if "timed out" in msg:
        return "连接超时，请检查网络后重试。"
    if "DRM" in msg:
        return "不支持 DRM 保护的内容。"
    return msg.strip()[-500:] or "处理失败，请检查文件和网络。"


def probe(p):
    cmd = [
        "ffprobe",
        "-v",
        "error",
        *SAFE_INPUT,
        "-show_entries",
        "stream=codec_type,codec_name,height,width:stream_disposition=attached_pic:format=duration",
        "-of",
        "json",
        str(p),
    ]
    r = sp.run(cmd, capture_output=True, timeout=45)
    if r.returncode:
        raise ValueError("文件无法读取，可能下载不完整、格式不受支持或链接返回了网页。")
    data = json.loads(r.stdout)
    streams = data.get("streams", [])
    video = next(
        (
            s
            for s in streams
            if s["codec_type"] == "video" and not s.get("disposition", {}).get("attached_pic")
        ),
        {},
    )
    audio = next((s for s in streams if s["codec_type"] == "audio"), {})
    if not video and not audio:
        raise ValueError("未发现音视频轨道。")
    return dict(
        duration=float(data.get("format", {}).get("duration") or 0),
        v=video.get("codec_name", ""),
        height=video.get("height", 0),
        a=audio.get("codec_name", ""),
    )


def yt_base():
    exe = engine()
    if not exe:
        raise ValueError(NEED)
    flags = [
        exe,
        "--ignore-config",
        "--no-plugin-dirs",
        "--no-warnings",
        "--color",
        "no_color",
        "--socket-timeout",
        "20",
        "--retries",
        "4",
        "--fragment-retries",
        "4",
        "--abort-on-unavailable-fragments",
    ]
    node = shutil.which("node")
    if node:
        flags += ["--js-runtimes", "node:" + node]
    return flags


def parse_site(src, playlist):
    args = (
        yt_base()
        + ["-J", "--flat-playlist", "-I", "1:200"]
        + (["--yes-playlist"] if playlist else ["--no-playlist"])
    )
    p = sp.run(args + ["--", src], capture_output=True, timeout=120)
    if p.returncode:
        raise ValueError(text_error(p.stderr.decode(errors="replace")))
    data = json.loads(p.stdout)
    if data.get("is_live") or data.get("has_drm"):
        raise ValueError("暂不支持直播或 DRM 内容。")
    title = clean(data.get("title") or title_for(src))
    links = []
    for entry in data.get("entries") or []:
        if not entry:
            continue
        link = entry.get("webpage_url") or entry.get("url")
        if not link:
            continue
        try:
            links.append([http(link), clean(entry.get("title") or title_for(link))])
        except ValueError:
            pass
    if data.get("entries") is not None and not links:
        raise ValueError("播放列表中没有可用的公开链接。")
    if not links:
        links = [[src, title]]
    return dict(
        title=title,
        items=links,
        duration=data.get("duration") or 0,
        heights=sorted(
            {
                int(f["height"])
                for f in data.get("formats") or []
                if f.get("height") and not f.get("has_drm") and f.get("vcodec") != "none"
            },
            reverse=True,
        ),
    )


def route(src):
    if src.startswith("/"):
        return "file"
    if ext(src) in EXTS:
        return "direct"
    if ext(src) == "m3u8":
        return "hls"
    if ext(src) == "mpd":
        return "site"
    host = origin(src)
    if any(host == d or host.endswith("." + d) for d in SITES):
        return "site"
    return "page"


def preview(src, playlist=False):
    src = source(src)
    mode = route(src)
    if mode == "file":
        m = probe(src)
        return dict(
            title=title_for(src),
            items=[[src, title_for(src)]],
            duration=m["duration"],
            heights=[m["height"]] if m["height"] else [],
        )
    if mode == "site" or (playlist and engine() and mode == "page"):
        return parse_site(src, playlist)
    try:
        data = inspect_url(src)
    except Exception:
        if engine():
            return parse_site(src, playlist)
        raise
    urls = data["links"]
    if len(urls) == 1:
        items = [[src, data["title"]]]
    else:
        items = [[link, title_for(link)] for link in urls]
    return dict(title=data["title"], items=items, duration=0, heights=[])


def ytdownload(src, j, folder, report):
    filt = f"[height<={j['height']}]" if j["height"] else ""
    fmt = "ba/b" if j["fmt"] in AUDIO else f"bv*{filt}+ba/b{filt}/bv*+ba/b/bv"
    args = yt_base() + [
        "--no-playlist",
        "-I",
        "1",
        "--match-filters",
        "!is_live & !has_drm",
        "--continue",
        "--part",
        "-f",
        fmt,
        "--merge-output-format",
        "mkv",
        "--newline",
        "--progress",
        "--progress-delta",
        "0.35",
        "--progress-template",
        "download:RATE %(progress._percent_str)s|%(progress._speed_str)s",
        "--print",
        "before_dl:TITLE %(title)j",
        "--print",
        "after_move:FILE %(filepath)j",
        "--no-simulate",
        "-o",
        "input.%(ext)s",
        "--",
        http(src),
    ]
    last = "未返回可用媒体，直播和受保护的内容不支持下载。"
    path = None
    with sp.Popen(
        args,
        cwd=folder,
        stdout=sp.PIPE,
        stderr=sp.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
    ) as p:
        for line in p.stdout:
            s = line.strip()
            if s.startswith("RATE "):
                percent, _, speed = s[5:].partition("|")
                number = re.search(r"(\d+(?:\.\d+)?)%", percent)
                report(
                    progress=min(80, int(float(number[1]) * 0.8)) if number else 0,
                    detail="下载中  " + speed.strip(),
                )
            elif s.startswith("TITLE "):
                report(title=clean(json.loads(s[6:])))
            elif s.startswith("FILE "):
                path = (folder / json.loads(s[5:])).resolve()
            elif "ERROR:" in s:
                last = s
        if (
            p.wait()
            or not path
            or path.parent != folder.resolve()
            or not path.is_file()
            or not path.name.startswith("input.")
        ):
            raise ValueError(text_error(last))
    return path


def retrieve(j, folder, report):
    src = j["src"]
    mode = route(src)
    if mode == "file":
        return Path(src)
    dest = folder / "media.bin"
    if dest.is_file():
        return dest
    report(detail="正在解析链接…")
    ref = ""
    if mode == "page":
        try:
            page = inspect_url(src)
        except Exception:
            if engine():
                return ytdownload(src, j, folder, report)
            raise
        ref = src
        src = page["links"][0]
        report(title=page["title"])
        kind = page.get("kind") or ext(src)
        mode = {"m3u8": "hls", "mpd": "site"}.get(kind, "direct")
    if mode == "site":
        return ytdownload(src, j, folder, report)
    if mode == "hls":
        try:
            hls(src, dest, j["height"], report, ref)
        except ComplexStream:
            return ytdownload(src, j, folder, report)
    else:
        fetch(src, dest, report, ref)
    return dest


def transcode(src, out, m, j, report):
    fmt = j["fmt"]
    audio = fmt in AUDIO
    if audio and not m["a"]:
        raise ValueError("此文件没有音轨，无法提取音频。")
    if not audio and not m["v"]:
        raise ValueError("此文件只有声音，请选择 M4A 或 MP3 等音频格式。")
    a, b = j["start"], j["end"]
    if m["duration"] and a >= m["duration"]:
        raise ValueError("开始时间已超过文件时长。")
    length = (min(b, m["duration"]) if b and m["duration"] else b or m["duration"]) - a
    limit = j["height"]
    scale = limit and m["height"] > limit
    cut = bool(a or b)
    args = [
        "ffmpeg",
        "-hide_banner",
        "-nostdin",
        "-loglevel",
        "error",
        "-y",
        "-progress",
        "pipe:1",
        "-nostats",
        "-threads",
        "2",
        *SAFE_INPUT,
    ]
    if a:
        args += ["-ss", str(a)]
    args += ["-i", str(src)]
    if b:
        args += ["-t", str(b - a)]
    if audio:
        args += ["-map", "0:a:0", "-vn"] + {
            "m4a": ["-c:a", "aac", "-b:a", "192k"],
            "mp3": ["-c:a", "libmp3lame", "-q:a", "2"],
            "wav": ["-c:a", "pcm_s16le"],
            "flac": ["-c:a", "flac"],
        }[fmt]
    else:
        encode = scale or cut or (fmt == "mp4" and m["v"] not in ("h264", "hevc", "av1", "mpeg4"))
        args += ["-map", "0:V:0", "-map", "0:a:0?"]
        if encode:
            args += [
                "-vf",
                f"scale=-2:{limit}" if scale else "pad=ceil(iw/2)*2:ceil(ih/2)*2",
                "-c:v",
                "libx264",
                "-pix_fmt",
                "yuv420p",
                "-preset",
                "veryfast",
                "-crf",
                "19",
                "-threads",
                "3",
            ]
        else:
            args += ["-c:v", "copy"]
        if m["a"]:
            args += (
                ["-c:a", "aac", "-b:a", "192k"]
                if cut or fmt == "mp4" and m["a"] not in ("aac", "mp3", "alac")
                else ["-c:a", "copy"]
            )
    if fmt in ("mp4", "m4a"):
        args += ["-movflags", "+faststart"]
    args += ["-map_metadata", "-1", str(out)]
    floor = 0 if j["src"].startswith("/") else 80
    label = "正在提取音频" if audio else ("正在截取片段" if cut else "正在处理视频")
    report(progress=floor, detail=label + "…")
    last = ""
    with sp.Popen(args, stdout=sp.PIPE, stderr=sp.STDOUT, text=True, errors="replace") as p:
        for line in p.stdout:
            k, _, v = line.strip().partition("=")
            if k == "out_time_us" and v.isnumeric() and length > 0:
                report(
                    progress=min(99, floor + int((99 - floor) * int(v) / 1e6 / length)),
                    detail=label + "…",
                )
            elif not _:
                last = k
        if p.wait():
            raise ValueError("转换失败。" + text_error(last))


def run(j, send):
    if not shutil.which("ffprobe") or not shutil.which("ffmpeg"):
        raise ValueError("需要安装 FFmpeg 和 ffprobe。")
    folder = stage(j)
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    if folder.is_symlink():
        raise ValueError("临时目录不可使用符号链接。")

    def report(**k):
        j.update(k)
        send(**k)

    src = retrieve(j, folder, report)
    try:
        m = probe(src)
    except ValueError:
        if src.parent == folder and src.name == "media.bin":
            src.unlink(missing_ok=True)
        raise
    out = folder / ("finished." + j["fmt"])
    transcode(src, out, m, j, report)
    final = probe(out)
    if (j["fmt"] in AUDIO and not final["a"]) or (j["fmt"] not in AUDIO and not final["v"]):
        raise ValueError("输出缺少预期的音视频轨道，未保存。")
    if not out.stat().st_size:
        raise ValueError("输出文件为空。")
    if final["v"] and j.get("thumbnail", True):
        try:
            thumb = ROOT / "covers" / (j["id"] + ".jpg")
            thumb.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            sp.run(
                [
                    "ffmpeg",
                    "-v",
                    "error",
                    "-nostdin",
                    "-threads",
                    "1",
                    "-ss",
                    str(min(2, final["duration"] * 0.15)),
                    "-i",
                    str(out),
                    "-an",
                    "-frames:v",
                    "1",
                    "-vf",
                    "scale=320:180:force_original_aspect_ratio=increase,crop=320:180",
                    "-y",
                    str(thumb),
                ],
                timeout=12,
            )
        except (OSError, sp.TimeoutExpired):
            pass
    result = publish(out, j["title"], j["fmt"], Path(j["directory"]))
    shutil.rmtree(folder, ignore_errors=True)
    return dict(
        path=str(result),
        title=result.stem,
        size=result.stat().st_size,
        duration=final["duration"],
        actual=final["height"],
        progress=100,
        detail="",
        status="done",
        error="",
    )
