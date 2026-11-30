"""The server-side SDK of Strybok, a deep-link service: a client of the management API.

>>> from strybok import Strybok
>>> strybok = Strybok(api_key=os.environ["STRYBOK_API_KEY"])
>>> link = strybok.links.create(app_id, {"routePath": "/product/42"})
"""

from ._client import DEFAULT_BASE_URL, Apps, Links, Plan, Strybok, Tags, Webhooks
from ._http import HttpRequest, HttpResponse, Transport, urllib_transport
from ._operations import OPERATIONS, Operation
from ._version import __version__
from .errors import (
    StrybokApiError,
    StrybokConflictError,
    StrybokError,
    StrybokForbiddenError,
    StrybokNetworkError,
    StrybokNotFoundError,
    StrybokPathLinkError,
    StrybokRateLimitedError,
    StrybokServerError,
    StrybokTimeoutError,
    StrybokUnauthorizedError,
    StrybokValidationError,
    StrybokWebhookVerificationError,
)
from .path_links import build_path_link
from .webhooks import verify_webhook

__all__ = [
    "DEFAULT_BASE_URL",
    "OPERATIONS",
    "Apps",
    "HttpRequest",
    "HttpResponse",
    "Links",
    "Operation",
    "Plan",
    "Strybok",
    "StrybokApiError",
    "StrybokConflictError",
    "StrybokError",
    "StrybokForbiddenError",
    "StrybokNetworkError",
    "StrybokNotFoundError",
    "StrybokPathLinkError",
    "StrybokRateLimitedError",
    "StrybokServerError",
    "StrybokTimeoutError",
    "StrybokUnauthorizedError",
    "StrybokValidationError",
    "StrybokWebhookVerificationError",
    "Tags",
    "Transport",
    "Webhooks",
    "__version__",
    "build_path_link",
    "urllib_transport",
    "verify_webhook",
]
