"""Notice which project files really changed, and match each change to the AI task running then.

Only names and change times are read; no file is ever opened.
"""
import collections
import os
import time

from ai_logs import ROOTS, area

SKIP = {"node_modules", "dist", "build", "out", "coverage", "venv", "target", "vendor"}  # made by tools, not by hand
KINDS = set("ts tsx js jsx mts mjs py sql css scss html svg vue svelte swift go rs rb php java kt "
            "md mdx txt docx json yaml yml toml sh".split())
BULK = 30  # this many files in one second is a checkout or a copy, not work
SLACK = 5  # seconds: logs and disk do not agree to the moment


def prepare(db):
    db.execute("CREATE TABLE IF NOT EXISTS file_state(path TEXT PRIMARY KEY, mtime REAL)")
    db.execute("CREATE TABLE IF NOT EXISTS file_change(t REAL, project TEXT, path TEXT, PRIMARY KEY(path,t))")
    db.execute("CREATE INDEX IF NOT EXISTS file_change_t ON file_change(t)")
    db.execute("CREATE TABLE IF NOT EXISTS scan(id INTEGER PRIMARY KEY CHECK(id=1), first REAL, last REAL)")
    db.commit()


def walk(roots):
    todo = [(None, r) for r in roots]
    while todo:
        project, folder = todo.pop()
        try:
            entries = list(os.scandir(folder))
        except OSError:
            continue  # removed or not readable: look again next time
        for e in entries:
            try:
                if e.name.startswith("."):  # also keeps .env files out
                    continue
                if e.is_dir(follow_symlinks=False):
                    if e.name not in SKIP:
                        todo.append((project or e.name, e.path))
                elif project and e.is_file(follow_symlinks=False) and e.name.rsplit(".", 1)[-1].lower() in KINDS:
                    yield project, e.path, e.stat(follow_symlinks=False).st_mtime
            except OSError:
                continue


def scan(db, roots=ROOTS):
    for r in roots:
        os.listdir(r)  # a folder we may not read must be an error, not "nothing changed"
    now = time.time()
    row = db.execute("SELECT last FROM scan").fetchone()
    known = dict(db.execute("SELECT path,mtime FROM file_state"))
    new = [(p, path, m) for p, path, m in walk(roots) if known.get(path) != m]
    burst = collections.Counter((p, int(m)) for p, _, m in new)
    for project, path, m in new:
        db.execute("REPLACE INTO file_state VALUES(?,?)", (path, m))
        # A file that appears with an old date was copied or restored: that date says nothing about work.
        if burst[project, int(m)] < BULK and m <= now + SLACK and (not row or m >= row[0] - SLACK):
            db.execute("INSERT OR IGNORE INTO file_change VALUES(?,?,?)", (m, project, path))
    db.execute("INSERT INTO scan VALUES(1,?,?) ON CONFLICT(id) DO UPDATE SET last=excluded.last", (now, now))
    db.commit()


def changes(db, since):
    """(changes, first): since `first`, a file change should have been seen if there was one."""
    rows = db.execute("SELECT t,project,path FROM file_change WHERE t>=? ORDER BY t", (since,)).fetchall()
    first = db.execute("SELECT first FROM scan").fetchone()
    return rows, first[0] if first else float("inf")


def match(turns, rows, first):
    """Replace guesses with files seen changing on disk. Changes that fit several tasks are left out."""
    seen = collections.defaultdict(dict)
    for t, project, path in rows:
        fits = [k for k in turns if project in k["all_projects"]
                and k["start"] - SLACK <= t <= k["work"][-1][1] + SLACK]
        named = [k for k in fits if os.path.basename(path) in k["names"]]
        fits = named or fits
        if len(fits) == 1:
            seen[fits[0]["key"]][path] = area(path)
    for k in turns:
        disk = {p: a for p, a in seen[k["key"]].items() if os.path.basename(p) not in k["edited_names"]}
        if k["evidence"] != "edited" and not disk:
            if k["evidence"] == "guessed" and k["start"] >= first:
                k["evidence"], k["areas"] = "none", {}  # we were watching, and no project file changed
            continue
        areas = collections.Counter(k["areas"] if k["evidence"] == "edited" else {})
        areas.update(disk.values())
        k["evidence"], k["areas"] = "edited", dict(areas)
    return turns
