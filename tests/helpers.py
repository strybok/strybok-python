import json
import urllib.parse
from typing import Any, Callable, Dict, List, Optional, Tuple, Union

from strybok import HttpRequest, HttpResponse, Strybok

API_KEY = "lb_abcd1234_0123456789abcdefghijklmnopqrstuvwxyzABCD"
BASE_URL = "https://api.strybok.test"

Answer = Union[HttpResponse, BaseException]


class FakeApi:
    """A transport that records every request and answers with the next of ``answers``, or with
    ``default(request)``. Without an answer it fails the test loudly."""

    def __init__(
        self, *answers: Answer, default: Optional[Callable[[HttpRequest], HttpResponse]] = None
    ) -> None:
        self.answers: List[Answer] = list(answers)
        self.default = default
        self.requests: List[HttpRequest] = []
        self.sleeps: List[float] = []

    def __call__(self, request: HttpRequest) -> HttpResponse:
        self.requests.append(request)
        if self.answers:
            answer = self.answers.pop(0)
        elif self.default is not None:
            answer = self.default(request)
        else:
            raise AssertionError(f"unexpected request {request.method} {request.url}")
        if isinstance(answer, BaseException):
            raise answer
        return answer

    def paths(self) -> List[str]:
        return [urllib.parse.urlsplit(request.url).path for request in self.requests]

    def queries(self) -> List[List[Tuple[str, str]]]:
        return [
            urllib.parse.parse_qsl(urllib.parse.urlsplit(request.url).query)
            for request in self.requests
        ]

    def bodies(self) -> List[Any]:
        return [
            None if request.body is None else json.loads(request.body)
            for request in self.requests
        ]


def answer(
    body: Any = None, status: int = 200, headers: Optional[Dict[str, str]] = None
) -> HttpResponse:
    raw = b"" if body is None else (body if isinstance(body, bytes) else json.dumps(body).encode())
    return HttpResponse(
        status, {"content-type": "application/json", "x-request-id": "req_test_1", **(headers or {})}, raw
    )


def api_error(
    status: int,
    code: str,
    details: Optional[Dict[str, Any]] = None,
    headers: Optional[Dict[str, str]] = None,
) -> HttpResponse:
    body = {"error": {"code": code, "message": f"{code} message", "details": details or {}}}
    return answer(body, status, headers)


def make_client(api: FakeApi, **options: Any) -> Strybok:
    """A client on the fake transport whose waits are recorded in ``api.sleeps``, not slept."""
    options.setdefault("base_url", BASE_URL)
    if "access_token" not in options:
        options.setdefault("api_key", API_KEY)
    client = Strybok(transport=api, **options)
    client._http.sleep = api.sleeps.append
    return client
