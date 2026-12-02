"""SecurityAnalystAgent: wires perception -> context -> alerts -> index and answers questions."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date
from typing import Dict, Iterable, List, Optional, Tuple

from .alerts import AlertEngine
from .config import Config
from .context import ContextMemory
from .extractor import (ANIMAL_WORDS, HAZARD_WORDS, MAKES, MODEL_KIND, PERSON_WORDS, VEHICLE_WORDS, ZONES,
                        ZONE_ALIASES, Extractor, RuleBasedExtractor)
from .index import FrameIndex
from .llm import LLM
from .models import Alert, Detection, Frame, Severity
from .semantic import SemanticIndex

VERBS = {"enter": "entered", "exit": "exited", "park": "parked", "loiter": "loitering", "walk": "walking",
         "run": "running", "climb": "climbing", "tamper": "tampering", "deliver": "delivering",
         "present": "spotted"}

TIME_WINDOWS = {"night": ("22:00", "05:59"), "midnight": ("00:00", "01:00"), "morning": ("06:00", "11:59"),
                "afternoon": ("12:00", "17:59"), "evening": ("18:00", "21:59"), "overnight": ("22:00", "05:59")}


@dataclass
class FrameResult:
    frame: Frame
    detections: List[Detection]
    alerts: List[Alert]
    log: List[str]


@dataclass
class Answer:
    text: str
    intent: str
    frame_ids: List[int] = field(default_factory=list)


class SecurityAnalystAgent:
    def __init__(self, config: Optional[Config] = None, db_path: str = ":memory:",
                 extractor: Optional[Extractor] = None, llm: Optional[LLM] = None):
        self.cfg = config or Config()
        self.extractor = extractor or RuleBasedExtractor()
        self.context = ContextMemory(self.cfg)
        self.engine = AlertEngine(self.cfg)
        self.index = FrameIndex(db_path)
        self.semantic = SemanticIndex()
        self.llm = llm
        self.errors: List[str] = []
        self.results: List[FrameResult] = []

    # ------------------------------------------------------------- ingestion pipeline
    def process_frame(self, frame: Frame, commit: bool = True) -> FrameResult:
        dets = self.extractor.extract(frame)
        obs = [self.context.observe(d) for d in dets]
        alerts = self.engine.evaluate(frame, dets, obs)
        self.index.add(frame, dets, alerts, commit=commit)
        self.semantic.add(frame.frame_id, frame.description)
        log = [f"{d.display} {VERBS.get(d.activity, d.activity)} at {d.zone}, {d.hhmm}." for d in dets]
        if not log:
            log = [f"No activity at {frame.telemetry.location}, {frame.ts:%H:%M}."]
        self.context.remember(f"{frame.ts:%H:%M} {frame.telemetry.location}: {frame.description}")
        res = FrameResult(frame, dets, alerts, log)
        self.results.append(res)
        return res

    def ingest(self, frames: Iterable[Frame | dict], skip_invalid: bool = True) -> List[FrameResult]:
        """Frames may be Frame objects or raw dicts (validated). Bad records are logged, not fatal."""
        out: List[FrameResult] = []
        for raw in frames:
            try:
                frame = raw if isinstance(raw, Frame) else Frame.from_dict(raw)
            except ValueError as exc:
                if not skip_invalid:
                    raise
                self.errors.append(str(exc))
                continue
            out.append(self.process_frame(frame, commit=False))
        self.index.commit()
        return out

    # ------------------------------------------------------------- summaries
    def all_alerts(self, min_severity: Severity = Severity.INFO):
        return self.index.alerts(min_severity)

    def summary_one_line(self) -> str:
        n = self.index.count_frames()
        if n == 0:
            return "No frames have been analysed yet."
        rows = self.index.all_frames()
        day = rows[0]["ts"][:10]
        people = len(self.index.detections(obj="person"))
        vehicles = {r["label"] for r in self.index.detections(obj="vehicle")}
        al = self.all_alerts()
        crit = sum(1 for a in al if a["severity"] == Severity.CRITICAL)
        high = sum(1 for a in al if a["severity"] == Severity.HIGH)
        notable = [a for a in al if a["severity"] >= Severity.HIGH]
        top = max(notable, key=lambda a: (a["severity"], -a["epoch"]), default=None)
        s = (f"On {day} the drone analysed {n} frames: {people} person sightings and {len(vehicles)} distinct "
             f"vehicle(s); {len(al)} alert(s) raised ({crit} critical, {high} high)")
        return s + (f"; most serious: {top['message']}." if top else ".")

    def report(self) -> str:
        lines = ["SECURITY REPORT", "=" * 60, self.summary_one_line(), "", "Alerts (most recent last):"]
        for a in self.all_alerts():
            lines.append(f"  {a['ts'][11:16]}  {Severity(a['severity']).name:<8} {a['message']}")
        lines += ["", "Tracked objects:"]
        for r in self.index.distinct_objects():
            lines.append(f"  {r['display']:<22} {r['kind']:<8} seen {r['n']}x  ({r['first_seen'][11:16]}-{r['last_seen'][11:16]})")
        return "\n".join(lines)

    # ------------------------------------------------------------- Q&A
    @staticmethod
    def _parse_time(q: str) -> Optional[Tuple[str, str, str]]:
        m = re.search(r"between\s+(\d{1,2}):(\d{2})\s*(?:and|to|-)\s*(\d{1,2}):(\d{2})", q)
        if m:
            a, b, c, d = m.groups()
            return f"{int(a):02d}:{b}", f"{int(c):02d}:{d}", f"between {int(a):02d}:{b} and {int(c):02d}:{d}"
        m = re.search(r"\bat\s+(\d{1,2}):(\d{2})\b", q)
        if m:
            h, mi = m.groups()
            return f"{int(h):02d}:{mi}", f"{int(h):02d}:{mi}", f"at {int(h):02d}:{mi}"
        if "after midnight" in q:
            return "00:00", "06:00", "after midnight"
        for word, (a, b) in TIME_WINDOWS.items():
            if re.search(rf"\b{word}\b", q):
                return a, b, f"during the {word}"
        return None

    def _parse_zone(self, q: str) -> Optional[str]:
        for z in sorted(ZONES, key=len, reverse=True):
            if re.search(rf"\b{re.escape(z)}\b", q):
                return ZONE_ALIASES.get(z, z)
        return None

    def _parse_object(self, q: str) -> Optional[str]:
        qn = q.replace("-", "")
        labels = sorted((r["label"] for r in self.index.distinct_objects()), key=len, reverse=True)
        for lab in labels:
            if lab in qn:
                return lab
        words = re.findall(r"[a-z0-9]+", qn)
        known = VEHICLE_WORDS | PERSON_WORDS | ANIMAL_WORDS | HAZARD_WORDS | MAKES | set(MODEL_KIND) | {"vehicles"}
        for w in words:
            if w in known or (w.endswith("s") and w[:-1] in known):
                return w
        return None

    def _fmt_detections(self, rows) -> Tuple[str, List[int]]:
        lines, ids = [], []
        for r in rows:
            verb = VERBS.get(r["activity"], r["activity"])
            extra = f" [{r['attributes']}]" if r["attributes"] else ""
            lines.append(f"- {r['display']} {verb} at {r['zone']}, {r['ts'][11:16]}{extra} (frame {r['frame_id']})")
            ids.append(r["frame_id"])
        return "\n".join(lines), ids

    def ask(self, question: str) -> Answer:
        q = question.lower().strip()
        if self.index.count_frames() == 0:
            return Answer("I have not analysed any frames yet.", "empty")
        tw, zone, obj = self._parse_time(q), self._parse_zone(q), self._parse_object(q)
        kw = lambda *ws: any(w in q for w in ws)

        if kw("recommend", "what should", "next step", "what action", "advice"):
            al = [a for a in self.all_alerts() if a["severity"] >= Severity.MEDIUM]
            if not al:
                return Answer("No actionable alerts - continue routine patrols.", "recommend")
            seen, lines = set(), []
            for a in sorted(al, key=lambda a: (-a["severity"], a["epoch"])):
                if a["rule"] in seen:
                    continue
                seen.add(a["rule"])
                lines.append(f"- [{Severity(a['severity']).name}] {a['message']}\n    -> {a['recommendation']}")
            return Answer("\n".join(lines), "recommend", [a["frame_id"] for a in al if a["frame_id"]])

        if kw("how many times", "how often", "how many visits") and obj:
            tracks = self.context.visits(obj.rstrip("s") if obj.endswith("s") and obj != "bus" else obj)
            if not tracks:
                return Answer(f"I have no record of '{obj}'.", "count")
            parts = [f"{t.display}: {t.visits} visit(s), {t.sightings} sighting(s), first {t.first_seen:%H:%M}, "
                     f"last {t.last_seen:%H:%M}" for t in tracks]
            return Answer("\n".join(parts), "count")

        if kw("alert", "suspicious", "incident", "threat", "security issue", "critical", "dangerous"):
            al = self.all_alerts()
            if tw:
                al = [a for a in al if (tw[0] <= a["ts"][11:16] <= tw[1]) or
                      (tw[0] > tw[1] and (a["ts"][11:16] >= tw[0] or a["ts"][11:16] <= tw[1]))]
            if zone:
                al = [a for a in al if a["zone"] == zone]
            if not al:
                return Answer("No alerts match that filter.", "alerts")
            return Answer("\n".join(f"- {a['ts'][11:16]} [{Severity(a['severity']).name}] {a['message']}" for a in al),
                          "alerts", [a["frame_id"] for a in al if a["frame_id"]])

        if kw("what objects", "which objects", "list objects", "objects were", "what did you see",
              "what was seen", "who was seen", "what vehicles", "what people") and not (tw or zone):
            rows = self.index.distinct_objects()
            return Answer("\n".join(f"- {r['display']} ({r['kind']}): {r['n']} sighting(s), "
                                    f"{r['first_seen'][11:16]}-{r['last_seen'][11:16]}" for r in rows), "objects")

        if kw("summar", "overview", "recap", "what happened today") and not (tw or zone or obj):
            return Answer(self.summary_one_line(), "summary")

        if obj or zone or tw:
            rows = self.index.detections(obj=obj, zone=zone, tod_from=tw[0] if tw else None,
                                         tod_to=tw[1] if tw else None)
            desc = " ".join(x for x in [obj and f"'{obj}'", zone and f"at {zone}", tw and tw[2]] if x)
            if not rows:
                return Answer(f"No events found matching {desc}.", "events")
            text, ids = self._fmt_detections(rows)
            return Answer(f"{len(rows)} event(s) matching {desc}:\n{text}", "events", ids)

        hits = self.semantic.search(question, k=5)
        if self.llm:
            ctx = "\n".join(f"{self.index.get_frame(f)['ts'][11:16]} {self.index.get_frame(f)['description']}" for f, _ in hits)
            reply = self.llm.complete(
                "You are a drone security analyst. Answer only from the provided frame log; say if unknown.",
                f"Frame log:\n{ctx}\n\nRecent context:\n" + "\n".join(self.context.recent[-10:]) + f"\n\nQuestion: {question}")
            return Answer(reply, "llm", [f for f, _ in hits])
        if not hits:
            return Answer("I couldn't find anything relevant in the indexed frames.", "search")
        lines = [f"- {self.index.get_frame(f)['ts'][11:16]} @ {self.index.get_frame(f)['zone']}: "
                 f"{self.index.get_frame(f)['description']} (score {s:.2f})" for f, s in hits]
        return Answer("Closest frames:\n" + "\n".join(lines), "search", [f for f, _ in hits])
