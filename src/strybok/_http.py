import http.client
import json
import math
import random
import re
import socket
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from email.message import Message
from email.utils import parsedate_to_datetime
from typing import IO, Any, Callable, Dict, Mapping, NamedTuple, Optional, Sequence, Type, Union

from ._operations import Operation
from ._version import __version__
from .errors import (
    StrybokApiError,
    StrybokConflictError,
    StrybokError,
    StrybokForbiddenError,
    StrybokNetworkError,
    StrybokNotFoundError,
    StrybokRateLimitedError,
    StrybokServerError,
    StrybokTimeoutError,
    StrybokUnauthorizedError,
    StrybokValidationError,
)

USER_AGENT = f"strybok-python/{__version__}"
#: The first retry waits 0.25-0.5 s, each later one twice as long, at most 8 s.
INITIAL_BACKOFF = 0.5
MAX_BACKOFF = 8.0
#: 5xx answers that say the server lacks a setting: another attempt cannot succeed.
PERMANENT_SERVER_CODES = frozenset(
    {"WEBHOOKS_NOT_CONFIGURED", "CUSTOM_DOMAINS_NOT_CONFIGURED", "ATTESTATION_NOT_CONFIGURED"}
)
_KEY = re.compile(r"[\x20-\x7e]{1,255}")


class HttpRequest(NamedTuple):
    """One request, as a transport receives it."""

    method: str
    url: str
    headers: Dict[str, str]
    body: Optional[bytes]
    #: Seconds, for connecting and for each read.
    timeout: float


class HttpResponse(NamedTuple):
    """One answer, as a transport returns it."""

    status: int
    #: Header names in lower case.
    headers: Mapping[str, str]
    body: bytes


#: HTTP transport: raises ``OSError`` (``TimeoutError`` for a timeout) when there is no answer.
Transport = Callable[[HttpRequest], HttpResponse]

QueryValue = Union[str, int, Sequence[str], None]


class _NoRedirects(urllib.request.HTTPRedirectHandler):
    """The API never redirects; following one would send the credentials somewhere else."""

    def redirect_request(
        self,
        req: urllib.request.Request,
        fp: IO[bytes],
        code: int,
        msg: str,
        headers: Message,
        newurl: str,
    ) -> Optional[urllib.request.Request]:
        return None


_OPENER = urllib.request.build_opener(_NoRedirects)


def _lower(headers: Message) -> Dict[str, str]:
    return {name.lower(): value for name, value in headers.items()}


def urllib_transport(request: HttpRequest) -> HttpResponse:
    """The default transport: ``urllib.request`` with the system's certificates, no redirects."""
    req = urllib.request.Request(
        request.url, data=request.body, headers=request.headers, method=request.method
    )
    try:
        with _OPENER.open(req, timeout=request.timeout) as response:
            return HttpResponse(response.status, _lower(response.headers), response.read())
    except urllib.error.HTTPError as error:
        try:
            body = error.read()
        finally:
            error.close()
        return HttpResponse(error.code, _lower(error.headers), body)


def check_idempotency_key(key: object) -> str:
    if not isinstance(key, str) or not _KEY.fullmatch(key):
        raise ValueError(
            "Strybok: idempotency_key must be 1 to 255 printable ASCII characters, such as a UUID"
        )
    return key


def format_idempotency_key(key: str) -> str:
    """A Structured Field String, as the IETF draft defines ``Idempotency-Key``."""
    escaped = key.replace("\\", "\\\\").replace('"', '\\"')
    return f'"{escaped}"'


class Http:
    def __init__(
        self,
        *,
        base_url: str,
        token: str,
        timeout: float,
        max_retries: int,
        max_retry_after: float,
        transport: Transport,
    ) -> None:
        self._base_url = base_url
        self._token = token
        self._timeout = timeout
        self._max_retries = max_retries
        self._max_retry_after = max_retry_after
        self._transport = transport
        #: Replaced by tests.
        self.sleep: Callable[[float], None] = time.sleep

    def request(
        self,
        operation: Operation,
        params: Mapping[str, str],
        *,
        query: Optional[Mapping[str, QueryValue]] = None,
        body: Any = None,
        idempotency_key: Optional[str] = None,
        timeout: Optional[float] = None,
        max_retries: Optional[int] = None,
    ) -> Any:
        """Sends one call and retries it while that is safe: after a failure without an answer
        and after a 5xx unless the operation must not run twice (``retry == "once"``), after
        ``429`` always, and after ``409 IDEMPOTENCY_KEY_IN_USE`` for creates. ``Retry-After`` is
        honoured up to ``max_retry_after``; otherwise the waits grow exponentially, with jitter.
        """
        path = _build_path(operation.path, params)
        url = self._base_url + path + _build_query(query or {})
        attempt_timeout = positive("timeout", timeout, self._timeout)
        retries = whole("max_retries", max_retries, self._max_retries)

        key: Optional[str] = None
        if operation.retry == "create":
            key = (
                check_idempotency_key(idempotency_key)
                if idempotency_key is not None
                else str(uuid.uuid4())
            )
        headers = {
            "Accept": "application/json",
            "Authorization": f"Bearer {self._token}",
            "User-Agent": USER_AGENT,
        }
        data: Optional[bytes] = None
        if body is not None:
            data = json.dumps(body, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
            headers["Content-Type"] = "application/json"
        if key is not None:
            headers["Idempotency-Key"] = format_idempotency_key(key)
        where = _Where(operation.method, path, key)

        attempt = 0
        while True:
            error: StrybokError
            wait = _backoff(attempt)
            try:
                response = self._transport(
                    HttpRequest(operation.method, url, headers, data, attempt_timeout)
                )
            except (OSError, http.client.HTTPException) as exc:
                if _is_timeout(exc):
                    error = StrybokTimeoutError(
                        method=where.method,
                        path=where.path,
                        idempotency_key=where.idempotency_key,
                        timeout=attempt_timeout,
                    )
                else:
                    error = StrybokNetworkError(
                        method=where.method, path=where.path, idempotency_key=where.idempotency_key
                    )
                error.__cause__ = exc
                retryable = operation.retry != "once"
            else:
                if 200 <= response.status < 300:
                    return _parse_success(response, where)
                api_error = _error_of(response, where)
                error = api_error
                retryable = self._may_retry(operation, api_error)
                if api_error.retry_after is not None:
                    wait = api_error.retry_after
            if not retryable or attempt >= retries:
                raise error
            self.sleep(wait)
            attempt += 1

    def _may_retry(self, operation: Operation, error: StrybokApiError) -> bool:
        wait_fits = error.retry_after is None or error.retry_after <= self._max_retry_after
        if error.status == 429:
            return wait_fits
        if error.status == 409:
            return (
                operation.retry == "create" and error.code == "IDEMPOTENCY_KEY_IN_USE" and wait_fits
            )
        if error.status >= 500:
            return (
                operation.retry != "once"
                and error.code not in PERMANENT_SERVER_CODES
                and wait_fits
            )
        return False


class _Where(NamedTuple):
    method: str
    path: str
    idempotency_key: Optional[str]


def _build_path(template: str, params: Mapping[str, str]) -> str:
    def replace(match: "re.Match[str]") -> str:
        name = match.group(1)
        value = params.get(name)
        if not isinstance(value, str) or value == "":
            raise TypeError(f"Strybok: {_snake(name)} must be a non-empty string")
        return urllib.parse.quote(value, safe="")

    return re.sub(r"\{(\w+)\}", replace, template)


def _snake(name: str) -> str:
    return re.sub(r"(?<!^)([A-Z])", r"_\1", name).lower()


def _build_query(query: Mapping[str, QueryValue]) -> str:
    """``?a=1&tag=x&tag=y``; values percent-encoded (a space is ``%20``), ``None`` left out."""
    parts = []
    for key, value in query.items():
        if value is None:
            continue
        values = [value] if isinstance(value, (str, int)) else list(value)
        for item in values:
            parts.append(
                f"{urllib.parse.quote(key, safe='')}={urllib.parse.quote(str(item), safe='')}"
            )
    return "?" + "&".join(parts) if parts else ""


def _backoff(attempt: int) -> float:
    """Full jitter on the upper half: attempt 0 waits 0.25-0.5 s, attempt 1 0.5-1 s, ..."""
    ceiling = min(MAX_BACKOFF, INITIAL_BACKOFF * 2.0**attempt)
    return ceiling / 2 + random.random() * (ceiling / 2)


def _is_timeout(exc: BaseException) -> bool:
    timeouts = (socket.timeout, TimeoutError)
    if isinstance(exc, timeouts):
        return True
    return isinstance(exc, urllib.error.URLError) and isinstance(exc.reason, timeouts)


def _parse_json(body: bytes) -> Any:
    try:
        return json.loads(body.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        return _NOT_JSON


_NOT_JSON = object()


def _parse_success(response: HttpResponse, where: _Where) -> Any:
    if response.status == 204 or response.body == b"":
        return None
    parsed = _parse_json(response.body)
    if parsed is _NOT_JSON:
        raise StrybokApiError(
            status=response.status,
            code=None,
            message=f"{where.method} {where.path} answered {response.status} "
            "with a body that is not JSON",
            details={},
            request_id=_header(response, "x-request-id"),
            retry_after=None,
            method=where.method,
            path=where.path,
            idempotency_key=where.idempotency_key,
        )
    return parsed


def _header(response: HttpResponse, name: str) -> Optional[str]:
    value = response.headers.get(name)
    if value is None:
        for key, candidate in response.headers.items():
            if key.lower() == name:
                value = candidate
                break
    return value if isinstance(value, str) and value != "" else None


def _parse_retry_after(value: Optional[str]) -> Optional[float]:
    """``Retry-After`` in seconds: the header is a number of seconds or an HTTP date."""
    if value is None:
        return None
    value = value.strip()
    if value.isdigit():
        return float(value)
    try:
        at = parsedate_to_datetime(value)
    except (TypeError, ValueError, IndexError):
        return None
    if at.tzinfo is None:
        return None
    return float(max(0, math.ceil(at.timestamp() - time.time())))


_ERRORS: Dict[int, Type[StrybokApiError]] = {
    400: StrybokValidationError,
    401: StrybokUnauthorizedError,
    403: StrybokForbiddenError,
    404: StrybokNotFoundError,
    409: StrybokConflictError,
    413: StrybokValidationError,
    422: StrybokValidationError,
    429: StrybokRateLimitedError,
}


def _error_of(response: HttpResponse, where: _Where) -> StrybokApiError:
    parsed = _parse_json(response.body)
    error = parsed.get("error") if isinstance(parsed, dict) else None
    if not isinstance(error, dict):
        error = {}
    code = error.get("code") if isinstance(error.get("code"), str) else None
    message = error.get("message")
    if not isinstance(message, str) or message == "":
        message = f"{where.method} {where.path} answered {response.status}"
    details = error.get("details")
    if not isinstance(details, dict):
        details = {}
    retry_after = _parse_retry_after(_header(response, "retry-after"))
    from_details = details.get("retryAfterSeconds")
    if (
        retry_after is None
        and isinstance(from_details, (int, float))
        and not isinstance(from_details, bool)
        and math.isfinite(from_details)
    ):
        retry_after = float(from_details)
    kind = _ERRORS.get(response.status)
    if kind is None:
        kind = StrybokServerError if response.status >= 500 else StrybokApiError
    return kind(
        status=response.status,
        code=code,
        message=message,
        details=details,
        request_id=_header(response, "x-request-id"),
        retry_after=retry_after,
        method=where.method,
        path=where.path,
        idempotency_key=where.idempotency_key,
    )


def positive(name: str, value: Optional[float], fallback: float) -> float:
    if value is None:
        return fallback
    if (
        isinstance(value, bool)
        or not isinstance(value, (int, float))
        or not math.isfinite(value)
        or value <= 0
    ):
        raise ValueError(f"Strybok: {name} must be a positive number of seconds")
    return float(value)


def whole(name: str, value: Optional[int], fallback: int) -> int:
    if value is None:
        return fallback
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ValueError(f"Strybok: {name} must be a whole number, 0 or more")
    return value
