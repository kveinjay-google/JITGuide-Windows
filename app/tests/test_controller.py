"""Tests for WizardController: signal routing, stale response handling."""
from __future__ import annotations

import pytest
from unittest.mock import MagicMock, patch

from PySide6.QtCore import QCoreApplication

from jitguide.backend import BackendCommand, BackendRequest, BackendResponse
from jitguide.controller import WizardController
from jitguide.errors import ErrorCode, UserError
from jitguide.models import StepStatus
from jitguide.wizard_state import WizardState


# Need a QCoreApplication for signal/slot to work in tests
@pytest.fixture(scope="session", autouse=True)
def qapp():
    app = QCoreApplication.instance()
    if app is None:
        app = QCoreApplication([])
    return app


@pytest.fixture
def state():
    return WizardState()


@pytest.fixture
def controller(state):
    return WizardController(state)


class TestControllerInit:
    def test_initial_state(self, controller, state):
        assert not state.busy
        assert controller._pending_request_id == ""

    def test_start_worker_without_worker_fails(self, controller):
        # When start_worker returns False, do_ping should emit a user error
        # We patch start_worker to return False to avoid starting a real worker
        errors = []
        controller.error_shown.connect(lambda e: errors.append(e))

        # Mock start_worker to return False (simulating worker startup failure)
        with patch.object(controller, 'start_worker', return_value=False):
            controller.do_ping()

        assert len(errors) == 1
        assert "未能启动" in (errors[0].message + errors[0].remedy)


class TestStaleResponseHandling:
    def test_stale_request_id_ignored(self, controller, state):
        """Response with wrong request_id is discarded."""
        received = []
        controller.state_changed.connect(lambda: received.append(True))

        # Simulate: set a pending request, then send a response with different id
        controller._pending_request_id = "old_id"
        state.set_busy(True, "环境检测")
        controller._pending_command = "ping"
        controller._pending_generation = state.context_generation

        resp = BackendResponse(
            request_id="new_id",  # doesn't match
            command="ping",
            status="success",
        )
        controller._on_response(resp)
        # Should not have processed
        assert len(received) == 0
        assert state.busy and controller._pending_request_id == "old_id"

    def test_stale_generation_ignored(self, controller, state):
        """Response from old context generation is discarded."""
        received = []
        controller.state_changed.connect(lambda: received.append(True))

        controller._pending_request_id = "rid"
        controller._pending_command = "ping"
        controller._pending_generation = 0  # old generation

        # Bump generation
        state._context_generation = 5

        resp = BackendResponse(
            request_id="rid",
            command="ping",
            status="success",
        )
        controller._on_response(resp)
        assert len(received) == 0

    def test_matching_response_processed(self, controller, state):
        """Response with matching request_id and generation is processed."""
        received = []
        controller.state_changed.connect(lambda: received.append(True))

        controller._pending_request_id = "rid"
        controller._pending_command = BackendCommand.PING.value
        controller._pending_generation = state.context_generation

        resp = BackendResponse(
            request_id="rid",
            command=BackendCommand.PING.value,
            status="success",
            data={"pmd3_version": "8.0"},
        )
        controller._on_response(resp)
        assert len(received) == 1
        assert state.evidence(1).status == StepStatus.OK


class TestCommandHandlers:
    def test_ping_success(self, controller, state):
        controller._pending_request_id = "r1"
        controller._pending_command = BackendCommand.PING.value
        controller._pending_generation = state.context_generation

        resp = BackendResponse(
            request_id="r1",
            command=BackendCommand.PING.value,
            status="success",
            data={"pmd3_version": "8.0"},
        )
        controller._on_response(resp)
        assert state.evidence(1).status == StepStatus.OK
        assert not state.busy

    def test_ping_fail(self, controller, state):
        errors = []
        controller.error_shown.connect(lambda e: errors.append(e))

        controller._pending_request_id = "r1"
        controller._pending_command = BackendCommand.PING.value
        controller._pending_generation = state.context_generation

        resp = BackendResponse(
            request_id="r1",
            command=BackendCommand.PING.value,
            status="fail",
            message="worker not ready",
            error_code=ErrorCode.UNKNOWN,
        )
        controller._on_response(resp)
        assert state.evidence(1).status == StepStatus.FAIL
        assert len(errors) == 1

    def test_detect_devices_success(self, controller, state):
        changed = []
        controller.state_changed.connect(lambda: changed.append(True))
        controller._pending_request_id = "r1"
        controller._pending_command = BackendCommand.DETECT_DEVICES.value
        controller._pending_generation = state.context_generation

        resp = BackendResponse(
            request_id="r1",
            command=BackendCommand.DETECT_DEVICES.value,
            status="success",
            data={"devices": [
                {"udid": "U1", "connection_type": "USB"},
                {"udid": "U2", "connection_type": "USB"},
            ]},
        )
        controller._on_response(resp)
        assert len(state.device_list) == 2
        assert len(changed) == 1

    def test_pair_success(self, controller, state):
        controller._pending_request_id = "r1"
        controller._pending_command = BackendCommand.PAIR_DEVICE.value
        controller._pending_generation = state.context_generation

        resp = BackendResponse(
            request_id="r1",
            command=BackendCommand.PAIR_DEVICE.value,
            status="success",
            data={"paired": True, "info": {"udid": "U1", "name": "Test"}},
        )
        controller._on_response(resp)
        assert state.evidence(3).status == StepStatus.OK

    def test_developer_mode_enabled(self, controller, state):
        controller._pending_request_id = "r1"
        controller._pending_command = BackendCommand.CHECK_DEVELOPER_MODE.value
        controller._pending_generation = state.context_generation

        resp = BackendResponse(
            request_id="r1",
            command=BackendCommand.CHECK_DEVELOPER_MODE.value,
            status="success",
            data={"developer_mode": "enabled"},
        )
        controller._on_response(resp)
        assert state.evidence(4).status == StepStatus.OK

    def test_jit_success(self, controller, state):
        # Set up device and app first
        from jitguide.models import AppInfo, Debuggable
        state.set_device_list([{"udid": "U1"}])
        state.select_device("U1")
        app = AppInfo(bundle_id="com.a", display_name="A",
                      debuggable=Debuggable.YES)
        state.set_apps([app])
        state.select_app("com.a")

        controller._pending_request_id = "r1"
        controller._pending_command = BackendCommand.EXECUTE_JIT.value
        controller._pending_generation = state.context_generation

        resp = BackendResponse(
            request_id="r1",
            command=BackendCommand.EXECUTE_JIT.value,
            status="success",
            data={"debug_authorized": True, "pid": 42, "bundle_id": "com.a"},
        )
        controller._on_response(resp)
        assert state.evidence(7).status == StepStatus.OK
        assert state.evidence(7).data["hardware_verified"] is False
        assert state.evidence(7).data["pid"] == 42
        assert state.evidence(7).data["bundle_id"] == "com.a"

    def test_jit_success_missing_pid(self, controller, state):
        """Response without pid should not pass."""
        from jitguide.models import AppInfo, Debuggable
        state.set_device_list([{"udid": "U1"}])
        state.select_device("U1")
        app = AppInfo(bundle_id="com.a", display_name="A",
                      debuggable=Debuggable.YES)
        state.set_apps([app])
        state.select_app("com.a")

        controller._pending_request_id = "r1"
        controller._pending_command = BackendCommand.EXECUTE_JIT.value
        controller._pending_generation = state.context_generation

        resp = BackendResponse(
            request_id="r1",
            command=BackendCommand.EXECUTE_JIT.value,
            status="success",
            data={"debug_authorized": True, "bundle_id": "com.a"},
        )
        controller._on_response(resp)
        assert state.evidence(7).status != StepStatus.OK

    def test_jit_success_wrong_bundle(self, controller, state):
        """Response with wrong bundle_id should not pass."""
        from jitguide.models import AppInfo, Debuggable
        state.set_device_list([{"udid": "U1"}])
        state.select_device("U1")
        app = AppInfo(bundle_id="com.a", display_name="A",
                      debuggable=Debuggable.YES)
        state.set_apps([app])
        state.select_app("com.a")

        controller._pending_request_id = "r1"
        controller._pending_command = BackendCommand.EXECUTE_JIT.value
        controller._pending_generation = state.context_generation

        resp = BackendResponse(
            request_id="r1",
            command=BackendCommand.EXECUTE_JIT.value,
            status="success",
            data={"debug_authorized": True, "pid": 42, "bundle_id": "com.wrong"},
        )
        controller._on_response(resp)
        assert state.evidence(7).status != StepStatus.OK

    def test_jit_success_no_selected_app(self, controller, state):
        """Response when no app is selected should not pass."""
        controller._pending_request_id = "r1"
        controller._pending_command = BackendCommand.EXECUTE_JIT.value
        controller._pending_generation = state.context_generation

        resp = BackendResponse(
            request_id="r1",
            command=BackendCommand.EXECUTE_JIT.value,
            status="success",
            data={"debug_authorized": True, "pid": 42, "bundle_id": "com.a"},
        )
        controller._on_response(resp)
        assert state.evidence(7).status != StepStatus.OK

    def test_jit_fail(self, controller, state):
        errors = []
        controller.error_shown.connect(lambda e: errors.append(e))

        controller._pending_request_id = "r1"
        controller._pending_command = BackendCommand.EXECUTE_JIT.value
        controller._pending_generation = state.context_generation

        resp = BackendResponse(
            request_id="r1",
            command=BackendCommand.EXECUTE_JIT.value,
            status="fail",
            message="attach failed",
            error_code=ErrorCode.JIT_ATTACH_FAILED,
        )
        controller._on_response(resp)
        assert state.evidence(7).status == StepStatus.FAIL
        assert len(errors) == 1


class TestBusyManagement:
    def test_set_busy(self, controller, state):
        busy_signals = []
        controller.busy_changed.connect(lambda b, a: busy_signals.append((b, a)))

        state.set_busy(True, "testing")
        assert state.busy is True
        assert state.busy_action == "testing"

        state.set_busy(False)
        assert state.busy is False

    def test_clear_pending_resets_busy(self, controller, state):
        state.set_busy(True, "working")
        controller._clear_pending()
        assert not state.busy
        assert controller._pending_request_id == ""


class TestCancelCurrent:
    def test_cancel_without_worker(self, controller, state):
        # Should not crash
        controller._pending_request_id = "r1"
        controller.cancel_current()
        assert controller._pending_request_id == ""
        assert not state.busy
