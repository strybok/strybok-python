"""The default transport against a real HTTP server on 127.0.0.1."""

import json
import socket
import socketserver
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Dict, Iterator, List, Tuple

import pytest

from strybok import (
    Strybok,
    StrybokApiError,
    StrybokNetworkError,
    StrybokNotFoundError,
    StrybokTimeoutError,
)

API_KEY = "lb_abcd1234_0123456789abcdefghijklmnopqrstuvwxyzABCD"


class Handler(BaseHTTPRequestHandler):
    seen: List[Tuple[str, str, Dict[str, str], bytes]] = []

    def log_message(self, format: str, *args: Any) -> None:
        pass

    def answer(self, status: int, body: bytes, headers: Dict[str, str]) -> None:
        self.send_response(status)
        for name, value in headers.items():
            self.send_header(name, value)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def handle_any(self) -> None:
        length = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(length) if length else b""
        Handler.seen.append((self.command, self.path, dict(self.headers.items()), body))
        if self.path.startswith("/v1/apps/app_1"):
            self.answer(
                200,
                json.dumps({"id": "app_1", "name": "Café"}).encode(),
                {"Content-Type": "application/json", "X-Request-Id": "req_ok"},
            )
        elif self.path.startswith("/v1/links/missing"):
            error = {"error": {"code": "NOT_FOUND", "message": "Link not found", "details": {}}}
            self.answer(
                404,
                json.dumps(error).encode(),
                {"Content-Type": "application/json", "X-Request-Id": "req_404"},
            )
        elif self.path.startswith("/v1/apps/moved"):
            self.answer(302, b"", {"Location": "http://example.com/elsewhere"})
        elif self.path.startswith("/v1/apps/slow"):
            time.sleep(1.0)
            self.answer(200, b"{}", {"Content-Type": "application/json"})
        else:
            self.answer(500, b"", {})

    do_GET = handle_any
    do_POST = handle_any


class Server(ThreadingHTTPServer):
    def server_bind(self) -> None:
        # HTTPServer looks up the host's full name here, which can wait for DNS for half a
        # minute; the name is not needed.
        socketserver.TCPServer.server_bind(self)
        self.server_name, self.server_port = "127.0.0.1", self.server_address[1]


@pytest.fixture(scope="module")
def server() -> Iterator[str]:
    httpd = Server(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{httpd.server_address[1]}"
    httpd.shutdown()
    httpd.server_close()


def test_sends_the_request_and_reads_the_answer(server: str) -> None:
    Handler.seen.clear()
    client = Strybok(api_key=API_KEY, base_url=server)
    assert client.apps.get("app_1") == {"id": "app_1", "name": "Café"}
    assert client.links.create("app_1", {"routePath": "/a", "title": "Київ"})["id"] == "app_1"
    method, path, headers, body = Handler.seen[-1]
    assert (method, path) == ("POST", "/v1/apps/app_1/links")
    assert headers["Authorization"] == f"Bearer {API_KEY}"
    assert headers["Content-Type"] == "application/json"
    assert headers["Idempotency-Key"].startswith('"')
    assert headers["User-Agent"].startswith("strybok-python/")
    assert json.loads(body) == {"routePath": "/a", "title": "Київ"}


def test_reads_error_answers(server: str) -> None:
    with pytest.raises(StrybokNotFoundError) as raised:
        Strybok(api_key=API_KEY, base_url=server).links.get("missing")
    assert raised.value.code == "NOT_FOUND"
    assert raised.value.request_id == "req_404"


def test_never_follows_a_redirect(server: str) -> None:
    Handler.seen.clear()
    with pytest.raises(StrybokApiError) as raised:
        Strybok(api_key=API_KEY, base_url=server).apps.get("moved")
    assert raised.value.status == 302
    assert len(Handler.seen) == 1


def test_times_out(server: str) -> None:
    client = Strybok(api_key=API_KEY, base_url=server, timeout=0.2, max_retries=0)
    with pytest.raises(StrybokTimeoutError):
        client.apps.get("slow")


def test_a_refused_connection_is_a_network_error() -> None:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    client = Strybok(api_key=API_KEY, base_url=f"http://127.0.0.1:{port}", max_retries=1)
    client._http.sleep = lambda seconds: None
    with pytest.raises(StrybokNetworkError) as raised:
        client.apps.get("app_1")
    assert isinstance(raised.value.__cause__, OSError)
