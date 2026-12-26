"""Open any report in the browser: citations, code or both.

``pl.py open`` shows the finished ``report.html`` from an address on 127.0.0.1. It never
rebuilds the report, so every finding in it stays. When the check has references, the page
can also send source files here; they are saved in the check folder, read, matched to their
references and added. The report changes when the claims are rechecked.

The files stay on this computer. The helper listens on 127.0.0.1 only, every address
carries a random token made for this run, and requests whose Host or Origin is not this
helper are refused, so another web page cannot reach it.
"""

from __future__ import annotations

import hmac
import http.client
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import time
import urllib.parse
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from typing import cast

import pl_core
import pl_resolve
import pl_workspace
from pl_cmd_setup import out
from pl_cmd_sources import NotAdded, add_file_for, import_paths, source_hashes
from pl_identify import _ref_title
from pl_workspace import Work

# Largest single file the page may send, in bytes.
MAX_UPLOAD = 300 * 1024 * 1024
# Folder inside the check folder where files from the page wait to be matched.
INCOMING = "incoming"
# Folder inside that one for files that could not be matched to a reference.
UNRECOGNISED = "not-recognised"
_JSON = "application/json; charset=utf-8"
_HTML = "text/html; charset=utf-8"
_DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
_CHUNK = 64 * 1024
# File in the check folder with the address of the helper that is showing its report.
RUNNING = ".report-address.json"
# How long to wait for a helper that may already be running, in seconds.
_PING_WAIT = 5
# How each kind of saved source is shown. A saved web page is sandboxed, so nothing in it
# can run as part of the report or read the report's address.
_SOURCE_TYPES = {
    ".pdf": "application/pdf",
    ".txt": "text/plain; charset=utf-8",
    ".md": "text/plain; charset=utf-8",
    ".xml": "text/plain; charset=utf-8",
    ".html": _HTML,
    ".htm": _HTML,
    ".docx": _DOCX,
}
# Largest list of file hashes the page may send, in bytes.
_MAX_LIST = 1024 * 1024
# Largest settings message the page may send, in bytes.
_MAX_SETTING = 2048
_RESULT_LISTS = ("matched", "ambiguous", "unmatched", "duplicates", "already_imported")


# The Mac's own open panel, asked to accept files and folders together. A web page can only
# offer a files dialog or a folder dialog, never one for both; the helper runs on the
# person's own computer, so it can show the system's.
_MAC_CHOOSER = """
ObjC.import('AppKit');
var app = $.NSApplication.sharedApplication;
app.setActivationPolicy($.NSApplicationActivationPolicyAccessory);
var panel = $.NSOpenPanel.openPanel;
panel.canChooseFiles = true;
panel.canChooseDirectories = true;
panel.allowsMultipleSelection = true;
panel.message = $('Choose the papers, or a folder that holds them');
panel.prompt = $('Add');
app.activateIgnoringOtherApps(true);
var chosen = [];
if (panel.runModal == $.NSModalResponseOK) {
  var urls = panel.URLs;
  for (var i = 0; i < urls.count; i++) chosen.push(ObjC.unwrap(urls.objectAtIndex(i).path));
}
JSON.stringify(chosen);
"""
# How long the system chooser may stay open before the request is given up, in seconds.
_CHOOSER_WAIT = 900


def has_system_chooser() -> bool:
    """True where the helper can open one system chooser for files and folders (a Mac)."""
    return sys.platform == "darwin" and shutil.which("osascript") is not None


def choose_paths() -> list[str]:
    """Open the system chooser and return the files and folders picked; [] when cancelled."""
    res = subprocess.run(
        ["osascript", "-l", "JavaScript", "-e", _MAC_CHOOSER],
        capture_output=True,
        timeout=_CHOOSER_WAIT,
    )
    if res.returncode != 0:
        raise Refused(500, "The system chooser could not be opened.")
    return [str(p) for p in json.loads(res.stdout.decode("utf-8") or "[]")]


class Refused(Exception):
    """A request the helper will not serve, with the HTTP status to answer with."""

    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status
        self.message = message


def safe_name(name: str) -> str:
    """A file name with no folders in it and only ordinary characters; '' when nothing is left."""
    base = name.replace("\\", "/").rsplit("/", 1)[-1]
    return re.sub(r"[^\w.() \-]+", "_", base).strip(" .")


def free_path(folder: Path, name: str) -> Path:
    """A path in ``folder`` for ``name`` that does not overwrite a file already there."""
    path = folder / name
    n = 1
    while path.exists():
        n += 1
        path = folder / f"{Path(name).stem} ({n}){Path(name).suffix}"
    return path


class OpenReport:
    """What the helper does for one check folder."""

    def __init__(self, work: Work, port: int):
        self.work = work
        self.port = port
        self.token = secrets.token_urlsafe(16)
        self.added: list[dict] = []
        self.added_at: list[tuple[float, dict]] = []
        self.left: dict[str, str] = {}
        self.chosen: list[str] = []
        self.email_changed = False
        self.finished = False
        self.last_seen = time.monotonic()

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.port}/{self.token}/report.html"

    def _hosts(self) -> tuple[str, str]:
        return (f"127.0.0.1:{self.port}", f"localhost:{self.port}")

    def check(self, method: str, raw_path: str, headers) -> tuple[str, dict]:
        """Refuse a request that is not for this helper; return its route and query otherwise."""
        if headers.get("Host") not in self._hosts():
            raise Refused(403, "This address is not served here.")
        parts = urllib.parse.urlsplit(raw_path)
        token, _, route = parts.path.lstrip("/").partition("/")
        if not hmac.compare_digest(token.encode(), self.token.encode()):
            raise Refused(404, "Not found.")
        if method == "POST" and headers.get("Origin") not in tuple(
            "http://" + h for h in self._hosts()
        ):
            raise Refused(403, "Requests must come from the report page.")
        return route, urllib.parse.parse_qs(parts.query)

    def report(self) -> bytes:
        """The finished report, exactly as the check wrote it."""
        path = self.work.p("report.html")
        if not path.is_file():
            raise Refused(404, "The report is no longer in the check folder.")
        return path.read_bytes()

    def ping(self) -> dict:
        """What the page can do here: take files when the check has references to match."""
        return {
            "ok": self.work.p("refs.json").exists(),
            "chooser": has_system_chooser(),
            "waiting": self.waiting(),
        }

    def waiting(self) -> list[dict]:
        """Sources added since the report was written, whose claims need a recheck."""
        path = self.work.p("report.html")
        written = path.stat().st_mtime if path.is_file() else 0.0
        return [item for when, item in self.added_at if when > written]

    def source(self, name: str) -> tuple[str, str, bytes]:
        """Name, type and content of one source saved in the check folder."""
        folder = self.work.p("sources").resolve()
        path = (folder / name).resolve()
        kind = _SOURCE_TYPES.get(path.suffix.lower())
        if path.parent != folder or kind is None or not path.is_file():
            raise Refused(404, "Not found.")
        return path.name, kind, path.read_bytes()

    def word(self) -> tuple[str, bytes]:
        """Name and content of the Word copy with suggested edits, when one has been written."""
        path = self.work.p(pl_core.word_export_name(self.work.paper()))
        if not path.exists():
            raise Refused(404, "No Word report has been written for this check yet.")
        return path.name, path.read_bytes()

    def save(self, name: str, length: int, stream) -> dict:
        """Save one file sent by the page into the incoming folder."""
        clean = safe_name(name)
        if Path(clean).suffix.lower() not in pl_resolve.USER_FILE_EXTS:
            kinds = ", ".join(pl_resolve.USER_FILE_EXTS)
            raise Refused(415, f"{clean or 'This file'} is not a type Athetize reads ({kinds}).")
        if length <= 0:
            raise Refused(400, f"{clean} is empty.")
        if length > MAX_UPLOAD:
            raise Refused(413, f"{clean} is larger than {MAX_UPLOAD // (1024 * 1024)} MB.")
        folder = self.work.p(INCOMING)
        folder.mkdir(exist_ok=True)
        dest = free_path(folder, clean)
        with open(dest, "wb") as fh:
            left = length
            while left > 0:
                block = stream.read(min(_CHUNK, left))
                if not block:
                    break
                fh.write(block)
                left -= len(block)
        if left:
            dest.unlink()
            raise Refused(400, f"{clean} did not arrive whole.")
        return {"saved": dest.name}

    def save_for(self, ref_id: str, name: str, length: int, stream) -> dict:
        """Take one file the person chose for one reference, and add it as that source.

        Nothing is matched: the reference is the one whose row they pressed.
        """
        refs = {r["id"]: r for r in self.work.refs()}
        if ref_id not in refs:
            raise Refused(404, f"Reference {ref_id or '(none)'} is not in this paper.")
        waiting = self.work.p(INCOMING, self.save(name, length, stream)["saved"])
        try:
            added = add_file_for(self.work, ref_id, waiting)
        except NotAdded as refused:
            raise Refused(422, str(refused)) from refused
        finally:
            waiting.unlink()
        added["title"] = self._title(refs[ref_id])
        if added["looks_like"]:
            added["looks_like_title"] = self._title(refs[added["looks_like"]])
        self._remember(added)
        return added

    @staticmethod
    def _title(ref: dict) -> str:
        """A reference's title, or its entry as printed when it has none."""
        return _ref_title(ref) or pl_core._clean_raw(ref["raw"])

    def take_in(self) -> dict:
        """Match the waiting files to references, add the ones recognised and say what happened."""
        folder = self.work.p(INCOMING)
        if not folder.is_dir():
            return {key: [] for key in _RESULT_LISTS}
        result = import_paths(self.work, [folder])
        self._note_added(result)
        filed = [m["file"] for m in result["matched"]] + result["already_imported"]
        for name in filed + [d["file"] for d in result["duplicates"]]:
            (folder / name).unlink()
        for item in result["ambiguous"]:
            self._set_aside(item, "could be " + " or ".join(item["could_be"]))
        for item in result["unmatched"]:
            self._set_aside(item, item["why"])
        result.pop("dry_run")
        return result

    def choose(self) -> dict:
        """Let the person pick files or folders in the system chooser, then add what matches.

        The files are read where they are and copied into the check; the person's own
        files and folders are never moved, renamed or deleted.
        """
        if not has_system_chooser():
            raise Refused(404, "This computer has no single chooser for files and folders.")
        picked = [Path(p) for p in choose_paths()]
        if not picked:
            return {"cancelled": True}
        readable = [
            p for p in picked if p.is_dir() or p.suffix.lower() in pl_resolve.USER_FILE_EXTS
        ]
        result = import_paths(self.work, readable, recursive=True)
        self._note_added(result)
        for item in result["ambiguous"]:
            self.left[item["file"]] = "could be " + " or ".join(item["could_be"])
        for item in result["unmatched"]:
            self.left[item["file"]] = item["why"]
        self.chosen += [str(p) for p in picked]
        result.pop("dry_run")
        result["other_files"] = len(picked) - len(readable)
        return result

    def _note_added(self, result: dict) -> None:
        """Give each added file its reference's title and remember it for the summary."""
        refs = {r["id"]: r for r in self.work.refs()}
        for m in result["matched"]:
            m["title"] = self._title(refs[m["ref"]])
            self._remember(m)

    def _remember(self, item: dict) -> None:
        """Keep an added file for the summary and for the page's list of waiting sources."""
        self.added.append({k: item[k] for k in ("file", "ref", "status")})
        shown = {k: item[k] for k in ("file", "ref", "status", "title")}
        self.added_at.append((time.time(), shown))

    def settings(self) -> dict:
        """The settings the page can show: whether a contact email is stored, never the address."""
        email = pl_workspace.load_config().get("email") or ""
        shown = pl_workspace.masked_email(email) if email else ""
        return {"has_email": bool(email), "email": shown}

    def save_settings(self, body: bytes) -> dict:
        """Store the contact email the person typed; an empty one removes it."""
        try:
            value = json.loads(body.decode("utf-8"))["email"]
        except (ValueError, KeyError, TypeError) as exc:
            raise Refused(400, "The setting could not be read.") from exc
        if not isinstance(value, str):
            raise Refused(400, "The setting could not be read.")
        try:
            pl_workspace.set_email(value)
        except ValueError as refused:
            raise Refused(422, str(refused)) from refused
        self.email_changed = True
        return self.settings()

    def known(self, body: bytes) -> dict:
        """Which of the content hashes the page asks about are already among the sources."""
        try:
            asked = json.loads(body.decode("utf-8"))["hashes"]
        except (ValueError, KeyError, TypeError) as exc:
            raise Refused(400, "The list of files could not be read.") from exc
        if not isinstance(asked, list):
            raise Refused(400, "The list of files could not be read.")
        have = source_hashes(self.work)
        return {"known": [h for h in asked if h in have]}

    def _set_aside(self, item: dict, why: str) -> None:
        """Keep a file that was not recognised, out of the way of the next import."""
        aside = self.work.p(INCOMING, UNRECOGNISED)
        aside.mkdir(exist_ok=True)
        kept = free_path(aside, item["file"])
        self.work.p(INCOMING, item["file"]).rename(kept)
        self.left[kept.name] = why

    def summary(self, reason: str) -> dict:
        """What was added while the helper ran, for Claude to act on."""
        waiting = self.work.p(INCOMING, UNRECOGNISED)
        return {
            "stopped": reason,
            "added": self.added,
            "not_recognised": [{"file": f, "why": why} for f, why in sorted(self.left.items())],
            "not_recognised_folder": str(waiting) if waiting.is_dir() else None,
            "chosen_in_system_chooser": self.chosen,
            "email_changed": self.email_changed,
            "next": self._next_step(),
        }

    def _next_step(self) -> str:
        """What Claude should do once the helper has stopped."""
        if self.email_changed:
            return (
                "The contact email changed. Run resolve again so open-access copies are "
                "looked up with it, then the recheck step."
            )
        return "Run the recheck step." if self.added else "Nothing was added."


class _Handler(BaseHTTPRequestHandler):
    """Answers the report page. The names do_GET and do_POST are fixed by the base class."""

    server_version = "Athetize"
    timeout = 60

    def log_message(self, format, *args):  # the base class writes to stderr; stay quiet
        return

    def _answer(
        self, status: int, ctype: str, body: bytes, download: str = "", sandbox: bool = False
    ) -> None:
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        if download:
            self.send_header("Content-Disposition", f'attachment; filename="{download}"')
        if sandbox:
            self.send_header("Content-Security-Policy", "sandbox")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "same-origin")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, status: int, data: dict) -> None:
        self._answer(status, _JSON, json.dumps(data).encode("utf-8"))

    def _serve(self, method: str, routes: dict) -> None:
        app = cast(HelperServer, self.server).app
        app.last_seen = time.monotonic()
        try:
            route, query = app.check(method, self.path, self.headers)
            if method == "GET" and route.startswith("sources/"):
                self._source(app, urllib.parse.unquote(route[len("sources/") :]))
            elif route in routes:
                routes[route](app, query)
            else:
                raise Refused(404, "Not found.")
        except Refused as refused:
            self._json(refused.status, {"error": refused.message})

    def do_GET(self):
        self._serve(
            "GET",
            {
                "report.html": lambda app, q: self._answer(200, _HTML, app.report()),
                "api/ping": lambda app, q: self._json(200, app.ping()),
                "api/settings": lambda app, q: self._json(200, app.settings()),
                "word.docx": self._word,
            },
        )

    def do_POST(self):
        self._serve(
            "POST",
            {
                "api/upload": self._upload,
                "api/upload-for": self._upload_for,
                "api/known": self._known,
                "api/settings": self._settings,
                "api/choose": lambda app, q: self._json(200, app.choose()),
                "api/import": lambda app, q: self._json(200, app.take_in()),
                "api/done": self._done,
            },
        )

    def _word(self, app: OpenReport, query: dict) -> None:
        name, body = app.word()
        self._answer(200, _DOCX, body, download=safe_name(name))

    def _source(self, app: OpenReport, name: str) -> None:
        name, kind, body = app.source(name)
        download = safe_name(name) if kind == _DOCX else ""
        self._answer(200, kind, body, download=download, sandbox=kind == _HTML)

    def _upload(self, app: OpenReport, query: dict) -> None:
        length = self.headers.get("Content-Length") or ""
        if not length.isdigit():
            raise Refused(411, "The file's size was not given.")
        name = (query.get("name") or [""])[0]
        self._json(200, app.save(name, int(length), self.rfile))

    def _upload_for(self, app: OpenReport, query: dict) -> None:
        length = self.headers.get("Content-Length") or ""
        if not length.isdigit():
            raise Refused(411, "The file's size was not given.")
        ref_id = (query.get("ref") or [""])[0]
        name = (query.get("name") or [""])[0]
        self._json(200, app.save_for(ref_id, name, int(length), self.rfile))

    def _known(self, app: OpenReport, query: dict) -> None:
        length = self.headers.get("Content-Length") or ""
        if not length.isdigit() or int(length) > _MAX_LIST:
            raise Refused(413, "The list of files is too long.")
        self._json(200, app.known(self.rfile.read(int(length))))

    def _settings(self, app: OpenReport, query: dict) -> None:
        length = self.headers.get("Content-Length") or ""
        if not length.isdigit() or int(length) > _MAX_SETTING:
            raise Refused(413, "The setting is too long.")
        self._json(200, app.save_settings(self.rfile.read(int(length))))

    def _done(self, app: OpenReport, query: dict) -> None:
        app.finished = True
        self._json(200, {"ok": True, "added": len(app.added)})


class HelperServer(HTTPServer):
    """The helper for one check folder, listening on 127.0.0.1."""

    def __init__(self, work: Work, port: int = 0):
        super().__init__(("127.0.0.1", port), _Handler)
        self.timeout = 0.5
        self.app = OpenReport(work, self.server_address[1])


def run(server: HelperServer, idle_seconds: float) -> dict:
    """Serve until the page says it is finished or nothing has asked for a while."""
    app = server.app
    try:
        while not app.finished:
            server.handle_request()
            if time.monotonic() - app.last_seen > idle_seconds:
                return app.summary("idle")
        return app.summary("finished")
    finally:
        server.server_close()


def running_url(work: Work) -> str | None:
    """The address already showing this check's report, or None when no helper answers there."""
    note = work.p(RUNNING)
    if not note.is_file():
        return None
    url = json.loads(note.read_text("utf-8"))["url"]
    parts = urllib.parse.urlsplit(url)
    if parts.hostname != "127.0.0.1":
        raise SystemExit(f"{note} does not hold an address on this computer. Delete it.")
    conn = http.client.HTTPConnection("127.0.0.1", parts.port or 0, timeout=_PING_WAIT)
    try:
        conn.request("GET", parts.path.rsplit("/", 1)[0] + "/api/ping")
        reply = conn.getresponse()
        reply.read()
        return url if reply.status == 200 else None
    except (OSError, http.client.HTTPException):
        # The helper that wrote the note has stopped; a new one takes its place.
        return None
    finally:
        conn.close()


def _write_note(work: Work, url: str) -> None:
    """Record the address for the next ``open``. Only this user may read it: it has the token."""
    note = work.p(RUNNING)
    note.unlink(missing_ok=True)
    with open(os.open(note, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as fh:
        json.dump({"url": url}, fh)


def _remove_note(work: Work, url: str) -> None:
    """Remove the address, unless another helper has since written its own."""
    note = work.p(RUNNING)
    if note.is_file() and json.loads(note.read_text("utf-8"))["url"] == url:
        note.unlink()


def _announce(url: str, already_open: bool) -> None:
    """Open the address in the person's browser and print where it is."""
    opened = webbrowser.open(url)
    print(
        json.dumps(
            {
                "url": url,
                "opened_in_browser": opened,
                "already_running": already_open,
                "note": "The address works on this computer only."
                + ("" if opened else " No browser could be opened: give the person the address."),
            }
        ),
        flush=True,
    )


def cmd_open(args):
    """Open a finished report, whichever checks it holds, and take source files from its page."""
    work = Work(args.work)
    if not work.p("report.html").is_file():
        raise SystemExit(f"There is no report.html in {work.root}. Run a check first.")
    url = running_url(work)
    if url:
        _announce(url, already_open=True)
        return
    server = HelperServer(work, args.port)
    _write_note(work, server.app.url)
    try:
        _announce(server.app.url, already_open=False)
        out(run(server, args.idle_minutes * 60))
    finally:
        _remove_note(work, server.app.url)
