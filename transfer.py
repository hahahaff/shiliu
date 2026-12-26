"""Conservative HTTP transport. Native streaming for simple, unencrypted HLS VOD."""

import hashlib
import json
import os
import platform
import re
import tempfile
import time
from html.parser import HTMLParser
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import quote, urljoin, urlsplit
from urllib.request import Request, urlopen

from common import EXTS, ROOT, atomic_write, clean, http, human, read_json, title_for

AGENT = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/131.0 Safari/537.36"
STREAMS = {"m3u8", "mpd"}


def ext(url):
    return Path(urlsplit(url).path).suffix[1:].lower()


def request(url, headers=None):
    http(url)
    url = quote(url, safe=":/?#[]@!$&'()*+,;=%~-._")
    req = Request(
        url, headers={"User-Agent": AGENT, "Accept-Encoding": "identity", **(headers or {})}
    )
    r = urlopen(req, timeout=22)
    try:
        http(r.geturl())
    except Exception:
        r.close()
        raise
    return r


class Page(HTMLParser):
    def __init__(self, url):
        super().__init__()
        self.url, self.urls, self.title, self.in_title = url, [], "", False

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "title":
            self.in_title = True
        link = ""
        if tag in ("video", "audio", "source") and not str(a.get("type", "")).startswith("image/"):
            link = a.get("src")
        if tag == "meta" and (a.get("property") or a.get("name")) in (
            "og:video",
            "og:video:url",
            "og:video:secure_url",
            "og:audio",
            "twitter:player:stream",
        ):
            link = a.get("content")
        if tag == "a" and a.get("href") and ext(a["href"]) in EXTS | STREAMS:
            link = a["href"]
        if not link:
            return
        try:
            link = http(urljoin(self.url, link.strip()))
        except ValueError:
            return
        if ext(link) in ("png", "svg", "jpg", "jpeg", "gif", "webp", "avif", "html", "php"):
            return
        if link not in self.urls and len(self.urls) < 200:
            self.urls.append(link)

    def handle_endtag(self, tag):
        if tag == "title":
            self.in_title = False

    def handle_data(self, data):
        if self.in_title:
            self.title += data


def inspect_url(url):
    if ext(url) in EXTS | STREAMS:
        return {"links": [url], "title": title_for(url)}
    with request(url) as r:
        kind = r.headers.get_content_type()
        final = r.geturl()
        if kind.startswith(("video/", "audio/")) or kind in (
            "application/octet-stream",
            "application/ogg",
            "application/vnd.apple.mpegurl",
            "application/x-mpegurl",
            "application/dash+xml",
        ):
            typ = "m3u8" if "mpegurl" in kind else ("mpd" if "dash" in kind else "")
            return {"links": [final], "title": title_for(final), "kind": typ}
        p = Page(final)
        p.feed(r.read(2 * 1024 * 1024).decode(r.headers.get_content_charset() or "utf8", "replace"))
        if not p.urls:
            raise ValueError("网页中未发现公开媒体。可在「设置」安装或更新站点解析器，再重试。")
        return {"links": p.urls, "title": clean(p.title) if p.title else title_for(p.urls[0])}


def integer(s):
    return int(s) if s and str(s).isdigit() else 0


def fetch(url, dest, report, referer=""):
    """Only append after checking Content-Range and the server-side object validator."""
    part = dest.with_suffix(".part")
    meta = dest.with_suffix(".http")
    info = read_json(meta, {})
    offset = part.stat().st_size if part.exists() else 0
    key = hashlib.sha256(url.encode()).hexdigest()
    if key != info.get("key") or not info.get("tag"):
        offset = 0
    headers = {"Referer": urljoin(referer, "/")} if referer else {}
    for attempt in range(2):
        try:
            r = request(
                url,
                {
                    **headers,
                    **({"Range": f"bytes={offset}-", "If-Range": info["tag"]} if offset else {}),
                },
            )
        except HTTPError as err:
            if err.code == 416 and offset:
                err.close()
                offset = 0
                continue
            raise
        with r:
            if r.headers.get_content_type() in ("text/html", "application/xhtml+xml"):
                raise ValueError("服务器返回了网页，请检查媒体地址或访问权限。")
            length = integer(r.headers.get("Content-Length"))
            tag = r.headers.get("ETag") or ""
            if not tag or tag.startswith("W/"):
                tag = r.headers.get("Last-Modified") or ""
            if r.status == 206:
                m = re.fullmatch(r"bytes (\d+)-(\d+)/(\d+)", r.headers.get("Content-Range", ""))
                if (
                    not m
                    or int(m[1]) != offset
                    or int(m[2]) < offset
                    or int(m[2]) >= int(m[3])
                    or (length and int(m[2]) - offset + 1 != length)
                    or (offset and tag and tag != info.get("tag"))
                    or (offset and info.get("size") and info["size"] != int(m[3]))
                ):
                    offset = 0
                    continue
                total = int(m[3])
            elif r.status == 200:
                offset, total = 0, length
            else:
                raise ValueError(f"服务器返回 HTTP {r.status}")
            start = time.monotonic()
            n = last = 0
            with part.open("ab" if offset else "wb") as f:
                atomic_write(meta, dict(key=key, tag=tag, size=total))
                while True:
                    data = r.read(128 * 1024)
                    if not data:
                        break
                    f.write(data)
                    n += len(data)
                    elapsed = time.monotonic() - start
                    if elapsed - last >= 0.25:
                        last = elapsed
                        done = offset + n
                        report(
                            progress=min(79, int(80 * done / total)) if total else 0,
                            detail=f"{human(done)}"
                            + (f" / {human(total)}" if total else "")
                            + f"    {human(n / elapsed)}/s",
                        )
            if (total and offset + n != total) or (length and n != length) or not n:
                raise ValueError("下载未完整，已保留进度，请点击重试。")
            os.replace(part, dest)
            meta.unlink(missing_ok=True)
            return
    raise ValueError("服务器返回的文件范围有误，未合并不匹配的内容。")


class ComplexStream(ValueError):
    pass


def hls(url, dest, limit, report, referer="", level=0):
    if level > 3:
        raise ValueError("播放列表嵌套过深。")
    headers = {"Referer": urljoin(referer, "/")} if referer else {}
    with request(url, headers) as r:
        url = r.geturl()
        raw = r.read(4 * 1024 * 1024 + 1)
    if len(raw) > 4 * 1024 * 1024:
        raise ValueError("播放列表过长。")
    lines = [s.strip() for s in raw.decode("utf-8-sig").splitlines() if s.strip()]
    if not lines or lines[0] != "#EXTM3U":
        raise ValueError("HLS 播放列表无效。")
    if any(s.startswith(("#EXT-X-KEY:", "#EXT-X-SESSION-KEY:")) for s in lines):
        raise ValueError("此 HLS 含有加密标记，拾流只处理公开、未加密的流。")
    if any(
        s.startswith(("#EXT-X-BYTERANGE:", "#EXT-X-MAP:", "#EXT-X-MEDIA:", "#EXT-X-DISCONTINUITY"))
        for s in lines
    ):
        raise ComplexStream("复杂 HLS 需要站点解析器。")
    choices = []
    for i, line in enumerate(lines[:-1]):
        if line.startswith("#EXT-X-STREAM-INF:"):
            height = re.search(r"RESOLUTION=\d+x(\d+)", line)
            rate = re.search(r"BANDWIDTH=(\d+)", line)
            choices.append(
                (int(height[1]) if height else 0, int(rate[1]) if rate else 0, lines[i + 1])
            )
    if choices:
        candidates = [v for v in choices if not limit or v[0] <= limit]
        choice = max(candidates) if candidates else min(choices)
        return hls(http(urljoin(url, choice[2])), dest, limit, report, referer, level + 1)
    if "#EXT-X-ENDLIST" not in lines:
        raise ValueError("当前版本仅处理点播内容，暂不支持直播。")
    urls = [http(urljoin(url, s)) for s in lines if not s.startswith("#")]
    if not urls:
        raise ValueError("未找到可用的媒体分片。")
    part, index = dest.with_suffix(".segments"), dest.with_suffix(".hls")
    key = hashlib.sha256(raw + url.encode()).hexdigest()
    record = read_json(index, {})
    pos = n = 0
    if part.exists() and record.get("key") == key and record["pos"] <= part.stat().st_size:
        pos, n = record["pos"], record["n"]
    with part.open("r+b" if part.exists() else "wb") as f:
        f.truncate(pos)
        f.seek(pos)
        for i, link in enumerate(urls[n:], n + 1):
            with request(link, headers) as r:
                if r.status != 200 or r.headers.get_content_type() in (
                    "text/html",
                    "application/xhtml+xml",
                ):
                    raise ValueError("服务器没有返回完整的媒体分片，请检查来源。")
                length = integer(r.headers.get("Content-Length"))
                before = f.tell()
                while True:
                    data = r.read(128 * 1024)
                    if not data:
                        break
                    f.write(data)
                if f.tell() == before or (length and f.tell() - before != length):
                    raise ValueError("分片下载中断，请重试。")
            f.flush()
            atomic_write(index, dict(key=key, pos=f.tell(), n=i))
            report(progress=int(80 * i / len(urls)), detail=f"下载分片  {i} / {len(urls)}")
    os.replace(part, dest)
    index.unlink(missing_ok=True)


def secure_release(url):
    r = request(url)
    if urlsplit(r.geturl()).scheme.lower() != "https":
        r.close()
        raise ValueError("安装文件必须通过 HTTPS 获取。")
    return r


def install(report):
    """Fetch one official Linux binary on explicit request, validate before atomic rename."""
    names = {"x86_64": "yt-dlp_linux", "aarch64": "yt-dlp_linux_aarch64"}
    name = names.get(platform.machine())
    if not name:
        raise ValueError("此架构请手动安装 yt-dlp。")
    report(detail="正在查询官方稳定版…")
    with secure_release("https://api.github.com/repos/yt-dlp/yt-dlp/releases/latest") as r:
        release = json.loads(r.read(2 * 1024 * 1024))
    tag = release["tag_name"]
    if not re.fullmatch(r"[0-9]+(?:\.[0-9]+){2,3}", tag):
        raise ValueError("无法确认版本号。")
    base = "https://github.com/yt-dlp/yt-dlp/releases/download/" + tag + "/"
    with secure_release(base + "SHA2-256SUMS") as r:
        lines = r.read(256 * 1024).decode().splitlines()
    checks = [
        s.split()[0] for s in lines if len(s.split()) == 2 and s.split()[1].lstrip("*") == name
    ]
    if len(checks) != 1 or not re.fullmatch("[a-fA-F0-9]{64}", checks[0]):
        raise ValueError("无法取得官方校验值。")
    target = ROOT / "bin/yt-dlp"
    target.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    sha = hashlib.sha256()
    tmp = None
    try:
        with (
            secure_release(base + name) as r,
            tempfile.NamedTemporaryFile(dir=target.parent, delete=False) as f,
        ):
            tmp = Path(f.name)
            while True:
                chunk = r.read(256 * 1024)
                if not chunk:
                    break
                if f.tell() + len(chunk) > 150 * 1024 * 1024:
                    raise ValueError("解析器大小异常。")
                f.write(chunk)
                sha.update(chunk)
                report(detail=f"正在下载 yt-dlp {tag}  ·  {human(f.tell())}")
        if sha.hexdigest() != checks[0].lower():
            raise ValueError("校验失败，已停止安装。")
        tmp.chmod(0o755)
        os.replace(tmp, target)
        return {"version": tag}
    finally:
        if tmp:
            tmp.unlink(missing_ok=True)
