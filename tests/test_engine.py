"""Offline integration tests. HTTP responses are simulated, media processing is real."""

import hashlib
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from email.message import Message
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import common
import media
import transfer

REAL_ENGINE = common.engine()


class Reply(io.BytesIO):
    def __init__(
        self, body, url="https://media.example/v.mp4", status=200, kind="video/mp4", **headers
    ):
        super().__init__(body)
        self.u = url
        self.status = status
        self.headers = Message()
        for k, v in {"Content-Type": kind, "Content-Length": str(len(body)), **headers}.items():
            self.headers[k] = str(v)

    def geturl(self):
        return self.u


def sink(**kw):
    pass


class Checks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.base = Path(cls.tmp.name)
        cls.src = cls.base / "示例 video.mp4"
        cls.url = "https://media.example/test.mp4?token=1234"
        subprocess.run(
            [
                "ffmpeg",
                "-loglevel",
                "error",
                "-f",
                "lavfi",
                "-i",
                "testsrc2=duration=2:size=800x450:rate=24",
                "-f",
                "lavfi",
                "-i",
                "sine=frequency=440:duration=2",
                "-c:v",
                "libx264",
                "-preset",
                "ultrafast",
                "-g",
                "24",
                "-threads",
                "2",
                "-c:a",
                "aac",
                str(cls.src),
            ],
            check=True,
        )
        cls.data = cls.src.read_bytes()
        cls.patches = [
            patch.object(m, "ROOT", cls.base / "private") for m in (common, media, transfer)
        ]
        for p in cls.patches:
            p.start()

    @classmethod
    def tearDownClass(cls):
        for p in cls.patches:
            p.stop()
        cls.tmp.cleanup()

    def setUp(self):
        self.out = self.base / self._testMethodName
        self.out.mkdir()

    def test_invalid(self):
        for url in [
            "file:///etc/passwd",
            "ftp://test",
            "javascript:x",
            "data:text/html",
            "https://name:pwd@test.example",
            "https://example.com:bad/",
            "https://a\nb",
        ]:
            with self.assertRaises(ValueError):
                common.source(url)
        with self.assertRaises(ValueError):
            common.job(self.url, self.out, start=3, end=1)
        self.assertEqual(common.seconds("1:03:05.25"), 3785.25)
        self.assertNotIn("/", common.clean("../../test/name"))

    def test_local_formats(self):
        for fmt in common.FORMATS:
            with self.subTest(fmt=fmt):
                j = common.job(str(self.src), self.out, fmt, 360, "00:00.25", "00:01.25")
                result = media.run(j, sink)
                p = Path(result["path"])
                self.assertTrue(p.is_file())
                meta = media.probe(p)
                self.assertTrue(meta["a"])
                self.assertAlmostEqual(meta["duration"], 1, delta=0.12)
                self.assertEqual(meta["height"], 0 if fmt in common.AUDIO else 360)
                self.assertFalse(common.stage(j).exists())

    def test_no_overwrite(self):
        before = self.src.read_bytes()
        j = common.job(str(self.src), self.base)
        result = media.run(j, sink)
        self.assertTrue(result["path"].endswith(" (2).mp4"))
        self.assertEqual(before, self.src.read_bytes())

    def test_direct_pipeline(self):
        with patch.object(transfer, "urlopen", return_value=Reply(self.data)):
            j = common.job(self.url, self.out)
            result = media.run(j, sink)
            self.assertTrue(result["path"].endswith("test.mp4"))
            self.assertEqual(result["actual"], 450)
            self.assertTrue((media.ROOT / "covers" / (j["id"] + ".jpg")).exists())

    def test_resume_http(self):
        size = len(self.data)
        dest = self.out / "media.bin"
        with patch.object(
            transfer,
            "urlopen",
            return_value=Reply(self.data[:50000], ETag='"abc"', **{"Content-Length": size}),
        ):
            with self.assertRaisesRegex(ValueError, "未完整"):
                transfer.fetch(self.url, dest, sink)

        def resume(req, **opts):
            self.assertEqual(req.headers["Range"], "bytes=50000-")
            self.assertEqual(req.headers["If-range"], '"abc"')
            return Reply(
                self.data[50000:],
                status=206,
                ETag='"abc"',
                **{"Content-Range": f"bytes 50000-{size - 1}/{size}"},
            )

        with patch.object(transfer, "urlopen", side_effect=resume):
            transfer.fetch(self.url, dest, sink)
        self.assertEqual(dest.read_bytes(), self.data)

    def test_changed_object(self):
        dest = self.out / "media.bin"
        replies = [
            Reply(b"a", ETag="a", **{"Content-Length": 5}),
            Reply(b"bbbb", status=206, ETag="b", **{"Content-Range": "bytes 1-4/5"}),
            Reply(b"bbbbb", ETag="b"),
        ]
        with patch.object(transfer, "urlopen", side_effect=replies):
            with self.assertRaises(ValueError):
                transfer.fetch(self.url, dest, sink)
            transfer.fetch(self.url, dest, sink)
        self.assertEqual(dest.read_bytes(), b"bbbbb")

    def test_ignored_range(self):
        dest = self.out / "media.bin"
        with patch.object(
            transfer,
            "urlopen",
            side_effect=[Reply(b"x", ETag="x", **{"Content-Length": 2}), Reply(b"full")],
        ):
            with self.assertRaises(ValueError):
                transfer.fetch(self.url, dest, sink)
            transfer.fetch(self.url, dest, sink)
        self.assertEqual(dest.read_bytes(), b"full")

    def test_static_webpage(self):
        html = b'<title>Lab  Demo</title><video src="x.mp4"></video><source src="/b.mp4"><audio src="file:///abc"><a href="x.mp4">'
        url = "https://test.example/dir/page"
        with patch.object(transfer, "urlopen", return_value=Reply(html, url, kind="text/html")):
            data = media.preview(url)
            self.assertEqual(data["title"], "Lab Demo")
            self.assertEqual(
                [x[0] for x in data["items"]],
                ["https://test.example/dir/x.mp4", "https://test.example/b.mp4"],
            )
        with patch.object(
            transfer, "urlopen", side_effect=[Reply(html, url, kind="text/html"), Reply(self.data)]
        ):
            result = media.run(common.job(url, self.out), sink)
            self.assertEqual(result["title"], "Lab Demo")

    def test_bad_servers(self):
        with patch.object(transfer, "urlopen", return_value=Reply(b"<html>", kind="text/html")):
            with self.assertRaisesRegex(ValueError, "网页"):
                transfer.fetch(self.url, self.out / "test.ts", sink)
        for m3u in ["#EXTM3U\n#EXT-X-KEY:METHOD=AES-128\n#EXT-X-ENDLIST", "#EXTM3U\nv.ts\n"]:
            with patch.object(transfer, "urlopen", return_value=Reply(m3u.encode())):
                with self.assertRaises(ValueError):
                    transfer.hls(self.url, self.out / "test.ts", 0, sink)

    def test_hls_and_resume(self):
        url = "https://media.example/index.m3u8"
        p = self.out / "low.m3u8"
        subprocess.run(
            [
                "ffmpeg",
                "-loglevel",
                "error",
                "-i",
                str(self.src),
                "-c",
                "copy",
                "-hls_time",
                "1",
                "-hls_list_size",
                "0",
                str(p),
            ],
            check=True,
        )
        parts = [path for path in p.read_text().splitlines() if not path.startswith("#") and path]
        self.assertEqual(len(parts), 2)
        master = b"#EXTM3U\n#EXT-X-STREAM-INF:BANDWIDTH=123,RESOLUTION=800x450\nlow.m3u8\n#EXT-X-STREAM-INF:BANDWIDTH=543,RESOLUTION=1920x1080\nhigh.m3u8"
        seen = []

        def open_fake(req, **opts):
            filename = req.full_url.split("/")[-1]
            seen.append(filename)
            if filename == parts[1] and seen.count(filename) == 1:
                raise OSError("network down")
            return Reply(
                master if filename == "index.m3u8" else (self.out / filename).read_bytes(),
                req.full_url,
            )

        with patch.object(transfer, "urlopen", side_effect=open_fake):
            j = common.job(url, self.out, "mp4", 720)
            with self.assertRaises(OSError):
                media.run(j, sink)
            r = media.run(j, sink)
            self.assertEqual(seen.count(parts[0]), 1)
            self.assertNotIn("high.m3u8", seen)
            self.assertAlmostEqual(r["duration"], 2, delta=0.2)

    def test_install_checksum(self):
        payload = b"test artifact, never executed"
        with patch.object(transfer.platform, "machine", return_value="x86_64"):
            for valid in (False, True):
                sha = hashlib.sha256(payload if valid else b"old").hexdigest()
                replies = [
                    Reply(b'{"tag_name":"2026.01.02"}'),
                    Reply((sha + "  yt-dlp_linux\n").encode()),
                    Reply(payload),
                ]
                with patch.object(transfer, "urlopen", side_effect=replies):
                    if not valid:
                        with self.assertRaisesRegex(ValueError, "校验失败"):
                            transfer.install(sink)
                    else:
                        transfer.install(sink)
                        f = transfer.ROOT / "bin/yt-dlp"
                        self.assertEqual(f.read_bytes(), payload)
                        self.assertTrue(os.access(f, os.X_OK))
                        f.unlink()

    def test_queue_recovery(self):
        item = common.job(self.url, self.out)
        item.update(status="working", progress=65)
        common.atomic_write(common.ROOT / "queue.json", dict(tasks=[item]))
        prefs, tasks = common.load_state(self.out)
        self.assertEqual(tasks[0]["status"], "paused")
        self.assertEqual(tasks[0]["progress"], 65)

    def test_adapter_contract(self):
        # Stand-in only verifies the subprocess interface. No claim of live site support.
        exe = self.out / "stub"
        exe.write_text(
            '#!/usr/bin/python3\nimport sys,json,shutil\nif "-J" in sys.argv:\n print(json.dumps(dict(title="hello",formats=[dict(height=720)])))\nelse:\n shutil.copyfile('
            + repr(str(self.src))
            + ',"input.mp4")\n print(\'TITLE "hello"\')\n print("RATE 50.3%|500KB/s")\n print(\'FILE "input.mp4"\')\n'
        )
        exe.chmod(0o700)
        with patch.object(media, "engine", return_value=str(exe)):
            s = "https://www.bilibili.com/video/example"
            self.assertEqual(media.preview(s)["heights"], [720])
            r = media.run(common.job(s, self.out), sink)
            self.assertEqual(r["title"], "hello")
            self.assertGreater(r["size"], 0)

    def test_invalid_range_end(self):
        dest = self.out / "media.bin"
        replies = [
            Reply(b"x", ETag="x", **{"Content-Length": 4}),
            Reply(b"zzz", status=206, ETag="x", **{"Content-Range": "bytes 1-1/4"}),
            Reply(b"good", ETag="x"),
        ]
        with patch.object(transfer, "urlopen", side_effect=replies):
            with self.assertRaises(ValueError):
                transfer.fetch(self.url, dest, sink)
            transfer.fetch(self.url, dest, sink)
        self.assertEqual(dest.read_bytes(), b"good")

    def test_bad_hls_part(self):
        data = b"#EXTM3U\n#EXTINF:2,\nclip.ts\n#EXT-X-ENDLIST\n"
        with patch.object(
            transfer, "urlopen", side_effect=[Reply(data), Reply(b"error", kind="text/html")]
        ):
            with self.assertRaisesRegex(ValueError, "分片"):
                transfer.hls(self.url, self.out / "test.ts", 0, sink)

    def test_missing_output_track(self):
        silent = self.out / "silent.mp4"
        subprocess.run(
            ["ffmpeg", "-v", "error", "-i", str(self.src), "-an", "-c:v", "copy", str(silent)],
            check=True,
        )
        with self.assertRaisesRegex(ValueError, "没有音轨"):
            media.run(common.job(str(silent), self.out, "mp3"), sink)
        self.assertEqual(list(self.out.glob("*.mp3")), [])

    def test_real_yt_dlp(self):
        """Exercise a locally installed yt-dlp on a generated, self-contained audio fixture."""
        import base64

        exe = REAL_ENGINE
        if not exe:
            self.skipTest("Optional yt-dlp executable was not found")
        src = self.out / "tone.m4a"
        subprocess.run(
            [
                "ffmpeg",
                "-loglevel",
                "error",
                "-f",
                "lavfi",
                "-i",
                "sine=frequency=440:duration=1",
                str(src),
            ],
            check=True,
        )
        url = "https://example.org/clip"
        fixture = self.out / "local.info.json"
        fixture.write_text(
            json.dumps(
                {
                    "id": "clip",
                    "title": "Local tone",
                    "webpage_url": url,
                    "extractor": "generic",
                    "extractor_key": "Generic",
                    "url": "data:audio/mp4;base64," + base64.b64encode(src.read_bytes()).decode(),
                    "ext": "m4a",
                    "vcodec": "none",
                    "acodec": "aac",
                }
            )
        )
        with patch.object(media, "engine", return_value=exe):
            args = media.yt_base() + ["--load-info-json", str(fixture)]
        with patch.object(media, "yt_base", return_value=args):
            self.assertEqual(media.parse_site(url, False)["title"], "Local tone")
            path = media.ytdownload(url, common.job(url, self.out, "mp3"), self.out, sink)
        self.assertEqual(path.read_bytes(), src.read_bytes())
        self.assertAlmostEqual(media.probe(path)["duration"], 1, delta=0.1)
