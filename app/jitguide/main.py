"""JITGuide main entry point.

Single instance via QLocalServer.listen (exclusive).
Second instance sends "activate" to raise existing window.
QApplication created BEFORE QLocalServer to avoid event-loop issues.
"""
from __future__ import annotations

import argparse
import sys

from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QFont,QIcon
from pathlib import Path
from jitguide.single_instance import acquire

from jitguide.diagnostics import DiagnosticLogger
from jitguide.demo import DemoScenario, create_demo_state
from jitguide.ui.main_window import MainWindow


SINGLE_INSTANCE_KEY = "JITGuide_SingleInstance_v2"


def _try_connect_existing() -> bool:
    """Try to connect to an existing instance. Returns True if connected."""
    socket = QLocalSocket()
    socket.connectToServer(SINGLE_INSTANCE_KEY)
    connected = socket.waitForConnected(500)
    if connected:
        socket.write(b"activate")
        socket.flush()
        socket.waitForBytesWritten(1000)
    socket.disconnectFromServer()
    return connected


def main() -> int:
    parser = argparse.ArgumentParser(description="JITGuide - iOS JIT 分步引导器")
    parser.add_argument("--demo", action="store_true", help="启动演示模式")
    parser.add_argument("--demo-scenario", type=str, default="success",
                        choices=[s.value for s in DemoScenario],
                        help="演示场景")
    args = parser.parse_args()

    # ── Single instance check (before QApplication) ─────────────
    # We need QLocalSocket which requires QApplication for event loop.
    # Create QApplication first, then check.
    app = QApplication(sys.argv)
    app.setApplicationName("JITGuide")
    app.setOrganizationName("JITGuide")

    app.setFont(QFont("Microsoft YaHei UI",10))
    app.setWindowIcon(QIcon(str(Path(__file__).parent/"icon.svg")))
    if not acquire():
        _try_connect_existing()
        return 0
    if _try_connect_existing():
        # Another instance is running; send activate and exit.
        return 0

    # ── Become the primary instance ─────────────────────────────
    server = QLocalServer()
    # Do NOT removeServer first — that would steal from a running instance.
    # listen() is exclusive: it fails if another server is already listening.
    if not server.listen(SINGLE_INSTANCE_KEY):
        # Race: another instance grabbed it between our check and listen.
        return 0

    log_path=Path(__file__).resolve().parents[2]/'data/logs/app.log'
    logger = DiagnosticLogger("jitguide",log_file=log_path)

    # Determine mode
    is_demo = args.demo
    demo_state = None
    if is_demo:
        try:
            scenario = DemoScenario(args.demo_scenario)
        except ValueError:
            scenario = DemoScenario.SUCCESS
        demo_state = create_demo_state(scenario)
        logger.info(f"Demo mode: scenario={scenario.value}")

    window = MainWindow(
        is_demo=is_demo,
        demo_state=demo_state,
        logger=logger,
        automatic=True,
    )
    window.show()

    # ── Handle activation from second instance ──────────────────
    def on_new_connection():
        conn = server.nextPendingConnection()
        if conn:
            conn.readyRead.connect(lambda: (conn.readAll(),_activate_window(window)))
            if conn.bytesAvailable():conn.readAll();_activate_window(window)
            conn.disconnected.connect(conn.deleteLater)

    def _activate_window(w):
        # raise() and activateWindow() must be separate calls, not chained with 'and'
        w.showNormal()
        w.raise_()
        w.activateWindow()

    server.newConnection.connect(on_new_connection)

    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
