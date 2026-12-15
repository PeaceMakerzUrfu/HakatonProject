"""Локальный HTTP-сервер без внешних зависимостей и доступа к произвольным файлам."""

import json
import sys
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread

from drc.runtime import TransitionError
from drc.ui.service import InputError, api, load_settings

ASSETS = {
    "/": ("index.html", "text/html"),
    "/style.css": ("style.css", "text/css"),
    "/app.js": ("app.js", "text/javascript"),
    "/graph.js": ("graph.js", "text/javascript"),
}
MAX_BODY = 1024 * 1024


class LocalServer(ThreadingHTTPServer):
    def __init__(self):
        super().__init__(("127.0.0.1", 0), Handler)
        self.host = f"127.0.0.1:{self.server_port}"
        self.last_seen = time.monotonic()

    def service_actions(self):
        if time.monotonic() - self.last_seen > 600:
            self.last_seen = time.monotonic()
            Thread(target=self.shutdown, daemon=True).start()


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass  # pythonw не имеет stderr

    def send(self, body, status=200, mime="application/json"):
        if not isinstance(body, bytes):
            body = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", mime + "; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; style-src 'self' 'unsafe-inline'; "
            "frame-ancestors 'none'; base-uri 'none'; object-src 'none'; form-action 'none'",
        )
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.headers.get("Host") != self.server.host or self.path not in ASSETS:
            return self.send({}, 404)
        name, mime = ASSETS[self.path]
        self.send(Path(__file__).with_name(name).read_bytes(), mime=mime)

    def do_POST(self):
        if (
            self.headers.get("Host") != self.server.host
            or self.headers.get("Origin") != "http://" + self.server.host
            or self.headers.get_content_type() != "application/json"
            or not self.path.startswith("/api/")
        ):
            return self.send({}, 403)
        self.server.last_seen = time.monotonic()
        try:
            size = int(self.headers.get("Content-Length", 0))
            if not 0 < size <= MAX_BODY:
                return self.send({"error": "Недопустимый размер запроса (до 1 МБ)."}, 413)
            data = json.loads(self.rfile.read(size))
            if not isinstance(data, dict):
                raise InputError("Ожидался JSON-объект.")
            action = self.path.removeprefix("/api/")
            if action == "stop":
                self.send({})
                self.server.shutdown()
                return
            result = {} if action == "ping" else api(action, data)
        except (InputError, TransitionError) as error:
            return self.send({"error": str(error)}, 400)
        except (ValueError, KeyError, TypeError, AttributeError, IndexError, RecursionError):
            return self.send({"error": "Проверьте формат исходных данных."}, 400)
        except Exception:
            return self.send({"error": "Сбой обработки. Проверьте комплектность проекта."}, 500)
        self.send(result)


def launch():
    load_settings()
    with LocalServer() as server:
        url = f"http://{server.host}/"
        if sys.stdout:
            print(url, flush=True)
        if not webbrowser.open(url) and not sys.stdout:
            import ctypes

            ctypes.windll.user32.MessageBoxW(0, f"Откройте в браузере {url}", "DRC", 64)
        server.serve_forever()


if __name__ == "__main__":
    launch()
