"""Layer 1: turn 5-second samples into app sessions, using ActivityWatch's merging rules."""
import os
import sqlite3
import sys
from datetime import datetime, timezone

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "vendor"))
from aw_core.models import Event  # noqa: E402
from aw_transform.flood import flood  # noqa: E402
from aw_transform.heartbeats import heartbeat_merge  # noqa: E402

AWAY = "(away)"
AWAY_AFTER = 180  # seconds without input, ActivityWatch's default
PULSE = 15  # a longer gap means the tracker was not running (sleep, quit)


def _dt(t):
    return datetime.fromtimestamp(t, timezone.utc)


def connect(path):
    db = sqlite3.connect(path, timeout=10)
    db.execute("PRAGMA journal_mode=WAL")
    db.execute("CREATE TABLE IF NOT EXISTS activity(id INTEGER PRIMARY KEY, start REAL, end REAL, app TEXT)")
    db.execute("CREATE INDEX IF NOT EXISTS activity_end ON activity(end)")
    db.execute("CREATE TABLE IF NOT EXISTS ai_cache(path TEXT PRIMARY KEY, stamp TEXT, turns TEXT)")
    db.execute("CREATE TABLE IF NOT EXISTS label(turn TEXT PRIMARY KEY, area TEXT)")
    db.commit()
    os.chmod(path, 0o600)
    return db


class Recorder:
    def __init__(self, db):
        self.db, self.last = db, None

    def add(self, s):
        away = s["locked"] or s["idle"] >= AWAY_AFTER
        start = s["t"]
        if away and self.last and self.last.data["app"] != AWAY and not s["locked"]:
            # Away began at the last input, not when we noticed: hand that time back.
            start = max(s["t"] - s["idle"], self.last.timestamp.timestamp())
            prev_end = self.last.timestamp.timestamp() + self.last.duration.total_seconds()
            if s["t"] - prev_end > PULSE:
                start = s["t"]  # tracker was asleep in between; claim nothing for the gap
            else:
                self.db.execute("UPDATE activity SET end=? WHERE id=?", (start, self.last.id))
        beat = Event(timestamp=_dt(start), duration=s["t"] - start, data={"app": AWAY if away else s["app"]})
        merged = heartbeat_merge(self.last, beat, PULSE) if self.last else None
        if merged:
            self.db.execute("UPDATE activity SET end=? WHERE id=?",
                            (merged.timestamp.timestamp() + merged.duration.total_seconds(), merged.id))
        else:
            beat.id = self.db.execute("INSERT INTO activity(start,end,app) VALUES(?,?,?)",
                                      (start, s["t"], beat.data["app"])).lastrowid
            self.last = beat
        self.db.commit()


def sessions(db, start, end):
    rows = db.execute("SELECT start,end,app FROM activity WHERE end>? AND start<? ORDER BY start", (start, end))
    events = flood([Event(timestamp=_dt(a), duration=b - a, data={"app": app}) for a, b, app in rows], PULSE)
    out = []
    for e in events:
        a = max(start, e.timestamp.timestamp())
        b = min(end, e.timestamp.timestamp() + e.duration.total_seconds())
        if b > a:
            out.append((a, b, e.data["app"]))
    return out
