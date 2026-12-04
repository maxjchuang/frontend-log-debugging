#!/usr/bin/env python3
"""Local browser log sink for frontend debugging."""

from __future__ import annotations

import argparse
import datetime as dt
import http.server
import json
import socketserver
import tempfile
import threading
from pathlib import Path
from typing import Any


class ThreadingHTTPServer(socketserver.ThreadingMixIn, http.server.HTTPServer):
    daemon_threads = True


def now_iso() -> str:
    return dt.datetime.now(dt.timezone.utc).astimezone().isoformat()


def make_debug_client(endpoint: str) -> str:
    return f"""(() => {{
  const endpoint = {json.dumps(endpoint)};
  window.__frontendDebugLog = (event, payload) => {{
    try {{
      fetch(endpoint, {{
        method: 'POST',
        mode: 'cors',
        headers: {{ 'content-type': 'application/json' }},
        body: JSON.stringify({{
          event,
          payload,
          href: window.location.href,
          time: new Date().toISOString(),
        }}),
      }}).catch(() => undefined);
    }} catch (_) {{}}
  }};
  console.info('[frontend-log-debugging] installed', endpoint);
}})();
"""


def build_handler(log_file: Path, endpoint: str):
    lock = threading.Lock()
    debug_client = make_debug_client(endpoint).encode("utf-8")

    class Handler(http.server.BaseHTTPRequestHandler):
        server_version = "FrontendLogDebugging/1.0"

        def log_message(self, fmt: str, *args: Any) -> None:
            print(f"[{now_iso()}] {self.address_string()} {fmt % args}")

        def add_cors_headers(self) -> None:
            self.send_header("access-control-allow-origin", "*")
            self.send_header("access-control-allow-methods", "GET,POST,OPTIONS")
            self.send_header("access-control-allow-headers", "content-type")
            self.send_header("access-control-max-age", "86400")

        def handle_options(self) -> None:
            self.send_response(204)
            self.add_cors_headers()
            self.end_headers()

        def handle_get(self) -> None:
            if self.path.startswith("/health"):
                body = json.dumps({"ok": True, "log_file": str(log_file)}).encode("utf-8")
                self.send_response(200)
                self.add_cors_headers()
                self.send_header("content-type", "application/json")
                self.send_header("content-length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return

            if self.path.startswith("/debug-client.js"):
                self.send_response(200)
                self.add_cors_headers()
                self.send_header("content-type", "application/javascript")
                self.send_header("content-length", str(len(debug_client)))
                self.end_headers()
                self.wfile.write(debug_client)
                return

            self.send_response(404)
            self.add_cors_headers()
            self.end_headers()

        def handle_post(self) -> None:
            if not self.path.startswith("/log"):
                self.send_response(404)
                self.add_cors_headers()
                self.end_headers()
                return

            length = int(self.headers.get("content-length", "0") or "0")
            raw = self.rfile.read(min(length, 1024 * 1024))
            try:
                payload: Any = json.loads(raw.decode("utf-8")) if raw else None
            except Exception:
                payload = {"raw": raw.decode("utf-8", errors="replace")}

            record = {
                "receivedAt": now_iso(),
                "client": self.client_address[0],
                "userAgent": self.headers.get("user-agent"),
                "payload": payload,
            }
            with lock:
                with log_file.open("a", encoding="utf-8") as f:
                    f.write(json.dumps(record, ensure_ascii=False, separators=(",", ":")) + "\n")

            body = b'{"ok":true}'
            self.send_response(200)
            self.add_cors_headers()
            self.send_header("content-type", "application/json")
            self.send_header("content-length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    setattr(Handler, "do_OPTIONS", Handler.handle_options)
    setattr(Handler, "do_GET", Handler.handle_get)
    setattr(Handler, "do_POST", Handler.handle_post)

    return Handler


def main() -> None:
    parser = argparse.ArgumentParser(description="Start a local HTTP server for frontend debug logs.")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--dir", default="")
    args = parser.parse_args()

    log_dir = Path(args.dir) if args.dir else Path(tempfile.mkdtemp(prefix="frontend-log-debugging-", dir="/tmp"))
    log_dir.mkdir(parents=True, exist_ok=True)
    log_file = log_dir / "browser.log.jsonl"
    endpoint = f"http://{args.host}:{args.port}/log"
    handler = build_handler(log_file, endpoint)

    server = ThreadingHTTPServer((args.host, args.port), handler)
    print(f"log_dir={log_dir}")
    print(f"log_file={log_file}")
    print(f"post_endpoint={endpoint}")
    print(f"debug_client=http://{args.host}:{args.port}/debug-client.js")
    print("Press Ctrl-C to stop.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nstopping")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
