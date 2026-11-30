from typing import Type

import pytest

from helpers import FakeApi, answer, api_error, make_client
from strybok import (
    StrybokApiError,
    StrybokConflictError,
    StrybokError,
    StrybokForbiddenError,
    StrybokNotFoundError,
    StrybokRateLimitedError,
    StrybokServerError,
    StrybokUnauthorizedError,
    StrybokValidationError,
)


@pytest.mark.parametrize(
    "status,kind",
    [
        (400, StrybokValidationError),
        (401, StrybokUnauthorizedError),
        (403, StrybokForbiddenError),
        (404, StrybokNotFoundError),
        (409, StrybokConflictError),
        (413, StrybokValidationError),
        (422, StrybokValidationError),
        (429, StrybokRateLimitedError),
        (500, StrybokServerError),
        (410, StrybokApiError),
    ],
)
def test_each_status_is_its_error(status: int, kind: Type[StrybokApiError]) -> None:
    api = FakeApi(api_error(status, "SOME_CODE"))
    with pytest.raises(kind) as raised:
        make_client(api, max_retries=0).links.get("link_1")
    assert isinstance(raised.value, StrybokApiError)
    assert isinstance(raised.value, StrybokError)
    assert raised.value.status == status


def test_errors_carry_code_message_details_status_and_request_id() -> None:
    details = {"limit": "applications", "maximum": 2, "used": 2, "plan": "free"}
    api = FakeApi(
        answer(
            {
                "error": {
                    "code": "PLAN_LIMIT_REACHED",
                    "message": "The plan allows 2 applications",
                    "details": details,
                }
            },
            403,
            {"x-request-id": "5b0c8f62-4f7e-4a8e-9a49-0d2c1e3f4a5b"},
        )
    )
    with pytest.raises(StrybokForbiddenError) as raised:
        make_client(api).apps.create("org_1", {"name": "Third"}, idempotency_key="k-1")
    error = raised.value
    assert str(error) == "The plan allows 2 applications"
    assert error.message == "The plan allows 2 applications"
    assert error.code == "PLAN_LIMIT_REACHED"
    assert error.details == details
    assert error.status == 403
    assert error.request_id == "5b0c8f62-4f7e-4a8e-9a49-0d2c1e3f4a5b"
    assert error.method == "POST"
    assert error.path == "/v1/organizations/org_1/apps"
    assert error.idempotency_key == "k-1"
    assert error.retry_after is None
    assert repr(error) == (
        "StrybokForbiddenError(status=403, code='PLAN_LIMIT_REACHED', "
        "message='The plan allows 2 applications', "
        "request_id='5b0c8f62-4f7e-4a8e-9a49-0d2c1e3f4a5b')"
    )


def test_validation_issues_stay_in_details() -> None:
    issues = [{"path": "routePath", "message": 'Must start with "/"'}]
    api = FakeApi(api_error(422, "VALIDATION_ERROR", {"issues": issues}))
    with pytest.raises(StrybokValidationError) as raised:
        make_client(api).links.create("app_1", {"routePath": "nope"})
    assert raised.value.details["issues"] == issues


def test_retry_after_comes_from_the_header_else_from_details() -> None:
    api = FakeApi(api_error(429, "RATE_LIMITED", {}, {"retry-after": "120"}))
    with pytest.raises(StrybokRateLimitedError) as limited:
        make_client(api).links.get("link_1")
    assert limited.value.retry_after == 120
    api = FakeApi(api_error(409, "IDEMPOTENCY_KEY_IN_USE", {"retryAfterSeconds": 90}))
    with pytest.raises(StrybokConflictError) as in_use:
        make_client(api).links.create("app_1", {"routePath": "/a"})
    assert in_use.value.retry_after == 90


def test_an_answer_from_a_proxy_has_no_code() -> None:
    api = FakeApi(answer(b"<html>Bad gateway</html>", 502, {"x-request-id": ""}))
    with pytest.raises(StrybokServerError) as raised:
        make_client(api, max_retries=0).apps.get("app_1")
    assert raised.value.code is None
    assert raised.value.details == {}
    assert str(raised.value) == "GET /v1/apps/app_1 answered 502"
    assert raised.value.request_id is None


def test_a_success_that_is_not_json_is_refused() -> None:
    api = FakeApi(answer(b"not json", 200))
    with pytest.raises(StrybokApiError) as raised:
        make_client(api).apps.get("app_1")
    assert raised.value.status == 200
    assert raised.value.code is None
    assert raised.value.request_id == "req_test_1"
