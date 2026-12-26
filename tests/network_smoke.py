"""Run the CLI against a real HTTP server with synthetic media, no accounts or keys."""

import argparse
import functools
import json
import os
import subprocess
import sys
import tempfile
import threading
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from common import job
from media import parse_site, probe, ytdownload
from transfer import fetch


class Handler(SimpleHTTPRequestHandler):
    requested_ranges = []

    def log_message(self, fmt, *args):
        pass

    def do_GET(self):
        if self.path != "/interrupted.mp4":
            return super().do_GET()
        blob = (Path(self.directory) / "sample.mp4").read_bytes()
        etag = '"clip-v1"'
        requested = self.headers.get("Range")
        type(self).requested_ranges.append(requested)
        if requested is None:
            self.send_response(200)
            self.send_header("Content-Length", str(len(blob)))
            payload = blob[: len(blob) // 2]
        else:
            if requested != f"bytes={len(blob) // 2}-" or self.headers.get("If-Range") != etag:
                return self.send_error(400)
            payload = blob[len(blob) // 2 :]
            self.send_response(206)
            self.send_header("Content-Range", f"bytes {len(blob) // 2}-{len(blob) - 1}/{len(blob)}")
            self.send_header("Content-Length", str(len(payload)))
        self.send_header("Content-Type", "video/mp4")
        self.send_header("ETag", etag)
        self.end_headers()
        self.wfile.write(payload)
        self.close_connection = True


def cli(exe, *args):
    res = subprocess.run(
        [sys.executable, str(exe), *args], capture_output=True, timeout=100, text=True
    )
    if res.returncode:
        raise RuntimeError((res.stdout + res.stderr)[-1200:])
    return json.loads(res.stdout.splitlines()[-1])["result"]


def generate(folder):
    subprocess.run(
        [
            "ffmpeg",
            "-loglevel",
            "error",
            "-f",
            "lavfi",
            "-i",
            "testsrc2=duration=3:size=640x360:rate=24",
            "-f",
            "lavfi",
            "-i",
            "sine=duration=3",
            "-c:v",
            "libx264",
            "-threads",
            "2",
            "-g",
            "24",
            "-preset",
            "ultrafast",
            "-c:a",
            "aac",
            str(folder / "sample.mp4"),
        ],
        check=True,
    )
    subprocess.run(
        [
            "ffmpeg",
            "-loglevel",
            "error",
            "-i",
            str(folder / "sample.mp4"),
            "-c",
            "copy",
            "-hls_time",
            "1",
            "-hls_list_size",
            "0",
            str(folder / "stream.m3u8"),
        ],
        check=True,
    )
    (folder / "index.html").write_text(
        '<title>Shiliu fixture</title><video controls src="sample.mp4"></video>'
    )


def run(opts, tmp):
    served = tmp / "http"
    out = tmp / "outputs"
    out.mkdir()
    served.mkdir()
    generate(served)
    os.environ["no_proxy"] = os.environ["NO_PROXY"] = "127.0.0.1,localhost"
    handler = functools.partial(Handler, directory=str(served))
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base = "http://127.0.0.1:" + str(server.server_port) + "/"
    try:
        result = cli(opts.exe, "info", base + "index.html")
        assert result["title"] == "Shiliu fixture", result
        clip = cli(
            opts.exe, "get", "-o", str(out), "--start", "0.5", "--end", "2.5", base + "index.html"
        )
        assert clip["actual"] == 360 and abs(clip["duration"] - 2) < 0.12, clip
        print("PASS / HTML discovery → HTTP video → two-second clip")
        audio = cli(opts.exe, "get", "-o", str(out), "-f", "mp3", base + "stream.m3u8")
        assert probe(audio["path"])["a"] == "mp3" and abs(audio["duration"] - 3) < 0.25
        print("PASS / HLS over HTTP → MP3")
        dst = out / "resumed.mp4"
        try:
            fetch(base + "interrupted.mp4", dst, lambda **data: None)
        except ValueError as err:
            assert "未完整" in str(err)
        else:
            raise AssertionError("Partial response should have been rejected")
        fetch(base + "interrupted.mp4", dst, lambda **data: None)
        assert Handler.requested_ranges[1].startswith("bytes=")
        assert (served / "sample.mp4").read_bytes() == dst.read_bytes()
        print("PASS / interrupted 200 → If-Range → 206 → identical bytes")
        if opts.engine:
            src = base + "sample.mp4"
            meta = parse_site(src, False)
            assert meta["items"]
            path = ytdownload(src, job(src, out), out, lambda **data: None)
            assert probe(path)["v"] == "h264"
            print("PASS / real yt-dlp metadata, progress and download on HTTP fixture")
    finally:
        server.shutdown()
        server.server_close()
        thread.join()
    if opts.public:
        url = "https://developer.mozilla.org/shared-assets/videos/flower.mp4"
        res = cli(opts.exe, "get", "-o", str(out), "--end", "1", url)
        assert res["actual"] > 0 and 0.8 <= res["duration"] <= 1.2, res
        print("PASS / MDN sample over HTTPS → one-second MP4")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--exe", type=Path, default=ROOT / "main.py")
    parser.add_argument("--engine", action="store_true", help="Include an installed yt-dlp")
    parser.add_argument(
        "--public", action="store_true", help="Also test the MDN flower clip via HTTPS"
    )
    with tempfile.TemporaryDirectory() as tmp:
        run(parser.parse_args(), Path(tmp))
