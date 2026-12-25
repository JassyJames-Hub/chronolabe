"""Layer 2 and 3: read when local AI tools worked, on which project, on what kind of files.

Reads the logs Claude Code and Codex already keep on this Mac. Message text is never stored:
only times, session titles, project folder names and counts per type of file.
"""
import collections
import glob
import json
import os
import re
from datetime import datetime

HOME = os.path.expanduser("~")
ROOTS = []  # folders that hold one project per subfolder; filled by set_roots
LONG_PAUSE = 600  # a longer silent gap may be a sleeping Mac or an unanswered prompt: not counted as work
CODEX_YOU = {None, "composer", "edit_user_message", "queue", "resume_interrupted_task"}
VERSION = 3  # raise when the reading rules change, so cached logs are read again
AREAS = ["Backend", "UI", "UX", "Tests", "Docs", "Other"]

_ROOT_RE = re.compile("(?!)")  # matches nothing until there are folders
_FILE_RE = re.compile(r"[\w@~()./\[\]-]+\.(?:tsx?|jsx?|mts|mjs|py|sql|css|scss|html|svg|vue|svelte|swift|go|rs|rb|"
                      r"php|java|kt|md|mdx|txt|docx|json|ya?ml|toml|sh)\b")
_WRITE_RE = re.compile(r"sed -i|cat\s*>|>\s*[\w./$~\"'-]+\.\w+|\btee |write_text|writeFile|open\([^)]*['\"][wa]|"
                       r"apply_patch|\*\*\* (?:Update|Add) File")


def set_roots(folders):
    global _ROOT_RE
    ROOTS[:] = folders
    names = [re.escape(n) for r in ROOTS for n in {r, r.replace(HOME, "~", 1)}]
    _ROOT_RE = re.compile("(?:%s)/([\\w.-]+)" % "|".join(names)) if names else re.compile("(?!)")


def area(path):
    p = path.lower()
    if re.search(r"[._](test|spec)\.|(^|/)(tests?|__tests__)/|(^|/)test_", p):
        return "Tests"
    if re.search(r"\.(md|mdx|txt|docx)$", p):
        return "Docs"
    if re.search(r"\.(css|scss|html|svg|vue|svelte|tsx|jsx)$|/components/", p):
        return "UI"
    if re.search(r"\.(sql|py|go|rs|rb|php|java|kt|sh|ts|mts|mjs|js)$", p):
        return "Backend"
    return "Other"


def _turn(key, trigger, start):
    return dict(key=key, trigger=trigger, start=start, work=[], waiting=0, uncertain=0,
                projects=collections.Counter(), edited=collections.Counter(), guessed=collections.Counter(),
                names=set(), edited_names=set())


def _projects(turn, text):
    for name in _ROOT_RE.findall(text):
        if any(os.path.isdir(os.path.join(r, name)) for r in ROOTS):
            turn["projects"][name] += 1


def _command(turn, command):
    if _WRITE_RE.search(command):
        for f in set(_FILE_RE.findall(command)):
            turn["guessed"][area(f)] += 1
            turn["names"].add(os.path.basename(f))


def _edit(turn, path):
    turn["edited"][area(path)] += 1
    turn["edited_names"].add(os.path.basename(path))


def _ts(d):
    return datetime.fromisoformat(d["timestamp"].replace("Z", "+00:00")).timestamp()


def _rows(path):
    with open(path, errors="ignore") as fh:
        for line in fh:
            try:
                d = json.loads(line)
            except ValueError:
                continue  # a line still being written
            if isinstance(d, dict):
                yield d


def _finish(tool, title, turns):
    total = collections.Counter()
    for t in turns:
        total.update(t["projects"])
    main = total.most_common(1)[0][0] if total else None
    for t in turns:
        own = t["projects"].most_common(1)
        t.update(tool=tool, title=title, project=own[0][0] if own else main, project_guess=not own and bool(main))
        t["evidence"] = "edited" if t["edited"] else "guessed" if t["guessed"] else "none"
        t["areas"] = dict(t["edited"] or t["guessed"])
        t["all_projects"] = sorted(t["projects"]) or [main]
        t["names"], t["edited_names"] = sorted(t["names"] | t["edited_names"]), sorted(t["edited_names"])
        for k in ("projects", "edited", "guessed"):
            del t[k]
    return [t for t in turns if t["work"]]


def read_claude(path):
    helper = "/subagents/" in path
    rows, title = [], None
    for d in _rows(path):
        title = d.get("customTitle") or d.get("aiTitle") or title
        if d.get("type") in ("user", "assistant") and d.get("timestamp"):
            rows.append((_ts(d), d))
    if helper:
        parent = path.split("/subagents/")[0] + ".jsonl"
        title = next((d["customTitle"] for d in _rows(parent) if d.get("customTitle")), None) \
            if os.path.exists(parent) else None
    rows.sort(key=lambda r: r[0])
    turns, cur, prev, asks, seen = [], None, None, set(), set()
    for t, d in rows:
        if d["uuid"] in seen:
            continue
        seen.add(d["uuid"])
        content = d["message"].get("content")
        blocks = content if isinstance(content, list) else []
        results = [b for b in blocks if b.get("type") == "tool_result"]
        prompt = d["type"] == "user" and not results
        if prompt and cur and (d.get("isMeta") or d.get("isCompactSummary") or helper):
            prev = t
            continue
        if prompt or cur is None:
            origin = d.get("origin") if isinstance(d.get("origin"), dict) else {}
            trigger = "helper" if helper else "you" if "human" in (origin.get("kind"), d.get("turnOrigin")) else \
                "schedule" if origin.get("subkind") == "scheduled-trigger" else "automatic"
            cur = _turn(d["uuid"], trigger, t)
            _projects(cur, (d.get("cwd") or "") + "/")
            turns.append(cur)
            prev = t
        gap = t - prev
        if any(b.get("tool_use_id") in asks for b in results):
            cur["waiting"] += gap
        elif gap > LONG_PAUSE:
            cur["uncertain"] += gap
        elif gap > 0:
            if cur["work"] and cur["work"][-1][1] == prev:
                cur["work"][-1][1] = t
            else:
                cur["work"].append([prev, t])
        prev = t
        for b in blocks:
            if b.get("type") != "tool_use":
                continue
            args = b.get("input") or {}
            _projects(cur, json.dumps(args))
            if b["name"] == "AskUserQuestion":
                asks.add(b["id"])
            elif b["name"] in ("Edit", "Write", "NotebookEdit"):
                _edit(cur, args.get("file_path") or args.get("notebook_path") or "")
            elif b["name"] == "Bash":
                _command(cur, args.get("command") or "")
    return _finish("Claude Code", title, turns)


def _codex_titles():
    p = os.path.join(HOME, ".codex", "session_index.jsonl")
    return {d.get("id"): d.get("thread_name") for d in _rows(p)} if os.path.exists(p) else {}


def read_codex(path):
    turns, open_turns, title = [], {}, None
    for d in _rows(path):
        p = d.get("payload") or {}
        kind = p.get("type")
        if d.get("type") == "session_meta":
            if p.get("thread_source") == "guardian_review":
                return []  # Codex checking its own commands, not work on your project
            title = _codex_titles().get(p.get("id"))
        elif kind == "task_started":
            trigger = (p.get("turn_attribution") or {}).get("turn_trigger")
            cur = _turn(p["turn_id"], "you" if trigger in CODEX_YOU else "automatic", p["started_at"])
            open_turns[p["turn_id"]] = cur
            turns.append(cur)
        elif kind in ("task_complete", "turn_aborted") and p.get("turn_id") in open_turns:
            cur = open_turns[p["turn_id"]]
            cur["end"] = p.get("completed_at")
        elif kind == "item_completed" and p.get("turn_id") in open_turns:
            cur, item = open_turns[p["turn_id"]], p["item"]
            cur["seen"] = p["completed_at_ms"] / 1000
            if item["type"] == "FileChange":
                for f in item.get("changes") or {}:
                    _edit(cur, f)
                    _projects(cur, f)
            elif item["type"] == "CommandExecution":
                command = " ".join(map(str, item.get("command") or []))
                _projects(cur, command + " " + (item.get("cwd") or "") + "/")
                _command(cur, command)
    for t in turns:
        end = t.pop("end", None) or t.get("seen")
        t.pop("seen", None)
        if end and end > t["start"]:
            t["work"].append([t["start"], end])
    return _finish("Codex", title, turns)


def load(db, since):
    """All AI turns with work after `since`. Unchanged log files come from the cache."""
    best = {}
    for pattern, reader in ((HOME + "/.claude/projects/**/*.jsonl", read_claude),
                            (HOME + "/.codex/sessions/**/*.jsonl", read_codex)):
        for path in glob.glob(pattern, recursive=True):
            st = os.stat(path)
            if st.st_mtime < since:
                continue
            stamp = "%s:%s:%s:%s" % (VERSION, st.st_mtime_ns, st.st_size, "|".join(ROOTS))
            row = db.execute("SELECT stamp,turns FROM ai_cache WHERE path=?", (path,)).fetchone()
            if row and row[0] == stamp:
                turns = json.loads(row[1])
            else:
                turns = reader(path)
                db.execute("REPLACE INTO ai_cache VALUES(?,?,?)", (path, stamp, json.dumps(turns)))
                db.commit()
            for t in turns:  # a resumed session copies old turns into a new file: keep the fullest copy
                old = best.get(t["key"])
                if not old or t["work"][-1][1] > old["work"][-1][1]:
                    best[t["key"]] = t
    return [t for t in best.values() if t["work"][-1][1] > since]
