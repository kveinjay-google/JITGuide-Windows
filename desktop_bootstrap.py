"""Windows launcher for the colocated portable runtime or a source checkout."""
import ctypes
import os
from pathlib import Path
import subprocess
import sys


def main():
    frozen = getattr(sys, "frozen", False)
    root = Path(sys.executable if frozen else __file__).resolve().parent
    python = root / "venv/Scripts/pythonw.exe"
    app = root / "app"
    data = root / "data"
    if not python.is_file() or not (app / "jitguide/__main__.py").is_file():
        raise RuntimeError("请完整解压 ZIP，保留 app、bin 和 venv 文件夹，再运行 JIT轻启.exe。")
    for child in ("logs", "temp", "appdata", "localappdata"):
        (data / child).mkdir(parents=True, exist_ok=True)
    if frozen:
        # Do not leak PyInstaller's temporary DLL search path to Qt or the worker.
        ctypes.windll.kernel32.SetDllDirectoryW(None)
    env = os.environ.copy()
    for key in ("PYTHONHOME", "QT_PLUGIN_PATH", "QT_QPA_PLATFORM_PLUGIN_PATH"):
        env.pop(key, None)
    env.update(PYTHONPATH=str(app), PYTHONUTF8="1", TEMP=str(data / "temp"),
               TMP=str(data / "temp"), APPDATA=str(data / "appdata"),
               LOCALAPPDATA=str(data / "localappdata"))
    log_path = data / "logs/launch.log"
    with log_path.open("ab") as log:
        child = subprocess.Popen(
            [str(python), "-B", "-X", "utf8", "-m", "jitguide", *sys.argv[1:]],
            cwd=app, env=env, stdin=subprocess.DEVNULL, stdout=log, stderr=log,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
        try:
            if child.wait(timeout=1.5) != 0:
                raise RuntimeError(f"启动未完成，请查看日志文件\n{log_path}")
        except subprocess.TimeoutExpired:
            pass


if __name__ == "__main__":
    try:
        main()
    except (OSError, RuntimeError) as error:
        ctypes.windll.user32.MessageBoxW(
            None, f"{error}\n\n请将压缩包解压到有写入权限的本地文件夹。", "JIT 轻启", 16)
        sys.exit(1)
