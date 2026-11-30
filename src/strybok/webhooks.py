"""Checking the webhook requests Strybok sends to your endpoint (Standard Webhooks)."""

import base64
import binascii
import hashlib
import hmac
import json
import re
import time
from typing import Any, List, Mapping, Optional, Sequence, Union, cast

from .errors import StrybokWebhookVerificationError
from .types import WebhookEvent

_SECRET_PREFIX = "whsec_"
_BASE64 = re.compile(r"[A-Za-z0-9+/]*={0,2}")
_TIMESTAMP = re.compile(r"[0-9]{1,15}")


def verify_webhook(
    secret: Union[str, Sequence[str]],
    headers: Mapping[str, Any],
    body: Union[bytes, bytearray, memoryview, str],
    *,
    tolerance: float = 300,
) -> WebhookEvent:
    """Checks that a webhook request comes from Strybok, signed with your endpoint's secret, and
    returns the event. Raises :class:`StrybokWebhookVerificationError` otherwise: answer such a
    request with 400 and do nothing with it.

    ``secret`` is the endpoint's ``whsec_...`` secret; during a rotation you may pass both.
    ``headers`` are the request's headers in any case (Flask's ``request.headers``, Django's
    ``request.headers``, a ``dict``). ``body`` is the body exactly as it arrived (Flask's
    ``request.get_data()``, Django's ``request.body``), not JSON parsed and written out again.

    ``webhook-signature`` is ``v1,<base64 HMAC-SHA256>`` over
    ``<webhook-id>.<webhook-timestamp>.<body>``, keyed with the base64-decoded part of the
    secret after ``whsec_``; after a rotation it holds two signatures, and either is enough. A
    timestamp more than ``tolerance`` seconds away from now is refused, so that a recorded request
    cannot be replayed later. The same event can still arrive twice (deliveries are at least
    once): drop repeats by ``webhook-id``.
    """
    message_id = _header(headers, "webhook-id")
    timestamp = _header(headers, "webhook-timestamp")
    signatures = _header(headers, "webhook-signature")
    if not message_id or not timestamp or not signatures:
        raise StrybokWebhookVerificationError(
            "missing_headers",
            "A webhook request has webhook-id, webhook-timestamp and webhook-signature headers",
        )
    if isinstance(tolerance, bool) or not isinstance(tolerance, (int, float)) or tolerance < 0:
        raise ValueError("Strybok: tolerance must be a number of seconds, 0 or more")
    if not _TIMESTAMP.fullmatch(timestamp) or abs(time.time() - int(timestamp)) > tolerance:
        raise StrybokWebhookVerificationError(
            "timestamp_out_of_range",
            f"webhook-timestamp is more than {tolerance:g} seconds away from this machine's clock",
        )
    secrets = [secret] if isinstance(secret, str) else list(secret)
    keys = [_secret_key(candidate) for candidate in secrets]
    if not keys or any(key is None for key in keys):
        raise StrybokWebhookVerificationError(
            "invalid_secret", "The secret must be the whsec_... value Strybok showed for the endpoint"
        )
    raw = body.encode("utf-8") if isinstance(body, str) else bytes(body)
    signed = f"{message_id}.{timestamp}.".encode("utf-8") + raw
    expected = [hmac.new(cast(bytes, key), signed, hashlib.sha256).digest() for key in keys]

    valid = False
    for candidate in signatures.split(" "):
        parts = candidate.split(",")
        if len(parts) != 2 or parts[0] != "v1":
            continue
        given = _base64(parts[1])
        if given is None or len(given) != 32:
            continue
        for mac in expected:
            if hmac.compare_digest(mac, given):
                valid = True
    if not valid:
        raise StrybokWebhookVerificationError(
            "invalid_signature", "No signature of the request matches the secret"
        )

    try:
        event = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        event = None
    if not isinstance(event, dict) or not isinstance(event.get("type"), str):
        raise StrybokWebhookVerificationError(
            "invalid_body", "The signed body is not a JSON event with a type"
        )
    return cast(WebhookEvent, event)


def _header(headers: Mapping[str, Any], name: str) -> Optional[str]:
    value = headers.get(name)
    if value is None:
        for key, candidate in headers.items():
            if isinstance(key, str) and key.lower() == name:
                value = candidate
                break
    if isinstance(value, str):
        return value.strip()
    if isinstance(value, (list, tuple)) and all(isinstance(item, str) for item in value):
        return " ".join(cast(List[str], list(value))).strip()
    return None


def _secret_key(secret: object) -> Optional[bytes]:
    if not isinstance(secret, str) or not secret.startswith(_SECRET_PREFIX):
        return None
    key = _base64(secret[len(_SECRET_PREFIX) :])
    return key if key else None


def _base64(value: str) -> Optional[bytes]:
    if not _BASE64.fullmatch(value) or len(value) % 4 != 0:
        return None
    try:
        return base64.b64decode(value, validate=True)
    except (binascii.Error, ValueError):
        return None
