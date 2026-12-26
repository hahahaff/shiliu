"""Offscreen GUI and worker tests. Optional argv[1] is a built .pyz or installed program."""

import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
tmp = tempfile.TemporaryDirectory()
base = Path(tmp.name)
os.environ["SHILIU_HOME"] = str(base / "profile")
root = Path(__file__).resolve().parents[1]
exe = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else root / "main.py"
sys.argv = [str(exe)]
sys.path.insert(0, str(exe if exe.name != "main.py" else root))
from PyQt5.QtCore import Qt
from PyQt5.QtTest import QTest

from gui import CSS, QApplication, QDialog, QTimer, Window


def wait_for(f, timeout=10):
    limit = time.monotonic() + timeout
    while not f() and time.monotonic() < limit:
        QTest.qWait(30)
    assert f(), "timed out"


def close_dialog():
    d = app.activeModalWidget()
    assert isinstance(d, QDialog)
    d.reject()


app = QApplication([])
app.setStyle("Fusion")
app.setStyleSheet(CSS)
src = base / "test.mp4"
dest = base / "saved"
subprocess.run(
    [
        "ffmpeg",
        "-loglevel",
        "error",
        "-f",
        "lavfi",
        "-i",
        "testsrc2=duration=6:size=1280x720:rate=24",
        "-f",
        "lavfi",
        "-i",
        "sine=duration=6",
        "-c:v",
        "libx264",
        "-threads",
        "2",
        "-preset",
        "ultrafast",
        "-c:a",
        "aac",
        str(src),
    ],
    check=True,
)
w = Window()
w.show()
w.resize(910, 620)
QTest.qWait(80)
assert w.res.width() >= 90 and w.cut.width() >= 85 and w.fmt.width() >= 75
for fn in (w.settings, w.engine_dialog, w.batch, w.clip):
    QTimer.singleShot(100, close_dialog)
    fn()
w.prefs.update(directory=str(dest), height=360, slots=1)
w.line.setText(str(src))
QTest.keyClick(w.line, Qt.Key_Return)
w.prefs.update(fmt="mp3")
w.enqueue([(str(src), "原始音频")])
assert len(w.tasks) == 2 and len(w.running) == 1
w.toggle_all()
wait_for(lambda: not w.running)
assert all(x["status"] == "paused" for x in w.tasks), w.tasks
w.close()
w = Window()
w.show()
QTest.qWait(80)
assert len(w.tasks) == 2 and all(j["status"] == "paused" for j in w.tasks)
w.toggle_all()
wait_for(lambda: not w.running)
QTest.qWait(100)
assert all(j["status"] == "done" for j in w.tasks), w.tasks
assert w.tasks[0]["actual"] == 360
assert Path(w.tasks[1]["path"]).is_file()
w.select("audio")
assert len(w.cards) == 1
w.query.setText("not found")
assert w.pages.currentIndex() == 1
w.query.clear()
w.select("all")
w.reverse()
assert len(w.cards) == 2
w.select("video")
assert len(w.cards) == 1
QTest.qWait(80)
w.close()
print(
    "PASS: small window, four settings dialogs, two queued tasks, pause, restart, resume, audio/video, filters, search, order"
)
tmp.cleanup()
