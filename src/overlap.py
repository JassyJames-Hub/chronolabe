"""Put the two clocks side by side: you (layer 1) and your AI tools (layers 2 and 3)."""
import collections

from activity import AWAY
from categories import ai_site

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


def without(x, y):
    """The parts of x that are not in y; both sorted and without overlaps."""
    out = []
    for a, b in x:
        for c, d in y:
            if d > a and c < b:
                if c > a:
                    out.append([a, c])
                a = max(a, d)
        if b > a:
            out.append([a, b])
    return out


def length(spans):
    return sum(b - a for a, b in spans)


def clocks(sessions, turns):
    """When you were active, and when any AI worked."""
    return union([a, b] for a, b, app in sessions if app != AWAY), union(s for t in turns for s in t["work"])


def site(url):
    host = url.split("/")[0]
    return host[4:] if host.startswith("www.") else host


def records(sessions, details, turns, start, end):
    """Every single record, newest first: your apps with what was open in them, and each AI turn."""
    rows, known, active = [], collections.defaultdict(list), clocks(sessions, [])[0]
    for a, b, d in details:
        for x, y in both([[a, b]], active):
            known[d["app"]].append([x, y])
            rows.append(dict(start=x, seconds=y - x, who="you", name=d["app"], what=d["title"], where=d["url"] or d["file"]))
    known = {app: union(s) for app, s in known.items()}
    for a, b, app in sessions:
        for x, y in without([[a, b]], known.get(app, [])):
            rows.append(dict(start=x, seconds=y - x, who="away" if app == AWAY else "you", name="Away" if app == AWAY else app, what="", where=""))
    for t in turns:
        work = both(union(t["work"]), [[start, end]])
        if work:
            rows.append(dict(start=work[0][0], seconds=length(work), who="ai", name=t["tool"], what=t["title"] or "Untitled", where=t["project"] or ""))
    return sorted((r for r in rows if r["seconds"] >= 1), key=lambda r: -r["start"])


def opened(details, active):
    """Websites with their pages, and apps with their windows or files, counted only while you were active."""
    sites, apps = {}, {}
    for a, b, d in details:
        if d["url"]:
            group, key = sites.setdefault(site(d["url"]), {}), d["url"]
        else:
            group, key = apps.setdefault(d["app"], {}), d["file"] or d["title"]
        one = group.setdefault(key, dict(name=d["file"].rsplit("/", 1)[-1] or d["title"], where=d["url"] or d["file"], spans=[]))
        one["spans"].append([a, b])

    def rank(groups):
        out = []
        for name, items in groups.items():
            for i in items.values():
                i["seconds"] = length(both(union(i.pop("spans")), active))
            rows = sorted(items.values(), key=lambda i: -i["seconds"])
            out.append(dict(name=name, seconds=sum(i["seconds"] for i in rows), count=len(rows), items=rows[:10]))
        return sorted((g for g in out if g["seconds"] >= 1), key=lambda g: -g["seconds"])[:20]
    return dict(sites=rank(sites), windows=rank(apps))


def report(sessions, turns, labels, start, end, details=()):
    apps = collections.defaultdict(list)
    for a, b, app in sessions:
        apps[app].append([a, b])
    away_s = length(apps.pop(AWAY, []))
    ai_sites = collections.defaultdict(list)
    for a, b, d in details:
        name = ai_site(site(d["url"]))
        if name:  # time on chatgpt.com is time with an AI tool, not just "a browser"
            ai_sites[name] += both([[a, b]], union(apps.get(d["app"], [])))
    seen = union(s for spans in ai_sites.values() for s in spans)
    apps = dict({app: without(union(s), seen) for app, s in apps.items()}, **{n: union(s) for n, s in ai_sites.items()})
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
        start=start, end=end, apps=sorted((dict(name=app, seconds=length(s), spans=[[round(a), round(b)] for a, b in union(s)])
                     for app, s in apps.items() if s), key=lambda a: -a["seconds"]), active=length(active), away=away_s,
        ai=dict(summed=summed, clock=length(clock), together=alongside, elsewhere=elsewhere,
                away=length(both(clock, away)), untracked=length(clock) - length(both(clock, tracked)),
                waiting=waiting, uncertain=uncertain, triggers=triggers.most_common(),
                tools={t: length(union(s)) for t, s in per_tool.items()}),
        rows=dict(you=active, ai=clock, together=together),
        ai_sites=sorted(((n, length(union(s))) for n, s in ai_sites.items() if s), key=lambda s: -s[1]),
        projects=sorted(projects.items(), key=lambda p: -p[1]["seconds"]))
