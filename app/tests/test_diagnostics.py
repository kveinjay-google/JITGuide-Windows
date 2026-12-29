"""Tests for diagnostics redaction."""
import json
import logging
from logging.handlers import RotatingFileHandler

import pytest
from jitguide.diagnostics import (
    redact_string, redact_dict, DiagnosticLogger,
    _is_sensitive_field, _normalize_field_name,
)


class TestFieldNormalization:
    def test_underscore_removed(self):
        assert _normalize_field_name("root_private_key") == "rootprivatekey"

    def test_hyphen_removed(self):
        assert _normalize_field_name("host-id") == "hostid"

    def test_case_insensitive(self):
        assert _normalize_field_name("RootPrivateKey") == "rootprivatekey"

    def test_combined(self):
        assert _normalize_field_name("Pair-Record_V2") == "pairrecordv2"


class TestSensitiveFieldDetection:
    def test_root_private_key(self):
        assert _is_sensitive_field("RootPrivateKey") is True

    def test_host_private_key(self):
        assert _is_sensitive_field("HostPrivateKey") is True

    def test_api_key(self):
        assert _is_sensitive_field("api_key") is True

    def test_pair_record(self):
        assert _is_sensitive_field("pair_record") is True

    def test_host_id(self):
        assert _is_sensitive_field("HostID") is True

    def test_system_buid(self):
        assert _is_sensitive_field("SystemBUID") is True

    def test_escrow_bag(self):
        assert _is_sensitive_field("EscrowBag") is True

    def test_safe_field(self):
        assert _is_sensitive_field("device_name") is False

    def test_udid_field(self):
        assert _is_sensitive_field("UDID") is True


class TestRedactString:
    def test_pair_record_redacted(self):
        text = 'PairRecord: "abc123secret"'
        result = redact_string(text)
        assert "abc123secret" not in result
        assert "***REDACTED***" in result

    def test_root_private_key_redacted(self):
        text = 'RootPrivateKey: "SECRET_ROOT"'
        result = redact_string(text)
        assert "SECRET_ROOT" not in result

    def test_modern_udid_masked(self):
        text = "device 00008110-0011223344556677 failed"
        result = redact_string(text)
        assert "00008110-0011223344556677" not in result

    def test_legacy_udid_masked(self):
        text = "old udid: " + "a" * 40
        result = redact_string(text)
        assert "a" * 40 not in result

    def test_pem_block_redacted(self):
        text = "-----BEGIN RSA PRIVATE KEY-----\nAAAA\n-----END RSA PRIVATE KEY-----"
        result = redact_string(text)
        assert "AAAA" not in result
        assert "PEM_REDACTED" in result

    def test_password_redacted(self):
        text = "password=supersecret"
        result = redact_string(text)
        assert "supersecret" not in result
        assert "***REDACTED***" in result

    @pytest.mark.parametrize("text", [
        "PairRecord=do-not-print",
        "host-ID: do-not-print",
        "request failed: access_token='abc do-not-print'",
        'message: {"WiFiPassword": "abc do-not-print',
        "Authorization: Bearer do-not-print",
    ])
    def test_free_text_credentials(self, text):
        assert "do-not-print" not in redact_string(text)

    def test_nested_json_preserves_safe_values(self):
        text = json.dumps([{
            "details": {"API-key": 'abc"do-not-print', "passwd": "do-not-print"},
            "PairRecord": {"other": "do-not-print"},
            "message": json.dumps({"token": "do-not-print", "code": 42}),
            "status": "成功",
        }])
        result = redact_string(text)
        assert "do-not-print" not in result
        entry = json.loads(result)[0]
        assert entry["PairRecord"] == "***REDACTED***"
        assert json.loads(entry["message"])["code"] == 42
        assert entry["status"] == "成功"

    def test_long_hex_redacted(self):
        text = "key=" + "a" * 64
        result = redact_string(text)
        assert "aaaa" not in result
        assert "HEX_REDACTED" in result

    def test_normal_text_unchanged(self):
        text = "Hello, this is normal text"
        assert redact_string(text) == text


class TestRedactDict:
    def test_sensitive_field_redacted(self):
        data = {"RootPrivateKey": "secret_value", "name": "test"}
        result = redact_dict(data)
        assert result["RootPrivateKey"] == "***REDACTED***"
        assert result["name"] == "test"

    def test_nested_redaction(self):
        data = {"outer": {"password": "hidden", "safe": "ok"}}
        result = redact_dict(data)
        assert result["outer"]["password"] == "***REDACTED***"
        assert result["outer"]["safe"] == "ok"

    def test_list_redaction(self):
        data = [{"token": "secret"}, {"safe": "value"}]
        result = redact_dict(data)
        assert result[0]["token"] == "***REDACTED***"
        assert result[1]["safe"] == "value"

    def test_bytes_redacted(self):
        data = {"cert": b"\x00\x01\x02"}
        result = redact_dict(data)
        assert result["cert"] == "***BYTES_REDACTED***"

    def test_mixed_containers_and_numeric_keys(self):
        data = {1: (bytearray(b"hidden"), memoryview(b"hidden"), {"passwd": "hidden"})}
        result = redact_dict(data)
        assert "hidden" not in json.dumps(result)
        assert result[1][2]["passwd"] == "***REDACTED***"
        assert data[1][2]["passwd"] == "hidden"

    def test_depth_limit_no_raw_sensitive(self):
        data = {"level": 0}
        current = data
        for i in range(25):
            current["child"] = {"level": i + 1, "password": "secret"}
            current = current["child"]
        result = redact_dict(data)
        # At depth limit, sensitive values should NOT be returned raw
        result_str = str(result)
        assert "secret" not in result_str
        assert "***DEPTH_LIMIT***" in result_str

    def test_non_dict_passthrough(self):
        assert redact_dict(42) == 42
        assert redact_dict("plain") == "plain"

    def test_certificate_field_redacted(self):
        data = {"pair_record": {"certificate": "SECRET_CERT"}}
        result = redact_dict(data)
        assert result["pair_record"] == "***REDACTED***"


class TestDiagnosticLogger:
    def test_reuse_and_rotate_log(self, tmp_path, monkeypatch):
        monkeypatch.setattr("jitguide.diagnostics.LOG_MAX_BYTES", 256)
        monkeypatch.setattr("jitguide.diagnostics.LOG_BACKUPS", 2)
        path = tmp_path / "logs" / "app.log"
        name = "test.diagnostics.rotation"
        logger = logging.getLogger(name)
        try:
            first = DiagnosticLogger(name, path)
            second = DiagnosticLogger(name, path)
            assert sum(isinstance(h, RotatingFileHandler) for h in logger.handlers) == 1
            first.debug("unique entry")
            assert path.read_text(encoding="utf-8").count("unique entry") == 1
            for i in range(12):
                second.debug(f"event {i}", token="do-not-print")
            assert "event 11" in path.read_text(encoding="utf-8")
            files = list(path.parent.glob("app.log*"))
            assert len(files) == 3
            assert all("do-not-print" not in p.read_text(encoding="utf-8") for p in files)
        finally:
            for handler in logger.handlers[:]:
                logger.removeHandler(handler)
                handler.close()

    def test_export_diagnostics(self):
        logger = DiagnosticLogger("test")
        data = {"RootPrivateKey": "secret", "device": "iPhone"}
        exported = logger.export_diagnostics(data)
        assert "secret" not in exported
        assert "iPhone" in exported
