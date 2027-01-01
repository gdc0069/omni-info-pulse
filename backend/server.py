"""Zero-dependency real-time daemon & HTTP server for cloud/self-hosted mode (GCP e2-micro / Docker / Linux).

Features:
- Serves the mobile-first PWA reader & life journal from docs/
- Background thread polling breaking news every N minutes + scheduled 07:30 / 12:30 / 21:00 CST digests
- REST API for live feed refresh (/api/refresh) and cross-device '12. 记录生活' journal sync (/api/journal)
"""

from __future__ import annotations

import json
import logging
import mimetypes
import queue
import threading
import time
from datetime import datetime
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Set
from urllib.parse import urlparse

from .config import CST, PROJECT_ROOT, Config
from .pipeline import run_pipeline
from .storage import Storage

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger("omni.server")

DOCS_DIR = PROJECT_ROOT / "docs"
_pipeline_lock = threading.Lock()
_sse_lock = threading.Lock()
_sse_clients: Set[queue.Queue] = set()


def _broadcast_event(event_name: str, payload: dict) -> None:
    msg = f"event: {event_name}\ndata: {json.dumps(payload, ensure_ascii=False)}\n\n"
    with _sse_lock:
        dead = []
        for q in list(_sse_clients):
            try:
                q.put_nowait(msg)
            except queue.Full:
                dead.append(q)
        for q in dead:
            _sse_clients.discard(q)


def _safe_run(mode: str, dry_run_push: bool = False) -> dict:
    with _pipeline_lock:
        res = run_pipeline(mode=mode, dry_run_push=dry_run_push)
    _broadcast_event(
        "feed_updated",
        {
            "mode": mode,
            "inserted_live": res.get("inserted_live", 0),
            "total_exported": res.get("total_exported", 0),
            "time_cst": datetime.now(CST).isoformat(timespec="seconds"),
        },
    )
    return res


def _scheduler_loop(cfg: Config, stop_event: threading.Event) -> None:
    """True real-time loop: polls breaking news every N minutes and fires 07:30 / 12:30 / 21:00 CST digests."""
    fired_slots: Set[str] = set()
    # Initial full sync on boot (no duplicate digest spam)
    try:
        _safe_run(mode="all", dry_run_push=True)
    except Exception as exc:
        logger.error("Initial sync error: %s", exc)

    interval_sec = max(60, cfg.breaking_poll_minutes * 60)
    last_breaking = time.monotonic()

    while not stop_event.is_set():
        now = datetime.now(CST)
        today = now.strftime("%Y-%m-%d")
        hm = (now.hour, now.minute)

        # Scheduled daily time slots (CST)
        for slot, target_hm in (("morning", (7, 30)), ("noon", (12, 30)), ("evening", (21, 0))):
            key = f"{today}:{slot}"
            if hm == target_hm and key not in fired_slots:
                fired_slots.add(key)
                logger.info("Triggering scheduled %s digest...", slot)
                try:
                    _safe_run(mode=slot, dry_run_push=False)
                except Exception as exc:
                    logger.error("Scheduled %s error: %s", slot, exc)

        # Real-time breaking news radar
        if time.monotonic() - last_breaking >= interval_sec:
            last_breaking = time.monotonic()
            try:
                _safe_run(mode="breaking", dry_run_push=False)
            except Exception as exc:
                logger.error("Breaking poll error: %s", exc)

        # Prune old slot keys
        if len(fired_slots) > 30:
            fired_slots = {k for k in fired_slots if k.startswith(today)}

        stop_event.wait(20)


def make_handler(cfg: Config):
    store = Storage(cfg.db_path, cfg.feed_json_path)

    class OmniHandler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args) -> None:
            logger.info("%s - %s", self.address_string(), format % args)

        def _send_json(self, status: int, data: dict) -> None:
            body = json.dumps(data, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Access-Control-Allow-Headers", "Content-Type, Authorization")
            self.send_header("Access-Control-Allow-Methods", "GET, POST, DELETE, OPTIONS")
            self.end_headers()
            self.wfile.write(body)

        def _check_journal_auth(self) -> bool:
            if not cfg.journal_sync_token:
                return True
            auth = self.headers.get("Authorization", "")
            token = auth.removeprefix("Bearer ").strip()
            return token == cfg.journal_sync_token

        def do_OPTIONS(self) -> None:
            self.send_response(HTTPStatus.NO_CONTENT)
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Access-Control-Allow-Headers", "Content-Type, Authorization")
            self.send_header("Access-Control-Allow-Methods", "GET, POST, DELETE, OPTIONS")
            self.end_headers()

        def do_GET(self) -> None:
            parsed = urlparse(self.path)
            path = parsed.path

            if path == "/api/health":
                self._send_json(
                    200,
                    {
                        "status": "ok",
                        "time_cst": datetime.now(CST).isoformat(timespec="seconds"),
                        "channels": cfg.configured_push_channels(),
                        "poll_minutes": cfg.breaking_poll_minutes,
                    },
                )
                return

            if path == "/api/feed":
                if cfg.feed_json_path.is_file():
                    raw = cfg.feed_json_path.read_bytes()
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json; charset=utf-8")
                    self.send_header("Cache-Control", "no-cache")
                    self.send_header("Access-Control-Allow-Origin", "*")
                    self.send_header("Content-Length", str(len(raw)))
                    self.end_headers()
                    self.wfile.write(raw)
                else:
                    self._send_json(404, {"error": "feed not generated yet"})
                return

            if path == "/api/stream":
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream; charset=utf-8")
                self.send_header("Cache-Control", "no-cache")
                self.send_header("Connection", "keep-alive")
                self.send_header("X-Accel-Buffering", "no")
                self.send_header("Access-Control-Allow-Origin", "*")
                self.end_headers()
                client_q: queue.Queue = queue.Queue(maxsize=16)
                with _sse_lock:
                    _sse_clients.add(client_q)
                try:
                    init_msg = (
                        f"event: connected\ndata: "
                        f"{json.dumps({'poll_minutes': cfg.breaking_poll_minutes, 'time_cst': datetime.now(CST).isoformat(timespec='seconds')}, ensure_ascii=False)}\n\n"
                    )
                    self.wfile.write(init_msg.encode("utf-8"))
                    self.wfile.flush()
                    while True:
                        try:
                            chunk = client_q.get(timeout=25)
                            self.wfile.write(chunk.encode("utf-8"))
                            self.wfile.flush()
                        except queue.Empty:
                            self.wfile.write(b": ping\n\n")
                            self.wfile.flush()
                except (BrokenPipeError, ConnectionResetError, OSError):
                    pass
                finally:
                    with _sse_lock:
                        _sse_clients.discard(client_q)
                return

            if path == "/api/journal":
                if not self._check_journal_auth():
                    self._send_json(401, {"error": "invalid sync token"})
                    return
                self._send_json(200, {"entries": store.list_journals()})
                return

            # Serve static files from docs/
            rel = path.lstrip("/") or "index.html"
            target = (DOCS_DIR / rel).resolve()
            if not str(target).startswith(str(DOCS_DIR.resolve())) or not target.is_file():
                target = DOCS_DIR / "index.html"
            if not target.is_file():
                self.send_error(404, "Not Found")
                return
            mime, _ = mimetypes.guess_type(str(target))
            raw = target.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", (mime or "application/octet-stream") + ("; charset=utf-8" if (mime or "").startswith("text/") or mime == "application/json" or mime == "application/javascript" else ""))
            self.send_header("Cache-Control", "no-cache" if target.suffix in (".json", ".html") else "public, max-age=3600")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def do_POST(self) -> None:
            parsed = urlparse(self.path)
            length = int(self.headers.get("Content-Length") or "0")
            raw_body = self.rfile.read(min(length, 1_000_000)) if length > 0 else b"{}"
            try:
                body = json.loads(raw_body.decode("utf-8") or "{}")
            except Exception:
                self._send_json(400, {"error": "invalid json"})
                return

            if parsed.path == "/api/refresh":
                mode = str(body.get("mode") or "all")
                if mode not in ("breaking", "all"):
                    mode = "all"
                res = _safe_run(mode=mode, dry_run_push=bool(body.get("no_push", True)))
                self._send_json(200, {"ok": True, "result": res})
                return

            if parsed.path == "/api/journal":
                if not self._check_journal_auth():
                    self._send_json(401, {"error": "invalid sync token"})
                    return
                if not str(body.get("body") or "").strip():
                    self._send_json(400, {"error": "body required"})
                    return
                saved = store.upsert_journal(body)
                self._send_json(200, {"ok": True, "entry": saved})
                return

            self._send_json(404, {"error": "unknown endpoint"})

        def do_DELETE(self) -> None:
            parsed = urlparse(self.path)
            if parsed.path.startswith("/api/journal/"):
                if not self._check_journal_auth():
                    self._send_json(401, {"error": "invalid sync token"})
                    return
                jid = parsed.path.removeprefix("/api/journal/").strip()
                deleted = store.delete_journal(jid)
                self._send_json(200, {"ok": deleted})
                return
            self._send_json(404, {"error": "unknown endpoint"})

    return OmniHandler


def run_server(no_scheduler: bool = False) -> None:
    cfg = Config.load()
    stop_event = threading.Event()
    if not no_scheduler:
        t = threading.Thread(target=_scheduler_loop, args=(cfg, stop_event), daemon=True)
        t.start()
        logger.info("Real-time breaking radar started (interval=%d min)", cfg.breaking_poll_minutes)

    httpd = ThreadingHTTPServer((cfg.server_host, cfg.server_port), make_handler(cfg))
    logger.info("Omni Info Pulse Server listening on http://%s:%d", cfg.server_host, cfg.server_port)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        stop_event.set()
        httpd.server_close()


if __name__ == "__main__":
    run_server()
