"""Tests for WizardState: step gating, context_generation, evidence clearing."""
from __future__ import annotations

import pytest

from jitguide.models import (
    AppInfo, Debuggable, DeviceInfo, StepStatus,
)
from jitguide.wizard_state import WizardState, STEP_IDS


class TestWizardStateInit:
    def test_initial_step_is_1(self):
        s = WizardState()
        assert s.current_step == 1
        assert s.unlocked_steps == frozenset({1})

    def test_initial_evidence_all_pending(self):
        s = WizardState()
        for sid in STEP_IDS:
            ev = s.evidence(sid)
            assert ev.status == StepStatus.PENDING
            assert not ev.passed

    def test_initial_no_device(self):
        s = WizardState()
        assert s.selected_device is None
        assert s.device_list == []

    def test_initial_no_app(self):
        s = WizardState()
        assert s.selected_app is None
        assert s.app_list == []

    def test_not_busy(self):
        s = WizardState()
        assert not s.busy
        assert s.busy_action == ""


class TestStepNavigation:
    def test_can_navigate_to_unlocked(self):
        s = WizardState()
        assert s.can_navigate_to(1) is True

    def test_cannot_navigate_to_locked(self):
        s = WizardState()
        assert s.can_navigate_to(3) is False

    def test_navigate_to_locked_fails(self):
        s = WizardState()
        assert s.navigate_to(3) is False
        assert s.current_step == 1

    def test_advance_requires_evidence(self):
        s = WizardState()
        assert s.can_advance() is False
        assert s.advance() is False

    def test_advance_after_step1_pass(self):
        s = WizardState()
        s.set_env_check(True)
        assert s.can_advance() is True
        assert s.advance() is True
        assert s.current_step == 2
        assert 2 in s.unlocked_steps

    def test_cannot_advance_when_busy(self):
        s = WizardState()
        s.set_env_check(True)
        s.set_busy(True, "testing")
        assert s.can_advance() is False

    def test_step8_no_advance(self):
        s = WizardState()
        # Force to step 8
        for sid in range(1, 8):
            s.set_env_check(True)
            s.advance()
        # Manually set evidence for steps 2-7
        s._evidence[2] = type(s.evidence(2))(2, StepStatus.OK)
        s._evidence[3] = type(s.evidence(3))(3, StepStatus.OK)
        s._evidence[4] = type(s.evidence(4))(4, StepStatus.OK)
        s._evidence[5] = type(s.evidence(5))(5, StepStatus.OK)
        s._evidence[6] = type(s.evidence(6))(6, StepStatus.OK)
        s._evidence[7] = type(s.evidence(7))(7, StepStatus.OK)
        s._unlocked_steps.add(8)
        s._current_step = 8
        assert s.can_advance() is False


class TestDeviceSelection:
    def test_select_device_from_list(self):
        s = WizardState()
        s.set_device_list([
            {"udid": "AAA", "name": "iPhone A"},
            {"udid": "BBB", "name": "iPhone B"},
        ])
        assert s.select_device("AAA") is True
        assert s.selected_device is not None
        assert s.selected_device.udid == "AAA"

    def test_select_device_not_in_list(self):
        s = WizardState()
        s.set_device_list([{"udid": "AAA"}])
        assert s.select_device("ZZZ") is False

    def test_select_device_clears_downstream(self):
        s = WizardState()
        s.set_env_check(True)
        s.advance()  # step 2
        s.set_device_list([{"udid": "AAA"}, {"udid": "BBB"}])
        s.select_device("AAA")
        # Step 2 evidence should be cleared (device changed)
        # Actually select_device clears from step 2 onward
        gen_before = s.context_generation
        s.select_device("BBB")  # BBB is in list, so this should succeed
        # After re-select, generation should bump
        assert s.context_generation > gen_before

    def test_select_device_unknown_rejected(self):
        """Selecting a device not in the list should be rejected and preserve current device."""
        s = WizardState()
        s.set_env_check(True)
        s.advance()  # step 2
        s.set_device_list([{"udid": "AAA"}, {"udid": "BBB"}])
        s.select_device("AAA")
        assert s.selected_device is not None
        assert s.selected_device.udid == "AAA"
        gen_before = s.context_generation
        # Try to select a device not in the list
        result = s.select_device("ZZZ")
        assert result is False
        # Current device should be preserved
        assert s.selected_device is not None
        assert s.selected_device.udid == "AAA"
        # Generation should not change for rejected selection
        assert s.context_generation == gen_before

    def test_set_device_list_empty_clears_selected(self):
        s = WizardState()
        s.set_device_list([{"udid": "AAA"}])
        s.select_device("AAA")
        s.set_device_list([])
        assert s.selected_device is None


class TestDeviceInfo:
    def test_set_device_info_updates(self):
        s = WizardState()
        s.set_device_list([{"udid": "AAA", "name": "Test"}])
        s.select_device("AAA")
        info = DeviceInfo(udid="AAA", name="My iPhone",
                          ios_version="17.2", product_type="iPhone14,5")
        s.set_device_info(info)
        assert s.selected_device.ios_version == "17.2"
        assert s.evidence(2).status == StepStatus.OK
        assert 3 in s.unlocked_steps


class TestTrustPair:
    def test_pair_success(self):
        s = WizardState()
        s.set_pair_result(True)
        assert s.evidence(3).status == StepStatus.OK
        assert 4 in s.unlocked_steps

    def test_pair_failure(self):
        s = WizardState()
        s.set_pair_result(False)
        assert s.evidence(3).status == StepStatus.FAIL
        assert 4 not in s.unlocked_steps


class TestDeveloperMode:
    def test_enabled(self):
        s = WizardState()
        s.set_developer_mode("enabled")
        assert s.evidence(4).status == StepStatus.OK
        assert 5 in s.unlocked_steps

    def test_disabled(self):
        s = WizardState()
        s.set_developer_mode("disabled")
        assert s.evidence(4).status == StepStatus.FAIL
        assert 5 not in s.unlocked_steps

    def test_not_applicable_skipped(self):
        s = WizardState()
        s.set_developer_mode("not_applicable")
        assert s.evidence(4).status == StepStatus.SKIPPED
        assert s.evidence(4).passed is True
        assert 5 in s.unlocked_steps

    def test_unknown(self):
        s = WizardState()
        s.set_developer_mode("unknown")
        assert s.evidence(4).status == StepStatus.FAIL


class TestMount:
    def test_mount_success(self):
        s = WizardState()
        s.set_mount_result(True)
        assert s.evidence(5).status == StepStatus.OK
        assert 6 in s.unlocked_steps

    def test_mount_failure(self):
        s = WizardState()
        s.set_mount_result(False, "tunnel failed")
        assert s.evidence(5).status == StepStatus.FAIL


class TestAppSelection:
    def test_set_apps(self):
        s = WizardState()
        apps = [
            AppInfo(bundle_id="com.a", display_name="A",
                    debuggable=Debuggable.YES),
            AppInfo(bundle_id="com.b", display_name="B",
                    debuggable=Debuggable.NO),
        ]
        s.set_apps(apps)
        assert len(s.app_list) == 2
        # Reading the app list does NOT automatically pass step6
        # User must explicitly select an app
        assert s.evidence(6).status == StepStatus.PENDING
        assert 7 not in s.unlocked_steps

    def test_select_app(self):
        s = WizardState()
        apps = [AppInfo(bundle_id="com.a", display_name="A",
                        debuggable=Debuggable.YES)]
        s.set_apps(apps)
        assert s.select_app("com.a") is True
        assert s.selected_app.bundle_id == "com.a"

    def test_select_app_not_debuggable_no(self):
        """App with debuggable=NO should not pass."""
        s = WizardState()
        apps = [AppInfo(bundle_id="com.a", display_name="A",
                        debuggable=Debuggable.NO)]
        s.set_apps(apps)
        assert s.select_app("com.a") is False
        assert s.selected_app is None

    def test_select_app_not_debuggable_unknown(self):
        """App with debuggable=UNKNOWN should not pass."""
        s = WizardState()
        apps = [AppInfo(bundle_id="com.a", display_name="A",
                        debuggable=Debuggable.UNKNOWN)]
        s.set_apps(apps)
        assert s.select_app("com.a") is False
        assert s.selected_app is None

    def test_select_app_not_found(self):
        s = WizardState()
        s.set_apps([AppInfo(bundle_id="com.a")])
        assert s.select_app("com.zzz") is False


class TestJitResult:
    def test_jit_success(self):
        s = WizardState()
        s.set_jit_result(True, pid=123, bundle_id="com.a",
                       message="authorized")
        assert s.evidence(7).status == StepStatus.OK
        assert s.evidence(7).data["hardware_verified"] is False
        assert 8 in s.unlocked_steps

    def test_jit_failure(self):
        s = WizardState()
        s.set_jit_result(False, message="failed", error_code="jit_fail")
        assert s.evidence(7).status == StepStatus.FAIL
        assert s.evidence(7).data["hardware_verified"] is False


class TestContextGeneration:
    def test_generation_increments_on_device_change(self):
        s = WizardState()
        gen0 = s.context_generation
        s.set_device_list([{"udid": "A"}, {"udid": "B"}])
        s.select_device("A")
        gen1 = s.context_generation
        assert gen1 > gen0

    def test_restart_resets_generation(self):
        s = WizardState()
        s.set_env_check(True)
        s.advance()
        gen_before = s.context_generation
        s.restart()
        assert s.context_generation > gen_before
        assert s.current_step == 1
        assert s.selected_device is None

    def test_clear_downstream_resets_evidence(self):
        s = WizardState()
        s.set_env_check(True)
        s.advance()
        s.set_device_list([{"udid": "A"}])
        s.select_device("A")
        # Set some evidence
        s.set_pair_result(True)
        assert s.evidence(3).status == StepStatus.OK
        # Select different device -> clears from step 2
        s.set_device_list([{"udid": "A"}, {"udid": "B"}])
        s.select_device("B")
        assert s.evidence(3).status == StepStatus.PENDING
        assert 3 not in s.unlocked_steps


class TestExportSummary:
    def test_export_has_required_fields(self):
        s = WizardState()
        s.set_env_check(True)
        summary = s.export_summary()
        assert "context_generation" in summary
        assert "current_step" in summary
        assert "steps" in summary
        assert "is_demo" in summary

    def test_export_demo_flag(self):
        s = WizardState(is_demo=True)
        s.demo_scenario = "success"
        summary = s.export_summary()
        assert summary["is_demo"] is True
        assert summary["demo_scenario"] == "success"