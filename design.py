"""Small vector drawing library for the native widgets."""

from PyQt5.QtCore import QPointF, QRectF, QSize, Qt
from PyQt5.QtGui import QColor, QIcon, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap
from PyQt5.QtSvg import QSvgRenderer
from PyQt5.QtWidgets import QComboBox, QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout

PURPLE = "#5c50df"
INK = "#20243d"
MUTED = "#737b94"
WHITE = "#ffffff"
LOGO = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">
<defs><linearGradient id="v" x2=".92" y2="1"><stop stop-color="#8176ff"/><stop offset="1" stop-color="#4836d3"/></linearGradient></defs>
<rect width="64" height="64" rx="19" fill="url(#v)"/>
<path fill="#aaa5ff" d="M12 24q-2-4 3-4h8l12 16-7 8z"/>
<path fill="#fff" d="M19 14h11l6 8-6 8zM42 14h8q3 0 1 4L34 44q-4 6-8 0l-5-7q6 4 10-5Z"/>
<rect x="14" y="49" width="35" height="4" rx="2" fill="#d3eeff"/></svg>"""
PATHS = {
    "all": "M4 3h5v7H3V4a1 1 0 0 1 1-1z M15 3h5a1 1 0 0 1 1 1v6h-6z M3 15h6v6H4a1 1 0 0 1-1-1z M15 15h6v5a1 1 0 0 1-1 1h-5z",
    "download": "M12 3v12m-5-5 5 5 5-5M4 15v4a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-4",
    "done": "M21 12a9 9 0 1 1-9-9 9 9 0 0 1 9 9zM8 12l3 3 5-6",
    "failed": "M21 12a9 9 0 1 1-9-9 9 9 0 0 1 9 9zM12 7v6m0 3v.3",
    "video": "M4 4h16a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2zM10 9l5 3-5 3z",
    "audio": "M9 17V6l11-3v12M9 17a3 3 0 1 1-3-3h3m11 1a3 3 0 1 1-3-3h3",
    "star": "M12 2l3 6 7 1-5 5 1 7-6-3-6 3 1-7-5-5 7-1z",
    "folder": "M4 5h6l2 2h8a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V7a2 2 0 0 1 2-2zM3 10h18",
    "search": "M17 10a7 7 0 1 1-14 0 7 7 0 1 1 14 0zM15 15l6 6",
    "settings": "M12 2l2.2.3.8 2.2 2 .9 2.3-.7 2 3.4-1.5 2 .1 3.2 1.4 2-2.2 3.5-2.4-.6-2 .9-.7 2.2h-4l-.8-2.2-2-.9-2.4.6-2-3.5 1.4-2v-3l-1.5-2.2 2.1-3.4 2.4.7 2-.9.8-2.2zM15.5 12a3.5 3.5 0 1 1-7 0 3.5 3.5 0 1 1 7 0z",
    "link": "M10 13a5 5 0 0 0 7 .4l3-3a5 5 0 0 0-7-7l-2 2M14 11a5 5 0 0 0-7-.4l-3 3a5 5 0 0 0 7 7l2-2",
    "paste": "M9 5H6a2 2 0 0 0-2 2v12a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V7a2 2 0 0 0-2-2h-3M9 3h6v4H9zM8 12h8m-8 4h5",
    "batch": "M8 5h13M8 12h13M8 19h13M3 5h.5M3 12h.5M3 19h.5",
    "local": "M14 3H6a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V9zM14 3v6h6M12 18v-6m-3 3 3-3 3 3",
    "clip": "M9 6a3 3 0 1 1-6 0 3 3 0 1 1 6 0zM9 18a3 3 0 1 1-6 0 3 3 0 1 1 6 0zM8 8l12 12M8 16 20 4",
    "quality": "M4 4h16a1 1 0 0 1 1 1v12H3V5a1 1 0 0 1 1-1zM8 21h8m-4-4v4",
    "down": "M6 9l6 6 6-6",
    "right": "M9 6l6 6-6 6",
    "pause": "M8 5v14m8-14v14",
    "play": "M6 4l13 8-13 8z",
    "retry": "M4 9a8 8 0 1 1 1 8M4 4v6h6",
    "more": "M5 12h.1M12 12h.1M19 12h.1",
    "engine": "M6 5h12a1 1 0 0 1 1 1v12a1 1 0 0 1-1 1H6a1 1 0 0 1-1-1V6a1 1 0 0 1 1-1zM9 9h6v6H9zM9 2v3m6-3v3m6 4h-2m2 6h-2M9 19v3m6-3v3M2 9h3m-3 6h3",
    "sort": "M3 6h11M3 12h8M3 18h5M18 5v14m-4-4 4 4 4-4",
    "plus": "M12 5v14M5 12h14",
    "eye": "M2 12Q12-4 22 12Q12 28 2 12M15 12a3 3 0 1 1-6 0 3 3 0 1 1 6 0z",
    "trash": "M3 6h18M6 6l1 15h10l1-15M9 6V3h6v3M10 10v7m4-7v7",
}


def vector(s, w, h):
    px = QPixmap(w * 2, h * 2)
    px.fill(Qt.transparent)
    p = QPainter(px)
    QSvgRenderer(s.encode()).render(p)
    p.end()
    px.setDevicePixelRatio(2)
    return px


def glyph(k, color=MUTED, size=18):
    if k == "logo":
        return vector(LOGO, size, size)
    width = 3.8 if k == "more" else (2.8 if k == "pause" else 1.8)
    return vector(
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><path d="{PATHS[k]}" fill="none" stroke="{color}" stroke-width="{width}" stroke-linecap="round" stroke-linejoin="round"/></svg>',
        size,
        size,
    )


def art():
    return vector(
        """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 240 150">
    <defs>
    <linearGradient id="a" x1="0" y1="0" x2=".7" y2="1"><stop stop-color="#a7a0ff"/><stop offset="1" stop-color="#6256eb"/></linearGradient>
    <linearGradient id="b" x1="0" y1="0" x2=".1" y2=".96"><stop stop-color="#ffffff"/><stop offset="1" stop-color="#dcdcff"/></linearGradient>
    <linearGradient id="c" x2=".82" y2=".82"><stop stop-color="#8be3ed"/><stop offset="1" stop-color="#62a5fa"/></linearGradient>
    </defs>
    <ellipse cx="120" cy="128" rx="81" ry="8" fill="#f0f1ff"/>
    <circle cx="116" cy="70" r="62" fill="#f6f6ff"/>
    <path d="M56 94l12-29q2-5 8-5h85q6 0 8 5l13 29v25H56Z" fill="#c1c1fa"/>
    <g transform="rotate(15 155 62)"><rect x="127" y="32" width="57" height="61" rx="11" fill="url(#c)"/>
    <path fill="none" stroke="#fff" stroke-width="4" stroke-linecap="round" d="M143 59v8m8-14v20m8-26v30m8-22v14"/></g>
    <g transform="rotate(-12 106 58)"><rect x="65" y="25" width="79" height="66" rx="11" fill="url(#a)"/>
    <path d="M97 46q0-3 3-2l20 13q2 1 0 3l-20 12q-3 1-3-2z" fill="white"/></g>
    <path d="M56 88h36q4 0 6 5l3 6q1 3 5 3h26q4 0 6-4l3-6q2-4 7-4h34v27q0 10-10 10H66q-10 0-10-10Z" fill="url(#b)" stroke="#bbbef4" stroke-width="1.4"/>
    <path fill="#b2a6ff" d="M38 36l3 8 8 3-8 3-3 8-3-8-8-3 8-3zM198 80l2 6 6 2-6 2-2 6-2-6-6-2 6-2z"/>
    <circle cx="193" cy="22" r="3.5" fill="#a4d7ff"/><circle cx="31" cy="90" r="3" fill="#c3c7ff"/>
    </svg>""",
        206,
        129,
    )


def box(parent=None, vertical=False, margins=(0, 0, 0, 0), space=0):
    layout = (QVBoxLayout if vertical else QHBoxLayout)(parent)
    layout.setContentsMargins(*margins)
    layout.setSpacing(space)
    return layout


def label(txt="", size=14, color=INK, bold=False):
    w = QLabel(txt)
    w.setTextFormat(Qt.PlainText)
    w.setStyleSheet(
        f"background:transparent;color:{color};font-size:{size}px;font-weight:{600 if bold else 400};border:none;"
    )
    return w


def pic(pix):
    w = label()
    w.setPixmap(pix)
    return w


def btn(txt, fn=None, icon=None, kind="flat", color=None, h=36, tip="", size=17):
    w = QPushButton(("  " if icon and txt else "") + txt)
    w.setObjectName(kind)
    w.setFixedHeight(h)
    w.setCursor(Qt.PointingHandCursor)
    if icon:
        w.setIcon(
            QIcon(
                glyph(
                    icon, color or (WHITE if kind in ("primary", "glass", "hero") else MUTED), size
                )
            )
        )
        w.setIconSize(QSize(size, size))
    if fn:
        w.clicked.connect(lambda _=False: fn())
    if tip:
        w.setToolTip(tip)
    w.setAccessibleName(tip or txt)
    if not txt and kind != "glass":
        w.setFixedWidth(h)
    return w


class Composer(QFrame):
    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect())
        w, h = r.width(), r.height()
        bg = QLinearGradient(0, h, w, 0)
        bg.setColorAt(0, QColor("#5143cf"))
        bg.setColorAt(0.58, QColor("#6958e8"))
        bg.setColorAt(1, QColor("#647cfa"))
        path = QPainterPath()
        path.addRoundedRect(r, 18, 18)
        p.fillPath(path, bg)
        p.setClipPath(path)
        p.setPen(QPen(QColor(210, 233, 255, 40), 1.1))
        for i in range(32):
            path = QPainterPath(QPointF(w * 0.15, h + 15 + i * 4))
            path.cubicTo(w * 0.57, h + 45 - i * 6, w * 0.83, -135 + i * 10, w + 10, 60 + i * 5)
            p.drawPath(path)
        p.setPen(QPen(QColor(181, 249, 255, 38), 1.2))
        for i in range(22):
            path = QPainterPath(QPointF(w * 0.42, -i * 5))
            path.cubicTo(w * 0.82, 300 - i * 2, w * 0.90, 5 - i * 8, w + 10, 80 - i * 6)
            p.drawPath(path)


class Combo(QComboBox):
    def paintEvent(self, e):
        super().paintEvent(e)
        p = QPainter(self)
        p.drawPixmap(self.width() - 24, (self.height() - 14) // 2, glyph("down", MUTED, 14))


CSS = """
QWidget { background:transparent; color:#23273e; font-family:'Noto Sans CJK SC','Microsoft YaHei',sans-serif; font-size:14px; }
QMainWindow,QDialog,QMessageBox,QMenu,QAbstractItemView { background:white; }
QFrame#sidebar { background:#f6f7fc;border-right:1px solid #eceef6; }
QFrame#input { background:white;border-radius:11px; }
QFrame#search { background:#f6f7fb;border:1px solid #eceef5;border-radius:10px; }
QLineEdit,QPlainTextEdit,QListWidget,QComboBox { background:white;border:1px solid #dfe2ed;border-radius:8px;padding:7px 10px;selection-background-color:#6656e6; }
QLineEdit:focus,QPlainTextEdit:focus,QComboBox:focus {border:1px solid #8377fa;}
QLineEdit#bare { border:none;background:transparent;padding:0px; }
QPushButton { padding:0px 10px;border:none;background:transparent;border-radius:8px; color:#505873; }
QPushButton:hover {background:#f0f0fc;color:#5545d3;}
QPushButton:pressed {background:#e0defa;}
QPushButton:disabled {color:#a6abc0;}
QPushButton#primary {background:#6051e4;color:white;font-weight:600;padding:0px 18px;}
QPushButton#primary:hover {background:#4839c6;}
QPushButton#primary:disabled {background:#a09ae0;}
QPushButton#outline {border:1px solid #dde0ec;background:white;}
QPushButton#outline:hover {background:#f4f4ff;border:1px solid #cac8fa;}
QPushButton#soft {background:#efedff;color:#5c50df;}
QPushButton#soft:hover {background:#e1ddff;}
QPushButton#hero,QPushButton#glass {color:white;border-radius:7px;font-size:13px;padding:0 8px;}
QPushButton#glass {background:rgba(255,255,255,32);border:1px solid rgba(255,255,255,52);}
QPushButton#hero:hover,QPushButton#glass:hover {background:rgba(255,255,255,62);}
QPushButton#nav { text-align:left; padding-left:15px; color:#575e76; border-radius:10px; font-size:15px; }
QPushButton#nav:checked { color:#5948df;background:#eae8ff;font-weight:600;}
QPushButton#nav:hover:!checked {background:#edeef7;}
QMenu {padding:6px;border:1px solid #e2e5f0;border-radius:7px;}
QMenu::item { padding:7px 25px 7px 16px;border-radius:5px; }
QMenu::item:selected,QComboBox QAbstractItemView::item:selected {background:#eeedff;color:#5445d4;}
QMenu::separator {height:1px;background:#e8e9f3;margin:5px;}
QScrollArea {border:none;background:transparent;}
QScrollBar:vertical {background:transparent;width:7px;}
QScrollBar::handle:vertical {background:#ced1e3;border-radius:3px;min-height:24px;}
QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical {height:0;}
QProgressBar {border:0;background:#eceefa;border-radius:3px;}
QProgressBar::chunk {background:#7162ed;border-radius:3px;}
QComboBox::drop-down {border:none;width:27px;}
QComboBox::down-arrow {image:none;}
QComboBox QAbstractItemView {background:#fff;selection-background-color:#7264e9;padding:3px;}
QToolTip {background:#292c49;color:white;padding:5px;border:none;}
QListWidget::item {padding:6px 0px;}
"""
