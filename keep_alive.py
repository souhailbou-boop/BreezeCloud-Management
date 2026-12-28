import asyncio
import os
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import aiohttp


class _HealthHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.end_headers()
        self.wfile.write(b"ok")

    def do_HEAD(self):
        self.send_response(200)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.end_headers()

    def log_message(self, format, *args):
        return


def start_health_server():
    port = int(os.getenv("PORT", "10000"))
    server = ThreadingHTTPServer(("0.0.0.0", port), _HealthHandler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    print(f"[keepalive] Health server listening on 0.0.0.0:{port}")


async def keepalive_loop():
    """Optional self-ping loop when KEEP_ALIVE_URL or RENDER_EXTERNAL_URL is set."""
    url = (os.getenv("KEEP_ALIVE_URL") or os.getenv("RENDER_EXTERNAL_URL") or "").strip()
    if not url:
        return
    interval = max(30, int(os.getenv("KEEP_ALIVE_INTERVAL", "240")))
    async with aiohttp.ClientSession() as session:
        while True:
            try:
                async with session.get(url, timeout=aiohttp.ClientTimeout(total=15)) as resp:
                    print(f"[keepalive] GET {url} -> {resp.status}")
            except Exception as exc:
                print(f"[keepalive] ping failed: {exc}")
            await asyncio.sleep(interval)
