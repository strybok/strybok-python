import base64
import hashlib
import hmac
import json
import time
from typing import Dict, Iterator, List, Union

import pytest

from strybok import StrybokWebhookVerificationError, verify_webhook

# The Standard Webhooks test vector (https://github.com/standard-webhooks/standard-webhooks).
SECRET = "whsec_MfKQ9r8GKYqrTwjUPD8ILPZIo2LaLaSw"
MESSAGE_ID = "msg_p5jXN8AQM9LWM0D4loKWxJek"
TIMESTAMP = 1614265330
VECTOR_BODY = '{"test": 2432232314}'
VECTOR_SIGNATURE = "v1,g0hM9SsE+OTPJTGt/tmIKtSyZlE3uFJELVlNIOLJ1OE="

EVENT = {
    "type": "webhook.test",
    "timestamp": "2021-02-25T15:02:10.000Z",
    "data": {"organizationId": "org_1", "webhookId": "whk_1", "message": "A test event."},
}
BODY = json.dumps(EVENT)


def sign(secret: str, message_id: str, timestamp: int, body: str) -> str:
    key = base64.b64decode(secret[len("whsec_") :])
    mac = hmac.new(key, f"{message_id}.{timestamp}.{body}".encode(), hashlib.sha256).digest()
    return "v1," + base64.b64encode(mac).decode()


def headers(
    signature: str, timestamp: int = TIMESTAMP, message_id: str = MESSAGE_ID
) -> Dict[str, Union[str, List[str]]]:
    return {
        "webhook-id": message_id,
        "webhook-timestamp": str(timestamp),
        "webhook-signature": signature,
    }


def reason(**arguments: object) -> str:
    with pytest.raises(StrybokWebhookVerificationError) as raised:
        verify_webhook(**arguments)  # type: ignore[arg-type]
    return raised.value.reason


@pytest.fixture(autouse=True)
def clock(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    monkeypatch.setattr(time, "time", lambda: TIMESTAMP + 60.0)
    yield


def test_signs_the_way_the_standard_webhooks_vector_says() -> None:
    assert sign(SECRET, MESSAGE_ID, TIMESTAMP, VECTOR_BODY) == VECTOR_SIGNATURE


def test_accepts_a_signed_event_and_returns_it() -> None:
    signature = sign(SECRET, MESSAGE_ID, TIMESTAMP, BODY)
    assert verify_webhook(SECRET, headers(signature), BODY) == EVENT


def test_reads_headers_in_any_case_lists_and_raw_bytes() -> None:
    signature = sign(SECRET, MESSAGE_ID, TIMESTAMP, BODY)
    mixed = {
        "Webhook-Id": MESSAGE_ID,
        "WEBHOOK-TIMESTAMP": str(TIMESTAMP),
        "webhook-signature": [signature],
    }
    for body in (BODY.encode(), bytearray(BODY.encode()), memoryview(BODY.encode())):
        assert verify_webhook(SECRET, mixed, body) == EVENT


def test_accepts_either_signature_after_a_rotation_and_either_secret() -> None:
    other = "whsec_AAECAwQFBgcICQoLDA0ODxAREhMUFRYXGBkaGxwdHh8="
    current = sign(other, MESSAGE_ID, TIMESTAMP, BODY)
    previous = sign(SECRET, MESSAGE_ID, TIMESTAMP, BODY)
    both = headers(f"{current} {previous}")
    assert verify_webhook(SECRET, both, BODY) == EVENT
    assert verify_webhook(other, both, BODY) == EVENT
    assert verify_webhook([other, SECRET], headers(previous), BODY) == EVENT


def test_refuses_anything_altered_or_signed_with_another_secret() -> None:
    signature = sign(SECRET, MESSAGE_ID, TIMESTAMP, BODY)
    tampered = BODY.replace("org_1", "org_2")
    assert reason(secret=SECRET, headers=headers(signature), body=tampered) == "invalid_signature"
    assert (
        reason(secret=SECRET, headers=headers(signature, TIMESTAMP, "msg_other"), body=BODY)
        == "invalid_signature"
    )
    assert (
        reason(secret="whsec_AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA", headers=headers(signature), body=BODY)
        == "invalid_signature"
    )
    for broken in (signature.replace("v1,", "v2,"), "v1,", "v1,abc", f"{signature},x"):
        assert reason(secret=SECRET, headers=headers(broken), body=BODY) == "invalid_signature"
    assert reason(secret=SECRET, headers=headers(""), body=BODY) == "missing_headers"


def test_refuses_a_timestamp_more_than_five_minutes_away_or_the_tolerance() -> None:
    old = TIMESTAMP - 301
    signature = sign(SECRET, MESSAGE_ID, old, BODY)
    assert reason(secret=SECRET, headers=headers(signature, old), body=BODY) == (
        "timestamp_out_of_range"
    )
    assert verify_webhook(SECRET, headers(signature, old), BODY, tolerance=600) == EVENT
    future = TIMESTAMP + 400
    assert (
        reason(
            secret=SECRET,
            headers=headers(sign(SECRET, MESSAGE_ID, future, BODY), future),
            body=BODY,
        )
        == "timestamp_out_of_range"
    )


def test_refuses_missing_headers_bad_secrets_and_bodies_that_are_not_events() -> None:
    signature = sign(SECRET, MESSAGE_ID, TIMESTAMP, BODY)
    assert reason(secret=SECRET, headers={"webhook-id": MESSAGE_ID}, body=BODY) == "missing_headers"
    secrets: List[Union[str, List[str]]] = [
        "MfKQ9r8GKYqrTwjUPD8ILPZIo2LaLaSw",
        "whsec_",
        "whsec_not base64!",
        [],
    ]
    for secret in secrets:
        assert reason(secret=secret, headers=headers(signature), body=BODY) == "invalid_secret"
    not_json = "not json"
    assert (
        reason(
            secret=SECRET,
            headers=headers(sign(SECRET, MESSAGE_ID, TIMESTAMP, not_json)),
            body=not_json,
        )
        == "invalid_body"
    )
