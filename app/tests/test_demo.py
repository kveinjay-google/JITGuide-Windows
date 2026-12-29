"""Tests for demo mode engine."""
import pytest
from jitguide.demo import (
    DemoScenario, DemoAppState, create_demo_state, demo_step_result,
)
from jitguide.models import TaskResultStatus, TrustState, DeveloperModeState
from jitguide.errors import ErrorCode


class TestCreateDemoState:
    def test_success_scenario(self):
        state = create_demo_state(DemoScenario.SUCCESS)
        assert state.scenario == DemoScenario.SUCCESS
        assert len(state.devices) == 1
        assert state.trust_completed is True
        assert state.developer_mode_enabled is True
        assert state.apps_listed is True

    def test_no_device_scenario(self):
        state = create_demo_state(DemoScenario.NO_DEVICE)
        assert state.scenario == DemoScenario.NO_DEVICE
        assert len(state.devices) == 0

    def test_untrusted_scenario(self):
        state = create_demo_state(DemoScenario.UNTRUSTED)
        assert state.trust_completed is False

    def test_developer_mode_off_scenario(self):
        state = create_demo_state(DemoScenario.DEVELOPER_MODE_OFF)
        assert state.developer_mode_enabled is False
        assert state.trust_completed is True

    def test_not_supported_scenario(self):
        state = create_demo_state(DemoScenario.NOT_SUPPORTED)
        assert state.devices[0].ios_version == "26.0"


class TestDemoAppState:
    def test_to_device_info_with_device(self):
        state = create_demo_state(DemoScenario.SUCCESS)
        info = state.to_device_info()
        assert info is not None
        assert info.name == "Demo iPhone"
        assert info.trust_state == TrustState.PAIRED
        assert info.developer_mode == DeveloperModeState.ENABLED

    def test_to_device_info_no_device(self):
        state = create_demo_state(DemoScenario.NO_DEVICE)
        info = state.to_device_info()
        assert info is None

    def test_get_apps_when_listed(self):
        state = create_demo_state(DemoScenario.SUCCESS)
        apps = state.get_apps()
        assert len(apps) == 3
        assert apps[0].debuggable.value == "yes"
        assert apps[1].debuggable.value == "no"
        assert apps[2].debuggable.value == "unknown"

    def test_get_apps_when_not_listed(self):
        state = create_demo_state(DemoScenario.UNTRUSTED)
        apps = state.get_apps()
        assert len(apps) == 0


class TestDemoStepResult:
    def test_success_step(self):
        result = demo_step_result(DemoScenario.SUCCESS, 3)
        assert result.is_success is True
        assert result.is_demo is True

    def test_no_device_step_2(self):
        result = demo_step_result(DemoScenario.NO_DEVICE, 2)
        assert result.is_success is False
        assert result.data.get("error_code") == ErrorCode.NO_DEVICE

    def test_untrusted_pair_step_3(self):
        result = demo_step_result(DemoScenario.UNTRUSTED, 3)
        assert result.is_success is False
        assert result.data.get("error_code") == ErrorCode.PAIR_FAILED

    def test_developer_mode_off_step_4(self):
        result = demo_step_result(DemoScenario.DEVELOPER_MODE_OFF, 4)
        assert result.is_success is False
        assert result.data.get("error_code") == ErrorCode.DEVELOPER_MODE_OFF

    def test_not_supported_step_5(self):
        result = demo_step_result(DemoScenario.NOT_SUPPORTED, 5)
        assert result.status == TaskResultStatus.UNSUPPORTED

    def test_failure_step_7(self):
        result = demo_step_result(DemoScenario.FAILURE, 7)
        assert result.is_success is False
        assert result.data.get("error_code") == ErrorCode.JIT_PROTOCOL_FAILED

    def test_all_results_are_demo(self):
        for scenario in DemoScenario:
            for step in range(1, 9):
                result = demo_step_result(scenario, step)
                assert result.is_demo is True
