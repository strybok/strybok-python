# strybok

[![PyPI](https://img.shields.io/pypi/v/strybok.svg)](https://pypi.org/project/strybok/) [![License](https://img.shields.io/badge/license-Apache%202.0-blue.svg)](./LICENSE)

The server-side SDK of [Strybok](https://strybok.com), a deep-link service, for Python: create
and manage links, applications, tags and webhook endpoints from your backend, read your
workspace's plan, check the webhooks Strybok sends you, and write path links without an API
call.

Python 3.9 and later, standard library only (`urllib`). Synchronous. Typed: the package ships
`py.typed`, and the API's requests and answers are `TypedDict`s.

> **Status: 0.1.0, not published yet.** Covered by pytest on Python 3.9 and 3.14 with a fake
> transport and with `urllib` against a local HTTP server. **Not tried against the Strybok API,
> local or hosted**; the Node.js SDK, which makes the same requests, ran against the API running
> locally.

```python
import os
from strybok import Strybok

strybok = Strybok(api_key=os.environ["STRYBOK_API_KEY"])

link = strybok.links.create(
    "app_…",
    {"routePath": "/product/42", "payload": {"productId": 42}, "title": "Red shoes"},
)
print(link["url"])  # https://<your-app>.strybok.link/<slug>
```

Full guide, with the same in Node.js: [`docs/server-sdks.md`](./docs/server-sdks.md).

## Install

```sh
pip install strybok
```

## Credentials

Create an API key under **Settings → API keys** in the dashboard (owners and admins). A key
belongs to one workspace and can do only what its scopes allow: `apps:read`, `apps:write`,
`links:read`, `links:write`. It is a secret: keep it on the server. `strybok.me()` tells you
which workspace (`["organizations"][0]["id"]`) it belongs to.

## What it covers

| Call                                                                                                               | API                                                               |
| ------------------------------------------------------------------------------------------------------------------ | ----------------------------------------------------------------- |
| `me()`                                                                                                             | `GET /v1/me`                                                      |
| `apps.list(org_id)`, `apps.get(app_id)`                                                                            | `GET /v1/organizations/{orgId}/apps`, `GET /v1/apps/{appId}`      |
| `apps.create(org_id, app)`, `apps.update(app_id, changes)`                                                         | `POST /v1/organizations/{orgId}/apps`, `PATCH /v1/apps/{appId}`   |
| `links.create(app_id, link)`, `links.create_batch(app_id, batch)`                                                  | `POST /v1/apps/{appId}/links`, `…/links/batch`                    |
| `links.get(link_id)`, `links.update(link_id, changes)`                                                             | `GET`, `PATCH /v1/links/{linkId}`                                 |
| `links.list(app_id, ...)`, `links.list_all(app_id, ...)`                                                           | `GET /v1/apps/{appId}/links`                                      |
| `links.disable(link_id)`, `links.enable(link_id)`                                                                  | `DELETE /v1/links/{linkId}`, `PATCH` with `status`                |
| `links.bulk(app_id, action)`                                                                                       | `POST /v1/apps/{appId}/links/bulk`                                |
| `tags.list(app_id)`                                                                                                | `GET /v1/apps/{appId}/tags`                                       |
| `plan.get(org_id)`                                                                                                 | `GET /v1/organizations/{orgId}/plan`                              |
| `webhooks.list`, `create`, `get`, `update`, `delete`, `rotate_secret`, `test`, `list_deliveries`, `retry_delivery` | `/v1/organizations/{orgId}/webhooks`, `/v1/webhooks/{webhookId}…` |
| `verify_webhook(secret, headers, body)`                                                                            | Checks a request Strybok sent to your endpoint                    |
| `build_path_link(app, route_path, payload=...)`                                                                    | No request: a path link, written locally                          |

Requests and answers use the API's own field names (`routePath`, `nextCursor`): what you pass is
what is sent. Analytics are not part of this SDK.

**Webhook endpoints cannot be managed with an API key**: the API answers `403 FORBIDDEN`. Use a
client made with `access_token=` (a signed-in owner's or admin's token) for them, or the
dashboard. `verify_webhook` needs only the endpoint's secret.

## Lists

```python
page = strybok.links.list(app_id, tag=["spring"], status="active", limit=50)
# page["data"], page["nextCursor"]

for link in strybok.links.list_all(app_id, q="shoes"):
    print(link["slug"])
```

## Errors

Every error the API answers with is a `StrybokApiError` with the API's `code` and `details`,
the HTTP `status` and the `request_id` (`X-Request-Id`; quote it when you write to support):

```python
from strybok import StrybokApiError, StrybokConflictError

try:
    strybok.links.create(app_id, {"routePath": "/promo", "slug": "spring"})
except StrybokConflictError as error:
    if error.code == "SLUG_CONFLICT":
        ...  # pick another slug
    raise
except StrybokApiError as error:
    print(error.status, error.code, error.details, error.request_id)
    raise
```

Subclasses by status: `StrybokValidationError` (400, 413, 422), `StrybokUnauthorizedError`
(401), `StrybokForbiddenError` (403), `StrybokNotFoundError` (404), `StrybokConflictError` (409),
`StrybokRateLimitedError` (429, with `retry_after`), `StrybokServerError` (5xx). Without an
answer: `StrybokNetworkError` and `StrybokTimeoutError` (the transport's exception is
`__cause__`). All of them extend `StrybokError`.

## Retries and `Idempotency-Key`

Every create (`apps.create`, `links.create`, `links.create_batch`, `webhooks.create`) sends an
`Idempotency-Key`: a new UUID per call, the same one on every retry of that call, so a retry
after a lost answer gets the first answer instead of a second link. Pass your own key — an
order id, say — with `idempotency_key=`; an error of a create carries the key it sent
(`error.idempotency_key`), so you can repeat the call later with it. The API keeps answers for
24 hours.

The client retries, at most `max_retries` times (default 2), with waits that grow from
0.25–0.5 s to at most 8 s:

- after a network error, a timeout or a 5xx, when another attempt cannot do more than the first:
  reads, `PATCH`, `links.disable`, `links.bulk` and the creates, which carry their key;
- after `429`, any call, waiting as long as `Retry-After` says when that is at most
  `max_retry_after` (default 60 seconds); longer, it raises at once;
- after `409 IDEMPOTENCY_KEY_IN_USE`, the creates: the first attempt is still running.

`webhooks.rotate_secret`, `webhooks.test`, `webhooks.retry_delivery` and `webhooks.delete` are
retried only after `429`: a second rotation would drop the secret your receiver still uses.

## Options

```python
Strybok(
    api_key,  # or access_token=...
    base_url="https://api.strybok.com",
    timeout=30.0,  # seconds per attempt, for connecting and for each read
    max_retries=2,
    max_retry_after=60.0,
    transport=None,  # default: urllib, which never follows redirects
)
```

Each call also takes `timeout=` and `max_retries=`, and the creates `idempotency_key=`. A
`transport` is a function from `HttpRequest` to `HttpResponse` that raises `OSError` when there
is no answer: wrap `requests` or `httpx` in one if you need connection pooling. The default
transport takes a proxy from `HTTPS_PROXY` in the environment, as `urllib` does.

## Verifying webhooks

```python
from strybok import StrybokWebhookVerificationError, verify_webhook

# Flask
@app.post("/webhooks/strybok")
def strybok_webhook():
    try:
        event = verify_webhook(
            os.environ["STRYBOK_WEBHOOK_SECRET"],  # whsec_…
            request.headers,
            request.get_data(),  # the raw bytes, not parsed JSON
        )
    except StrybokWebhookVerificationError:
        return "", 400
    if event["type"] == "link.created":
        print(event["data"]["url"])
    return "", 204
```

It checks the Standard Webhooks signature with the secret (two secrets during a rotation are
fine) and refuses a `webhook-timestamp` more than five minutes away. Deliveries are at least
once: drop repeats by the `webhook-id` header.

## Path links

With path links switched on for the application (`parameterLinks.paths`), any address whose path
matches one of its route patterns opens that route; nothing is created. `build_path_link` writes
one and checks it against the application's settings first:

```python
from strybok import build_path_link

app = strybok.apps.get(app_id)
url = build_path_link(app, "/product/42", payload={"id": 7}, campaign={"source": "newsletter"})
# https://<host>/product/42?id=7&utm_source=newsletter
```

## Development

In this package's directory:

```sh
python -m venv .venv && . .venv/bin/activate
pip install pytest mypy
python -m pytest
python -m mypy
```

## Licence

Apache 2.0, see [LICENSE](./LICENSE).
