"""Put the two clocks side by side: you (layer 1) and your AI tools (layers 2 and 3)."""
import collections

from activity import AWAY

BUILD_APPS = {"Terminal", "iTerm2", "Warp", "Ghostty", "Code", "Visual Studio Code", "Cursor", "Windsurf", "Zed", "Xcode"}
TOOL_APPS = {"Claude Code": {"Claude"} | BUILD_APPS, "Codex": {"ChatGPT", "Codex"} | BUILD_APPS}


def union(spans):
    out = []
    for a, b in sorted(spans):
        if out and a <= out[-1][1]:
            out[-1][1] = max(out[-1][1], b)
        elif b > a:
            out.append([a, b])
    return out


def both(x, y):
    out, i, j = [], 0, 0
    while i < len(x) and j < len(y):
        a, b = max(x[i][0], y[j][0]), min(x[i][1], y[j][1])
        if b > a:
            out.append([a, b])
        if x[i][1] < y[j][1]:
            i += 1
        else:
            j += 1
    return out


def length(spans):
    return sum(b - a for a, b in spans)


def report(sessions, turns, labels, start, end):
    apps = collections.Counter()
    for a, b, app in sessions:
        apps[app] += b - a
    away_s = apps.pop(AWAY, 0)
    active = union([a, b] for a, b, app in sessions if app != AWAY)
    away = union([a, b] for a, b, app in sessions if app == AWAY)
    beside = {tool: union([a, b] for a, b, app in sessions if app in names) for tool, names in TOOL_APPS.items()}

    per_tool, triggers, tasks, together = collections.defaultdict(list), collections.Counter(), {}, []
    summed = waiting = uncertain = 0
    for t in turns:
        work = both(t["work"], [[start, end]])
        secs = length(work)
        if not secs:
            continue
        summed += secs
        waiting += t["waiting"]
        uncertain += t["uncertain"]
        triggers[t["trigger"]] += secs
        per_tool[t["tool"]] += work
        key = "%s|%s|%s" % (t["tool"], t["project"], t["title"])
        k = tasks.setdefault(key, dict(key=key, tool=t["tool"], title=t["title"] or "Untitled", project=t["project"],
                                       seconds=0, work=[], areas=collections.Counter(), edited=0, guessed=0,
                                       unknown=0, project_guess=0, label=labels.get(key)))
        k["seconds"] += secs
        k["work"] += work
        k["project_guess"] += secs if t["project_guess"] else 0
        files = sum(t["areas"].values())
        for name, n in t["areas"].items():  # time is shared out by number of file changes: a rough split
            k["areas"][name] += secs * n / files
        k[{"edited": "edited", "guessed": "guessed", "none": "unknown"}[t["evidence"]]] += secs

    for tool, spans in per_tool.items():
        together += both(union(spans), beside[tool])
    clock = union(s for spans in per_tool.values() for s in spans)
    together = union(together)
    tracked = union(active + away)
    alongside, elsewhere = length(together), length(both(clock, active)) - length(together)

    projects = {}
    for k in tasks.values():
        spans = union(k.pop("work"))
        k["together"] = length(both(spans, beside[k["tool"]]))
        k["spans"] = [[round(a), round(b)] for a, b in spans]
        p = projects.setdefault(k["project"] or "No project found", dict(seconds=0, tasks=[]))
        p["seconds"] += k["seconds"]
        p["tasks"].append(k)
    for p in projects.values():
        p["tasks"].sort(key=lambda k: -k["seconds"])
    return dict(
        start=start, end=end, apps=apps.most_common(), active=length(active), away=away_s,
        ai=dict(summed=summed, clock=length(clock), together=alongside, elsewhere=elsewhere,
                away=length(both(clock, away)), untracked=length(clock) - length(both(clock, tracked)),
                waiting=waiting, uncertain=uncertain, triggers=triggers.most_common(),
                tools={t: length(union(s)) for t, s in per_tool.items()}),
        rows=dict(you=active, ai=clock, together=together),
        projects=sorted(projects.items(), key=lambda p: -p[1]["seconds"]))
