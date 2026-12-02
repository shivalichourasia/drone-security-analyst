"""Rule engine: Detection/Telemetry + context -> Alerts. Rules are small pure functions so they are easy to test."""
from __future__ import annotations

from typing import Callable, Dict, List, Optional, Tuple

from .config import Config
from .context import Observation
from .models import Alert, Detection, Frame, Severity

RECOMMENDATIONS = {
    "LOITERING": "Hold drone on target and stream live video; notify on-site security / owner to verify.",
    "AFTER_HOURS_PRESENCE": "Keep the drone tracking; verify identity against the expected-visitor list.",
    "UNKNOWN_VEHICLE_AFTER_HOURS": "Capture plate/close-up pass; compare with known-vehicle list; notify owner.",
    "RESTRICTED_ZONE": "Dispatch a guard to the restricted area and keep eyes on target.",
    "PERIMETER_BREACH": "Treat as intrusion: dispatch security / call police and keep recording.",
    "SUSPICIOUS_ITEM": "Escalate immediately; do not approach; contact security and emergency services.",
    "HAZARD": "Alert emergency services and the owner; keep distance and monitor spread.",
    "REPEAT_VISITOR": "Informational - confirm this recurring visitor is expected; add to known list if so.",
    "BATTERY_LOW": "Finish current task and return to dock to charge.",
    "BATTERY_CRITICAL": "Abort patrol and return to dock now.",
    "ALTITUDE_VIOLATION": "Descend to the configured patrol ceiling.",
    "GEOFENCE_BREACH": "Return to the property boundary; check navigation / GPS.",
}

RuleFn = Callable[[Detection, Observation, Config], Optional[Tuple[Severity, str, str]]]


def _at(det: Detection) -> str:
    return f"{det.zone}, {det.hhmm}"


def rule_loitering(det, obs, cfg):
    if det.kind != "person" or det.activity != "loiter":
        return None
    if cfg.is_night(det.ts):
        return Severity.HIGH, "LOITERING", f"Person loitering at {_at(det)}"
    if obs.dwell_s >= cfg.loiter_seconds:
        return Severity.MEDIUM, "LOITERING", f"Person loitering at {_at(det)} for {int(obs.dwell_s // 60)} min"
    return None


def rule_after_hours_presence(det, obs, cfg):
    if det.kind == "person" and det.activity != "loiter" and cfg.is_night(det.ts):
        return Severity.MEDIUM, "AFTER_HOURS_PRESENCE", f"Person detected after hours at {_at(det)}"
    return None


def rule_unknown_vehicle(det, obs, cfg):
    if det.kind == "vehicle" and cfg.is_night(det.ts) and det.label not in cfg.known_vehicles:
        return (Severity.HIGH, "UNKNOWN_VEHICLE_AFTER_HOURS",
                f"Unknown vehicle ({det.display}) at {_at(det)}")
    return None


def rule_restricted_zone(det, obs, cfg):
    if det.kind == "person" and det.zone in cfg.restricted_zones:
        sev = Severity.HIGH if cfg.is_night(det.ts) else Severity.MEDIUM
        return sev, "RESTRICTED_ZONE", f"Person in restricted zone '{det.zone}' at {det.hhmm}"
    return None


def rule_perimeter(det, obs, cfg):
    if det.kind == "person" and det.activity in {"climb", "tamper"}:
        verb = "climbing" if det.activity == "climb" else "tampering with"
        return Severity.CRITICAL, "PERIMETER_BREACH", f"Person {verb} {det.zone}, {det.hhmm} - possible intrusion"
    return None


def rule_suspicious_item(det, obs, cfg):
    if det.kind != "person":
        return None
    bad = [a for a in det.attributes if a in cfg.dangerous_items]
    tools = [a for a in det.attributes if a in cfg.tool_items]
    if bad:
        return Severity.CRITICAL, "SUSPICIOUS_ITEM", f"Person carrying {bad[0]} at {_at(det)}"
    if tools:
        return Severity.HIGH, "SUSPICIOUS_ITEM", f"Person with {tools[0]} at {_at(det)}"
    return None


def rule_hazard(det, obs, cfg):
    if det.kind == "hazard":
        return Severity.CRITICAL, "HAZARD", f"{det.display} detected at {_at(det)}"
    return None


def rule_repeat_visitor(det, obs, cfg):
    if det.kind == "vehicle" and obs.new_visit and obs.track.visits >= 2:
        return (Severity.INFO, "REPEAT_VISITOR",
                f"{obs.track.display} has entered {obs.track.visits} times today (latest {det.hhmm})")
    return None


DETECTION_RULES: List[RuleFn] = [rule_loitering, rule_after_hours_presence, rule_unknown_vehicle,
                                 rule_restricted_zone, rule_perimeter, rule_suspicious_item,
                                 rule_hazard, rule_repeat_visitor]


def telemetry_alerts(frame: Frame, cfg: Config) -> List[Alert]:
    t, out = frame.telemetry, []

    def mk(sev, rule, msg):
        out.append(Alert(frame.ts, sev, rule, msg, t.location, frame.frame_id, "drone",
                         RECOMMENDATIONS[rule]))

    if t.battery < cfg.battery_critical:
        mk(Severity.HIGH, "BATTERY_CRITICAL", f"Drone battery critical ({t.battery:.0f}%) at {frame.ts:%H:%M}")
    elif t.battery < cfg.battery_low:
        mk(Severity.MEDIUM, "BATTERY_LOW", f"Drone battery low ({t.battery:.0f}%) at {frame.ts:%H:%M}")
    if t.altitude > cfg.max_altitude:
        mk(Severity.MEDIUM, "ALTITUDE_VIOLATION",
           f"Drone altitude {t.altitude:.0f} m exceeds {cfg.max_altitude:.0f} m ceiling at {frame.ts:%H:%M}")
    x0, y0, x1, y1 = cfg.geofence
    if not (x0 <= t.x <= x1 and y0 <= t.y <= y1):
        mk(Severity.HIGH, "GEOFENCE_BREACH", f"Drone outside geofence at ({t.x:.0f},{t.y:.0f}), {frame.ts:%H:%M}")
    return out


class AlertEngine:
    """Applies rules and de-duplicates repeats within a cooldown window."""

    def __init__(self, config: Config):
        self.cfg = config
        self._last: Dict[Tuple[str, str, str], object] = {}

    def _cooldown_ok(self, a: Alert) -> bool:
        key = (a.rule, a.entity, a.zone)
        prev = self._last.get(key)
        if prev is not None and (a.ts - prev).total_seconds() < self.cfg.alert_cooldown_s:
            return False
        self._last[key] = a.ts
        return True

    def evaluate(self, frame: Frame, detections: List[Detection], observations: List[Observation]) -> List[Alert]:
        alerts: List[Alert] = telemetry_alerts(frame, self.cfg)
        for det, obs in zip(detections, observations):
            for rule in DETECTION_RULES:
                res = rule(det, obs, self.cfg)
                if res:
                    sev, name, msg = res
                    alerts.append(Alert(det.ts, sev, name, msg, det.zone, det.frame_id, det.label,
                                        RECOMMENDATIONS.get(name, "")))
        # the generic presence alert is redundant when a more specific rule already fired for the same target
        specific = {(a.entity, a.zone) for a in alerts
                    if a.rule in {"LOITERING", "PERIMETER_BREACH", "SUSPICIOUS_ITEM", "RESTRICTED_ZONE"}}
        alerts = [a for a in alerts if not (a.rule == "AFTER_HOURS_PRESENCE" and (a.entity, a.zone) in specific)]
        return [a for a in alerts if self._cooldown_ok(a)]
