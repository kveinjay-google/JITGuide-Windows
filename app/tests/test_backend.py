"""Tests for backend request/response protocol."""
import json
from unittest.mock import MagicMock

import pytest
from PySide6.QtCore import QByteArray, QProcess
from PySide6.QtWidgets import QApplication

from jitguide.backend import BackendRequest, BackendResponse, BackendCommand, BackendWorker


class TestBackendRequest:
    def test_auto_request_id(self):
        req = BackendRequest(command=BackendCommand.PING)
        assert len(req.request_id) == 12
        assert req.request_id != ""

    def test_explicit_request_id(self):
        req = BackendRequest(command=BackendCommand.PING, request_id="test123")
        assert req.request_id == "test123"

    def test_to_json_contains_fields(self):
        req = BackendRequest(
            command=BackendCommand.DETECT_DEVICES,
            udid="ABC123",
            params={"key": "value"},
            request_id="rid001",
        )
        data = json.loads(req.to_json())
        assert data["command"] == "detect_devices"
        assert data["udid"] == "ABC123"
        assert data["params"] == {"key": "value"}
        assert data["request_id"] == "rid001"

    def test_unique_request_ids(self):
        ids = set()
        for _ in range(100):
            req = BackendRequest(command=BackendCommand.PING)
            ids.add(req.request_id)
        assert len(ids) == 100


class TestBackendResponse:
    def test_from_json_valid(self):
        raw = '{"request_id":"abc","command":"ping","status":"success","message":"pong","data":{},"error_code":""}'
        resp = BackendResponse.from_json(raw)
        assert resp is not None
        assert resp.request_id == "abc"
        assert resp.command == "ping"
        assert resp.status == "success"
        assert resp.is_success is True

    def test_from_json_invalid(self):
        resp = BackendResponse.from_json("not json")
        assert resp is None

    def test_from_json_missing_status_does_not_imply_success(self):
        raw = '{"request_id":"x"}'
        resp = BackendResponse.from_json(raw)
        assert resp is not None
        assert resp.command == ""
        assert not resp.is_success

    def test_is_success_false(self):
        raw = '{"request_id":"abc","command":"test","status":"fail","message":"err","error_code":"E01"}'
        resp = BackendResponse.from_json(raw)
        assert resp.is_success is False

    def test_roundtrip(self):
        req = BackendRequest(command=BackendCommand.LIST_APPS, udid="DEV1", request_id="r1")
        resp_json = req.to_json()
        resp = BackendResponse.from_json(resp_json)
        assert resp.request_id == req.request_id
        assert resp.command == req.command.value


@pytest.fixture
def worker():
    app = QApplication.instance() or QApplication([])
    backend = BackendWorker(logger=MagicMock())
    backend._process = MagicMock(spec=QProcess)
    backend._process.state.return_value = QProcess.Running
    backend._process.write.side_effect = len
    yield backend
    backend._timeout_timer.stop()


@pytest.mark.parametrize("raw", [
    "null", "[]", "123", '"text"', '{"data":[]}', '{"message":{}}',
])
def test_invalid_response_shape_is_ignored(raw):
    assert BackendResponse.from_json(raw) is None


def test_backend_handles_fragmented_unicode_and_ignores_unrelated_frames(worker):
    responses, notices = [], []
    worker.response_ready.connect(responses.append)
    worker.log_line.connect(notices.append)
    worker._handle_stdout_line("{}")
    worker.send_request(BackendRequest(BackendCommand.LIST_APPS, udid="private-device",
                                       params={"path": "private-path"}, request_id="r1"))
    worker._process.readAllStandardOutput.return_value = QByteArray(
        b'[]\n{}\n{"request_id":"r1","command":"ping","status":"success"}\n'
        b'{"request_id":"old","command":"list_apps","status":"success"}\n')
    worker._on_stdout()
    assert not responses and worker._timeout_timer.isActive()

    data = {"apps": [{"display_name": "手机📱private-app"}]}
    raw = json.dumps(dict(request_id="r1", command="list_apps", status="success",
                          data=data), ensure_ascii=False).encode() + b"\r\n"
    for byte in raw:
        worker._process.readAllStandardOutput.return_value = QByteArray(bytes([byte]))
        worker._on_stdout()
    assert len(responses) == 1 and responses[0].data == data
    assert not worker._timeout_timer.isActive() and not notices
    assert "private-" not in str(worker._logger.mock_calls)


def test_backend_forwards_only_redacted_engine_progress(worker):
    notices = []
    worker.log_line.connect(notices.append)
    worker.send_request(BackendRequest(BackendCommand.MOUNT_DEVELOPER_IMAGE))
    raw = "ignored\n[JITserver] 正在下载 token=private-value\n".encode()
    split = raw.index("在".encode()) + 1
    for chunk in (raw[:split], raw[split:]):
        worker._process.readAllStandardError.return_value = QByteArray(chunk)
        worker._on_stderr()
    assert notices == ["[JITserver] 正在下载 token=***REDACTED***"]
    assert "private-value" not in str(worker._logger.mock_calls)


def test_write_failure_releases_pending_request(worker):
    errors = []
    worker.error_occurred.connect(errors.append)
    worker._process.write.side_effect = None
    worker._process.write.return_value = -1
    worker._process.errorString.return_value = "write failed"
    worker.send_request(BackendRequest(BackendCommand.PING))
    assert len(errors) == 1
    assert worker._current_request is None and not worker._timeout_timer.isActive()


def test_real_worker_roundtrip_without_device_access(tmp_path, monkeypatch):
    # Missing UDID is rejected before the worker tries to contact any device.
    from PySide6.QtCore import QEventLoop, QTimer
    from pathlib import Path
    from jitguide.errors import ErrorCode

    app = QApplication.instance() or QApplication([])
    backend = BackendWorker()
    root = Path(backend._get_app_root())
    monkeypatch.setenv("PYTHONPATH", str(root))
    (tmp_path / "app").mkdir()
    monkeypatch.setattr(backend, "_get_app_root", lambda: str(tmp_path / "app"))
    loop, timer = QEventLoop(), QTimer()
    timer.setSingleShot(True)
    timer.timeout.connect(loop.quit)
    responses = []
    backend.response_ready.connect(responses.append)
    backend.response_ready.connect(loop.quit)
    try:
        assert backend.start()
        backend.send_request(BackendRequest(BackendCommand.GET_DEVICE_INFO))
        timer.start(5000)
        loop.exec()
        assert len(responses) == 1 and responses[0].error_code == ErrorCode.NO_DEVICE
    finally:
        timer.stop()
        backend.stop()
    assert not backend.running
