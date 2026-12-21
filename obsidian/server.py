"""Local HTTP server: JSON API + dashboard static files."""

from __future__ import annotations

import json
import mimetypes
import os
import re
import sys
import traceback
import urllib.parse
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from . import config, service
from .config import APP_NAME, VERSION, integrations_status
from .report import render_markdown
from .store import Store

WEB_DIR = Path(__file__).resolve().parent / "web"
ID_RE = re.compile(r"^(an|job)_[a-f0-9]{10}$")
MAX_BODY = 64 * 1024

STAGES = [
    {"key": "scout", "name": "Scout", "status": "online", "detail": "Public channel, upload and trend collector"},
    {"key": "analyst", "name": "Analyst", "status": "online", "detail": "Demand, competitor and opportunity scoring"},
    {"key": "blueprint", "name": "Blueprint", "status": "online", "detail": "Structural DNA and original remix brief"},
    {"key": "writer", "name": "Writer", "status": "next", "detail": "Script, fact-check and originality gate"},
    {"key": "forge", "name": "Forge", "status": "next", "detail": "Voice, visuals, captions, motion and render"},
    {"key": "publisher", "name": "Publisher", "status": "locked", "detail": "YouTube OAuth, scheduling and auto-publish"},
    {"key": "learning", "name": "Learning", "status": "locked", "detail": "Analytics feedback and posting-time optimisation"},
]


class AppState:
    def __init__(self, store: Store, data_root: Path | None = None):
        self.store = store
        self.data_root = data_root or config.data_dir()
        self.executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="obsidian-job")


def _run_job(state: AppState, job_id: str, query: str, limit: int) -> None:
    store = state.store
    try:
        store.update_job(job_id, status="running", stage="Starting scan", progress=2)

        def progress(stage: str, pct: int) -> None:
            store.update_job(job_id, stage=stage, progress=max(2, min(99, int(pct))))

        analysis = service.analyze_query(query, progress=progress, competitor_limit=limit)
        store.save_analysis(analysis)
        store.update_job(job_id, status="done", stage="Analysis complete", progress=100, analysis_id=analysis["id"], error=None)
    except Exception as exc:  # noqa: BLE001 - background job must capture every failure
        message = str(exc) or exc.__class__.__name__
        store.update_job(job_id, status="error", stage="Failed", error=message[:600])
        if os.environ.get("OBSIDIAN_VERBOSE"):
            traceback.print_exc()


def _safe_int(value: str | None, default: int, lo: int, hi: int) -> int:
    try:
        return max(lo, min(hi, int(value))) if value is not None else default
    except (TypeError, ValueError):
        return default


class Handler(BaseHTTPRequestHandler):
    server_version = f"{APP_NAME}/{VERSION}"
    state: AppState  # attached by make_server

    # ---- response helpers --------------------------------------------------------------

    def _send(self, status: int, body: bytes, content_type: str, extra: dict[str, str] | None = None) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        if extra:
            for k, v in extra.items():
                self.send_header(k, v)
        self.end_headers()
        if self.command != "HEAD":
            try:
                self.wfile.write(body)
            except (BrokenPipeError, ConnectionResetError):
                pass

    def _json(self, status: int, data: Any) -> None:
        body = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self._send(status, body, "application/json; charset=utf-8", {"Cache-Control": "no-store"})

    def _error(self, status: int, message: str, code: str = "error") -> None:
        self._json(status, {"ok": False, "error": message, "code": code})

    def _read_json(self) -> dict[str, Any] | None:
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            return None
        if length <= 0 or length > MAX_BODY:
            return None
        raw = self.rfile.read(length)
        try:
            data = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            return None
        return data if isinstance(data, dict) else None

    # ---- routing -----------------------------------------------------------------------

    def do_GET(self) -> None:  # noqa: N802
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        query = urllib.parse.parse_qs(parsed.query)
        try:
            if path.startswith("/api/"):
                self._api_get(path, query)
            else:
                self._serve_static(path)
        except Exception as exc:  # noqa: BLE001
            if os.environ.get("OBSIDIAN_VERBOSE"):
                traceback.print_exc()
            self._error(500, f"Internal error: {exc.__class__.__name__}")

    def do_HEAD(self) -> None:  # noqa: N802
        self.do_GET()

    def do_POST(self) -> None:  # noqa: N802
        parsed = urllib.parse.urlparse(self.path)
        if parsed.path != "/api/analyze":
            self._error(404, "Unknown endpoint", "not_found")
            return
        data = self._read_json()
        if data is None:
            self._error(400, "Request body must be a JSON object.", "bad_json")
            return
        raw_query = data.get("query")
        if not isinstance(raw_query, str) or not raw_query.strip():
            self._error(400, "Provide a YouTube video URL, channel URL, @handle or channel name.", "missing_query")
            return
        q = raw_query.strip()
        if len(q) > 400:
            self._error(400, "Query is too long (max 400 characters).", "query_too_long")
            return
        limit = _safe_int(str(data.get("competitor_limit", 20)), 20, 5, 20)
        job = self.state.store.create_job(q, limit)
        self.state.executor.submit(_run_job, self.state, job["id"], q, limit)
        self._json(202, {"ok": True, "job": job})

    def do_DELETE(self) -> None:  # noqa: N802
        parsed = urllib.parse.urlparse(self.path)
        m = re.fullmatch(r"/api/analyses/(an_[a-f0-9]{10})", parsed.path)
        if not m:
            self._error(404, "Unknown endpoint", "not_found")
            return
        deleted = self.state.store.delete_analysis(m.group(1))
        if deleted:
            self._json(200, {"ok": True, "deleted": m.group(1)})
        else:
            self._error(404, "Analysis not found", "not_found")

    def _api_get(self, path: str, query: dict[str, list[str]]) -> None:
        store = self.state.store
        if path == "/api/health":
            self._json(200, {
                "ok": True,
                "app": APP_NAME,
                "version": VERSION,
                "integrations": integrations_status(),
                "stages": STAGES,
                "time": service.now_iso(),
            })
            return
        if path == "/api/overview":
            stats = store.stats()
            self._json(200, {
                "ok": True,
                "stats": stats,
                "jobs": store.list_jobs(limit=8),
                "analyses": store.list_analyses(limit=12),
                "stages": STAGES,
                "integrations": integrations_status(),
            })
            return
        if path == "/api/analyses":
            limit = _safe_int((query.get("limit") or ["100"])[0], 100, 1, 500)
            self._json(200, {"ok": True, "analyses": store.list_analyses(limit)})
            return
        m = re.fullmatch(r"/api/analyses/(an_[a-f0-9]{10})", path)
        if m:
            analysis = store.get_analysis(m.group(1))
            if not analysis:
                self._error(404, "Analysis not found", "not_found")
                return
            self._json(200, {"ok": True, "analysis": analysis})
            return
        m = re.fullmatch(r"/api/analyses/(an_[a-f0-9]{10})/report\.md", path)
        if m:
            analysis = store.get_analysis(m.group(1))
            if not analysis:
                self._error(404, "Analysis not found", "not_found")
                return
            md = render_markdown(analysis).encode("utf-8")
            download = (query.get("download") or ["0"])[0] == "1"
            extra = {"Cache-Control": "no-store"}
            if download:
                extra["Content-Disposition"] = f'attachment; filename="obsidian-{m.group(1)}.md"'
            self._send(200, md, "text/markdown; charset=utf-8", extra)
            return
        m = re.fullmatch(r"/api/jobs/(job_[a-f0-9]{10})", path)
        if m:
            job = store.get_job(m.group(1))
            if not job:
                self._error(404, "Job not found", "not_found")
                return
            self._json(200, {"ok": True, "job": job})
            return
        if path == "/api/jobs":
            self._json(200, {"ok": True, "jobs": store.list_jobs(limit=20)})
            return
        if path == "/api/schedule":
            self._json(200, {"ok": True, "unlocked": False, "slots": [], "detail": "Scheduling unlocks in the Publisher build after YouTube OAuth is connected."})
            return
        if path == "/api/config":
            self._json(200, {"ok": True, "integrations": integrations_status(), "stages": STAGES, "app": APP_NAME, "version": VERSION})
            return
        self._error(404, "Unknown API endpoint", "not_found")

    def _serve_static(self, path: str) -> None:
        rel = "index.html" if path in ("", "/") else path.lstrip("/")
        # SPA-style fallback for extension-less client routes.
        candidate = (WEB_DIR / rel).resolve()
        try:
            candidate.relative_to(WEB_DIR.resolve())
        except ValueError:
            self._error(403, "Forbidden", "forbidden")
            return
        if not candidate.is_file():
            if "." not in Path(rel).name:
                candidate = WEB_DIR / "index.html"
            else:
                self._error(404, "Not found", "not_found")
                return
        try:
            body = candidate.read_bytes()
        except OSError:
            self._error(404, "Not found", "not_found")
            return
        ctype = mimetypes.guess_type(str(candidate))[0] or "application/octet-stream"
        if ctype.startswith("text/") or ctype in ("application/javascript", "application/json", "image/svg+xml"):
            ctype += "; charset=utf-8"
        self._send(200, body, ctype, {"Cache-Control": "no-cache"})

    def log_message(self, fmt: str, *args: Any) -> None:  # quiet by default
        if os.environ.get("OBSIDIAN_VERBOSE"):
            sys.stderr.write("[obsidian] " + (fmt % args) + "\n")


class ObsidianServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True


def make_server(host: str = "127.0.0.1", port: int = 4317, store: Store | None = None) -> ObsidianServer:
    store = store or Store()
    store.fail_stale_jobs()
    state = AppState(store)

    class BoundHandler(Handler):
        pass

    BoundHandler.state = state
    httpd = ObsidianServer((host, port), BoundHandler)
    httpd.state = state  # type: ignore[attr-defined]
    return httpd


def serve(host: str | None = None, port: int | None = None, open_browser: bool = False) -> None:
    port_env = os.environ.get("PORT", "").strip()
    host = host or os.environ.get("OBSIDIAN_HOST", "").strip() or ("0.0.0.0" if port_env else "127.0.0.1")
    port = int(port if port is not None else (port_env or 4317))
    httpd = make_server(host, port)
    url = f"http://{host}:{port}/"
    print(f"{APP_NAME} dashboard running at {url}")
    print("Press Ctrl+C to stop.")
    if open_browser:
        import webbrowser

        webbrowser.open(url)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping OBSIDIAN.")
    finally:
        httpd.state.executor.shutdown(wait=False, cancel_futures=True)  # type: ignore[attr-defined]
        httpd.server_close()
