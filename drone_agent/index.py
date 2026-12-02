"""Frame-by-frame index backed by SQLite (+FTS5 for text search).

Tables
  frames(frame_id PK, ts, epoch, tod, description, zone, x, y, altitude, battery, speed)
  detections(id, frame_id -> frames, ts, kind, label, display, subtype, color, make, model, activity, zone, attributes)
  alerts(id, frame_id, ts, severity, rule, message, zone, entity, recommendation)
  frames_fts(description)   -- FTS5, rowid = frame_id

Indexes on (epoch), (tod), (label), (kind), (zone) give O(log n) time / object / place lookups.
Storing the text description (and not pixels) is the 'frame as a document' idea: with a real VLM the
description (or an embedding of the image) is what you index; raw video stays in object storage.
"""
from __future__ import annotations

import sqlite3
from datetime import datetime
from typing import Iterable, List, Optional, Sequence

from .models import Alert, Detection, Frame, Severity

SCHEMA = """
CREATE TABLE IF NOT EXISTS frames(
  frame_id INTEGER PRIMARY KEY, ts TEXT NOT NULL, epoch REAL NOT NULL, tod TEXT NOT NULL,
  description TEXT NOT NULL, zone TEXT, x REAL, y REAL, altitude REAL, battery REAL, speed REAL);
CREATE TABLE IF NOT EXISTS detections(
  id INTEGER PRIMARY KEY AUTOINCREMENT, frame_id INTEGER NOT NULL REFERENCES frames(frame_id) ON DELETE CASCADE,
  ts TEXT, epoch REAL, tod TEXT, kind TEXT, label TEXT, display TEXT, subtype TEXT, color TEXT, make TEXT,
  model TEXT, activity TEXT, zone TEXT, attributes TEXT);
CREATE TABLE IF NOT EXISTS alerts(
  id INTEGER PRIMARY KEY AUTOINCREMENT, frame_id INTEGER, ts TEXT, epoch REAL, severity INTEGER, rule TEXT,
  message TEXT, zone TEXT, entity TEXT, recommendation TEXT);
CREATE INDEX IF NOT EXISTS ix_frames_epoch ON frames(epoch);
CREATE INDEX IF NOT EXISTS ix_frames_tod ON frames(tod);
CREATE INDEX IF NOT EXISTS ix_det_label ON detections(label);
CREATE INDEX IF NOT EXISTS ix_det_kind ON detections(kind);
CREATE INDEX IF NOT EXISTS ix_det_zone ON detections(zone);
CREATE INDEX IF NOT EXISTS ix_det_epoch ON detections(epoch);
CREATE INDEX IF NOT EXISTS ix_alert_epoch ON alerts(epoch);
"""

_ALIASES = {
    "people": "person", "persons": "person", "men": "person", "women": "person", "man": "person",
    "woman": "person", "intruder": "person", "intruders": "person", "stranger": "person",
    "individual": "person", "pedestrian": "person", "worker": "person", "courier": "person",
    "pickup": "truck", "lorry": "truck", "jeep": "suv", "bike": "motorcycle", "hatchback": "car",
    "flames": "fire", "vehicles": "vehicle",
}


def _norm_obj(q: str) -> str:
    """'Trucks' -> 'truck', 'pickup' -> 'truck', 'people'/'intruder' -> 'person'."""
    q = q.strip().lower()
    if q in _ALIASES:
        return _ALIASES[q]
    q = q[:-1] if q.endswith("s") and not q.endswith("ss") and len(q) > 3 else q
    return _ALIASES.get(q, q)


def _tod(ts: datetime) -> str:
    return ts.strftime("%H:%M:%S")


class FrameIndex:
    def __init__(self, path: str = ":memory:"):
        self.db = sqlite3.connect(path)
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA foreign_keys=ON")
        self.db.executescript(SCHEMA)
        try:
            self.db.execute("CREATE VIRTUAL TABLE IF NOT EXISTS frames_fts USING fts5(description)")
            self.fts = True
        except sqlite3.OperationalError:            # SQLite built without FTS5 -> LIKE fallback
            self.fts = False

    # ----------------------------------------------------------------- writes
    def add(self, frame: Frame, detections: Sequence[Detection], alerts: Sequence[Alert] = (), commit: bool = True) -> None:
        t = frame.telemetry
        self.db.execute("DELETE FROM detections WHERE frame_id=?", (frame.frame_id,))   # idempotent re-ingest
        self.db.execute("DELETE FROM alerts WHERE frame_id=?", (frame.frame_id,))
        self.db.execute(
            "INSERT OR REPLACE INTO frames VALUES(?,?,?,?,?,?,?,?,?,?,?)",
            (frame.frame_id, frame.ts.isoformat(), frame.ts.timestamp(), _tod(frame.ts), frame.description,
             t.location, t.x, t.y, t.altitude, t.battery, t.speed))
        if self.fts:
            self.db.execute("DELETE FROM frames_fts WHERE rowid=?", (frame.frame_id,))
            self.db.execute("INSERT INTO frames_fts(rowid, description) VALUES(?,?)", (frame.frame_id, frame.description))
        self.db.executemany(
            "INSERT INTO detections(frame_id,ts,epoch,tod,kind,label,display,subtype,color,make,model,activity,zone,attributes)"
            " VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            [(d.frame_id, d.ts.isoformat(), d.ts.timestamp(), _tod(d.ts), d.kind, d.label, d.display, d.subtype,
              d.color, d.make, d.model, d.activity, d.zone, ",".join(d.attributes)) for d in detections])
        self.db.executemany(
            "INSERT INTO alerts(frame_id,ts,epoch,severity,rule,message,zone,entity,recommendation) VALUES(?,?,?,?,?,?,?,?,?)",
            [(a.frame_id, a.ts.isoformat(), a.ts.timestamp(), int(a.severity), a.rule, a.message, a.zone,
              a.entity, a.recommendation) for a in alerts])
        if commit:
            self.db.commit()

    def commit(self) -> None:
        self.db.commit()

    # ----------------------------------------------------------------- reads
    def get_frame(self, frame_id: int) -> Optional[sqlite3.Row]:
        return self.db.execute("SELECT * FROM frames WHERE frame_id=?", (frame_id,)).fetchone()

    def frames(self, start: Optional[datetime] = None, end: Optional[datetime] = None,
               tod_from: Optional[str] = None, tod_to: Optional[str] = None, zone: Optional[str] = None,
               limit: int = 1000) -> List[sqlite3.Row]:
        """Query by absolute datetime range and/or time-of-day window ('HH:MM'; window may wrap midnight)."""
        sql, args = "SELECT * FROM frames WHERE 1=1", []
        if start:
            sql += " AND epoch>=?"; args.append(start.timestamp())
        if end:
            sql += " AND epoch<=?"; args.append(end.timestamp())
        if tod_from and tod_to:
            f, t = tod_from + ":00", tod_to + ":59"
            sql += " AND (tod>=? AND tod<=?)" if f <= t else " AND (tod>=? OR tod<=?)"
            args += [f, t]
        if zone:
            sql += " AND zone=?"; args.append(zone.lower())
        sql += " ORDER BY epoch LIMIT ?"; args.append(limit)
        return self.db.execute(sql, args).fetchall()

    def detections(self, obj: Optional[str] = None, zone: Optional[str] = None, activity: Optional[str] = None,
                   start: Optional[datetime] = None, end: Optional[datetime] = None,
                   tod_from: Optional[str] = None, tod_to: Optional[str] = None, limit: int = 1000) -> List[sqlite3.Row]:
        sql, args = "SELECT * FROM detections WHERE 1=1", []
        if obj:
            o = _norm_obj(obj)
            sql += " AND (kind=? OR subtype=? OR make=? OR model=? OR label LIKE ?)"
            args += [o, o, o, o, f"%{o}%"]
        if zone:
            sql += " AND zone=?"; args.append(zone.lower())
        if activity:
            sql += " AND activity=?"; args.append(activity)
        if start:
            sql += " AND epoch>=?"; args.append(start.timestamp())
        if end:
            sql += " AND epoch<=?"; args.append(end.timestamp())
        if tod_from and tod_to:
            f, t = tod_from + ":00", tod_to + ":59"
            sql += " AND (tod>=? AND tod<=?)" if f <= t else " AND (tod>=? OR tod<=?)"
            args += [f, t]
        sql += " ORDER BY epoch, id LIMIT ?"; args.append(limit)
        return self.db.execute(sql, args).fetchall()

    def search_text(self, query: str, limit: int = 10) -> List[sqlite3.Row]:
        words = [w for w in "".join(c if c.isalnum() else " " for c in query.lower()).split() if w]
        if not words:
            return []
        if self.fts:
            q = " AND ".join(f'"{w}"*' for w in words)
            return self.db.execute(
                "SELECT f.* FROM frames_fts JOIN frames f ON f.frame_id=frames_fts.rowid "
                "WHERE frames_fts MATCH ? ORDER BY f.epoch LIMIT ?", (q, limit)).fetchall()
        like = " AND ".join("lower(description) LIKE ?" for _ in words)
        return self.db.execute(f"SELECT * FROM frames WHERE {like} ORDER BY epoch LIMIT ?",
                               [f"%{w}%" for w in words] + [limit]).fetchall()

    def alerts(self, min_severity: Severity = Severity.INFO) -> List[sqlite3.Row]:
        return self.db.execute("SELECT * FROM alerts WHERE severity>=? ORDER BY epoch, id",
                               (int(min_severity),)).fetchall()

    def distinct_objects(self) -> List[sqlite3.Row]:
        return self.db.execute(
            "SELECT kind, label, display, COUNT(*) AS n, MIN(ts) AS first_seen, MAX(ts) AS last_seen "
            "FROM detections GROUP BY kind, label ORDER BY kind, n DESC").fetchall()

    def count_frames(self) -> int:
        return self.db.execute("SELECT COUNT(*) FROM frames").fetchone()[0]

    def all_frames(self) -> List[sqlite3.Row]:
        return self.db.execute("SELECT * FROM frames ORDER BY epoch").fetchall()
