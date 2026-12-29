"""Domain models: Device, App, StepResult, CompatibilityMatrix."""
from __future__ import annotations

import enum
from dataclasses import dataclass, field, asdict
from typing import Optional, List, Dict, Any


class StepStatus(enum.Enum):
    PENDING = "pending"
    RUNNING = "running"
    OK = "ok"
    FAIL = "fail"
    SKIPPED = "skipped"
    NOT_SUPPORTED = "not_supported"


class DeveloperModeState(enum.Enum):
    ENABLED = "enabled"
    DISABLED = "disabled"
    UNKNOWN = "unknown"


class TrustState(enum.Enum):
    PAIRED = "paired"
    NOT_PAIRED = "not_paired"
    UNKNOWN = "unknown"


class Debuggable(enum.Enum):
    YES = "yes"
    NO = "no"
    UNKNOWN = "unknown"


class TaskResultStatus(enum.Enum):
    SUCCESS = "success"
    FAIL = "fail"
    UNSUPPORTED = "unsupported"
    TIMEOUT = "timeout"
    CANCELLED = "cancelled"


@dataclass
class DeviceInfo:
    udid: str = ""
    name: str = ""
    product_type: str = ""
    ios_version: str = ""
    trust_state: TrustState = TrustState.UNKNOWN
    developer_mode: DeveloperModeState = DeveloperModeState.UNKNOWN

    def to_dict(self) -> dict:
        d = asdict(self)
        d["trust_state"] = self.trust_state.value
        d["developer_mode"] = self.developer_mode.value
        return d

    @property
    def masked_udid(self) -> str:
        if len(self.udid) <= 8:
            return "****"
        return self.udid[:4] + "****" + self.udid[-4:]


@dataclass
class AppInfo:
    bundle_id: str = ""
    display_name: str = ""
    version: str = ""
    debuggable: Debuggable = Debuggable.UNKNOWN
    supports_jit: bool = False

    def to_dict(self) -> dict:
        d = asdict(self)
        d["debuggable"] = self.debuggable.value
        return d


@dataclass
class StepResult:
    step_id: int
    status: StepStatus = StepStatus.PENDING
    message: str = ""
    detail: Dict[str, Any] = field(default_factory=dict)
    timestamp: str = ""

    def to_dict(self) -> dict:
        d = asdict(self)
        d["status"] = self.status.value
        return d


@dataclass
class TaskResult:
    status: TaskResultStatus = TaskResultStatus.SUCCESS
    message: str = ""
    data: Dict[str, Any] = field(default_factory=dict)
    is_demo: bool = False

    def to_dict(self) -> dict:
        d = asdict(self)
        d["status"] = self.status.value
        return d

    @property
    def is_success(self) -> bool:
        return self.status == TaskResultStatus.SUCCESS
