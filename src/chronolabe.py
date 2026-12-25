"""Chronolabe: where your time went, what your AI got done, and when you worked together.

First run:  python3 src/chronolabe.py ~/code     (the folder that holds your projects; Mac only)
After that: python3 src/chronolabe.py            (Ctrl+C stops it)
Start at login: python3 src/chronolabe.py --at-login    (undo it with --not-at-login)
Then open the address it prints. Everything stays in the data folder on this Mac.
"""
import errno
import hmac
import json
import os
import secrets
import subprocess
import sys
import threading
import time
from datetime import datetime, timedelta
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

import activity
import ai_logs
import files
import login
import overlap

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "..", "data")
DB = os.path.join(DATA, "chronolabe.db")
PORT = 5610
reading = threading.Lock()
PAGES = {"/": ("page.html", "text/html"), "/page.css": ("page.css", "text/css"), "/page.js": ("page.js", "text/javascript"),
         "/astrolabe.js": ("astrolabe.js", "text/javascript"), "/kernel.js": ("../vendor/hairline/kernel.js", "text/javascript")}


def token():
    path = os.path.join(DATA, "token")
    if not os.path.exists(path):
        with os.fdopen(os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), "w") as f:
            f.write(secrets.token_urlsafe(24))
    with open(path) as f:
        return f.read()


def folders(given):
    """The project folders: those given now, else those saved last time."""
    path = os.path.join(DATA, "folders")
    if given:
        found = [os.path.abspath(os.path.expanduser(f)) for f in given]
        for f in found:
            if not os.path.isdir(f):
                sys.exit("There is no folder called %s" % f)
        with open(path, "w") as out:
            out.write("\n".join(found))
        return found
    if not os.path.exists(path):
        sys.exit("Tell Chronolabe which folder holds your projects, for example:\n  python3 src/chronolabe.py ~/code")
    with open(path) as saved:
        return saved.read().split("\n")


def record():
    binary, source = os.path.join(DATA, "watch"), os.path.join(HERE, "watch.swift")
    if not os.path.exists(binary) or os.path.getmtime(binary) < os.path.getmtime(source):
        subprocess.run(["swiftc", "-O", source, "-o", binary], check=True)
    recorder = activity.Recorder(activity.connect(DB))
    while True:
        with subprocess.Popen([binary], stdout=subprocess.PIPE, text=True) as p:
            for line in p.stdout:
                recorder.add(json.loads(line))
        print("The app watcher stopped; restarting it.", file=sys.stderr)
        time.sleep(5)


def watch_files():
    db, said = activity.connect(DB), None
    while True:
        try:
            files.scan(db)
            said = None
        except Exception as e:  # keep watching: one bad scan must not end the day's record
            db.rollback()
            if str(e) != said:
                said = str(e)
                print("Could not check project files:", e, file=sys.stderr)
        time.sleep(15)


def follow_app():
    """Started at login: if the app around us is gone, stop too, so macOS can start both again."""
    while os.getppid() != 1:
        time.sleep(5)
    os._exit(1)


def build(days, back):
    midnight = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
    last = midnight - timedelta(days=back)
    start = (last - timedelta(days=days - 1)).timestamp()
    end = min((last + timedelta(days=1)).timestamp(), time.time())
    db = activity.connect(DB)
    try:
        with reading:
            turns = files.match(ai_logs.load(db, start), *files.changes(db, start))
        labels = dict(db.execute("SELECT turn,area FROM label"))
        return overlap.report(activity.sessions(db, start, end), turns, labels, start, end)
    finally:
        db.close()


class Page(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def reply(self, code, body, kind="application/json", cookie=None):
        body = body if isinstance(body, bytes) else body.encode()
        self.send_response(code)
        self.send_header("Content-Type", kind + "; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy",
                         "default-src 'none'; style-src 'self'; script-src 'self'; connect-src 'self'")
        if cookie:
            self.send_header("Set-Cookie", "chronolabe=%s; HttpOnly; SameSite=Strict; Path=/; Max-Age=31536000" % cookie)
        self.end_headers()
        self.wfile.write(body)

    def allowed(self, given):
        # The Host check stops other websites from reaching this page through a renamed address.
        host_ok = self.headers.get("Host") in ("127.0.0.1:%d" % PORT, "localhost:%d" % PORT)
        return host_ok and hmac.compare_digest(given.encode(), token().encode())

    def cookie(self):
        c = SimpleCookie(self.headers.get("Cookie", "")).get("chronolabe")
        return c.value if c else ""

    def do_GET(self):
        url = urlparse(self.path)
        query = parse_qs(url.query)
        key = query.get("k", [""])[0]
        if not self.allowed(key or self.cookie()):
            return self.reply(403, "Open Chronolabe with the address printed when it started.", "text/plain")
        if url.path in PAGES:
            name, kind = PAGES[url.path]
            with open(os.path.join(HERE, name), "rb") as f:
                return self.reply(200, f.read(), kind, cookie=key or None)
        if url.path == "/api":
            try:
                days, back = int(query.get("days", ["1"])[0]), int(query.get("back", ["0"])[0])
            except ValueError:
                return self.reply(400, '{"error":"days and back must be numbers"}')
            if not (1 <= days <= 31 and 0 <= back <= 366):
                return self.reply(400, '{"error":"out of range"}')
            return self.reply(200, json.dumps(build(days, back)))
        self.reply(404, "Not found", "text/plain")

    def do_POST(self):
        if not self.allowed(self.cookie()) or self.path != "/label":
            return self.reply(403, '{"error":"not allowed"}')
        try:
            body = json.loads(self.rfile.read(min(int(self.headers.get("Content-Length", 0)), 4096)))
            task, area = body["key"], body["area"]
        except (ValueError, KeyError, TypeError):
            return self.reply(400, '{"error":"key and area are needed"}')
        if not isinstance(task, str) or area not in ai_logs.AREAS + [""]:
            return self.reply(400, '{"error":"unknown label"}')
        db = activity.connect(DB)
        with db:
            if area:
                db.execute("REPLACE INTO label VALUES(?,?)", (task, area))
            else:
                db.execute("DELETE FROM label WHERE turn=?", (task,))
        db.close()
        self.reply(200, "{}")


def address():
    return "http://127.0.0.1:%d/?k=%s" % (PORT, token())


if __name__ == "__main__":
    given = sys.argv[1:]
    flag = given.pop(0) if given and given[0].startswith("-") else None
    if flag not in (None, "--at-login", "--not-at-login"):
        sys.exit(__doc__)
    if flag == "--not-at-login":
        login.off()
        sys.exit()
    os.makedirs(DATA, mode=0o700, exist_ok=True)
    ai_logs.set_roots(folders(given))
    if flag == "--at-login":
        login.on(os.path.abspath(__file__))
        sys.exit()
    db = activity.connect(DB)
    files.prepare(db)
    db.close()
    try:
        server = ThreadingHTTPServer(("127.0.0.1", PORT), Page)
    except OSError as e:
        if e.errno != errno.EADDRINUSE:
            raise
        print("Open it here:", address())
        sys.exit("Chronolabe already runs.")
    at_login = os.environ.get("XPC_SERVICE_NAME") == login.NAME
    for job in (record, watch_files) + ((follow_app,) if at_login else ()):
        threading.Thread(target=job, daemon=True).start()
    print("Chronolabe is running:", address(), flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
