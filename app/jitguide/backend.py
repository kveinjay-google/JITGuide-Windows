"""Backend communication: QProcess-based worker for pymobiledevice3 operations.

Manages a single pending request at a time. Each request has a unique request_id.
Responses without matching request_id are ignored (late/cancelled).
Cancel/timeout terminates the worker and allows restart for next request.
"""
from __future__ import annotations

import json
import os
import sys
import uuid
from dataclasses import dataclass
from enum import Enum
from typing import Any, Dict, Optional

from PySide6.QtCore import QObject, QProcess, QProcessEnvironment, Signal, Slot, QTimer

from jitguide.diagnostics import DiagnosticLogger, redact_string
from jitguide.errors import ErrorCode, UserError


def _read_lines(buffer: bytearray, chunk: bytes):
    """Qt may split a UTF-8 code point between two readyRead signals."""
    start = len(buffer)
    buffer.extend(chunk)
    while (end := buffer.find(b"\n", start)) != -1:
        line = buffer[:end].decode("utf-8", errors="replace").strip()
        del buffer[:end + 1]
        start = 0
        if line:
            yield line


class BackendCommand(str, Enum):
    PING = "ping"
    DETECT_DEVICES = "detect_devices"
    GET_DEVICE_INFO = "get_device_info"
    PAIR_DEVICE = "pair_device"
    CHECK_DEVELOPER_MODE = "check_developer_mode"
    LIST_APPS = "list_apps"
    MOUNT_DEVELOPER_IMAGE = "mount_developer_image"
    EXECUTE_JIT = "execute_jit"
    EXPORT_PAIRING = "export_pairing"
    CANCEL = "cancel"
    SHUTDOWN = "shutdown"


@dataclass
class BackendRequest:
    command: BackendCommand
    udid: str = ""
    params: Dict[str, Any] = None
    request_id: str = ""

    def __post_init__(self):
        if not self.request_id:
            self.request_id = uuid.uuid4().hex[:12]

    def to_json(self) -> str:
        return json.dumps({
            "command": self.command.value,
            "udid": self.udid,
            "params": self.params or {},
            "request_id": self.request_id,
        }, ensure_ascii=False)


@dataclass
class BackendResponse:
    request_id: str = ""
    command: str = ""
    status: str = "success"
    message: str = ""
    data: Dict[str, Any] = None
    error_code: str = ""

    @staticmethod
    def from_json(raw: str) -> Optional["BackendResponse"]:
        try:
            obj = json.loads(raw)
            if not isinstance(obj, dict):
                return None
            if obj.get("data") is not None and not isinstance(obj["data"], dict):
                return None
            if not all(isinstance(obj.get(key, ""), str) for key in
                       ("request_id", "command", "status", "message", "error_code")):
                return None
            return BackendResponse(
                request_id=obj.get("request_id", ""),
                command=obj.get("command", ""),
                # Only explicit success from the worker can advance a step.
                status=obj.get("status", "fail"),
                message=obj.get("message", ""),
                data=obj.get("data"),
                error_code=obj.get("error_code", ""),
            )
        except (ValueError, RecursionError):
            return None

    @property
    def is_success(self) -> bool:
        return self.status == "success"


class BackendWorker(QObject):
    """Manages a QProcess running the worker subprocess.

    Signals:
        response_ready: Emitted when the worker returns a result for the current request.
        error_occurred: Emitted on communication errors.
        process_finished: Emitted when the worker process exits.
        log_line: Emitted for each stderr line from the worker.
    """

    response_ready = Signal(object)
    error_occurred = Signal(object)
    process_finished = Signal(int)
    log_line = Signal(str)

    def __init__(self, parent: Optional[QObject] = None,
                 logger: Optional[DiagnosticLogger] = None):
        super().__init__(parent)
        self._intentional_stop=False
        self._process = QProcess(self)
        self._process.setProcessChannelMode(QProcess.SeparateChannels)
        self._process.readyReadStandardOutput.connect(self._on_stdout)
        self._process.readyReadStandardError.connect(self._on_stderr)
        self._process.errorOccurred.connect(self._on_error)
        self._process.finished.connect(self._on_finished)
        self._process.stateChanged.connect(self._on_state_changed)

        self._logger = logger or DiagnosticLogger("jitguide.worker")
        self._current_request: Optional[BackendRequest] = None
        self._current_request_id: str = ""
        self._timeout_ms = 60000
        self._timeout_timer = QTimer(self)
        self._timeout_timer.setSingleShot(True)
        self._timeout_timer.timeout.connect(self._on_timeout)

        self._stdout_buffer = bytearray()
        self._stderr_buffer = bytearray()

    @property
    def running(self):return self._process.state()==QProcess.Running

    def _get_python_path(self) -> str:
        """Get the venv python executable path."""
        venv_python = os.path.join(
            os.path.dirname(__file__), "..", "..", "venv", "Scripts", "python.exe"
        )
        if os.path.exists(venv_python):
            return os.path.abspath(venv_python)
        return sys.executable

    def _get_app_root(self) -> str:
        """Get the app package root directory (parent of jitguide/)."""
        return os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))

    def start(self) -> bool:
        """Start the worker subprocess using python -u -m jitguide.worker."""
        self._intentional_stop=False
        self._stdout_buffer.clear()
        self._stderr_buffer.clear()
        python = self._get_python_path()
        app_root = self._get_app_root()

        if not os.path.exists(python):
            self._logger.error(f"Python not found: {python}")
            self.error_occurred.emit(UserError.from_code(
                ErrorCode.PYTHON_DEPENDENCY_MISSING,
                f"Python not found: {python}",
            ))
            return False

        env = QProcessEnvironment.systemEnvironment()
        # Ensure app root is in PYTHONPATH so 'jitguide' package is importable
        existing = env.value("PYTHONPATH") or ""
        new_path = f"{app_root};{existing}" if existing else app_root
        env.insert("PYTHONPATH", new_path)

        from pathlib import Path
        home=Path(app_root).parent/'data'
        for name in ('home','temp','appdata','localappdata'):(home/name).mkdir(parents=True,exist_ok=True)
        for name,folder in {'HOME':'home','USERPROFILE':'home','TEMP':'temp','TMP':'temp','APPDATA':'appdata','LOCALAPPDATA':'localappdata'}.items():env.insert(name,str(home/folder))
        env.insert('PYTHONUTF8','1')
        self._process.setProgram(python)
        self._process.setArguments(["-B", "-X", "utf8", "-u", "-m", "jitguide.worker"])
        self._process.setProcessEnvironment(env)
        self._process.setWorkingDirectory(app_root)
        self._process.start()

        if not self._process.waitForStarted(5000):
            self._logger.error("Worker process failed to start")
            self.error_occurred.emit(UserError.from_code(
                ErrorCode.UNKNOWN,
                "Worker process failed to start",
            ))
            return False

        self._logger.info("Worker process started", pid=self._process.processId())
        return True

    def send_request(self, request: BackendRequest,
                     timeout_ms: Optional[int] = None) -> None:
        """Send a request to the worker. Only one pending at a time."""
        if self._process.state() != QProcess.Running:
            self.error_occurred.emit(UserError.from_code(
                ErrorCode.UNKNOWN,
                "Worker process is not running",
            ))
            return

        if self._current_request is not None:
            self.error_occurred.emit(UserError.from_code(ErrorCode.UNKNOWN,'上一步仍在执行，请等待或先取消。'))
            return

        self._current_request = request
        self._current_request_id = request.request_id
        self._timeout_ms = timeout_ms or (610000 if request.command==BackendCommand.MOUNT_DEVELOPER_IMAGE else 155000 if request.command==BackendCommand.EXECUTE_JIT else 60000)
        self._timeout_timer.start(self._timeout_ms)

        self._logger.debug(f"Sending: {request.command.value} ({request.request_id})")
        payload = (request.to_json() + "\n").encode("utf-8")
        if self._process.write(payload) != len(payload) and self._current_request is request:
            self._on_error(QProcess.WriteError)

    def cancel(self) -> None:
        """Cancel the current operation by terminating the worker."""
        self._timeout_timer.stop()
        self._intentional_stop=True
        old_id = self._current_request_id
        self._current_request = None
        self._current_request_id = ""

        if self._process.state() == QProcess.Running:
            request=BackendRequest(command=BackendCommand.SHUTDOWN)
            self._process.write((request.to_json()+"\n").encode())
            self._process.closeWriteChannel()
            if not self._process.waitForFinished(2500):
                self._process.kill()
                self._process.waitForFinished(2000)

        self.error_occurred.emit(UserError.from_code(
            ErrorCode.JIT_CANCELLED,
            f"Operation cancelled (was: {old_id})",
        ))

    def stop(self) -> None:
        """Gracefully stop the worker process."""
        self._intentional_stop=True
        self._timeout_timer.stop()
        self._current_request = None
        self._current_request_id = ""
        if self._process.state() == QProcess.Running:
            req = BackendRequest(command=BackendCommand.SHUTDOWN)
            self._process.write((req.to_json() + "\n").encode("utf-8"))
            if not self._process.waitForFinished(3000):
                self._process.kill()
                self._process.waitForFinished(2000)

    @Slot()
    def _on_stdout(self) -> None:
        data = self._process.readAllStandardOutput().data()
        for line in _read_lines(self._stdout_buffer, data):
            self._handle_stdout_line(line)

    def _handle_stdout_line(self, line: str) -> None:
        request = self._current_request
        if request is None:
            return
        resp = BackendResponse.from_json(line)
        if resp is None or resp.request_id != request.request_id:
            return
        if resp.command != request.command.value or resp.status not in ("success", "fail", "cancelled"):
            return

        # Responses include device details and entire app lists. Keep them out
        # of both the diagnostic log and the UI progress channel.
        self._logger.debug(f"Received: {resp.command} ({resp.request_id}) {resp.status}")
        self._timeout_timer.stop()
        self._current_request = None
        self._current_request_id = ""
        self.response_ready.emit(resp)

    @Slot()
    def _on_stderr(self) -> None:
        data = self._process.readAllStandardError().data()
        for line in _read_lines(self._stderr_buffer, data):
            safe = redact_string(line)
            self._logger.debug(f"Worker stderr: {safe}")
            if self._current_request and safe.startswith("[JITserver]"):
                self.log_line.emit(safe)

    @Slot(QProcess.ProcessError)
    def _on_error(self, error: QProcess.ProcessError) -> None:
        if self._intentional_stop:return
        msg = self._process.errorString()
        self._logger.error(f"Process error: {msg}")
        self._timeout_timer.stop()
        self._current_request = None
        self._current_request_id = ""
        self.error_occurred.emit(UserError.from_code(ErrorCode.UNKNOWN, msg))

    @Slot(int, int)
    def _on_finished(self, exit_code: int, exit_status: int) -> None:
        self._logger.info(f"Worker exited: code={exit_code}")
        self._timeout_timer.stop()
        self.process_finished.emit(exit_code)
        if self._current_request is not None:
            self.error_occurred.emit(UserError.from_code(
                ErrorCode.DEVICE_DISCONNECTED,
                "Worker process exited unexpectedly",
            ))
            self._current_request = None
            self._current_request_id = ""

    @Slot(QProcess.ProcessState)
    def _on_state_changed(self, state: QProcess.ProcessState) -> None:
        if not self._intentional_stop and state == QProcess.NotRunning and self._process.exitStatus() != QProcess.NormalExit:
            self._logger.warning("Worker process not running abnormally")

    @Slot()
    def _on_timeout(self) -> None:
        self._intentional_stop=True
        old_id = self._current_request_id
        self._timeout_timer.stop()
        self._current_request = None
        self._current_request_id = ""

        # Terminate the hung worker
        if self._process.state() == QProcess.Running:
            request=BackendRequest(command=BackendCommand.SHUTDOWN)
            self._process.write((request.to_json()+"\n").encode())
            self._process.closeWriteChannel()
            if not self._process.waitForFinished(2500):
                self._process.kill()
                self._process.waitForFinished(1000)

        self.error_occurred.emit(UserError.from_code(
            ErrorCode.JIT_TIMEOUT,
            f"Operation timed out after {self._timeout_ms}ms (was: {old_id})",
        ))
