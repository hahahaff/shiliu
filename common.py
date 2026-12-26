"""Shared validation, persistent state and file naming for 拾流."""

import json
import os
import re
import shutil
import tempfile
import time
import uuid
from pathlib import Path
from urllib.parse import unquote, urlsplit

VERSION = "1.0.1"
ROOT = (
    Path(
        os.environ.get("SHILIU_HOME")
        or Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share") / "shiliu"
    )
    .expanduser()
    .absolute()
)
AUDIO = ("m4a", "mp3", "wav", "flac")
FORMATS = ("mp4", "mkv", *AUDIO)
EXTS = set(FORMATS) | set(
    "m4v mov webm ts ogg oga ogv aac wma wmv flv avi opus mpg mpeg mka aiff m2ts 3gp".split()
)
QUALITIES = (0, 2160, 1440, 1080, 720, 480, 360)
STATE = {
    "ready": "等待中",
    "working": "处理中",
    "stopping": "正在暂停",
    "paused": "已暂停",
    "done": "已完成",
    "failed": "失败",
}


def engine():
    local = ROOT / "bin/yt-dlp"
    return str(local) if local.is_file() and os.access(local, os.X_OK) else shutil.which("yt-dlp")


def human(n):
    if n is None or n == "":
        return "—"
    n = float(n)
    for unit in ["B", "KB", "MB", "GB", "TB"]:
        if n < 1024 or unit == "TB":
            return f"{n:.0f} B" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024


def clock(t):
    t = max(0, int(float(t or 0)))
    h, r = divmod(t, 3600)
    return (f"{h:02}:" if h else "") + f"{r // 60:02}:{r % 60:02}"


def seconds(value):
    if not value:
        return 0
    s = str(value).strip()
    if not re.fullmatch(r"(?:\d+:){0,2}\d+(?:\.\d{1,3})?", s):
        raise ValueError("请输入秒数或 时:分:秒，例如 01:20。")
    parts = list(map(float, s.split(":")))
    if any(x >= 60 for x in parts[1:]):
        raise ValueError("时间的分、秒应小于 60。")
    val = sum(p * 60**i for i, p in enumerate(reversed(parts)))
    if val > 604800:
        raise ValueError("时间范围过长。")
    return val


def clean(s):
    name = re.sub(r'[\x00-\x1f\x7f/\\<>:"|?*\u202a-\u202e\u2066-\u2069]+', " ", str(s))
    return " ".join(name.split()).encode()[:170].decode("utf8", "ignore").strip(" .") or "媒体文件"


def http(url):
    if not isinstance(url, str) or not url or len(url) > 65536:
        raise ValueError("链接为空或过长。")
    u = urlsplit(url)
    if (
        u.scheme.lower() not in ("http", "https")
        or not u.hostname
        or u.username is not None
        or re.search(r"[\x00-\x20\\]", url)
    ):
        raise ValueError("请输入有效的 HTTP 或 HTTPS 链接。")
    _ = u.port
    return url


def source(value):
    s = value.strip()
    if not s:
        raise ValueError("请粘贴链接或选择本地音视频文件。")
    if s.startswith(("/", "./", "../", "~/")):
        p = Path(s).expanduser().resolve()
        if not p.is_file() or p.suffix.lower()[1:] not in EXTS:
            raise ValueError("本地文件不存在或不是支持的音视频格式。")
        return str(p)
    return http(s)


def title_for(src):
    if src.startswith("/"):
        return clean(Path(src).stem)
    u = urlsplit(src)
    name = Path(unquote(u.path)).name
    if "." in name or len(name) > 5:
        return clean(Path(name).stem)
    return clean(u.hostname or name or "媒体文件")


def origin(src):
    return (
        "本地文件" if src.startswith("/") else (urlsplit(src).hostname or "").removeprefix("www.")
    )


def job(src, directory, fmt="mp4", height=0, start=0, end=0, title=""):
    src = source(src)
    a, b = seconds(start), seconds(end)
    if b and b <= a:
        raise ValueError("结束时间必须大于开始时间。")
    if fmt not in FORMATS or height not in QUALITIES:
        raise ValueError("暂不支持该格式或画质。")
    return dict(
        id=uuid.uuid4().hex,
        src=src,
        directory=str(Path(directory).expanduser().absolute()),
        fmt=fmt,
        height=height if fmt not in AUDIO else 0,
        start=a,
        end=b,
        title=clean(title) if title else title_for(src),
        status="ready",
        progress=0,
        created=time.time(),
        detail="",
        error="",
        path="",
        size=0,
        duration=0,
        star=False,
    )


def signature(j):
    return tuple(j[k] for k in ("src", "directory", "fmt", "height", "start", "end"))


def stage(j):
    if not re.fullmatch("[0-9a-f]{32}", j["id"]):
        raise ValueError("任务编号错误。")
    return Path(j["directory"]) / (".shiliu-" + j["id"])


def atomic_write(path, value):
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", encoding="utf8", dir=path.parent, delete=False) as f:
        tmp = Path(f.name)
        try:
            json.dump(value, f, ensure_ascii=False, allow_nan=False)
            f.flush()
            os.fsync(f.fileno())
            os.replace(tmp, path)
        finally:
            tmp.unlink(missing_ok=True)


def read_json(path, default=None):
    if not path.is_file():
        return default
    return json.loads(path.read_text("utf8"))


def load_state(default_dir):
    val = read_json(ROOT / "queue.json", {})
    prefs = {"directory": str(default_dir), "fmt": "mp4", "height": 0, "slots": 2}
    prefs.update(val.get("prefs", {}))
    tasks = val.get("tasks", [])
    for j in tasks:
        if j["status"] in ("working", "ready", "stopping"):
            j.update(status="paused", detail="")
    return prefs, tasks


def publish(src, title, ext, dest):
    """Create a fresh name even if another worker finishes at exactly the same time."""
    for i in range(1, 10000):
        out = dest / (clean(title) + (f" ({i})" if i > 1 else "") + "." + ext)
        try:
            os.link(src, out)
            return out
        except FileExistsError:
            continue
        except OSError:
            try:
                f = out.open("xb")
            except FileExistsError:
                continue
            try:
                with f, src.open("rb") as r:
                    shutil.copyfileobj(r, f)
                return out
            except BaseException:
                out.unlink(missing_ok=True)
                raise
    raise ValueError("同名文件过多，请更换目录。")
