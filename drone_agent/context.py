"""Context memory: what the agent remembers *across* frames (this is what makes 'entered twice today' possible)."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Dict, List, Optional, Set, Tuple

from .config import Config
from .models import Detection


@dataclass
class Track:
    label: str
    display: str
    kind: str
    day: date
    first_seen: datetime
    last_seen: datetime
    visits: int = 1
    sightings: int = 1
    zones: Set[str] = field(default_factory=set)
    last_activity: str = "present"
    inside: bool = True          # False after an 'exit' until the next sighting


@dataclass
class Observation:
    """What the memory learned from one detection - consumed by the alert rules."""
    track: Track
    new_visit: bool
    dwell_s: float          # seconds this label has been continuously present in this zone


class ContextMemory:
    def __init__(self, config: Config):
        self.cfg = config
        self.tracks: Dict[Tuple[date, str], Track] = {}
        self._episodes: Dict[Tuple[date, str, str], Tuple[datetime, datetime]] = {}
        self.recent: List[str] = []          # rolling window of frame summaries (for LLM prompts)

    def observe(self, det: Detection) -> Observation:
        day = det.ts.date()
        key = (day, det.label)
        tr = self.tracks.get(key)
        new_visit = False
        if tr is None:
            tr = Track(det.label, det.display, det.kind, day, det.ts, det.ts, zones={det.zone},
                       last_activity=det.activity, inside=det.activity != "exit")
            self.tracks[key] = tr
            new_visit = True
        else:
            gap = (det.ts - tr.last_seen).total_seconds()
            # Visit state machine: a visit starts on an arrival ('enter') when the object was outside
            # (or silent for a long time = missed exit), or on any sighting after it had exited.
            if det.activity == "enter":
                new_visit = (not tr.inside) or gap > self.cfg.visit_gap_s
            elif det.activity != "exit":
                new_visit = not tr.inside
            if new_visit:
                tr.visits += 1
            tr.inside = det.activity != "exit"
            tr.last_seen = max(tr.last_seen, det.ts)
            tr.sightings += 1
            tr.zones.add(det.zone)
            tr.last_activity = det.activity
        # dwell episode per (label, zone)
        ekey = (day, det.label, det.zone)
        ep = self._episodes.get(ekey)
        if ep is None or (det.ts - ep[1]).total_seconds() > self.cfg.episode_gap_s:
            ep = (det.ts, det.ts)
        else:
            ep = (ep[0], det.ts)
        self._episodes[ekey] = ep
        return Observation(tr, new_visit, (ep[1] - ep[0]).total_seconds())

    def remember(self, line: str, keep: int = 50) -> None:
        self.recent.append(line)
        del self.recent[:-keep]

    def visits(self, label_query: str, day: Optional[date] = None) -> List[Track]:
        q = label_query.lower()
        return [t for (d, _), t in self.tracks.items()
                if (day is None or d == day) and (q in t.label or q == t.kind or q == t.label.split()[-1])]
