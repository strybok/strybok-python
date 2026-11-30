"""The errors the SDK raises. All of them extend :class:`StrybokError`, except ``TypeError`` and
``ValueError`` for invalid arguments."""

from typing import Any, Dict, Optional


class StrybokError(Exception):
    """Base class of every error the SDK raises."""


class StrybokApiError(StrybokError):
    """The API answered with an error.

    ``code`` and ``details`` are the API's (``code`` is ``None`` when the answer did not carry the
    API's error body, as from a proxy); ``request_id`` is the answer's ``X-Request-Id``: quote it
    when you write to Strybok's support; ``retry_after`` is when the API says to try again, in
    seconds.
    ``idempotency_key`` is the ``Idempotency-Key`` the SDK sent (creates only): pass it again to
    repeat the call safely later.
    """

    def __init__(
        self,
        *,
        status: int,
        code: Optional[str],
        message: str,
        details: Dict[str, Any],
        request_id: Optional[str],
        retry_after: Optional[float],
        method: str,
        path: str,
        idempotency_key: Optional[str],
    ) -> None:
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message
        self.details = details
        self.request_id = request_id
        self.retry_after = retry_after
        self.method = method
        self.path = path
        self.idempotency_key = idempotency_key

    def __repr__(self) -> str:
        return (
            f"{type(self).__name__}(status={self.status!r}, code={self.code!r}, "
            f"message={self.message!r}, request_id={self.request_id!r})"
        )


class StrybokValidationError(StrybokApiError):
    """400, 413 or 422: the request was refused as it is (``VALIDATION_ERROR`` lists
    ``details["issues"]``)."""


class StrybokUnauthorizedError(StrybokApiError):
    """401: no credentials, or an API key that is wrong, revoked or expired."""


class StrybokForbiddenError(StrybokApiError):
    """403: a missing scope, a role below the one required, a plan limit, a suspended workspace."""


class StrybokNotFoundError(StrybokApiError):
    """404: nothing with that id in the workspaces the credentials reach."""


class StrybokConflictError(StrybokApiError):
    """409: a taken slug, a limit (``details["reason"]``), or ``IDEMPOTENCY_KEY_IN_USE`` after the
    retries."""


class StrybokRateLimitedError(StrybokApiError):
    """429 after the retries: ``RATE_LIMITED`` or ``NEW_ACCOUNT_LIMIT``; see ``retry_after``."""


class StrybokServerError(StrybokApiError):
    """5xx after the retries."""


class StrybokNetworkError(StrybokError):
    """No answer: the connection failed (DNS, refused, reset, TLS) on every attempt. The
    transport's exception is ``__cause__``."""

    def __init__(self, *, method: str, path: str, idempotency_key: Optional[str]) -> None:
        super().__init__(f"{method} {path} failed: no answer from the Strybok API")
        self.method = method
        self.path = path
        self.idempotency_key = idempotency_key


class StrybokTimeoutError(StrybokError):
    """No answer within ``timeout`` seconds, on every attempt."""

    def __init__(
        self, *, method: str, path: str, idempotency_key: Optional[str], timeout: float
    ) -> None:
        super().__init__(f"{method} {path} timed out after {timeout:g} s")
        self.method = method
        self.path = path
        self.idempotency_key = idempotency_key
        self.timeout = timeout


class StrybokWebhookVerificationError(StrybokError):
    """The request is not a webhook Strybok signed with your secret, or it is too old.

    ``reason``: ``missing_headers``, ``timestamp_out_of_range``, ``invalid_secret``,
    ``invalid_signature`` or ``invalid_body``.
    """

    def __init__(self, reason: str, message: str) -> None:
        super().__init__(message)
        self.reason = reason


class StrybokPathLinkError(StrybokError):
    """:func:`build_path_link` refused: the link host would not open the URL as you meant it.

    ``reason``: ``off``, ``invalid_host``, ``invalid_route``, ``reserved_path``,
    ``route_not_allowed``, ``payload_key_not_allowed``, ``invalid_payload_value``,
    ``payload_too_large``, ``invalid_campaign_value``, ``looks_like_firebase_link`` or
    ``too_long``.
    """

    def __init__(self, reason: str, message: str) -> None:
        super().__init__(message)
        self.reason = reason
