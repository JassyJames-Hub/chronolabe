"""Layer 1: turn 5-second samples into app sessions, using ActivityWatch's merging rules."""
import os
import re
import sqlite3
import sys
from datetime import datetime, timezone
from urllib.parse import unquote, urlsplit

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "vendor"))
from aw_core.models import Event  # noqa: E402
from aw_transform.flood import flood  # noqa: E402
from aw_transform.heartbeats import heartbeat_merge  # noqa: E402

AWAY = "(away)"
AWAY_AFTER = 180  # seconds without input, ActivityWatch's default
PULSE = 15  # a longer gap means the tracker was not running (sleep, quit)


_NOISE = re.compile(r"^(?:[\u2800-\u28ff\u2731-\u273f*●○◐◑◒◓]\s+|\(\d+\+?\)\s*)+")  # spinners and unread counts


def opened(s):
    """What was open, cut down to what is worth keeping: an address loses everything after ? and #, where secrets hide."""
    url = path = ""
    try:
        d = urlsplit(s.get("document") or "")
        if d.scheme in ("http", "https") and d.hostname:
            url = d.hostname + d.path
        elif d.scheme == "file":
            path = unquote(d.path)
    except ValueError:
        pass  # not a real address
    return dict(app=s["app"], title=_NOISE.sub("", s["title"]).strip()[:300], url=url[:500], file=path)


def _dt(t):
    return datetime.fromtimestamp(t, timezone.utc)


def connect(path):
    db = sqlite3.connect(path, timeout=10)
    db.execute("PRAGMA journal_mode=WAL")
    db.execute("CREATE TABLE IF NOT EXISTS activity(id INTEGER PRIMARY KEY, start REAL, end REAL, app TEXT)")
    db.execute("CREATE INDEX IF NOT EXISTS activity_end ON activity(end)")
    db.execute("CREATE TABLE IF NOT EXISTS ai_cache(path TEXT PRIMARY KEY, stamp TEXT, turns TEXT)")
    db.execute("CREATE TABLE IF NOT EXISTS label(turn TEXT PRIMARY KEY, area TEXT)")
    db.execute("CREATE TABLE IF NOT EXISTS app_category(app TEXT PRIMARY KEY, category TEXT)")
    db.execute("CREATE TABLE IF NOT EXISTS detail(id INTEGER PRIMARY KEY, start REAL, end REAL, "
               "app TEXT, title TEXT, url TEXT, file TEXT)")
    db.execute("CREATE INDEX IF NOT EXISTS detail_end ON detail(end)")
    db.commit()
    os.chmod(path, 0o600)
    return db


class Recorder:
    def __init__(self, db):
        self.db, self.last, self.open = db, None, None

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
        self._detail(s, away)
        self.db.commit()

    def _detail(self, s, away):
        if away or not s.get("title"):
            self.open = None
            return
        beat = Event(timestamp=_dt(s["t"]), duration=0, data=opened(s))
        merged = heartbeat_merge(self.open, beat, PULSE) if self.open else None
        if merged:
            self.db.execute("UPDATE detail SET end=? WHERE id=?", (s["t"], merged.id))
        else:
            d = beat.data
            beat.id = self.db.execute("INSERT INTO detail(start,end,app,title,url,file) VALUES(?,?,?,?,?,?)",
                                      (s["t"], s["t"], d["app"], d["title"], d["url"], d["file"])).lastrowid
            self.open = beat


def sessions(db, start, end):
    rows = db.execute("SELECT start,end,app FROM activity WHERE end>? AND start<? ORDER BY start", (start, end))
    return [(a, b, d["app"]) for a, b, d in _smooth([(a, b, {"app": app}) for a, b, app in rows], start, end)]


def details(db, start, end):
    rows = db.execute("SELECT start,end,app,title,url,file FROM detail WHERE end>? AND start<? ORDER BY start", (start, end))
    return _smooth([(r[0], r[1], dict(zip(("app", "title", "url", "file"), r[2:]))) for r in rows], start, end)


def _smooth(rows, start, end):
    events = flood([Event(timestamp=_dt(a), duration=b - a, data=d) for a, b, d in rows], PULSE)
    out = []
    for e in events:
        a = max(start, e.timestamp.timestamp())
        b = min(end, e.timestamp.timestamp() + e.duration.total_seconds())
        if b > a:
            out.append((a, b, e.data))
    return out
