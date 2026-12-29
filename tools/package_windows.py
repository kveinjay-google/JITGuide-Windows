"""Build a relocatable Windows x64 ZIP using a clean, locked Python venv.

Run from the repository root after building the native engine. No data,
user environment, absolute pyvenv.cfg, or development logs are packaged.
"""
import argparse
import hashlib
from importlib import metadata
import os
from pathlib import Path
import subprocess
import sys
from zipfile import ZipFile, ZIP_DEFLATED

ROOT = Path(__file__).resolve().parents[1]
BUILD = ROOT / "build"
BASE = Path(sys.base_prefix)
RUNTIME = Path("venv/Scripts")
SITE = RUNTIME / "Lib/site-packages"
VERSION = "0.4.0"
NAME = "JITGuide-Windows"
SKIP = {
    "av",  # optional HEVC screen streaming, not used by the USB wizard
    "altgraph", "iniconfig", "pefile", "pluggy", "pytest", "pyinstaller",
    "pyinstaller-hooks-contrib", "pywin32-ctypes", "pyside6_addons",
    "pyside6_pdf", "pyside6_webengine",
}
QT_FILES = {
    "QtCore.pyd", "QtGui.pyd", "QtWidgets.pyd", "QtNetwork.pyd", "QtSvg.pyd",
    "Qt6Core.dll", "Qt6Gui.dll", "Qt6Widgets.dll", "Qt6Network.dll", "Qt6Svg.dll",
    "pyside6.abi3.dll", "concrt140.dll", "plugins/platforms/qwindows.dll",
    "plugins/platforms/qoffscreen.dll", "plugins/iconengines/qsvgicon.dll",
    "plugins/styles/qmodernwindowsstyle.dll", "plugins/imageformats/qsvg.dll",
    "plugins/imageformats/qico.dll", "plugins/imageformats/qjpeg.dll",
}


def runtime_files():
    for name in ("python.exe", "pythonw.exe", "python3.dll", "python311.dll",
                 "LICENSE.txt", "vcruntime140.dll", "vcruntime140_1.dll"):
        yield RUNTIME / name, BASE / name
    yield Path("bin/vcruntime140.dll"), BASE / "vcruntime140.dll"
    for f in (BASE / "DLLs").iterdir():
        if f.suffix in (".pyd", ".dll") and not f.name.startswith(("_test", "_tk", "tk8", "tcl8")):
            yield RUNTIME / "DLLs" / f.name, f
    for f in (BASE / "Lib").rglob("*.py"):
        rel = f.relative_to(BASE / "Lib")
        if not set(rel.parts).intersection({"site-packages", "test", "tests", "idlelib",
                                             "ensurepip", "tkinter", "turtledemo", "venv"}):
            yield RUNTIME / "Lib" / rel, f
    for line in (ROOT / "app/requirements-lock.txt").read_text().splitlines():
        package, version = line.strip().split("==")
        if package.lower() in SKIP:
            continue
        dist = metadata.distribution(package)
        if dist.version != version:
            raise ValueError(f"Expected {line}, got {dist.version}")
        for file in dist.files or []:
            rel = Path(file)
            if rel.is_absolute() or ".." in rel.parts or "__pycache__" in rel.parts:
                continue
            if rel.name in ("direct_url.json", "RECORD", "INSTALLER", "REQUESTED"):
                continue
            if rel.suffix.lower() in (".pyc", ".pyo", ".pdb", ".lib", ".chm", ".exe", ".pyi"):
                continue
            if rel.parts[:2] == ("Crypto", "SelfTest"):
                continue
            if rel.parts[0] == "PySide6":
                sub = rel.relative_to("PySide6").as_posix()
                if not (sub in QT_FILES or sub.startswith(("msvcp140", "vcruntime140"))
                        or rel.suffix == ".py"):
                    continue
            src = Path(dist.locate_file(file))
            if not src.is_file():
                raise FileNotFoundError(src)
            yield SITE / rel, src


def build(engine, output):
    if sys.platform != "win32" or sys.version_info[:2] != (3, 11) or sys.maxsize < 2**32:
        raise RuntimeError("Use CPython 3.11 x64 on Windows")
    output.mkdir(exist_ok=True, parents=True)
    env = dict(os.environ, PYINSTALLER_CONFIG_DIR=str(BUILD / "pyinstaller"))
    subprocess.run([sys.executable, "-B", "-m", "PyInstaller", "--noconfirm",
                    "--onefile", "--windowed", "--noupx", "--name", "JIT轻启",
                    "--icon", str(ROOT / "tools/icon.ico"), "--specpath", "build",
                    "--distpath", "build/launcher", "--workpath", "build/pyi",
                    "desktop_bootstrap.py"], cwd=ROOT, env=env, check=True)
    files = dict(runtime_files())
    files[Path("JIT轻启.exe")] = BUILD / "launcher/JIT轻启.exe"
    files[Path("bin/jitguide-jitserver-engine.exe")] = engine
    files[Path("使用说明.txt")] = ROOT / "tools/使用说明.txt"
    # The native bridge and bundled scripts are included with corresponding source.
    tracked = subprocess.check_output(["git", "ls-files", "-z", "--", "app", "tools",
                                       "desktop_bootstrap.py"], cwd=ROOT)
    for name in tracked.decode("utf-8").split("\0"):
        if name and not name.startswith(("app/tests/", "tools/")):
            files[Path(name)] = ROOT / name
    target = output / f"{NAME}-v{VERSION}-x64.zip"
    with ZipFile(target, "w", compression=ZIP_DEFLATED, compresslevel=6) as archive:
        archive.writestr(f"{NAME}/venv/Scripts/python311._pth",
                         ".\nDLLs\nLib\nLib/site-packages\n../../app\nimport site\n")
        for dest, src in sorted(files.items()):
            archive.write(src, f"{NAME}/{dest.as_posix()}")
    with target.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    (output / "SHA256SUMS.txt").write_text(f"{digest}  {target.name}\n", encoding="ascii")
    print(target, target.stat().st_size, digest)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--engine", type=Path, default=ROOT / "bin/jitguide-jitserver-engine.exe")
    parser.add_argument("--output", type=Path, default=BUILD / "release")
    args = parser.parse_args()
    build(args.engine.resolve(), args.output.resolve())
