"""Diagnostic logging with sensitive data redaction.

Field name normalization: strip underscores, hyphens, lowercase before comparison.
Protects: pair records, keys, certificates, UDIDs (modern 8hex-16hex and legacy 40hex),
PEM blocks, bytes values, nested structures.
"""
from __future__ import annotations

import json
import logging
import re
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Any, Dict, Optional

LOG_MAX_BYTES = 2 * 1024 * 1024
LOG_BACKUPS = 3

# Only match the field name. Free-form values may include spaces or broken quotes.
_FIELD = re.compile(r"""(?<![\w-])([\w-]+)["']?\s*[:=]\s*""")

# Patterns to redact from log strings
REDACT_PATTERNS = [
    # Modern UDID: 8hex-16hex (e.g. 00008110-0011223344556677)
    (re.compile(r'\b([0-9a-fA-F]{8})-([0-9a-fA-F]{16})\b'), r'\1-****REDACTED****'),
    # Legacy UDID: 40 hex chars
    (re.compile(r'\b[0-9a-fA-F]{40}\b'), '***UDID_REDACTED***'),
    # PEM blocks
    (re.compile(r'-----BEGIN [A-Z ]+-----[\s\S]*?-----END [A-Z ]+-----'),
     '***PEM_REDACTED***'),
    # Long hex strings that might be keys (64+ chars)
    (re.compile(r'\b[0-9a-fA-F]{64,}\b'), '***HEX_REDACTED***'),
]

# Sensitive field names for dict key matching (after normalization)
SENSITIVE_FIELD_NAMES_NORMALIZED = {
    "pairrecord", "keyblob", "rootprivatekey", "hostprivatekey",
    "devicecertificate", "hostcertificate", "hostid", "systembuid",
    "escrowbag", "wifipassword", "password", "secret", "token",
    "apikey", "privatekey", "certificate", "udid", "serial",
    "passwd", "serialnumber", "rootcertificate", "authorization",
}


def _normalize_field_name(name: str) -> str:
    """Normalize a field name for comparison: remove _, -, lowercase."""
    return name.lower().replace("_", "").replace("-", "")


def _is_sensitive_field(name: str) -> bool:
    """Check if a field name refers to sensitive data."""
    if not isinstance(name, str):
        return False
    normalized = _normalize_field_name(name)
    return normalized in SENSITIVE_FIELD_NAMES_NORMALIZED or normalized.endswith(
        ("token", "secret", "password", "passwd", "apikey")
    )


def redact_string(text: str, _depth: int = 0) -> str:
    """Preserve structured JSON, including escaped and nested sensitive values."""
    if text.lstrip().startswith(("{", "[")):
        try:
            data = json.loads(text)
        except ValueError:
            pass  # A plain log message or truncated JSON.
        except RecursionError:
            return "***DEPTH_LIMIT***"
        else:
            return json.dumps(redact_dict(data, _depth + 1), ensure_ascii=False)

    result = text
    for pattern, replacement in REDACT_PATTERNS:
        result = pattern.sub(replacement, result)
    for match in _FIELD.finditer(result):
        if _is_sensitive_field(match[1]):
            # There is no reliable delimiter for free-form credentials.
            return result[:match.end()] + "***REDACTED***"
    return result


def redact_dict(data: Any, _depth: int = 0) -> Any:
    """Recursively redact sensitive fields in a dict/list structure.

    Handles: dicts, lists, strings, bytes, and depth-limited recursion.
    At max depth, sensitive-looking values are still redacted, not returned raw.
    """
    if _depth > 20:
        return "***DEPTH_LIMIT***"

    if isinstance(data, dict):
        return {
            k: "***REDACTED***" if _is_sensitive_field(k) else redact_dict(v, _depth + 1)
            for k, v in data.items()
        }
    if isinstance(data, (list, tuple)):
        return [redact_dict(item, _depth + 1) for item in data]
    if isinstance(data, (bytes, bytearray, memoryview)):
        return "***BYTES_REDACTED***"
    if isinstance(data, str):
        return redact_string(data, _depth)
    return data


class DiagnosticLogger:
    """Logging with built-in redaction for diagnostic output."""

    def __init__(self, name: str = "jitguide", log_file: Optional[Path] = None):
        self._logger = logging.getLogger(name)
        self._logger.setLevel(logging.DEBUG)
        self._log_file = log_file

        if not self._logger.handlers:
            ch = logging.StreamHandler()
            ch.setLevel(logging.INFO)
            ch.setFormatter(logging.Formatter(
                "%(asctime)s [%(levelname)s] %(name)s: %(message)s",
                datefmt="%H:%M:%S",
            ))
            self._logger.addHandler(ch)

        if log_file:
            log_file = Path(log_file).resolve()
            if any(isinstance(handler, logging.FileHandler)
                   and Path(handler.baseFilename) == log_file
                   for handler in self._logger.handlers):
                return
            log_file.parent.mkdir(parents=True, exist_ok=True)
            fh = RotatingFileHandler(log_file, maxBytes=LOG_MAX_BYTES,
                                     backupCount=LOG_BACKUPS, encoding="utf-8")
            fh.setLevel(logging.DEBUG)
            fh.setFormatter(logging.Formatter(
                "%(asctime)s [%(levelname)s] %(name)s: %(message)s",
            ))
            self._logger.addHandler(fh)

    def debug(self, msg: str, **kwargs: Any) -> None:
        safe = redact_dict({"msg": msg, **kwargs}) if kwargs else redact_string(msg)
        self._logger.debug(str(safe))

    def info(self, msg: str, **kwargs: Any) -> None:
        safe = redact_dict({"msg": msg, **kwargs}) if kwargs else redact_string(msg)
        self._logger.info(str(safe))

    def warning(self, msg: str, **kwargs: Any) -> None:
        safe = redact_dict({"msg": msg, **kwargs}) if kwargs else redact_string(msg)
        self._logger.warning(str(safe))

    def error(self, msg: str, **kwargs: Any) -> None:
        safe = redact_dict({"msg": msg, **kwargs}) if kwargs else redact_string(msg)
        self._logger.error(str(safe))

    def export_diagnostics(self, session_data: Dict[str, Any]) -> str:
        """Export redacted diagnostic data as JSON string."""
        redacted = redact_dict(session_data)
        return json.dumps(redacted, ensure_ascii=False, indent=2, default=str)
