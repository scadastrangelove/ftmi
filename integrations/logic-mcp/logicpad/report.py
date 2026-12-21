"""Local read-only inventory server. Never dispatch MCP or AX actions via HTTP."""

import json
import secrets
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from .inventory import render


def create_server(inventory, lock):
    token = "/" + secrets.token_urlsafe(24) + "/"
    cache = [0, None]

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            if (
                self.headers.get("Host") != host
                or self.path not in (token, token + "snapshot")
                or self.headers.get("Sec-Fetch-Site", "none") not in ("same-origin", "none")
            ):
                return self.send_error(404)
            snapshot = self.path.endswith("/snapshot")
            with lock:
                if cache[1] is None or time.monotonic() - cache[0] > 1:
                    try:
                        cache[:] = [time.monotonic(), inventory.snapshot()]
                    except (ValueError, RuntimeError, OSError):
                        return self.send_error(503)
                data = cache[1]
            content = json.dumps(data, ensure_ascii=False) if snapshot else render(data, live=True)
            body = content.encode("utf-8")
            self.send_response(200)
            self.send_header(
                "Content-Type", ("application/json" if snapshot else "text/html") + "; charset=utf-8"
            )
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header(
                "Content-Security-Policy",
                "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'",
            )
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(body)

    httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    host = "127.0.0.1:" + str(httpd.server_port)
    return httpd, f"http://{host}{token}"


class LiveReport:
    def __init__(self, inventory, lock):
        self.inventory = inventory
        self.lock = lock
        self.server = None
        self.url = None

    def open(self):
        if not self.server:
            self.server, self.url = create_server(self.inventory, self.lock)
            threading.Thread(target=self.server.serve_forever, daemon=True).start()
        return dict(open=True, url=self.url, note="Read-only. Stops on close or when this MCP process exits.")

    def close(self):
        if self.server:
            self.server.shutdown()
            self.server.server_close()
            self.server = None
            self.url = None
        return dict(open=False)
