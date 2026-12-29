"""Tests for models and error mapping."""
import pytest
from jitguide.models import (
    DeviceInfo, AppInfo, StepResult, TaskResult,
    StepStatus, TrustState, DeveloperModeState, Debuggable,
    TaskResultStatus,
)
from jitguide.errors import ErrorCode, UserError, ERROR_MESSAGES


class TestDeviceInfo:
    def test_masked_udid_short(self):
        d = DeviceInfo(udid="short")
        assert d.masked_udid == "****"

    def test_masked_udid_long(self):
        d = DeviceInfo(udid="00001111-2222-3333-4444-55556666777788889990")
        masked = d.masked_udid
        assert masked.startswith("0000")
        assert masked.endswith("9990")
        assert "****" in masked
        assert len(masked) < len(d.udid)

    def test_to_dict(self):
        d = DeviceInfo(udid="test", name="iPhone", ios_version="17.0")
        result = d.to_dict()
        assert result["udid"] == "test"
        assert result["trust_state"] == "unknown"
        assert result["developer_mode"] == "unknown"


class TestAppInfo:
    def test_to_dict(self):
        a = AppInfo(bundle_id="com.test", debuggable=Debuggable.YES)
        result = a.to_dict()
        assert result["debuggable"] == "yes"


class TestTaskResult:
    def test_is_success(self):
        r = TaskResult(status=TaskResultStatus.SUCCESS)
        assert r.is_success is True

    def test_is_not_success(self):
        r = TaskResult(status=TaskResultStatus.FAIL)
        assert r.is_success is False

    def test_is_demo(self):
        r = TaskResult(is_demo=True)
        assert r.is_demo is True

    def test_to_dict(self):
        r = TaskResult(status=TaskResultStatus.FAIL, message="err")
        d = r.to_dict()
        assert d["status"] == "fail"
        assert d["message"] == "err"


class TestUserError:
    def test_from_code_known(self):
        err = UserError.from_code(ErrorCode.NO_DEVICE)
        assert err.code == ErrorCode.NO_DEVICE
        assert err.title != ""
        assert err.message != ""

    def test_from_code_unknown(self):
        err = UserError.from_code("totally_unknown_code")
        assert err.code == "totally_unknown_code"
        assert err.title == ERROR_MESSAGES[ErrorCode.UNKNOWN]["title"]

    def test_from_code_with_detail(self):
        err = UserError.from_code(ErrorCode.PAIR_FAILED, detail="timeout")
        assert "timeout" in err.remedy

    def test_all_error_codes_have_messages(self):
        for attr in dir(ErrorCode):
            if attr.startswith("_"):
                continue
            code = getattr(ErrorCode, attr)
            assert code in ERROR_MESSAGES, f"Missing message for {code}"

    def test_to_dict(self):
        err = UserError(code="test", title="T", message="M", remedy="R")
        d = err.to_dict()
        assert d["code"] == "test"
        assert d["title"] == "T"
