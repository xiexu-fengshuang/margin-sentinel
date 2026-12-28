"""Short-lived, loopback-only UI. Never serve a directory or accept file paths."""
from __future__ import annotations

import csv
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
from secrets import compare_digest, token_urlsafe
import threading
import time
import webbrowser

from .config import _unique_fields
from .ui import page_template
from .workbench import MAX_FILE, Session, encode


class WorkbenchServer(ThreadingHTTPServer):
    allow_reuse_address = False
    daemon_threads = True

    def __init__(self):
        self.page = page_template(Path(__file__).with_name("workbench.html")).encode("utf-8")
        self.token = token_urlsafe(32)
        self.session = Session()
        self.lock = threading.Lock()
        self.last_use = time.monotonic()
        super().__init__(("127.0.0.1", 0), Handler)
        self.host = f"127.0.0.1:{self.server_port}"
        self.origin = "http://" + self.host
        self.url = self.origin + "/#" + self.token
        self.timeout = 0.25

    def run(self, idle_seconds: float) -> None:
        while True:
            with self.lock:
                if self.session.closed or time.monotonic() - self.last_use >= idle_seconds:
                    return
            self.handle_request()

    def handle_error(self, request, client_address):
        # Keep design details out of stderr if a connection drops mid-transfer.
        pass


class Handler(BaseHTTPRequestHandler):
    server: WorkbenchServer
    timeout = 15
    server_version = "MarginSentinel"
    sys_version = ""

    def log_message(self, *args):
        pass

    def reply(self, content: bytes, kind="json", status=HTTPStatus.OK):
        mime = {"json": "application/json; charset=utf-8", "page": "text/html; charset=utf-8",
                "html": "application/octet-stream", "zip": "application/zip"}
        self.send_response(status)
        self.send_header("Content-Type", mime[kind])
        self.send_header("Content-Length", str(len(content)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        self.send_header("Content-Security-Policy", "default-src 'none'; style-src 'unsafe-inline'; "
                         "script-src 'unsafe-inline'; img-src data:; connect-src 'self'; frame-ancestors 'none'; "
                         "form-action 'none'; base-uri 'none'")
        if kind in ("html", "zip"):
            self.send_header("Content-Disposition", f'attachment; filename="review.{kind}"')
        self.end_headers()
        self.wfile.write(content)

    def reject(self, error: str, status=HTTPStatus.BAD_REQUEST):
        self.reply(encode({"ok": False, "error": error[:500]}), status=status)

    def do_GET(self):
        if self.headers.get_all("Host") != [self.server.host] or self.path != "/":
            self.reject("未找到页面", HTTPStatus.NOT_FOUND)
            return
        self.reply(self.server.page, "page")

    def do_POST(self):
        # The fragment is read by this tab, never sent via the HTTP request URL.
        # Origin + Host stop cross-site forms and host aliases. Do not enable CORS.
        token = self.headers.get("X-Margin-Session", "")
        if (self.headers.get_all("Host") != [self.server.host]
                or self.headers.get_all("Origin") != [self.server.origin]
                or not token.isascii() or not compare_digest(token, self.server.token)
                or self.headers.get_content_type() != "application/json"):
            self.reject("请使用启动窗口中完整的本机链接", HTTPStatus.FORBIDDEN)
            return
        if "Transfer-Encoding" in self.headers or len(self.headers.get_all("Content-Length", [])) != 1:
            self.reject("请使用带长度的请求")
            return
        try:
            size = int(self.headers["Content-Length"])
            if not 0 < size <= 4 * MAX_FILE + 4096:  # three base64 files, plus JSON
                self.reject("请求过大或为空", HTTPStatus.REQUEST_ENTITY_TOO_LARGE)
                return
            body = self.rfile.read(size)
            if len(body) != size:
                raise ValueError("文件传输中断，请重试")
            payload = json.loads(body.decode("utf-8"),
                                 object_pairs_hook=lambda pairs: _unique_fields(pairs, source="request"))
            with self.server.lock:
                self.server.last_use = time.monotonic()
                try:
                    result = self.server.session.request(self.path.removeprefix("/"), payload)
                finally:
                    self.server.last_use = time.monotonic()
                # Finish sending the close response before the main loop exits.
                if self.server.session.closed:
                    self.reply(result[1], result[0])
                    return
        except (UnicodeError, json.JSONDecodeError, csv.Error, RecursionError):
            self.reject("文件格式或编码不正确。网表和配置须为 UTF-8 JSON，BOM 须为制表符分隔文件。")
            return
        except ValueError as exc:
            self.reject(str(exc).encode("utf-8", errors="replace").decode())
            return
        except (ArithmeticError, TypeError, IndexError, KeyError, AttributeError):
            self.reject("数据结构或数值超出范围，请检查器件、引脚和配置。")
            return
        except OSError:
            self.reject("本机临时目录或文件读写失败，请检查磁盘空间和权限。", HTTPStatus.INTERNAL_SERVER_ERROR)
            return
        self.reply(result[1], result[0])


def launch(args) -> int:
    from .workbench_input import preload

    review = preload(args)
    with WorkbenchServer() as server:
        server.session.review = review
        del review
        server.last_use = time.monotonic()
        print(f"裕量哨兵 · 本机工作台\n{server.url}\n请勿分享会话链接。"
              "30 分钟未操作将退出，也可在页面中结束或按 Ctrl+C。", flush=True)
        if not args.no_browser:
            try:
                webbrowser.open(server.url)
            except (OSError, webbrowser.Error):
                print("如未自动打开，请在本机浏览器中打开上方链接。", flush=True)
        try:
            server.run(30 * 60)
        except KeyboardInterrupt:
            pass
    print("本机工作台已结束。")
    return 0
