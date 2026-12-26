import fcntl
import json
import os
import shutil
import signal
import sys
from pathlib import Path

from PyQt5.QtCore import QPoint, QProcess, QStandardPaths, Qt, QTimer, QUrl
from PyQt5.QtGui import (
    QColor,
    QDesktopServices,
    QIcon,
    QKeySequence,
    QPainter,
    QPainterPath,
    QPalette,
    QPixmap,
)
from PyQt5.QtWidgets import (
    QApplication,
    QCheckBox,
    QDialog,
    QFileDialog,
    QFrame,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QScrollArea,
    QShortcut,
    QSizePolicy,
    QStackedWidget,
    QWidget,
)

from common import (
    AUDIO,
    FORMATS,
    QUALITIES,
    ROOT,
    STATE,
    VERSION,
    atomic_write,
    clock,
    engine,
    human,
    job,
    load_state,
    origin,
    seconds,
    signature,
    source,
    stage,
)
from design import CSS, INK, MUTED, PURPLE, WHITE, Combo, Composer, art, box, btn, glyph, label, pic
from media import NEED


def reveal(path):
    p = Path(path)
    if not p.exists() or not QDesktopServices.openUrl(QUrl.fromLocalFile(str(p))):
        QMessageBox.warning(None, "无法打开", "文件可能已移动，或没有合适的应用程序。\n" + str(p))


def clip_time(seconds):
    whole = clock(seconds)
    millis = round((seconds - int(seconds)) * 1000)
    return whole if not millis else whole + f".{millis:03d}".rstrip("0")


def quality(height):
    return f"{height}p" if height else "最佳画质"


def dialog(parent, title, width=440):
    d = QDialog(parent)
    d.setWindowTitle(title)
    d.setMinimumWidth(width)
    layout = box(d, True, (24, 21, 24, 23), 14)
    layout.addWidget(label(title, 19, INK, True))
    return d, layout


def buttons(d, layout, action, fn=None, extra=None):
    row = box(space=10)
    if extra:
        row.addWidget(extra)
    row.addStretch()
    row.addWidget(btn("取消", d.reject, kind="outline", h=38))
    ok = btn(action, fn or d.accept, kind="primary", h=38)
    ok.setDefault(True)
    row.addWidget(ok)
    layout.addLayout(row)
    return ok


class Worker(QProcess):
    """One disposable process per operation. Descendants share its session on Linux."""

    def __init__(self, parent, payload, update, finish):
        super().__init__(parent)
        self.update, self.finish = update, finish
        self.result, self.error = None, ""
        self.completed = False
        self.readyReadStandardOutput.connect(self.consume)
        self.readyReadStandardError.connect(lambda: self.readAllStandardError())
        self.finished.connect(self.end)
        self.errorOccurred.connect(self.problem)
        self.start(sys.executable, [os.path.abspath(sys.argv[0]), "_worker"])
        self.write(json.dumps(payload, ensure_ascii=False).encode() + b"\n")
        self.closeWriteChannel()

    def consume(self):
        while self.canReadLine():
            try:
                data = json.loads(bytes(self.readLine()))
            except Exception:
                continue
            if "result" in data:
                self.result = data["result"]
            elif "error" in data:
                self.error = data["error"]
            else:
                self.update(data)

    def problem(self, kind):
        if kind == QProcess.FailedToStart:
            self.error = self.errorString()
            QTimer.singleShot(0, self.end)

    def end(self, *_):
        if self.completed:
            return
        self.completed = True
        self.consume()
        self.finish(self.result, self.error or ("处理进程已停止。" if self.result is None else ""))
        self.deleteLater()

    def stop(self):
        pid = int(self.processId())
        if not pid:
            return
        try:
            if os.getpgid(pid) == pid:
                os.killpg(pid, signal.SIGTERM)
            else:
                self.terminate()
        except ProcessLookupError:
            pass


class TaskCard(QFrame):
    def __init__(self, win, j):
        super().__init__()
        self.win, self.j = win, j
        self.state_key = (
            j["status"],
            j.get("error"),
            bool(engine()) if j["status"] == "failed" else False,
        )
        self.setFixedHeight(110)
        self.setObjectName("task")
        self.setStyleSheet("QFrame#task{border-bottom:1px solid #ecedf5;}")
        row = box(self, margins=(1, 8, 1, 8), space=16)
        self.cover = pic(self.thumbnail())
        self.cover.setFixedSize(112, 68)
        row.addWidget(self.cover)
        body = box(vertical=True, space=6)
        body.addStretch()
        a = box(space=10)
        self.name = label("", 15, INK, True)
        self.name.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        a.addWidget(self.name, 1)
        self.state = label("", 13)
        a.addWidget(self.state)
        body.addLayout(a)
        self.bar = QProgressBar()
        self.bar.setFixedHeight(6)
        self.bar.setTextVisible(False)
        body.addWidget(self.bar)
        self.info = label("", 12, MUTED)
        self.info.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        body.addWidget(self.info)
        body.addStretch()
        row.addLayout(body, 1)
        status = j["status"]
        if status == "done":
            row.addWidget(btn("", self.open_file, "play", "soft", PURPLE, 34, "打开文件"))
            row.addWidget(btn("", lambda: reveal(j["directory"]), "folder", h=34, tip="打开文件夹"))
            self.cover.setCursor(Qt.PointingHandCursor)
            self.cover.mousePressEvent = lambda e: self.open_file()
        else:
            active = status in ("working", "ready", "stopping")
            icon = "pause" if active else ("retry" if status == "failed" else "play")
            if status == "failed" and j["error"] == NEED and not engine():
                action = btn("", win.engine_dialog, "engine", "soft", PURPLE, 34, "安装站点解析器")
            else:
                action = btn(
                    "",
                    lambda: win.toggle(j),
                    icon,
                    "soft",
                    PURPLE,
                    34,
                    "暂停" if active else ("重试" if status == "failed" else "继续"),
                )
            action.setDisabled(status == "stopping")
            row.addWidget(action)
            row.addWidget(btn("", lambda: win.remove(j), "trash", h=34, tip="移除任务"))
        self.more = btn("", self.menu, "more", h=32, tip="更多操作", size=20)
        row.addWidget(self.more)
        self.refresh()

    def open_file(self):
        reveal(self.j["path"])

    def thumbnail(self):
        audio = self.j["fmt"] in AUDIO
        dst = QPixmap(224, 136)
        dst.fill(Qt.transparent)
        p = QPainter(dst)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        mask = QPainterPath()
        mask.addRoundedRect(0, 0, 224, 136, 18, 18)
        p.setClipPath(mask)
        cover = ROOT / "covers" / (self.j["id"] + ".jpg")
        if self.j["status"] == "done" and cover.is_file() and not QPixmap(str(cover)).isNull():
            p.drawPixmap(0, 0, 224, 136, QPixmap(str(cover)))
        else:
            p.fillRect(dst.rect(), QColor("#daf5f3" if audio else "#eeecff"))
            p.drawPixmap(
                80,
                36,
                64,
                64,
                glyph("audio" if audio else "video", "#229a9b" if audio else "#8376f5", 36),
            )
        p.end()
        dst.setDevicePixelRatio(2)
        return dst

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.refresh()

    def refresh(self):
        j = self.j
        status = j["status"]
        self.bar.setVisible(status in ("working", "paused", "stopping"))
        self.bar.setValue(j["progress"])
        name = ("★  " if j.get("star") else "") + j["title"]
        self.name.setText(
            self.name.fontMetrics().elidedText(name, Qt.ElideRight, max(90, self.name.width()))
        )
        self.name.setToolTip(name)
        color = {
            "done": "#16816d",
            "working": PURPLE,
            "failed": "#c14557",
            "paused": "#ac6c18",
        }.get(status, MUTED)
        self.state.setStyleSheet(f"font-size:13px;color:{color};")
        self.state.setText(
            f"{j['progress']}%" if status == "working" and j["progress"] else STATE[status]
        )
        parts = [origin(j["src"]), j["fmt"].upper()]
        if j.get("actual"):
            parts.append(quality(j["actual"]))
        elif j["height"] and status != "done":
            parts.append(quality(j["height"]))
        if status == "done":
            if j["duration"]:
                parts.append(clock(j["duration"]))
            parts.append(human(j["size"]))
        elif status == "failed":
            parts = [j["error"].replace("\n", " ")]
        elif status == "working" and j["detail"]:
            parts.append(j["detail"])
        elif j["start"] or j["end"]:
            parts.append(clock(j["start"]) + " — " + (clock(j["end"]) if j["end"] else "结尾"))
        text = "    ·    ".join(parts)
        self.info.setText(
            self.info.fontMetrics().elidedText(text, Qt.ElideRight, max(100, self.info.width()))
        )
        self.info.setToolTip(text)
        if status == "failed":
            self.info.setStyleSheet("color:#be4456;font-size:12px;")

    def menu(self):
        j = self.j
        menu = QMenu(self)

        def star():
            j["star"] = not j.get("star")
            self.win.save()
            self.win.redraw()

        menu.addAction("取消收藏" if j.get("star") else "收藏任务", star)
        menu.addAction("复制来源", lambda: QApplication.clipboard().setText(j["src"]))
        if j["status"] == "failed":
            menu.addAction(
                "查看错误", lambda: QMessageBox.warning(self.win, "任务失败", j["error"])
            )
        if j["status"] == "done":
            menu.addAction("复制文件路径", lambda: QApplication.clipboard().setText(j["path"]))
        menu.addAction("重新添加到输入框", lambda: self.win.line.setText(j["src"]))
        menu.addSeparator()
        menu.addAction(
            "移除记录" if j["status"] == "done" else "移除任务", lambda: self.win.remove(j)
        )
        menu.exec_(self.more.mapToGlobal(QPoint(0, 33)))


class Window(QMainWindow):
    def __init__(self):
        super().__init__()
        default_dir = (
            Path(
                QStandardPaths.writableLocation(QStandardPaths.DownloadLocation)
                or Path.home() / "Downloads"
            )
            / "拾流"
        )
        self.prefs, self.tasks = load_state(default_dir)
        self.running = {}
        self.to_remove = set()
        self.cards = {}
        self.extra = None
        self.closing = False
        self.newest = True
        self.nav = {}
        self.current = "all"
        self.a = self.b = 0
        self.setWindowTitle("拾流  ·  Shiliu")
        self.setWindowIcon(QIcon(glyph("logo", size=64)))
        self.setAcceptDrops(True)
        self.setMinimumSize(910, 620)
        self.resize(1110, 740)
        center = QWidget()
        self.setCentralWidget(center)
        outer = box(center)
        bar = QFrame()
        bar.setObjectName("sidebar")
        bar.setFixedWidth(208)
        outer.addWidget(bar)
        self.sidebar(bar)
        main = box(vertical=True, margins=(32, 26, 32, 19), space=20)
        outer.addLayout(main, 1)
        head = box(space=12)
        self.heading = label("全部任务", 24, INK, True)
        head.addWidget(self.heading)
        head.addStretch()
        search = QFrame()
        search.setObjectName("search")
        search.setFixedSize(218, 38)
        sl = box(search, margins=(12, 0, 10, 0), space=7)
        sl.addWidget(pic(glyph("search")))
        self.query = QLineEdit()
        self.query.setObjectName("bare")
        self.query.setPlaceholderText("搜索任务")
        self.query.setClearButtonEnabled(True)
        self.query.textChanged.connect(self.redraw)
        sl.addWidget(self.query)
        head.addWidget(search)
        head.addWidget(
            btn("", self.open_dir, "folder", "outline", h=38, tip="打开保存目录", size=19)
        )
        main.addLayout(head)
        self.composer(main)
        lower = box(vertical=True, space=4)
        main.addLayout(lower, 1)
        mid = box(space=4)
        self.count = label("", 16, INK, True)
        mid.addWidget(self.count)
        mid.addStretch()
        self.allbutton = btn("全部暂停", self.toggle_all, "pause", h=32, size=15)
        mid.addWidget(self.allbutton)
        self.sort = btn("最新优先", self.reverse, "sort", h=32, size=16)
        mid.addWidget(self.sort)
        lower.addLayout(mid)
        rule = QFrame()
        rule.setFixedHeight(1)
        rule.setStyleSheet("background:#edeff4;")
        lower.addWidget(rule)
        self.pages = QStackedWidget()
        lower.addWidget(self.pages, 1)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.pages.addWidget(self.scroll)
        empty = QWidget()
        el = box(empty, True, space=7)
        el.addStretch(4)
        el.addWidget(pic(art()), 0, Qt.AlignCenter)
        self.empty_label = label("", 18, INK, True)
        el.addWidget(self.empty_label, 0, Qt.AlignCenter)
        self.empty_sub = label("", 14, MUTED)
        el.addWidget(self.empty_sub, 0, Qt.AlignCenter)
        el.addSpacing(12)
        self.empty_btn = btn("粘贴链接", self.paste, "paste", "soft", PURPLE, 37)
        el.addWidget(self.empty_btn, 0, Qt.AlignCenter)
        el.addStretch(5)
        self.pages.addWidget(empty)
        bottom = box(space=7)
        bottom.addWidget(pic(glyph("folder", "#939bb1", 16)))
        self.where = label("", 12, MUTED)
        self.where.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        bottom.addWidget(self.where, 1)
        bottom.addWidget(btn("更改目录", self.choose_dir, h=30))
        main.addLayout(bottom)
        self.engine_text()
        self.action_text()
        self.redraw()
        for edit in (self.line, self.query):
            pal = edit.palette()
            pal.setColor(QPalette.PlaceholderText, QColor("#9299b0"))
            edit.setPalette(pal)
        self.line.setFocus()
        for key, fn in [
            ("Ctrl+L", lambda: (self.line.setFocus(), self.line.selectAll())),
            ("Ctrl+F", self.query.setFocus),
            ("Ctrl+O", self.local),
            ("Ctrl+B", self.batch),
        ]:
            QShortcut(QKeySequence(key), self, activated=fn)

    def sidebar(self, bar):
        side = box(bar, True, (15, 27, 15, 19), 4)
        brand = box(margins=(12, 0, 0, 0), space=10)
        brand.addWidget(pic(glyph("logo", size=40)))
        brand.addWidget(label("拾流", 22, INK, True))
        brand.addWidget(label("Shiliu", 13, "#8589a5", True))
        brand.addStretch()
        side.addLayout(brand)
        for group, items in [
            (
                "下载管理",
                [
                    ("all", "全部任务"),
                    ("download", "进行中"),
                    ("done", "已完成"),
                    ("failed", "失败"),
                ],
            ),
            ("媒体库", [("video", "视频"), ("audio", "音频"), ("star", "我的收藏")]),
        ]:
            side.addSpacing(22)
            sect = label("    " + group, 12, "#8a91a6", True)
            side.addWidget(sect)
            side.addSpacing(5)
            for k, title in items:
                b = btn(title, lambda key=k: self.select(key), k, "nav", h=42, size=19)
                b.setCheckable(True)
                n = label("", 12, MUTED)
                n.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
                n.setParent(b)
                n.setGeometry(131, 0, 31, 42)
                n.setAttribute(Qt.WA_TransparentForMouseEvents)
                self.nav[k] = (b, n, title)
                side.addWidget(b)
        side.addStretch()
        self.engine_btn = btn("站点解析器", self.engine_dialog, "engine", "nav", h=40, size=19)
        side.addWidget(self.engine_btn)
        side.addWidget(btn("偏好设置", self.settings, "settings", "nav", h=40, size=19))

    def composer(self, main):
        panel = Composer()
        panel.setFixedHeight(182)
        main.addWidget(panel)
        content = box(panel, True, (22, 14, 22, 14), 9)
        top = box(space=5)
        top.addWidget(label("新建下载", 17, WHITE, True))
        top.addStretch()
        top.addWidget(btn("批量添加", self.batch, "batch", "hero", h=32))
        top.addWidget(btn("本地转换", self.local, "local", "hero", h=32))
        content.addLayout(top)
        container = QFrame()
        container.setObjectName("input")
        container.setFixedHeight(56)
        bar = box(container, margins=(15, 6, 6, 6), space=9)
        bar.addWidget(pic(glyph("link", "#888fa9", 21)))
        self.line = QLineEdit()
        self.line.setObjectName("bare")
        self.line.setPlaceholderText("粘贴视频、音频或网页链接")
        self.line.setClearButtonEnabled(True)
        self.line.setMaxLength(65536)
        self.line.returnPressed.connect(self.add)
        self.line.textChanged.connect(
            lambda s: self.line.setToolTip("按 Enter 添加到队列" if s else "输入网址或拖入本地文件")
        )
        bar.addWidget(self.line, 1)
        bar.addWidget(btn("", self.paste, "paste", h=34, tip="从剪贴板粘贴", size=19))
        bar.addWidget(btn("开始下载", self.add, "download", "primary", h=44, size=19))
        content.addWidget(container)
        row = box(space=8)
        self.fmt = btn("", self.choose_format, "video", "glass", h=33)
        self.res = btn("", self.choose_quality, "quality", "glass", h=33)
        self.cut = btn("", self.clip, "clip", "glass", h=33)
        for w in (self.fmt, self.res, self.cut):
            row.addWidget(w)
        row.addStretch()
        self.inspect = btn("解析预览", self.preview, "eye", "hero", h=33)
        row.addWidget(self.inspect)
        content.addLayout(row)

    def action_text(self):
        fmt = self.prefs["fmt"]
        self.fmt.setText("  " + fmt.upper() + "   ▾")
        self.fmt.setIcon(QIcon(glyph("audio" if fmt in AUDIO else "video", WHITE, 17)))
        self.res.setVisible(fmt not in AUDIO)
        self.res.setText("  " + quality(self.prefs["height"]) + "   ▾")
        self.cut.setText(
            "  "
            + (
                clip_time(self.a) + " – " + (clip_time(self.b) if self.b else "结尾")
                if self.a or self.b
                else "截取片段"
            )
        )
        self.where.setToolTip(self.prefs["directory"])
        self.update_dir()

    def update_dir(self):
        path = self.prefs["directory"].replace(str(Path.home()) + "/", "~/")
        self.where.setText(
            self.where.fontMetrics().elidedText(
                "保存到  " + path, Qt.ElideMiddle, max(self.where.width(), 280)
            )
        )

    def resizeEvent(self, e):
        super().resizeEvent(e)
        if hasattr(self, "where"):
            self.update_dir()

    def menu_choices(self, w, key, items):
        menu = QMenu(self)
        for value, title in items:
            act = menu.addAction(title)
            act.setCheckable(True)
            act.setChecked(value == self.prefs[key])
            act.setData(value)
        act = menu.exec_(w.mapToGlobal(QPoint(0, w.height() + 3)))
        if act:
            self.prefs[key] = act.data()
            self.action_text()
            self.save()

    def choose_format(self):
        self.menu_choices(
            self.fmt,
            "fmt",
            [(x, ("音频   " if x in AUDIO else "视频   ") + x.upper()) for x in FORMATS],
        )

    def choose_quality(self):
        self.menu_choices(self.res, "height", [(h, quality(h)) for h in QUALITIES])

    def clip(self):
        d, l = dialog(self, "截取片段")
        l.addWidget(label("留空表示从头开始或保留到结尾。支持秒数和时分秒。", 13, MUTED))
        line = box(space=12)
        a, b = QLineEdit(), QLineEdit()
        for w, t, token in [(a, self.a, "开始  00:00"), (b, self.b, "结束  01:30")]:
            w.setPlaceholderText(token)
            if t:
                w.setText(str(t))
            line.addWidget(w)
        l.addLayout(line)
        helptext = label("仅应用到下一批任务，原文件会保留。", 13, MUTED)
        l.addWidget(helptext)

        def apply():
            try:
                start = seconds(a.text())
                end = seconds(b.text())
                if end and end <= start:
                    raise ValueError("结束时间必须大于开始时间。")
            except ValueError as err:
                helptext.setText(str(err))
                return
            self.a, self.b = start, end
            self.action_text()
            d.accept()

        buttons(d, l, "应用", apply, btn("清空", lambda: (a.clear(), b.clear())))
        d.exec_()

    def engine_text(self):
        installed = bool(engine())
        if not hasattr(self, "engine_status"):
            self.engine_status = label("", 11, PURPLE, True)
            self.engine_status.setParent(self.engine_btn)
            self.engine_status.setAttribute(Qt.WA_TransparentForMouseEvents)
            self.engine_status.setAlignment(Qt.AlignCenter)
            self.engine_status.setGeometry(132, 10, 38, 20)
        self.engine_status.setStyleSheet(
            "background:#eae8ff;color:#6552d7;font-size:11px;border-radius:6px;"
        )
        self.engine_status.setText("安装")
        self.engine_status.setVisible(not installed)
        self.engine_btn.setToolTip(engine() or "可选组件，点击安装以解析更多视频网站")
        self.engine_btn.setIcon(QIcon(glyph("engine", "#279e86" if installed else MUTED, 19)))

    def engine_dialog(self):
        d, l = dialog(self, "站点解析器", 495)
        l.addWidget(
            label("yt-dlp   ·   " + ("已就绪" if engine() else "尚未安装"), 15, PURPLE, True)
        )
        desc = label(
            "B 站、YouTube 等平台的网页解析需要此组件。普通音视频直链、基础 HLS 点播和本地转换可以独立使用。\n\n点击安装后，将从 yt-dlp 官方 GitHub 下载 Linux 版本，核对 SHA-256 后存入当前用户目录。无需管理员权限。",
            14,
            MUTED,
        )
        desc.setWordWrap(True)
        l.addWidget(desc)
        path = label(engine() or str(ROOT / "bin/yt-dlp"), 12, MUTED)
        path.setWordWrap(True)
        l.addWidget(path)
        if self.extra:
            l.addWidget(label("其他操作尚未结束，请稍后再试。", 13, PURPLE))
            l.addWidget(btn("关闭", d.reject, kind="outline"))
        else:
            buttons(d, l, "更新解析器" if engine() else "安装解析器")
        if d.exec_() == QDialog.Accepted:
            self.assist({"action": "install"}, "正在安装解析器")

    def settings(self):
        d, l = dialog(self, "偏好设置", 480)
        l.addWidget(label("默认保存目录", 14, INK, True))
        row = box(space=6)
        path = QLineEdit(self.prefs["directory"])
        row.addWidget(path)

        def browse():
            chosen = QFileDialog.getExistingDirectory(d, "选择目录", str(Path(path.text()).parent))
            if chosen:
                path.setText(chosen)

        row.addWidget(btn("浏览", browse, kind="outline"))
        l.addLayout(row)
        slots = Combo()
        slots.addItems([f"同时处理 {i} 个任务" for i in range(1, 7)])
        slots.setCurrentIndex(self.prefs["slots"] - 1)
        l.addWidget(label("队列并发数", 14, INK, True))
        l.addWidget(slots)
        tips = label(
            f"拾流  {VERSION}   ·   FFmpeg  "
            + ("已就绪" if shutil.which("ffmpeg") and shutil.which("ffprobe") else "缺失")
            + "\n\nCtrl+L  输入链接       Ctrl+B  批量添加\nCtrl+O  本地文件       Ctrl+F  搜索任务\n\n记录和来源仅保存在本机。请只处理有权保存的内容。",
            13,
            MUTED,
        )
        tips.setWordWrap(True)
        l.addWidget(tips)

        def save():
            folder = Path(path.text().strip()).expanduser()
            if not folder.is_absolute():
                QMessageBox.warning(d, "请检查目录", "请填写绝对路径。")
                return
            try:
                folder.mkdir(parents=True, exist_ok=True)
            except OSError as e:
                QMessageBox.warning(d, "目录不可用", str(e))
                return
            self.prefs.update(directory=str(folder), slots=slots.currentIndex() + 1)
            self.save()
            self.action_text()
            self.pump()
            d.accept()

        buttons(d, l, "保存", save)
        d.exec_()

    def choose_dir(self):
        path = QFileDialog.getExistingDirectory(
            self, "更改后续任务的保存目录", self.prefs["directory"]
        )
        if path:
            self.prefs["directory"] = path
            self.action_text()
            self.save()

    def open_dir(self):
        try:
            Path(self.prefs["directory"]).mkdir(parents=True, exist_ok=True)
        except OSError as err:
            QMessageBox.warning(self, "无法打开目录", str(err))
            return
        reveal(self.prefs["directory"])

    def preview(self):
        try:
            src = source(self.line.text())
        except ValueError as err:
            QMessageBox.information(self, "解析预览", str(err))
            return
        self.assist(dict(action="info", src=src), "正在解析媒体")

    def assist(self, payload, title):
        if self.extra:
            QMessageBox.information(self, "请稍候", "解析或更新正在进行。")
            return
        d, l = dialog(self, title, 420)
        text = label("正在连接…", 14, MUTED)
        l.addWidget(text)
        bar = QProgressBar()
        bar.setRange(0, 0)
        bar.setFixedHeight(6)
        l.addWidget(bar)
        l.addWidget(btn("取消", d.reject, kind="outline"))
        result = {}

        def finish(data, error):
            self.extra = None
            result.update(data=data, error=error)
            d.accept()

        self.extra = Worker(self, payload, lambda v: text.setText(v.get("detail", "")), finish)
        if d.exec_() != QDialog.Accepted:
            if self.extra:
                self.extra.stop()
            return
        if result["error"]:
            msg = result["error"]
            if msg == NEED:
                self.engine_dialog()
                return
            if payload["action"] == "install":
                msg += "\n\n请检查能否访问 GitHub，或把官方 yt-dlp 可执行文件安装到 PATH 中。"
            QMessageBox.warning(self, "操作未完成", msg)
        elif payload["action"] == "install":
            self.engine_text()
            self.redraw()
            retry = [
                j for j in self.tasks if j.get("status") == "failed" and j.get("error") == NEED
            ]
            if retry:
                if (
                    QMessageBox.question(
                        self,
                        "安装成功",
                        f"解析器已就绪。重试之前缺少解析器的 {len(retry)} 个任务？",
                    )
                    == QMessageBox.Yes
                ):
                    for j in retry:
                        j["status"] = "ready"
                    self.pump()
            else:
                QMessageBox.information(
                    self, "安装成功", "yt-dlp " + result["data"]["version"] + " 已就绪。"
                )
        else:
            self.show_preview(result["data"])

    def show_preview(self, data):
        d, l = dialog(self, "解析结果", 520)
        desc = label(data["title"], 15, INK, True)
        desc.setWordWrap(True)
        l.addWidget(desc)
        items = data["items"]
        heights = data.get("heights", [])
        sub = [f"{len(items)} 项"]
        if data.get("duration"):
            sub.append(clock(data["duration"]))
        if heights:
            sub.append("可用画质  " + " / ".join(quality(x) for x in heights[:6]))
        l.addWidget(label("    ·    ".join(sub), 13, MUTED))
        listing = QListWidget()
        listing.setMinimumHeight(200 if len(items) > 1 else 58)
        listing.setMaximumHeight(300 if len(items) > 1 else 70)
        for url, t in items:
            item = QListWidgetItem(t + "   ·   " + origin(url))
            item.setCheckState(Qt.Checked)
            item.setToolTip(url)
            listing.addItem(item)
        l.addWidget(listing)
        row = box(space=8)
        fmt = Combo()
        fmt.addItems([f.upper() for f in FORMATS])
        fmt.setCurrentText(self.prefs["fmt"].upper())
        res = Combo()
        res.addItems([quality(h) for h in QUALITIES])
        res.setCurrentIndex(QUALITIES.index(self.prefs["height"]))
        fmt.currentTextChanged.connect(lambda s: res.setEnabled(s.lower() not in AUDIO))
        res.setEnabled(self.prefs["fmt"] not in AUDIO)
        row.addWidget(fmt, 1)
        row.addWidget(res, 1)
        l.addLayout(row)

        def toggle():
            state = (
                Qt.Unchecked
                if all(listing.item(i).checkState() == Qt.Checked for i in range(len(items)))
                else Qt.Checked
            )
            for i in range(len(items)):
                listing.item(i).setCheckState(state)

        def accept():
            pick = [
                item for i, item in enumerate(items) if listing.item(i).checkState() == Qt.Checked
            ]
            if not pick:
                return
            self.prefs.update(fmt=fmt.currentText().lower(), height=QUALITIES[res.currentIndex()])
            self.action_text()
            if self.enqueue(pick):
                d.accept()

        buttons(
            d, l, "下载所选", accept, btn("全选 / 取消全选", toggle) if len(items) > 1 else None
        )
        d.exec_()

    def paste(self):
        data = QApplication.clipboard().text().strip()
        if len(data.splitlines()) > 1:
            self.batch(data)
        else:
            self.line.setText(data)
            self.line.setFocus()

    def batch(self, text=None):
        d, l = dialog(self, "批量添加", 560)
        l.addWidget(label("每行一个链接。此批任务共用当前的格式、画质和片段设置。", 13, MUTED))
        editor = QPlainTextEdit()
        editor.setPlaceholderText("https://…\nhttps://…")
        editor.setPlainText(text if text is not None else self.line.text())
        editor.setMinimumHeight(170)
        l.addWidget(editor)
        playlist = QCheckBox("解析单个播放列表，手动勾选前 200 项内的内容")
        l.addWidget(playlist)

        def add():
            links = [s.strip() for s in editor.toPlainText().splitlines() if s.strip()]
            if not links:
                return
            if playlist.isChecked():
                if len(links) != 1:
                    QMessageBox.information(d, "播放列表", "请只提供一个播放列表链接。")
                    return
                try:
                    url = source(links[0])
                except ValueError as err:
                    QMessageBox.warning(d, "链接错误", str(err))
                    return
                d.accept()
                self.assist(dict(action="info", src=url, playlist=True), "正在读取播放列表")
            elif self.enqueue([(s, "") for s in links]):
                d.accept()

        buttons(d, l, "下一步", add)
        d.exec_()

    def local(self):
        paths, _ = QFileDialog.getOpenFileNames(self, "选择本地音视频文件")
        if paths:
            self.enqueue([(x, "") for x in paths])

    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls() or e.mimeData().hasText():
            e.acceptProposedAction()

    def dropEvent(self, e):
        md = e.mimeData()
        urls = (
            [u.toLocalFile() if u.isLocalFile() else u.toString() for u in md.urls()]
            if md.hasUrls()
            else md.text().splitlines()
        )
        if len(urls) == 1:
            self.line.setText(urls[0])
        elif urls:
            self.batch("\n".join(urls))
        e.acceptProposedAction()

    def add(self):
        if not self.line.text().strip():
            self.line.setFocus()
            self.line.setPlaceholderText("请先粘贴链接，或拖入本地音视频文件")
            return
        self.enqueue([(self.line.text(), "")])

    def enqueue(self, pairs):
        try:
            i = 1
            if len(pairs) > 200:
                raise ValueError("每批最多添加 200 个任务。")
            known = {
                signature(j)
                for j in self.tasks
                if j["status"] in ("ready", "working", "stopping", "paused")
            }
            new = []
            for i, (src, t) in enumerate(pairs, 1):
                j = job(
                    src,
                    self.prefs["directory"],
                    self.prefs["fmt"],
                    self.prefs["height"],
                    self.a,
                    self.b,
                    t,
                )
                if signature(j) not in known:
                    new.append(j)
                    known.add(signature(j))
            if not new:
                QMessageBox.information(self, "已有任务", "相同任务已在队列中，可直接继续。")
                return False
        except ValueError as e:
            QMessageBox.warning(
                self, "无法添加", f"第 {i} 项：{e}" if len(pairs) <= 200 else str(e)
            )
            return False
        self.tasks.extend(new)
        self.a = self.b = 0
        self.action_text()
        self.line.clear()
        self.query.clear()
        self.select("all")
        self.save()
        self.pump()
        return True

    def select(self, k):
        self.current = k
        self.redraw()

    def reverse(self):
        self.newest = not self.newest
        self.sort.setText("  最新优先" if self.newest else "  最早优先")
        self.redraw()

    def matches(self, j, k):
        s = j["status"]
        return {
            "all": True,
            "download": s in ("working", "stopping", "ready", "paused"),
            "done": s == "done",
            "failed": s == "failed",
            "video": j["fmt"] not in AUDIO,
            "audio": j["fmt"] in AUDIO,
            "star": j.get("star", False),
        }[k]

    def redraw(self, *_):
        for key, (b, n, title) in self.nav.items():
            checked = self.current == key
            b.setChecked(checked)
            b.setIcon(QIcon(glyph(key, PURPLE if checked else "#727b98", 19)))
            count = sum(self.matches(j, key) for j in self.tasks)
            n.setText(str(count) if count else "")
            n.setStyleSheet(f"font-size:12px;color:{PURPLE if checked else MUTED};")
            if checked:
                self.heading.setText(title)
        query = self.query.text().lower().strip()
        items = [
            j
            for j in self.tasks
            if self.matches(j, self.current)
            and query in (j["title"] + " " + j["src"] + " " + j["fmt"]).lower()
        ]
        if self.newest:
            items.reverse()
        self.count.setText(f"任务列表   {len(items)}" if items else "任务列表")
        self.sort.setEnabled(len(items) > 1)
        self.allbutton.setVisible(any(self.matches(j, "download") for j in self.tasks))
        self.pausing = any(j["status"] in ("ready", "working") for j in self.tasks)
        self.allbutton.setText("  全部暂停" if self.pausing else "  全部继续")
        self.allbutton.setIcon(QIcon(glyph("pause" if self.pausing else "play", size=15)))
        self.pages.setCurrentIndex(0 if items else 1)
        prev = self.cards
        self.cards = {}
        if not items:
            if self.scroll.widget():
                self.scroll.takeWidget().deleteLater()
            fresh = not query and self.current == "all"
            self.empty_label.setText(
                "还没有下载任务" if fresh else ("没有找到匹配的任务" if query else "此分类暂无任务")
            )
            self.empty_sub.setText(
                "粘贴链接开始下载，或将本地文件拖到这里"
                if fresh
                else ("试试其他关键词" if query else "符合条件的任务会显示在这里")
            )
            self.empty_btn.setVisible(fresh)
            return
        content = QWidget()
        rows = box(content, True)
        for j in items:
            card = prev.get(j["id"])
            if card is None or card.state_key != (
                j["status"],
                j.get("error"),
                bool(engine()) if j["status"] == "failed" else False,
            ):
                card = TaskCard(self, j)
            else:
                card.setParent(content)
                card.show()
            self.cards[j["id"]] = card
            rows.addWidget(card)
        rows.addStretch()
        scroll = self.scroll.verticalScrollBar().value()
        self.scroll.setWidget(content)
        self.scroll.verticalScrollBar().setValue(scroll)
        QTimer.singleShot(0, self.refresh_cards)

    def refresh_cards(self):
        for card in self.cards.values():
            card.refresh()

    def save(self):
        try:
            atomic_write(ROOT / "queue.json", dict(prefs=self.prefs, tasks=self.tasks))
        except OSError as e:
            if not getattr(self, "save_warned", False):
                self.save_warned = True
                QMessageBox.warning(self, "无法保存记录", str(e))

    def pump(self):
        if self.closing:
            return
        for j in self.tasks:
            if len(self.running) >= self.prefs["slots"]:
                break
            if j["status"] != "ready":
                continue
            j.update(status="working", detail="准备中…", error="")
            self.running[j["id"]] = Worker(
                self,
                dict(action="get", job=j),
                lambda v, item=j: self.progress(item, v),
                lambda r, e, item=j: self.finished_job(item, r, e),
            )
        self.redraw()
        self.save()

    def progress(self, j, data):
        j.update(data)
        card = self.cards.get(j["id"])
        if card:
            card.refresh()

    def finished_job(self, j, result, error):
        self.running.pop(j["id"], None)
        if result:
            j.update(result)
        elif j["status"] == "stopping":
            j.update(status="paused", detail="")
        else:
            j.update(status="failed", error=error, detail="")
        if j["id"] in self.to_remove:
            self.forget(j)
        self.pump()

    def pause(self, j):
        if j["status"] == "ready":
            j["status"] = "paused"
        if j["status"] == "working":
            j["status"] = "stopping"
            self.running[j["id"]].stop()

    def toggle(self, j):
        if j["status"] in ("ready", "working"):
            self.pause(j)
        elif j["status"] in ("paused", "failed"):
            j["status"] = "ready"
        self.pump()

    def toggle_all(self):
        for j in self.tasks:
            if self.pausing:
                self.pause(j)
            elif j["status"] == "paused":
                j["status"] = "ready"
        self.pump()

    def forget(self, j):
        self.to_remove.discard(j["id"])
        self.tasks.remove(j)
        shutil.rmtree(stage(j), ignore_errors=True)
        try:
            (ROOT / "covers" / (j["id"] + ".jpg")).unlink(missing_ok=True)
        except OSError:
            pass

    def remove(self, j):
        msg = (
            "移除这条记录？已保存的媒体文件会保留。"
            if j["status"] == "done"
            else "移除任务并清理未完成的临时文件？"
        )
        if (
            QMessageBox.question(
                self, "移除任务", msg, QMessageBox.Yes | QMessageBox.No, QMessageBox.No
            )
            != QMessageBox.Yes
        ):
            return
        if j["id"] in self.running:
            self.to_remove.add(j["id"])
            self.pause(j)
        else:
            self.forget(j)
        self.pump()

    def closeEvent(self, e):
        self.closing = True
        for j in self.tasks[:]:
            self.pause(j)
        for p in list(self.running.values()) + ([self.extra] if self.extra else []):
            if p is self.extra:
                p.stop()
            if not p.completed and not p.waitForFinished(1800):
                p.kill()
                p.waitForFinished(800)
        self.save()
        e.accept()


def launch():
    QApplication.setAttribute(Qt.AA_EnableHighDpiScaling)
    QApplication.setAttribute(Qt.AA_UseHighDpiPixmaps)
    app = QApplication(sys.argv)
    app.setApplicationName("拾流")
    app.setDesktopFileName("shiliu")
    app.setStyle("Fusion")
    app.setStyleSheet(CSS)
    ROOT.mkdir(mode=0o700, parents=True, exist_ok=True)
    guard = (ROOT / "app.lock").open("a")
    try:
        fcntl.flock(guard, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        QMessageBox.information(None, "拾流", "拾流已打开，请切换到现有窗口。")
        return 0
    try:
        w = Window()
    except Exception as exc:
        QMessageBox.warning(None, "拾流启动失败", str(exc))
        return 1
    w.show()
    return app.exec_()
