"""Tests for worker command handling."""
import asyncio
import io
from unittest.mock import AsyncMock, patch
import pytest
from jitguide.worker import handle_command, main_async
from jitguide.errors import ErrorCode


class TestWorkerDetectDevices:
    @patch("jitguide.worker.detect_devices", new_callable=AsyncMock,
           return_value={"devices": [], "count": 0})
    def test_detect_devices_no_udid_required(self, detect):
        """detect_devices must succeed without a UDID."""
        result = asyncio.run(handle_command({
            "command": "detect_devices",
            "request_id": "test-scan",
        }))
        detect.assert_awaited_once_with()
        assert result["status"] == "success" and result["data"]["count"] == 0

    @patch("jitguide.worker.detect_devices", new_callable=AsyncMock, side_effect=OSError)
    def test_detect_devices_returns_usbmux_error(self, detect):
        result = asyncio.run(handle_command({
            "command": "detect_devices",
            "request_id": "test-scan-2",
        }))
        assert result["status"] == "fail"
        assert result["error_code"] == ErrorCode.NO_USBMUX


class TestWorkerUdidRequired:
    def test_get_device_info_requires_udid(self):
        result = asyncio.run(handle_command({
            "command": "get_device_info",
            "request_id": "test-no-udid",
        }))
        assert result["status"] == "fail"
        assert result.get("error_code") == ErrorCode.NO_DEVICE

    def test_pair_device_requires_udid(self):
        result = asyncio.run(handle_command({
            "command": "pair_device",
            "request_id": "test-no-udid",
        }))
        assert result["status"] == "fail"
        assert result.get("error_code") == ErrorCode.NO_DEVICE

    def test_check_developer_mode_requires_udid(self):
        result = asyncio.run(handle_command({
            "command": "check_developer_mode",
            "request_id": "test-no-udid",
        }))
        assert result["status"] == "fail"
        assert result.get("error_code") == ErrorCode.NO_DEVICE

    def test_list_apps_requires_udid(self):
        result = asyncio.run(handle_command({
            "command": "list_apps",
            "request_id": "test-no-udid",
        }))
        assert result["status"] == "fail"
        assert result.get("error_code") == ErrorCode.NO_DEVICE

    def test_execute_jit_requires_udid(self):
        result = asyncio.run(handle_command({
            "command": "execute_jit",
            "request_id": "test-no-udid",
        }))
        assert result["status"] == "fail"
        assert result.get("error_code") == ErrorCode.NO_DEVICE


class TestWorkerPing:
    @pytest.fixture(autouse=True)
    def environment(self):
        support = {"needs_install": False, "needs_start": False}
        with patch("jitguide.apple_support.probe_apple_support", return_value=support), \
                patch("jitguide.worker.get_pmd3_version", return_value="test"), \
                patch("jitguide.jitserver_engine.request", return_value={"version": "test"}) as engine, \
                patch("jitguide.worker.detect_devices", return_value={"count": 0}) as scan:
            yield engine, scan

    def test_ping_no_udid(self, environment):
        result = asyncio.run(handle_command({
            "command": "ping",
            "request_id": "test-ping",
        }))
        assert result["status"] == "success"
        assert result.get("message") == "pong"
        engine, scan = environment
        engine.assert_awaited_once_with("version")
        scan.assert_awaited_once_with()

    def test_engine_failure_stops_scan(self, environment):
        engine, scan = environment
        engine.side_effect = RuntimeError("missing")
        result = asyncio.run(handle_command({"command": "ping"}))
        assert result["status"] == "fail" and result["error_code"] == "engine_missing"
        scan.assert_not_awaited()


def test_invalid_input_does_not_crash_worker():
    stream = io.StringIO('[]\nnull\nbad json\n{"command":"shutdown"}\n')
    with patch("sys.stdin", stream):
        asyncio.run(main_async())
    assert stream.tell() == len(stream.getvalue())


class TestWorkerCancelShutdown:
    def test_cancel_no_udid(self):
        result = asyncio.run(handle_command({
            "command": "cancel",
            "request_id": "test-cancel",
        }))
        assert result["status"] == "success"

    def test_shutdown_no_udid(self):
        result = asyncio.run(handle_command({
            "command": "shutdown",
            "request_id": "test-shutdown",
        }))
        assert result["status"] == "success"


class TestWorkerUnknownCommand:
    def test_unknown_command_with_udid(self):
        result = asyncio.run(handle_command({
            "command": "nonexistent",
            "udid": "TEST",
            "request_id": "test-unknown",
        }))
        assert result["status"] == "fail"
        assert "Unknown command" in result.get("message", "")
