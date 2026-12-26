#!/usr/bin/python3
"""Build standalone zipapp, Ubuntu package and source bundle, entirely offline."""

import shutil
import subprocess
import sys
import tempfile
import zipapp
import zipfile
from pathlib import Path

from common import VERSION
from design import LOGO

src = Path(__file__).resolve().parent
dist = Path(sys.argv[1]).absolute() if len(sys.argv) > 1 else src / "dist"
dist.mkdir(parents=True, exist_ok=True)
modules = ["main.py", "design.py", "gui.py", "transfer.py", "common.py", "media.py"]
extras = [
    "build.py",
    "README.md",
    "README.en.md",
    "LICENSE",
    "shiliu.desktop",
    "run.sh",
    "CONTRIBUTING.md",
    "CHANGELOG.md",
    "SECURITY.md",
    "screenshot.png",
    ".gitignore",
    "pyproject.toml",
    "tests/test_engine.py",
    "tests/ui_smoke.py",
    "tests/network_smoke.py",
    ".github/workflows/verify.yml",
]
pyz = dist / f"Shiliu-{VERSION}.pyz"
deb = dist / f"shiliu_{VERSION}_all.deb"
archive = dist / f"Shiliu-{VERSION}-source.zip"
with tempfile.TemporaryDirectory() as d:
    temp = Path(d)
    app = temp / "app"
    app.mkdir()
    for f in modules + ["README.md", "LICENSE"]:
        shutil.copy2(src / f, app / ("__main__.py" if f == "main.py" else f))
    zipapp.create_archive(app, target=pyz, interpreter="/usr/bin/python3", compressed=True)
    pyz.chmod(0o755)
    package = temp / "deb"

    def add(path, content):
        dest = package / path
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(content, encoding="utf-8")

    add(
        "DEBIAN/control",
        f"""Package: shiliu
Version: {VERSION}
Architecture: all
Maintainer: hahahaff <52902208+hahahaff@users.noreply.github.com>
Section: video
Priority: optional
Depends: python3 (>= 3.10), python3-pyqt5, python3-pyqt5.qtsvg, ffmpeg, ca-certificates
Recommends: fonts-noto-cjk
Description: Shiliu media downloader and converter for Linux
 A native Chinese desktop application for public video and audio downloads,
 batch processing, format conversion and clipping. Includes a CLI.
""",
    )
    add("usr/share/applications/shiliu.desktop", (src / "shiliu.desktop").read_text())
    add("usr/share/icons/hicolor/scalable/apps/shiliu.svg", LOGO)
    add(
        "usr/share/doc/shiliu/copyright",
        "Shiliu contributors. Distributed under GPL-3.0-only.\nSee /usr/share/common-licenses/GPL-3 for the complete license.\n",
    )
    add("usr/share/doc/shiliu/README.md", (src / "README.md").read_text())
    (package / "usr/bin").mkdir()
    shutil.copy2(pyz, package / "usr/bin/shiliu")
    for entry in [package, *package.rglob("*")]:
        entry.chmod(0o755 if entry.is_dir() or entry == package / "usr/bin/shiliu" else 0o644)
    subprocess.run(
        ["dpkg-deb", "--root-owner-group", "--build", str(package), str(deb)], check=True
    )
    with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for f in modules + extras:
            if (src / f).is_file():
                z.write(src / f, "Shiliu-" + VERSION + "/" + f)
for f in (pyz, deb, archive):
    print(f.name, f.stat().st_size)
