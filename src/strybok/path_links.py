"""Path links: links written without an API call (decision 0033 of the Strybok API)."""

import json
import re
import urllib.parse
from typing import Any, List, Mapping, NoReturn, Optional, Tuple, Union

from .errors import StrybokPathLinkError

# The rules of the link host that a URL must pass to be opened as a path link. They are repeated
# here so that a link is checked before it is shared.
_MAX_LINK_URL_LENGTH = 4096
_MAX_ROUTE_PATH_LENGTH = 512
_MAX_PAYLOAD_VALUE_LENGTH = 256
_MAX_PAYLOAD_BYTES = 4096
_ROUTE_CHARACTER = re.compile(r"[A-Za-z0-9\-._~!$&'()*+,;=:@%/]")
#: ``.`` and ``..``, also written with ``%2e``, which URL parsers treat as dots.
_DOT_SEGMENT = re.compile(r"(?:\.|%2e){1,2}", re.IGNORECASE)
_LONE_PERCENT = re.compile(r"%(?![0-9A-Fa-f]{2})")
_CONTROL = re.compile(r"[\u0000-\u001f\u007f-\u009f]")
_HOST = re.compile(
    r"(?=.{1,253}$)[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?(?:\.[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?)+"
)
_CAMPAIGN_VALUE = re.compile(r"[A-Za-z0-9._~-]{1,64}")
_CAMPAIGN_FIELDS = ("source", "medium", "campaign", "term", "content")
#: Paths browsers and crawlers ask for on their own; prefixes end with ``/``.
_RESERVED_LINK_PATHS = (
    "/.well-known/",
    "/_strybok/",
    "/favicon.ico",
    "/robots.txt",
    "/apple-touch-icon.png",
    "/apple-touch-icon-precomposed.png",
    "/sitemap.xml",
    "/ads.txt",
    "/app-ads.txt",
    "/security.txt",
    "/humans.txt",
    "/manifest.json",
    "/site.webmanifest",
    "/browserconfig.xml",
)


def build_path_link(
    app: Mapping[str, Any],
    route_path: str,
    *,
    payload: Optional[Mapping[str, Union[str, int, bool]]] = None,
    campaign: Optional[Mapping[str, Optional[str]]] = None,
    host: Optional[str] = None,
) -> str:
    """A path link of the application - ``https://<host><route>?<payload>&utm_*`` - written
    without an API call. ``app`` is what ``strybok.apps.get(app_id)`` returns (its
    ``linkHostname`` and ``parameterLinks`` are read); ``host`` picks another of its hosts.

    The application must have path links switched on (``parameterLinks.paths``); the route must
    match one of its route patterns and every payload key must be one of its payload keys, or
    the link host would not open the link as meant: this raises :class:`StrybokPathLinkError`
    instead. A route that is also the slug of a link you created (``/promo``) opens that link.
    """
    settings = app.get("parameterLinks") or {}
    if settings.get("paths") is not True:
        _fail("off", "Path links are switched off for this application (parameterLinks.paths)")
    link_host = host if host is not None else app.get("linkHostname")
    if not isinstance(link_host, str) or not _HOST.fullmatch(link_host):
        _fail("invalid_host", "host must be a host name of the application, such as go.example.com")
    route = _encode_route(route_path)
    if _is_reserved(route):
        _fail("reserved_path", f"{route} is a path browsers ask for on their own, never a link")
    patterns = settings.get("routePatterns") or []
    if not any(_matches(pattern, route) for pattern in patterns):
        _fail("route_not_allowed", f"{route} matches none of the application's route patterns")

    given = dict(payload or {})
    keys: List[str] = list(settings.get("payloadKeys") or [])
    for key in given:
        if key not in keys:
            _fail("payload_key_not_allowed", f"{key} is not one of the application's payload keys")
    query: List[Tuple[str, str]] = []
    values = {}
    # In the order of the application's keys, as the link host reads them.
    for key in keys:
        if key not in given:
            continue
        raw = given[key]
        if isinstance(raw, bool):
            value = "true" if raw else "false"
        elif isinstance(raw, (str, int, float)):
            value = raw if isinstance(raw, str) else str(raw)
        else:
            value = ""
        if not 1 <= _utf16_length(value) <= _MAX_PAYLOAD_VALUE_LENGTH or _CONTROL.search(value):
            _fail(
                "invalid_payload_value",
                f"The value of {key} must be 1-{_MAX_PAYLOAD_VALUE_LENGTH} characters without "
                "control characters",
            )
        values[key] = value
        query.append((key, value))
    size = len(json.dumps(values, ensure_ascii=False, separators=(",", ":")).encode("utf-8"))
    if size > _MAX_PAYLOAD_BYTES:
        _fail("payload_too_large", f"The payload is larger than {_MAX_PAYLOAD_BYTES} bytes of JSON")
    if route == "/" and settings.get("firebase") is True and "link" in values:
        _fail(
            "looks_like_firebase_link",
            "With Firebase long links on, /?link=... is read as a long link, not as a path link",
        )

    for field in _CAMPAIGN_FIELDS:
        campaign_value = (campaign or {}).get(field)
        if campaign_value is None:
            continue
        if not isinstance(campaign_value, str) or not _CAMPAIGN_VALUE.fullmatch(campaign_value):
            _fail(
                "invalid_campaign_value",
                f"campaign {field} must be 1-64 characters of A-Z a-z 0-9 . _ ~ -",
            )
        query.append((f"utm_{field}", campaign_value))

    search = "&".join(f"{_form_encode(key)}={_form_encode(value)}" for key, value in query)
    url = f"https://{link_host}{route}" + (f"?{search}" if search else "")
    if len(url) > _MAX_LINK_URL_LENGTH:
        _fail("too_long", f"The link is longer than {_MAX_LINK_URL_LENGTH} characters")
    return url


def _fail(reason: str, message: str) -> NoReturn:
    raise StrybokPathLinkError(reason, message)


def _utf16_length(value: str) -> int:
    """Characters as the link host counts them (UTF-16 code units); -1 for unpaired surrogates."""
    try:
        return len(value.encode("utf-16-le")) // 2
    except UnicodeEncodeError:
        return -1


def _encode_route(route_path: object) -> str:
    """The route as a URL path: characters a path may hold stay, ``%XX`` escapes stay,
    everything else is percent-encoded as UTF-8. ``?``, ``#`` and ``\\`` are refused: query
    values go into ``payload``."""
    if (
        not isinstance(route_path, str)
        or not route_path.startswith("/")
        or re.search(r"[?#\\]", route_path)
    ):
        _fail("invalid_route", 'route_path must start with "/" and have no "?", "#" or "\\"')
    route = ""
    for char in route_path:
        if _ROUTE_CHARACTER.fullmatch(char):
            route += char
            continue
        try:
            route += urllib.parse.quote(char.encode("utf-8"), safe="")
        except UnicodeEncodeError:
            _fail("invalid_route", "route_path holds a character that cannot be written in a URL")
    segments = route[1:].split("/")
    if (
        len(route) > _MAX_ROUTE_PATH_LENGTH
        or "//" in route
        or _LONE_PERCENT.search(route)
        or any(_DOT_SEGMENT.fullmatch(segment) for segment in segments)
    ):
        _fail(
            "invalid_route",
            f"route_path must be at most {_MAX_ROUTE_PATH_LENGTH} URL characters, without "
            '"//" or "." and ".." segments',
        )
    return route


def _is_reserved(path: str) -> bool:
    for reserved in _RESERVED_LINK_PATHS:
        if reserved.endswith("/"):
            if path == reserved[:-1] or path.startswith(reserved):
                return True
        elif path == reserved:
            return True
    return False


def _matches(pattern: str, route: str) -> bool:
    """Whether ``route`` is covered by ``pattern``, as the link host decides it: literal
    segments compared exactly, ``*`` for one segment, a final ``**`` for one or more."""
    if pattern == "/":
        return route == "/"
    want = pattern[1:].split("/")
    have = route[1:].split("/")
    if any(segment == "" for segment in have):
        return False
    deep = want[-1] == "**"
    if (len(have) < len(want)) if deep else (len(have) != len(want)):
        return False
    fixed = want[:-1] if deep else want
    return all(segment == "*" or segment == have[index] for index, segment in enumerate(fixed))


def _form_encode(value: str) -> str:
    """As JavaScript's ``URLSearchParams`` writes a value: only ``*-._`` and letters and digits
    stay, a space is ``+``. Both SDKs build the same URL for the same input."""
    return urllib.parse.quote(value, safe="*").replace("~", "%7E").replace("%20", "+")
