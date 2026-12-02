"""Tunable policy for one property. Everything the alert rules depend on lives here."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, time
from typing import FrozenSet, Tuple


@dataclass
class Config:
    night_start: time = time(22, 0)
    night_end: time = time(6, 0)
    loiter_seconds: int = 120          # dwell needed for a *daytime* loitering alert
    episode_gap_s: int = 300           # silence that ends a dwell episode
    visit_gap_s: int = 900             # silence that makes a vehicle's next sighting a new visit
    alert_cooldown_s: int = 600        # de-dup window per (rule, entity, zone)
    known_vehicles: FrozenSet[str] = frozenset({"blue ford f150"})
    restricted_zones: FrozenSet[str] = frozenset({"storage shed", "back door", "rooftop"})
    perimeter_zones: FrozenSet[str] = frozenset(
        {"north fence", "south fence", "east fence", "west fence", "back gate"})
    dangerous_items: FrozenSet[str] = frozenset({"weapon", "knife", "gun"})
    tool_items: FrozenSet[str] = frozenset({"crowbar", "bolt cutter", "ladder"})
    battery_low: float = 20.0
    battery_critical: float = 10.0
    max_altitude: float = 60.0
    geofence: Tuple[float, float, float, float] = (0.0, 0.0, 200.0, 200.0)  # xmin, ymin, xmax, ymax

    def is_night(self, ts: datetime) -> bool:
        t = ts.time()
        if self.night_start > self.night_end:          # window wraps midnight
            return t >= self.night_start or t < self.night_end
        return self.night_start <= t < self.night_end
