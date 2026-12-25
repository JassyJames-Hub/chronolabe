"""Run: python3 tests/test_chronolabe.py"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
import activity
import ai_logs
import categories
import files
import login
import overlap


def sample(t, app, idle=0, locked=False):
    return dict(t=t, app=app, idle=idle, locked=locked)


class Activity(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.db = activity.connect(os.path.join(self.dir.name, "t.db"))
        self.rec = activity.Recorder(self.db)

    def tearDown(self):
        self.db.close()
        self.dir.cleanup()

    def totals(self, end=10**6):
        out = {}
        for a, b, app in activity.sessions(self.db, 0, end):
            out[app] = out.get(app, 0) + b - a
        return out

    def test_switching_apps_fills_the_short_gap(self):
        for t in range(1000, 1061, 5):
            self.rec.add(sample(t, "Claude" if t < 1030 else "Safari"))
        got = self.totals()
        self.assertAlmostEqual(sum(got.values()), 60, 3)
        self.assertAlmostEqual(got["Claude"], 27.5, 3)

    def test_away_starts_at_last_input(self):
        for t in range(1000, 1401, 5):
            self.rec.add(sample(t, "Claude", idle=max(0, t - 1100)))
        got = self.totals()
        self.assertAlmostEqual(got["Claude"], 100, 3)
        self.assertAlmostEqual(got[activity.AWAY], 300, 3)

    def test_sleep_is_not_counted(self):
        for t in (1000, 1005, 9000, 9005):
            self.rec.add(sample(t, "Claude"))
        self.assertAlmostEqual(self.totals()["Claude"], 10, 3)

    def test_sleep_then_idle_claims_nothing_for_the_gap(self):
        self.rec.add(sample(1000, "Claude"))
        self.rec.add(sample(1005, "Claude"))
        self.rec.add(sample(9000, "Claude", idle=7995))
        self.rec.add(sample(9005, "Claude", idle=8000))
        got = self.totals()
        self.assertAlmostEqual(got["Claude"], 5, 3)
        self.assertAlmostEqual(got[activity.AWAY], 5, 3)


    def test_titles_sites_and_files(self):
        def at(t, app, title, document="", idle=0):
            self.rec.add(dict(sample(t, app, idle), title=title, document=document))
        for t in range(1000, 1101, 5):
            at(t, "Google Chrome", "(%d) A chat" % t, "https://me:pw@www.chatgpt.com/c/1?token=secret#x")
        for t in range(1105, 1201, 5):
            at(t, "Cursor", "a b.py", "file:///code/a%20b.py")
        self.rec.add(sample(1205, "Safari"))  # a window we may not know: only the app
        for t in range(1210, 1500, 5):
            at(t, "Notes", "List", idle=t - 1210)  # you left at 1210
        got = overlap.opened(activity.details(self.db, 0, 2000), overlap.clocks(activity.sessions(self.db, 0, 2000), [])[0])
        self.assertEqual([(g["name"], g["items"][0]["name"], g["items"][0]["where"]) for g in got["sites"]],
                         [("chatgpt.com", "A chat", "www.chatgpt.com/c/1")])
        self.assertEqual([(g["name"], g["items"][0]["name"]) for g in got["windows"]], [("Cursor", "a b.py"), ("Notes", "List")])
        self.assertLess(got["windows"][1]["seconds"], activity.PULSE)  # not the minutes you were away
        self.assertAlmostEqual(got["sites"][0]["seconds"], 102.5, 3)
        self.assertNotIn("secret", str(self.db.execute("SELECT * FROM detail").fetchall()))

    def test_the_watcher_only_reads(self):
        with open(os.path.join(os.path.dirname(ai_logs.__file__), "watch.swift")) as f:
            code = f.read()
        for word in ("SetAttributeValue", "PerformAction", "CGEventPost", ".post(", "AppleScript", "SBApplication", "URLSession"):
            self.assertNotIn(word, code)


    def test_ai_websites_and_single_records(self):
        for t in range(1000, 1301, 5):
            url = "https://chatgpt.com/c/1" if t < 1100 else "https://notchatgpt.com/" if t < 1200 else ""
            self.rec.add(dict(sample(t, "Google Chrome"), title="Page" if url else "", document=url))
        seen, opened = activity.sessions(self.db, 0, 2000), activity.details(self.db, 0, 2000)
        turn = dict(key="k", tool="Codex", title="Fix it", project="shop", project_guess=False, trigger="you", waiting=0,
                    uncertain=0, work=[[1050, 1060], [1090, 1100]], evidence="none", areas={})
        r = overlap.report(seen, [turn], {}, 0, 2000, opened)
        self.assertEqual([(n, round(s)) for n, s in r["ai_sites"]], [("chatgpt.com", 98)])
        self.assertAlmostEqual(sum(a["seconds"] for a in r["apps"]), 300, 3)  # moved, not counted twice
        self.assertEqual(categories.of("chatgpt.com", {}), "AI tools")
        rows = overlap.records(seen, opened, [turn], 0, 2000)
        self.assertAlmostEqual(sum(x["seconds"] for x in rows if x["who"] == "you"), 300, 3)
        self.assertEqual([(x["name"], x["what"], x["seconds"]) for x in rows if x["who"] == "ai"], [("Codex", "Fix it", 20)])

    @unittest.skipUnless(shutil.which("swiftc"), "needs Apple's command line tools")
    def test_private_windows_are_not_kept(self):
        binary = os.path.join(self.dir.name, "watch")
        subprocess.run(["swiftc", os.path.join(os.path.dirname(ai_logs.__file__), "watch.swift"), "-o", binary], check=True)
        titles = ["A - B - Google Chrome", "A - Google Chrome \u2013 Work", "A - Google Chrome - Work", "A - Google Chrome (Incognito)",
                  "A - Google Chrome (anonym)", "A - Google Chrome - Work (Incognito)", "A - Google Chrome \u2013 (x)", "A", ""]
        got = subprocess.run([binary, "--check"] + titles, check=True, stdout=subprocess.PIPE, universal_newlines=True).stdout
        self.assertEqual(got.splitlines(), ["A - B", "A", "A"] + ["(not kept)"] * 6)


class Logs(unittest.TestCase):
    def test_areas(self):
        for path, want in {"app/api/route.ts": "Backend", "src/Card.tsx": "UI", "a/card.test.tsx": "Tests",
                           "README.md": "Docs", "x.json": "Other", "db/1.sql": "Backend"}.items():
            self.assertEqual(ai_logs.area(path), want, path)

    def test_claude_turn(self):
        def row(uuid, kind, sec, content, **more):
            return dict(uuid=uuid, type=kind, timestamp="2026-01-01T10:%02d:%02dZ" % divmod(sec, 60),
                        message=dict(content=content), **more)
        use = lambda i, name, **args: [dict(type="tool_use", id=i, name=name, input=args)]
        done = lambda i: [dict(type="tool_result", tool_use_id=i)]
        rows = [row("a", "user", 0, "hi", origin=dict(kind="human")),
                row("b", "assistant", 30, use("1", "Edit", file_path="/x/Card.tsx")), row("c", "user", 40, done("1")),
                row("d", "assistant", 50, use("2", "AskUserQuestion")), row("e", "user", 350, done("2")),
                row("e", "user", 350, done("2")),
                row("f", "assistant", 360, use("3", "Bash", command="cat a.py")), row("g", "user", 1500, done("3")),
                row("h", "assistant", 1510, []), row("s", "user", 1510, "summary", isCompactSummary=True), dict(type="custom-title", customTitle="My task")]
        with tempfile.NamedTemporaryFile("w", suffix=".jsonl") as f:
            f.write("\n".join(map(json.dumps, rows)) + '\n{"half')
            f.flush()
            (t,) = ai_logs.read_claude(f.name)
        self.assertEqual((t["title"], t["trigger"], t["waiting"], t["uncertain"]), ("My task", "you", 300, 1140))
        self.assertEqual(overlap.length(t["work"]), 70)
        self.assertEqual((t["evidence"], t["areas"]), ("edited", {"UI": 1}))

    def test_projects_come_from_the_folders_you_name(self):
        self.addCleanup(ai_logs.set_roots, [])
        with tempfile.TemporaryDirectory() as root:
            os.mkdir(os.path.join(root, "shop"))
            t = ai_logs._turn("k", "you", 0)
            ai_logs._projects(t, root + "/shop/a.ts")
            self.assertFalse(t["projects"])  # no folder named yet
            ai_logs.set_roots([root])
            ai_logs._projects(t, root + "/shop/a.ts " + root + "/gone/b.ts")
            self.assertEqual(dict(t["projects"]), {"shop": 1})

    def test_reading_is_not_a_change(self):
        t = ai_logs._turn("k", "you", 0)
        ai_logs._command(t, "grep foo src/a.ts && cat b.py")
        self.assertFalse(t["guessed"])
        ai_logs._command(t, "sed -i '' s/a/b/ src/a.ts")
        self.assertEqual(dict(t["guessed"]), {"Backend": 1})


class Files(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.root = self.dir.name
        self.db = activity.connect(os.path.join(self.root, "t.db"))
        files.prepare(self.db)

    def tearDown(self):
        self.db.close()
        self.dir.cleanup()

    def put(self, path, when=None):
        full = os.path.join(self.root, path)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        open(full, "a").close()
        if when:
            os.utime(full, (when, when))

    def seen(self):
        files.scan(self.db, [self.root])
        return [os.path.relpath(p, self.root) for _, _, p in files.changes(self.db, 0)[0]]

    def test_scan(self):
        now = time.time()
        self.put("app/a.ts", now - 500)
        self.put("app/node_modules/x.js")
        self.put("app/.env")
        self.assertEqual(self.seen(), ["app/a.ts"])
        self.assertEqual(self.seen(), ["app/a.ts"])  # nothing new
        self.put("app/a.ts", now)
        self.put("app/restored.ts", now - 9000)  # old date: copied, not written
        for i in range(files.BULK):
            self.put("app/bulk/%d.ts" % i, now)
        self.put("two/b.css", now)
        self.assertEqual(sorted(self.seen()), ["app/a.ts", "two/b.css"])  # the burst hides app's second change

    def test_a_folder_we_cannot_read_is_an_error(self):
        with self.assertRaises(OSError):
            files.scan(self.db, [os.path.join(self.root, "gone")])
        self.assertEqual(files.changes(self.db, 0), ([], float("inf")))  # not counted as watching

    def turn(self, key, a, b, names=(), evidence="guessed", edited=()):
        return dict(key=key, start=a, work=[[a, b]], all_projects=["p"], names=list(names), edited_names=list(edited),
                    evidence=evidence, areas={"Docs": 1})

    def test_match(self):
        t = [self.turn("one", 100, 200), self.turn("two", 150, 300, ["b.sql"]), self.turn("logged", 900, 950, ["R.md"], "edited", ["R.md"]),
             self.turn("nothing", 1000, 1100), self.turn("before", 10, 20)]
        rows = [(120, "p", "/p/Card.tsx"), (160, "p", "/p/b.sql"), (170, "p", "/p/unclear.ts"), (180, "other", "/o/x.py"),
                (910, "p", "/p/R.md"), (920, "p", "/p/x.py"), (5000, "p", "/p/mine.py")]
        got = {k["key"]: (k["evidence"], k["areas"]) for k in files.match(t, rows, 50)}
        self.assertEqual(got, {"one": ("edited", {"UI": 1}), "two": ("edited", {"Backend": 1}),
                               "logged": ("edited", {"Docs": 1, "Backend": 1}), "nothing": ("none", {}),
                               "before": ("guessed", {"Docs": 1})})


class Categories(unittest.TestCase):
    def test_your_choice_wins(self):
        self.assertEqual(categories.of("safari", {}), "Web")
        self.assertEqual(categories.of("Safari", {"Safari": "Building"}), "Building")
        self.assertEqual(categories.of("Some New App", {}), categories.UNSORTED)


class Strip(unittest.TestCase):
    def test_days_and_the_period_before(self):
        import chronolabe
        with tempfile.TemporaryDirectory() as home:
            db = activity.connect(os.path.join(home, "t.db"))
            for back in (0, 1, 2):  # ten minutes of work just after midnight, three days running
                t = chronolabe.midnight(back).timestamp()
                db.execute("INSERT INTO activity(start,end,app) VALUES(?,?,?)", (t, t + 600 * (back + 1), "Claude"))
            db.commit()
            db.close()
            for where, name, value in ((chronolabe, "DB", os.path.join(home, "t.db")), (ai_logs, "HOME", home)):
                self.addCleanup(setattr, where, name, getattr(where, name))
                setattr(where, name, value)
            got = chronolabe.strip(1, 1)
        self.assertEqual(len(got["days"]), chronolabe.STRIP)
        self.assertEqual([d["you"] for d in got["days"][-4:-1]], [None, 1800, 1200])
        self.assertEqual(got["before"]["you"], 1800)


class Login(unittest.TestCase):
    def test_another_app_with_our_name_is_left_alone(self):
        with tempfile.TemporaryDirectory() as home:
            old, login.APP = login.APP, os.path.join(home, "Chronolabe.app")
            self.addCleanup(setattr, login, "APP", old)
            os.mkdir(login.APP)
            with self.assertRaises(SystemExit):
                login.off()
            self.assertTrue(os.path.exists(login.APP))


class Together(unittest.TestCase):
    def test_every_second_lands_in_one_state(self):
        def turn(key, tool, a, b):
            return dict(key=key, tool=tool, title=key, project="p", project_guess=False, trigger="you", waiting=0,
                        uncertain=0, work=[[a, b]], evidence="edited", areas={"UI": 1, "Backend": 1})
        seen = [(0, 100, "Claude"), (100, 200, "Safari"), (200, 300, activity.AWAY)]
        r = overlap.report(seen, [turn("a", "Claude Code", 50, 400), turn("b", "Codex", 0, 60)], {}, 0, 1000)
        ai = r["ai"]
        self.assertEqual((ai["summed"], ai["clock"]), (410, 400))
        self.assertEqual((ai["together"], ai["elsewhere"], ai["away"], ai["untracked"]), (50, 150, 100, 100))
        self.assertEqual(r["projects"][0][1]["tasks"][0]["areas"]["UI"], 175)
        self.assertEqual(r["projects"][0][1]["tasks"][0]["spans"], [[50, 400]])


if __name__ == "__main__":
    unittest.main()
