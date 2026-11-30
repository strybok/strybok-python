import random
import re
import socket
import urllib.error
from email.utils import format_datetime
from datetime import datetime, timezone

import pytest

from helpers import FakeApi, answer, api_error, make_client
from strybok import (
    StrybokConflictError,
    StrybokNetworkError,
    StrybokRateLimitedError,
    StrybokServerError,
    StrybokTimeoutError,
)

UUID = re.compile(r'"[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}"')
LINK = {"id": "link_1"}


def offline() -> OSError:
    return urllib.error.URLError(ConnectionRefusedError(61, "Connection refused"))


# --- creates -------------------------------------------------------------------------------


def test_creates_send_a_new_key_per_call_and_the_same_on_every_retry() -> None:
    api = FakeApi(offline(), api_error(503, "INTERNAL_ERROR"), answer(LINK, 201), answer(LINK, 201))
    client = make_client(api)
    client.links.create("app_1", {"routePath": "/a"})
    client.links.create("app_1", {"routePath": "/a"})
    keys = [request.headers["Idempotency-Key"] for request in api.requests]
    assert len(keys) == 4
    assert all(UUID.fullmatch(key) for key in keys)
    assert len(set(keys[:3])) == 1
    assert keys[3] != keys[0]


def test_a_key_of_the_caller_is_sent_quoted_with_escapes() -> None:
    api = FakeApi(answer(LINK, 201))
    make_client(api).links.create("app_1", {"routePath": "/a"}, idempotency_key='order "42" \\ x')
    assert api.requests[0].headers["Idempotency-Key"] == '"order \\"42\\" \\\\ x"'


@pytest.mark.parametrize("key", ["", "x" * 256, "naïve", "line\nbreak"])
def test_a_malformed_key_is_refused_before_sending(key: str) -> None:
    api = FakeApi()
    with pytest.raises(ValueError, match="idempotency_key"):
        make_client(api).apps.create("org_1", {"name": "Shop"}, idempotency_key=key)
    assert api.requests == []


def test_keys_go_with_creates_only() -> None:
    api = FakeApi(default=lambda request: answer({"id": "x", "data": [], "nextCursor": None}))
    client = make_client(api)
    client.apps.create("org_1", {"name": "Shop"})
    client.links.create("app_1", {"routePath": "/a"})
    client.links.create_batch("app_1", {"links": [{"routePath": "/a"}]})
    client.webhooks.create("org_1", {"url": "https://example.com/h", "eventTypes": ["link.created"]})
    client.links.bulk("app_1", {"action": "disable", "linkIds": ["link_1"]})
    client.webhooks.rotate_secret("whk_1")
    client.links.update("link_1", {"title": "x"})
    client.links.list("app_1")
    assert ["Idempotency-Key" in request.headers for request in api.requests] == [
        True,
        True,
        True,
        True,
        False,
        False,
        False,
        False,
    ]


def test_key_in_use_is_retried_after_retry_after_with_the_same_key() -> None:
    api = FakeApi(
        api_error(409, "IDEMPOTENCY_KEY_IN_USE", {"retryAfterSeconds": 1}, {"retry-after": "1"}),
        answer(LINK, 201),
    )
    assert make_client(api).links.create("app_1", {"routePath": "/a"}) == LINK
    assert api.sleeps == [1.0]
    assert api.requests[0].headers["Idempotency-Key"] == api.requests[1].headers["Idempotency-Key"]


def test_giving_up_on_key_in_use_keeps_the_key_for_later() -> None:
    in_use = api_error(409, "IDEMPOTENCY_KEY_IN_USE", {}, {"retry-after": "1"})
    api = FakeApi(in_use, in_use, in_use)
    with pytest.raises(StrybokConflictError) as raised:
        make_client(api).links.create("app_1", {"routePath": "/a"})
    assert f'"{raised.value.idempotency_key}"' == api.requests[0].headers["Idempotency-Key"]
    assert len(api.requests) == 3


def test_other_conflicts_are_never_retried() -> None:
    api = FakeApi(api_error(409, "SLUG_CONFLICT", {"slug": "spring"}))
    with pytest.raises(StrybokConflictError):
        make_client(api).links.create("app_1", {"routePath": "/a", "slug": "spring"})
    assert len(api.requests) == 1


def test_a_network_error_keeps_the_key_and_the_cause() -> None:
    cause = offline()
    api = FakeApi(cause, offline(), offline())
    with pytest.raises(StrybokNetworkError) as raised:
        make_client(api).apps.create("org_1", {"name": "Shop"})
    assert re.fullmatch(r"[0-9a-f-]{36}", raised.value.idempotency_key or "")
    assert isinstance(raised.value.__cause__, urllib.error.URLError)


# --- retries -------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "failure",
    [
        offline(),
        ConnectionResetError(54, "Connection reset by peer"),
        api_error(500, "INTERNAL_ERROR"),
        answer(b"<html>Bad gateway</html>", 502),
        api_error(503, "INTERNAL_ERROR"),
        answer(None, 504),
    ],
)
def test_reads_are_repeated_after_network_errors_and_5xx(failure: object) -> None:
    api = FakeApi(failure, answer({"id": "app_1"}))  # type: ignore[arg-type]
    assert make_client(api).apps.get("app_1") == {"id": "app_1"}
    assert len(api.requests) == 2


def test_retries_stop_after_max_retries_with_the_last_error() -> None:
    api = FakeApi(
        api_error(500, "INTERNAL_ERROR"), api_error(500, "INTERNAL_ERROR"), api_error(503, "X")
    )
    with pytest.raises(StrybokServerError) as raised:
        make_client(api).links.get("link_1")
    assert raised.value.status == 503
    assert len(api.requests) == 3


def test_max_retries_zero_for_the_client_or_one_call() -> None:
    api = FakeApi(api_error(500, "INTERNAL_ERROR"), answer({"id": "x"}))
    with pytest.raises(StrybokServerError):
        make_client(api, max_retries=0).links.get("link_1")
    assert len(api.requests) == 1
    api = FakeApi(api_error(500, "INTERNAL_ERROR"), answer({"id": "x"}))
    with pytest.raises(StrybokServerError):
        make_client(api).links.get("link_1", max_retries=0)
    assert len(api.requests) == 1


def test_waits_grow_from_a_half_second_up_to_eight(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(random, "random", lambda: 1.0)
    api = FakeApi(*[offline() for _ in range(6)], answer({"id": "x"}))
    make_client(api, max_retries=6).links.get("link_1")
    assert api.sleeps == [0.5, 1.0, 2.0, 4.0, 8.0, 8.0]


def test_what_must_not_run_twice_is_repeated_only_after_429() -> None:
    api = FakeApi(offline())
    with pytest.raises(StrybokNetworkError):
        make_client(api).webhooks.rotate_secret("whk_1")
    assert len(api.requests) == 1
    api = FakeApi(api_error(500, "INTERNAL_ERROR"))
    with pytest.raises(StrybokServerError):
        make_client(api).webhooks.test("whk_1")
    assert len(api.requests) == 1
    api = FakeApi(
        api_error(429, "RATE_LIMITED", {}, {"retry-after": "1"}),
        answer({"id": "whk_1", "secret": "whsec_x"}),
    )
    assert make_client(api).webhooks.rotate_secret("whk_1")["secret"] == "whsec_x"
    assert len(api.requests) == 2


def test_a_5xx_that_says_the_server_lacks_a_setting_is_not_repeated() -> None:
    api = FakeApi(api_error(503, "WEBHOOKS_NOT_CONFIGURED"))
    with pytest.raises(StrybokServerError) as raised:
        make_client(api).webhooks.list("org_1")
    assert raised.value.code == "WEBHOOKS_NOT_CONFIGURED"
    assert len(api.requests) == 1


@pytest.mark.parametrize("status", [400, 401, 403, 404, 410, 413, 422])
def test_4xx_is_never_repeated(status: int) -> None:
    api = FakeApi(api_error(status, "VALIDATION_ERROR"))
    with pytest.raises(Exception):
        make_client(api).links.update("link_1", {"title": "x"})
    assert len(api.requests) == 1


# --- 429 -----------------------------------------------------------------------------------


def test_429_waits_as_long_as_retry_after_says() -> None:
    api = FakeApi(api_error(429, "RATE_LIMITED", {}, {"retry-after": "60"}), answer({"id": "x"}))
    make_client(api).links.get("link_1")
    assert api.sleeps == [60.0]


def test_retry_after_may_be_an_http_date() -> None:
    at = datetime.fromtimestamp(datetime.now(timezone.utc).timestamp() + 5, timezone.utc)
    api = FakeApi(
        api_error(429, "RATE_LIMITED", {}, {"retry-after": format_datetime(at, usegmt=True)}),
        answer({"id": "x"}),
    )
    make_client(api).links.get("link_1")
    assert len(api.sleeps) == 1 and 3.0 <= api.sleeps[0] <= 6.0


def test_a_retry_after_longer_than_max_retry_after_raises_at_once() -> None:
    api = FakeApi(
        api_error(
            429,
            "RATE_LIMITED",
            {"limit": 100, "period": "day", "retryAfterSeconds": 50000},
            {"retry-after": "50000"},
        )
    )
    with pytest.raises(StrybokRateLimitedError) as raised:
        make_client(api).links.create("app_1", {"routePath": "/a"})
    assert raised.value.retry_after == 50000
    assert len(api.requests) == 1


def test_429_without_retry_after_backs_off_as_usual(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(random, "random", lambda: 0.0)
    api = FakeApi(answer(None, 429), answer({"id": "x"}))
    make_client(api).links.get("link_1")
    assert api.sleeps == [0.25]


# --- timeouts ------------------------------------------------------------------------------


def test_timeouts_are_retried_then_raised() -> None:
    timeouts = [socket.timeout("timed out"), urllib.error.URLError(socket.timeout()), TimeoutError()]
    api = FakeApi(*timeouts)
    with pytest.raises(StrybokTimeoutError) as raised:
        make_client(api, timeout=5).links.get("link_1")
    assert raised.value.timeout == 5
    assert str(raised.value) == "GET /v1/links/link_1 timed out after 5 s"
    assert [request.timeout for request in api.requests] == [5.0, 5.0, 5.0]


def test_timeout_for_one_call() -> None:
    api = FakeApi(answer({"id": "x"}))
    make_client(api).links.get("link_1", timeout=0.5)
    assert api.requests[0].timeout == 0.5
    with pytest.raises(ValueError, match="timeout"):
        make_client(FakeApi()).links.get("link_1", timeout=-1)


def test_exceptions_that_are_not_about_the_network_are_not_retried() -> None:
    api = FakeApi(KeyError("a bug in a custom transport"))
    with pytest.raises(KeyError):
        make_client(api).links.get("link_1")
    assert len(api.requests) == 1
