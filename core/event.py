from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum


class Severity(str, Enum):
    INFO = "info"
    WARNING = "warning"
    CRITICAL = "critical"


class AlarmState(str, Enum):
    TRIGGERED = "triggered"
    RECOVERED = "recovered"


@dataclass
class AlarmEvent:
    alarm_id: str
    description: str
    site_id: str
    site_name: str
    device: str
    address: int
    value: int | float
    severity: Severity
    state: AlarmState
    target_notifiers: list[str] = field(default_factory=list)
    triggered_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))

    @property
    def timestamp_iso(self) -> str:
        return self.triggered_at.isoformat()

    @property
    def device_tag(self) -> str:
        return f"{self.device}{self.address}"
