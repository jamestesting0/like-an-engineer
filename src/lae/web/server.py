"""The local web app server (web-app.md §2): 127.0.0.1 only, one token per project, the standard library only.

Every request needs the token cookie and a Host header naming this server; every POST also needs an Origin
header naming it, so other websites in the same browser can neither read nor change the records.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import secrets
import subprocess
import sys
import threading
import time
import urllib.request
import webbrowser
from http import cookies
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib import resources
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

from ..ids import DATED
from ..paths import LaeError, Project, read_json, write_json, write_lock
from ..store import Store

IDLE_SHUTDOWN_S = 2 * 60 * 60
DEMO_CSP = ("default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src data:; "
            "sandbox allow-scripts")
# The agent's demonstration looks like part of the app (font, colours in both themes, spacing) unless its own styles,
# which come after this, say otherwise.
DEMO_BASE = (b"<meta name='color-scheme' content='light dark'><style>"
             b":root{color-scheme:light dark;--ink:#16201c;--soft:#46524d;--line:#dadfd5;--bg:#fbfbf8;--raise:#fff}"
             b"@media (prefers-color-scheme:dark){:root{--ink:#e5ebe7;--soft:#b4beb8;--line:#2b332f;--bg:#161b18;--raise:#1b211e}}"
             b"html{background:var(--bg);color:var(--ink)}body{margin:0;padding:20px 22px;font:15px/1.5 ui-sans-serif,-apple-system,"
             b"BlinkMacSystemFont,'Segoe UI',Roboto,'Helvetica Neue',Arial,sans-serif}h1,h2,h3{line-height:1.25;margin:0 0 10px}p{margin:0 0 10px}small{color:var(--soft)}"
             b"button,select,input{font:inherit;color:inherit}button{border:1px solid var(--line);background:var(--raise);"
             b"border-radius:9px;padding:7px 13px;cursor:pointer}input[type=range]{accent-color:var(--ink)}"
             b"select,input:not([type]),input[type=text],input[type=number]{border:1px solid var(--line);background:var(--raise);"
             b"border-radius:8px;padding:6px 10px}</style>"
             # The frame can't see into the sandbox, so the demonstration says how tall it is, and the page fits it.
             b"<script>(()=>{const say=()=>parent.postMessage({laeDemoHeight:document.body.offsetHeight},'*');"
             b"addEventListener('DOMContentLoaded',()=>{new ResizeObserver(say).observe(document.body);say()});"
             b"addEventListener('load',say)})()</script>")
# Scripts run only with this page load's nonce: record text that slipped into the page as markup (an `onerror=`
# attribute, a `javascript:` link) can't run, even if a value somewhere was left unescaped.
APP_CSP = ("default-src 'self'; script-src 'nonce-{nonce}'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; "
           "frame-src 'self'; connect-src 'self'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'; object-src 'none'")


def port_for(root: Path) -> int:
    """A stable port per project, so bookmarks keep working: 41000–48999."""
    return 41000 + int(hashlib.sha256(str(root).encode()).hexdigest(), 16) % 8000


def app_html() -> bytes:
    return (STATIC / "app.html").read_bytes()


# The page's own files (app.html loads them): its stylesheet, its scripts (static/app/, one per area of the app), what a
# map level shows, how it is laid out, and the layout library (vendor/dagre.min.js.LEGAL.txt). Nothing else is served.
STATIC = resources.files("lae") / "web" / "static"
SCRIPTS = {"/static/app.css": ("app.css",), "/static/maplayout.js": ("maplayout.js",), "/static/mapscope.js": ("mapscope.js",),
           "/static/vendor/dagre.min.js": ("vendor", "dagre.min.js"),
           **{f"/static/app/{f.name}": ("app", f.name) for f in (STATIC / "app").iterdir() if f.name.endswith(".js")}}


class Handler(BaseHTTPRequestHandler):
    server_version = "LAE"
    root: Path
    token: str
    port: int
    last_seen = [time.monotonic()]

    def log_message(self, *args) -> None:  # requests aren't logged: they'd contain record titles
        return

    # ----- checks -----
    def _host_ok(self) -> bool:
        return self.headers.get("Host") in (f"127.0.0.1:{self.port}", f"localhost:{self.port}")

    def _token_ok(self) -> bool:
        jar = cookies.SimpleCookie(self.headers.get("Cookie") or "")
        given = jar.get(f"lae{self.port}")
        return bool(given) and hmac.compare_digest(given.value, self.token)

    def _origin_ok(self) -> bool:
        return self.headers.get("Origin") in (f"http://127.0.0.1:{self.port}", f"http://localhost:{self.port}")

    def _send(self, code: int, body: bytes, ctype: str, extra: dict | None = None) -> None:
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def _json(self, code: int, data) -> None:
        self._send(code, json.dumps(data, ensure_ascii=False, default=str).encode(), "application/json; charset=utf-8")

    def _locked_out(self) -> None:
        page = ("<!doctype html><meta charset=utf-8><title>LAE</title><body style='font:16px system-ui;margin:3em'>"
                "<h1>Open LAE from your project</h1><p>Ask your agent to run <code>lae open</code>, or run it yourself "
                "in the project folder. This page only opens with that link.</p></body>")
        self._send(401, page.encode(), "text/html; charset=utf-8")

    # ----- routes -----
    def do_GET(self) -> None:  # noqa: N802 (the standard library's name)
        Handler.last_seen[0] = time.monotonic()
        if not self._host_ok():
            self._send(400, b"Wrong host", "text/plain")
            return
        url = urlparse(self.path)
        if url.path == "/login":
            q = parse_qs(url.query)
            given = (q.get("t") or [""])[0]
            if not hmac.compare_digest(given, self.token):
                self._locked_out()
                return
            route = (q.get("r") or [""])[0].lstrip("#/")
            cookie = f"lae{self.port}={self.token}; HttpOnly; SameSite=Strict; Path=/; Max-Age=31536000"
            self._send(303, b"", "text/plain", {"Location": "/" + (f"#/{route}" if route else ""), "Set-Cookie": cookie})
            return
        if not self._token_ok():
            self._locked_out()
            return
        store = Store(Project(self.root))
        if url.path == "/":
            nonce = secrets.token_urlsafe(18)
            page = app_html().replace(b"<script", f'<script nonce="{nonce}"'.encode())
            self._send(200, page, "text/html; charset=utf-8", {"Content-Security-Policy": APP_CSP.format(nonce=nonce)})
        elif url.path in SCRIPTS:
            body = STATIC.joinpath(*SCRIPTS[url.path]).read_bytes()
            self._send(200, body, "text/css; charset=utf-8" if url.path.endswith(".css") else "text/javascript; charset=utf-8")
        elif url.path == "/api/state":
            self._send(200, state_body(self.root, store), "application/json; charset=utf-8")
        elif url.path == "/api/version":
            self._json(200, {"v": fingerprint(store)})
        elif url.path == "/api/served":
            self._json(200, {"root": checkout(self.root)})
        elif url.path.startswith("/api/evidence-output/"):
            from ..verify import output_of
            ev_id = url.path.rsplit("/", 1)[-1]
            output = output_of(store, ev_id) if ev_id.startswith("EV-") and DATED.fullmatch(ev_id) and store.receipt(ev_id) else None
            if output is None:
                self._send(404, b"Output is not on this computer.", "text/plain")
            else:
                self._send(200, output.encode(), "text/plain; charset=utf-8")
        elif url.path.startswith("/api/demo/"):
            slug = url.path.rsplit("/", 1)[-1]
            demo = store.lae / "studies" / slug / "demo.html"
            if "/" in slug or ".." in slug or not demo.is_file():
                self._send(404, b"No demonstration", "text/plain")
                return
            self._send(200, DEMO_BASE + demo.read_bytes(), "text/html; charset=utf-8", {"Content-Security-Policy": DEMO_CSP})
        elif url.path.startswith("/api/figure/"):
            # A walkthrough step's picture: a picture file directly in the study's `figures/` folder, nothing else.
            from ..studies import PICTURE_TYPES, figure
            parts = [unquote(p) for p in url.path[len("/api/figure/"):].split("/")]
            slug, name = parts if len(parts) == 2 else ("", "")
            path = figure(store.lae / "studies" / slug, name) if slug and not any(c in slug for c in "/\\") and slug not in (".", "..") else None
            if not path:
                self._send(404, b"Not found", "text/plain")
                return
            self._send(200, path.read_bytes(), PICTURE_TYPES[path.suffix.lower()], {"Content-Security-Policy": "default-src 'none'"})
        elif url.path.startswith("/api/attachment/"):
            name = url.path.rsplit("/", 1)[-1]
            path = store.lae / "attachments" / name
            types = {".png": "image/png", ".jpg": "image/jpeg", ".gif": "image/gif", ".webp": "image/webp"}
            if "/" in name or ".." in name or not path.is_file() or path.suffix not in types:
                self._send(404, b"Not found", "text/plain")
                return
            self._send(200, path.read_bytes(), types[path.suffix])
        elif url.path in ("/api/report.html", "/api/guide.html") or url.path.startswith("/api/export/"):
            self._download(store, url)
        else:
            self._send(404, b"Not found", "text/plain")

    def _download(self, store: Store, url) -> None:
        from ..views import client_report, export_feature, guide_markdown, to_html
        q = parse_qs(url.query)
        if url.path == "/api/report.html":
            body, name = to_html("Progress report", client_report(store)["text"]), "progress-report.html"
        elif url.path == "/api/guide.html":
            body, name = to_html("Project guide", guide_markdown(store)), "project-guide.html"
        else:
            key = url.path.rsplit("/", 1)[-1]
            version = int((q.get("v") or ["0"])[0]) or None
            body, name = export_feature(store, key, version), f"{key}-v{version or 'current'}.html"
        self._send(200, body.encode(), "text/html; charset=utf-8", {"Content-Disposition": f'attachment; filename="{name}"'})

    def do_POST(self) -> None:  # noqa: N802
        Handler.last_seen[0] = time.monotonic()
        if not (self._host_ok() and self._origin_ok() and self._token_ok()):
            self._send(403, b"Forbidden", "text/plain")
            return
        url = urlparse(self.path)
        length = int(self.headers.get("Content-Length") or 0)
        if length > 8_000_000:
            self._json(413, {"error": "That's too large to save."})
            return
        try:
            data = json.loads(self.rfile.read(length) or b"{}")
        except json.JSONDecodeError:
            self._json(400, {"error": "The page sent something LAE couldn't read. Reload and try again."})
            return
        if url.path == "/api/stop":
            self._json(200, {"ok": True})
            threading.Thread(target=self.server.shutdown, daemon=True).start()
            return
        if url.path != "/api/act":
            self._send(404, b"Not found", "text/plain")
            return
        from .actions import run
        project = Project(self.root)
        try:
            with write_lock(project.local):
                message = run(Store(project), data)
        except LaeError as e:
            self._json(409, {"error": str(e)})
            return
        except (KeyError, ValueError) as e:
            self._json(400, {"error": f"Something was missing from the form ({e}). Reload and try again."})
            return
        self._json(200, {"ok": True} | (message if isinstance(message, dict) else {"message": message}))


# The state document, kept while the records and the commit are as they were (the fingerprint the page polls to know
# when to refresh), for at most STATE_TTL_S so relative dates and unsaved code changes show soon; built once when the
# server starts, so the owner's first view finds it ready (a project two years in took 0.6 s to build).
STATE_TTL_S = 30
_STATE: dict = {"key": None, "at": 0.0, "body": b"", "refreshing": False}
_STATE_LOCK = threading.Lock()


def _rebuild(root: Path, store: Store, key) -> bytes:
    from .state import safe_build
    body = json.dumps(safe_build(store), ensure_ascii=False, default=str).encode()
    with _STATE_LOCK:
        _STATE.update(key=key, at=time.monotonic(), body=body, refreshing=False)
    return body


def state_body(root: Path, store: Store | None = None) -> bytes:
    """The state document. Records or commit changed: built now. Unchanged but older than STATE_TTL_S: the kept copy at
    once, refreshed in the background for the next request (only dates and unsaved code can have moved)."""
    store = store or Store(Project(root))
    key = (str(root), fingerprint(store))
    with _STATE_LOCK:
        if _STATE["key"] == key:
            if time.monotonic() - _STATE["at"] >= STATE_TTL_S and not _STATE["refreshing"]:
                _STATE["refreshing"] = True
                threading.Thread(target=_rebuild, args=(root, Store(Project(root)), key), daemon=True).start()
            return _STATE["body"]
    return _rebuild(root, store, key)


def fingerprint(store: Store) -> str:
    """Changes whenever a record changes or a commit lands, so open pages know to refresh."""
    h = hashlib.sha256()
    for path in sorted(store.lae.rglob("*")):
        if path.is_file():
            st = path.stat()
            h.update(f"{path}:{st.st_mtime_ns}:{st.st_size}\n".encode())
    head = store.p.root / ".git" / "HEAD"
    if head.is_file():
        h.update(head.read_bytes())
    return h.hexdigest()[:16]


def serve(root: Path, port: int, token: str) -> None:
    handler = type("BoundHandler", (Handler,), {"root": root, "token": token, "port": port})
    httpd = ThreadingHTTPServer(("127.0.0.1", port), handler)

    def idle_watch() -> None:
        while True:
            time.sleep(60)
            if time.monotonic() - Handler.last_seen[0] > IDLE_SHUTDOWN_S:
                httpd.shutdown()
                return
    threading.Thread(target=idle_watch, daemon=True).start()
    threading.Thread(target=state_body, args=(root,), daemon=True).start()  # ready before the browser asks
    try:
        httpd.serve_forever()
    finally:
        httpd.server_close()


def checkout(root: Path) -> str:
    """The project folder as the file system names it, so the same folder reached by another path compares equal."""
    return os.path.normcase(os.path.realpath(root))


def _ping(port: int, token: str, root: Path) -> bool:
    """Whether the app running at `port` with this token serves this project folder."""
    req = urllib.request.Request(f"http://127.0.0.1:{port}/api/served", headers={"Cookie": f"lae{port}={token}",
                                                                                  "Host": f"127.0.0.1:{port}"})
    try:
        with urllib.request.urlopen(req, timeout=1.5) as r:
            return json.loads(r.read()).get("root") == checkout(root)
    except (OSError, ValueError):
        return False


def _answers(port: int, token: str) -> bool:
    """Whether an LAE app is running at `port` and takes this sign-in, whichever folder it serves."""
    req = urllib.request.Request(f"http://127.0.0.1:{port}/api/version", headers={"Cookie": f"lae{port}={token}",
                                                                                   "Host": f"127.0.0.1:{port}"})
    try:
        with urllib.request.urlopen(req, timeout=1.5) as r:
            return r.status == 200
    except OSError:
        return False


def _stop(port: int, token: str) -> None:
    req = urllib.request.Request(f"http://127.0.0.1:{port}/api/stop", data=b"{}", method="POST",
                                 headers={"Cookie": f"lae{port}={token}", "Origin": f"http://127.0.0.1:{port}"})
    urllib.request.urlopen(req, timeout=3).close()


def open_app(store: Store, route: str, no_browser: bool, new_token: bool, stop: bool) -> str | None:
    local = store.p.local
    web = read_json(local / "web.json", {})
    older = "root" not in web  # saved by an LAE from before apps said which folder they serve
    if web.get("root") not in (None, checkout(store.p.root)):
        # Copied with the project folder (local state lives in .git): the address and sign-in of another copy's app.
        web = {k: v for k, v in web.items() if k not in ("port", "token")}
    web["root"] = checkout(store.p.root)
    port = web.get("port") or port_for(store.p.root)
    token = web.get("token")
    running = bool(token) and _ping(port, token, store.p.root)
    if not running and older and token and _answers(port, token):
        # This project's app, started before LAE was updated: it can't say which folder it serves, so it is stopped,
        # never reused (it may be a copy's), and a new one starts.
        _stop(port, token)
        if stop:
            print("Stopped the web app.")
            return None
    if stop:
        if running:
            _stop(port, token)
            print("Stopped the web app.")
        else:
            print("The web app isn't running.")
        return None
    if new_token or not token:
        token = secrets.token_urlsafe(24)
        if running:
            open_app(store, "", True, False, True)
            running = False
    if not running:
        port = free_port(port)
        web.update({"port": port, "token": token})
        write_json(local / "web.json", web)
        if os.name != "nt":
            os.chmod(local / "web.json", 0o600)  # the token signs the owner in
        log = open(local / "web-server.log", "ab")
        from ..hooks import DETACHED
        # The token goes through the environment, not the command line, where other users could list it.
        subprocess.Popen([sys.executable, "-m", "lae.web.server", str(store.p.root), str(port)],
                         stdin=subprocess.DEVNULL, stdout=log, stderr=log, env={**os.environ, "LAE_WEB_TOKEN": token},
                         **DETACHED)
        for _ in range(50):
            if _ping(port, token, store.p.root):
                break
            time.sleep(0.1)
        else:
            raise LaeError(f"The web app didn't start. Details are in {local / 'web-server.log'}.")
    else:
        write_json(local / "web.json", web)
    route = route.lstrip("#/")
    login = f"http://127.0.0.1:{port}/login?t={token}" + (f"&r={route}" if route else "")
    if no_browser:
        return f"Open this link in your browser (it signs you in; don't share it): {login}"
    webbrowser.open(login)
    return f"Opened LAE at http://127.0.0.1:{port}/" + (f"#/{route}" if route else "")


def free_port(preferred: int) -> int:
    import socket
    for port in [preferred] + list(range(preferred + 1, preferred + 50)):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            try:
                s.bind(("127.0.0.1", port))
                return port
            except OSError:
                continue
    raise LaeError("No free port for the web app near " + str(preferred) + ".")


if __name__ == "__main__":
    serve(Path(sys.argv[1]), int(sys.argv[2]), os.environ["LAE_WEB_TOKEN"])


def make_launcher(store: Store, windows: bool | None = None) -> Path:
    """A file the owner double-clicks to open the app. It holds this computer's paths, so git never sees it."""
    from ..init import lae_command
    root = store.p.root
    if os.name == "nt" if windows is None else windows:
        path = root / "Open LAE.bat"
        # Bytes, not text: text mode on Windows would turn each \r\n into \r\r\n.
        path.write_bytes(f'@echo off\r\ncd /d "%~dp0"\r\n{lae_command()} open\r\n'.encode("utf-8"))
    else:
        path = root / ("Open LAE.command" if sys.platform == "darwin" else "open-lae.sh")
        path.write_text(f'#!/bin/sh\ncd "$(dirname "$0")" && {lae_command()} open\n', encoding="utf-8")
        path.chmod(0o755)
    exclude = Path(gitops_dir(root)) / "info" / "exclude"
    exclude.parent.mkdir(parents=True, exist_ok=True)
    lines = exclude.read_text(encoding="utf-8").splitlines() if exclude.is_file() else []
    if f"/{path.name}" not in lines:
        exclude.write_text("\n".join(lines + [f"/{path.name}"]) + "\n", encoding="utf-8")
    return path


def gitops_dir(root: Path) -> str:
    from ..paths import git
    common = git(root, "rev-parse", "--git-common-dir").strip()
    return str((root / common).resolve())
