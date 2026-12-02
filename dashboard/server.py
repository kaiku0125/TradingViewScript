"""Serve the web dashboard on 127.0.0.1.

    python3 dashboard/server.py [--port 8787] [--no-browser]

Every 60 seconds a background thread fetches the quotes, rereads PNLRebalance when its
modification time changed, and recomputes the snapshot that GET /api/snapshot returns.
The service never writes a file.
"""

import argparse
import json
import sys
import threading
import traceback
import webbrowser
from datetime import datetime
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Callable, Optional

DASHBOARD_DIR = Path(__file__).resolve().parent
REPO_ROOT = DASHBOARD_DIR.parent
# `python3 dashboard/server.py` puts dashboard/ first on sys.path; the modules below import from the repo root.
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from dashboard.prices import REFERENCE_READERS, TAIPEI_TZ, PriceFeed  # noqa: E402
from dashboard.snapshot import Result, evaluate, snapshot_json  # noqa: E402
from dashboard.source import SourceData, SourceError, load_source  # noqa: E402

HOST = "127.0.0.1"
DEFAULT_PORT = 8787
REFRESH_SECONDS = 60
SOURCE_PATH = REPO_ROOT / "PNLRebalance"
STATIC_DIR = DASHBOARD_DIR / "static"


class Service:
    """Holds the latest snapshot. ``refresh`` runs one round; the HTTP handlers only read."""

    def __init__(self, source_path: Path, feed: PriceFeed, now: Callable[[], datetime] = lambda: datetime.now(TAIPEI_TZ)):
        self._source_path = Path(source_path)
        self._feed = feed
        self._now = now
        self._source_mtime: Optional[int] = None
        self._source: Optional[SourceData] = None
        self._source_error: Optional[str] = None
        self._last: Optional[Result] = None
        self._lock = threading.Lock()
        self._body = self._encode(snapshot_json(None, False, {}, None, now()))

    def snapshot_body(self) -> bytes:
        with self._lock:
            return self._body

    def refresh(self) -> None:
        self._reload_source_if_changed()
        quotes = self._feed.refresh()
        now = self._now()
        result = evaluate(self._source, quotes, now)
        if result is not None:
            self._last = result
        body = self._encode(snapshot_json(self._last, result is not None, quotes, self._source_error, now))
        with self._lock:
            self._body = body

    def run_forever(self, stop: threading.Event) -> None:
        while not stop.wait(REFRESH_SECONDS):
            try:
                self.refresh()
            except Exception:
                traceback.print_exc()

    def _reload_source_if_changed(self) -> None:
        try:
            mtime = self._source_path.stat().st_mtime_ns
        except OSError as error:
            self._source_mtime = None
            self._source_error = f"{type(error).__name__}: {error}"
            return
        if mtime == self._source_mtime:
            return
        self._source_mtime = mtime
        try:
            self._source = load_source(self._source_path)
        except SourceError as error:
            self._source_error = "；".join(error.problems)
        except Exception as error:
            self._source_error = f"{type(error).__name__}: {error}"
        else:
            self._source_error = None

    @staticmethod
    def _encode(snapshot: dict) -> bytes:
        return json.dumps(snapshot, ensure_ascii=False, allow_nan=False).encode("utf-8")


class Handler(SimpleHTTPRequestHandler):
    extensions_map = {
        **SimpleHTTPRequestHandler.extensions_map,
        ".html": "text/html; charset=utf-8",
        ".js": "text/javascript; charset=utf-8",
        ".css": "text/css; charset=utf-8",
    }

    def __init__(self, *args, service: Service, **kwargs):
        self.service = service
        super().__init__(*args, directory=str(STATIC_DIR), **kwargs)

    def do_GET(self) -> None:
        if self.path.split("?", 1)[0] == "/api/snapshot":
            body = self.service.snapshot_body()
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)
            return
        super().do_GET()

    def end_headers(self) -> None:
        # Static files revalidate on every load, so an edited app.js shows up without a hard refresh.
        if not getattr(self, "path", "").startswith("/api/"):
            self.send_header("Cache-Control", "no-cache")
        super().end_headers()

    def log_message(self, format: str, *args) -> None:
        pass


def make_server(service: Service, port: int) -> ThreadingHTTPServer:
    return ThreadingHTTPServer((HOST, port), partial(Handler, service=service))


def main(argv: Optional[list] = None) -> int:
    parser = argparse.ArgumentParser(description="Serve the web dashboard on 127.0.0.1.")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    parser.add_argument("--no-browser", action="store_true", help="do not open a browser window")
    args = parser.parse_args(argv)

    service = Service(SOURCE_PATH, PriceFeed(references=REFERENCE_READERS))
    try:
        httpd = make_server(service, args.port)
    except OSError as error:
        print(f"無法在 {HOST}:{args.port} 啟動：{error}", file=sys.stderr)
        return 1

    url = f"http://{HOST}:{args.port}/"
    print(f"讀取 {SOURCE_PATH} 並抓取報價…", flush=True)
    service.refresh()
    stop = threading.Event()
    threading.Thread(target=service.run_forever, args=(stop,), daemon=True).start()
    print(f"儀表板：{url}（Ctrl+C 結束）", flush=True)
    if not args.no_browser:
        webbrowser.open(url)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        stop.set()
        httpd.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
