"""Plain data models shared across the pipeline."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from enum import IntEnum
from typing import Any, Dict, Optional, Tuple


class Severity(IntEnum):
    INFO = 0
    MEDIUM = 1
    HIGH = 2
    CRITICAL = 3


@dataclass(frozen=True)
class Telemetry:
    location: str            # logical zone the drone camera is covering, e.g. "main gate"
    x: float = 0.0           # metres in property coordinates
    y: float = 0.0
    altitude: float = 0.0    # metres AGL
    battery: float = 100.0   # percent
    speed: float = 0.0       # m/s

    @staticmethod
    def from_dict(d: Dict[str, Any]) -> "Telemetry":
        if not isinstance(d, dict) or "location" not in d:
            raise ValueError("telemetry must be an object with a 'location'")
        try:
            return Telemetry(
                location=str(d["location"]).strip().lower(),
                x=float(d.get("x", 0.0)),
                y=float(d.get("y", 0.0)),
                altitude=float(d.get("altitude", 0.0)),
                battery=float(d.get("battery", 100.0)),
                speed=float(d.get("speed", 0.0)),
            )
        except (TypeError, ValueError) as exc:
            raise ValueError(f"bad telemetry values: {exc}") from exc


@dataclass(frozen=True)
class Frame:
    """One 'video frame': a timestamped text description (simulated VLM output) + telemetry."""
    frame_id: int
    ts: datetime
    description: str
    telemetry: Telemetry

    @staticmethod
    def from_dict(d: Dict[str, Any]) -> "Frame":
        try:
            ts = datetime.fromisoformat(str(d["timestamp"]))
            desc = str(d["description"]).strip()
            return Frame(int(d["frame_id"]), ts, desc, Telemetry.from_dict(d["telemetry"]))
        except KeyError as exc:
            raise ValueError(f"frame missing field {exc}") from exc
        except (TypeError, ValueError) as exc:
            raise ValueError(f"invalid frame: {exc}") from exc

    def to_dict(self) -> Dict[str, Any]:
        t = self.telemetry
        return {
            "frame_id": self.frame_id,
            "timestamp": self.ts.isoformat(),
            "description": self.description,
            "telemetry": {"location": t.location, "x": t.x, "y": t.y,
                          "altitude": t.altitude, "battery": t.battery, "speed": t.speed},
        }


@dataclass
class Detection:
    """A structured object/event extracted from a frame description."""
    frame_id: int
    ts: datetime
    kind: str                 # person | vehicle | animal | hazard
    label: str                # normalised identity key, e.g. "blue ford f150"
    display: str              # human readable, e.g. "Blue Ford F150"
    zone: str
    activity: str = "present"  # enter | exit | park | loiter | walk | run | climb | tamper | deliver | present
    subtype: str = ""         # truck, sedan, ...
    color: str = ""
    make: str = ""
    model: str = ""
    attributes: Tuple[str, ...] = ()

    @property
    def hhmm(self) -> str:
        return self.ts.strftime("%H:%M")


@dataclass
class Alert:
    ts: datetime
    severity: Severity
    rule: str
    message: str
    zone: str = ""
    frame_id: Optional[int] = None
    entity: str = ""
    recommendation: str = ""
    extra: Dict[str, Any] = field(default_factory=dict)

    @property
    def hhmm(self) -> str:
        return self.ts.strftime("%H:%M")

    def __str__(self) -> str:
        return f"[{self.severity.name}] {self.message} ({self.rule})"
