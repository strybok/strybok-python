# Server SDKs: Node.js and Python

Two small libraries call Strybok's management API from your backend: create links when an order
ships, sync applications from your own admin tool, read your plan's limits, check the webhooks
Strybok sends you (decision 0044).

| Language                                   | Package                                                 | Install                     |
| ------------------------------------------ | ------------------------------------------------------- | --------------------------- |
| Node.js 18+, Deno, Bun, Cloudflare Workers | [`@strybok/node`](https://github.com/strybok/strybok-node) (TypeScript) | `npm install @strybok/node` |
| Python 3.9+                                | [`strybok`](..) (typed)          | `pip install strybok`       |

Neither has dependencies: Node.js uses the global `fetch`, Python `urllib`. Both make the same
requests with the same rules, so this guide shows them side by side. They are for **servers**:
an API key is a secret. Apps use the client SDKs, with the publishable key.

> **Status:** 0.1.0, **not published** to npm or PyPI yet. Built and covered by automated tests
> (2026-11-30): unit tests of both with a fake HTTP transport; a contract test of both against
> the API description; the Node.js SDK against the API Worker running locally, over HTTP and
> inside the Workers runtime; the Python SDK's `urllib` against a local HTTP server, on Python
> 3.9 and 3.14. **Not tried:** the hosted API, Node.js 18, Deno, Bun, and the Python SDK
> against the API itself. Read [the limits](#limits).

## Credentials

Create an API key in the dashboard under **Settings → API keys** (owners and admins). It is shown
once. A key belongs to one workspace and does only what its scopes allow:

| Scope         | Calls                                                            |
| ------------- | ---------------------------------------------------------------- |
| `apps:read`   | `apps.list`, `apps.get`                                          |
| `apps:write`  | `apps.create`, `apps.update`                                     |
| `links:read`  | `links.get`, `links.list`, `tags.list`                           |
| `links:write` | `links.create`, the batch, `update`, `disable`, `enable`, `bulk` |
| any scope     | `me()`, `plan.get`                                               |

A missing scope is `403 FORBIDDEN`. Keep the key in your server's secrets, never in an app, a
web page or a repository.

**Webhook endpoints are not open to API keys** (the API answers `403 FORBIDDEN`): only signed-in
owners and admins manage them. The SDKs take a signed-in person's access token instead of a key
for that (`accessToken`, `access_token=`), but such a token expires within the hour, so in
practice manage endpoints in the dashboard and use the SDK to **verify** what they receive.

## First request

```ts
import { Strybok } from '@strybok/node';

const strybok = new Strybok({ apiKey: process.env.STRYBOK_API_KEY! });
const { organizations } = await strybok.me();
const orgId = organizations[0]!.id; // the key's workspace
const [app] = await strybok.apps.list(orgId);
const link = await strybok.links.create(app!.id, {
  routePath: '/product/42',
  payload: { productId: 42 },
  title: 'Red shoes',
});
console.log(link.url);
```

```python
import os
from strybok import Strybok

strybok = Strybok(api_key=os.environ["STRYBOK_API_KEY"])
org_id = strybok.me()["organizations"][0]["id"]  # the key's workspace
app = strybok.apps.list(org_id)[0]
link = strybok.links.create(
    app["id"], {"routePath": "/product/42", "payload": {"productId": 42}, "title": "Red shoes"}
)
print(link["url"])
```

Requests and answers use the API's own field names (`routePath`, `nextCursor`), in both
languages: Node.js has TypeScript types for them, Python `TypedDict`s. Answers are the API's JSON
as it came; the [API reference](https://strybok.com/docs/api/) describes every field.

## Applications

```ts
const app = await strybok.apps.create(orgId, {
  name: 'Shop',
  iosTeamId: 'ABCDE12345',
  iosBundleId: 'com.example.shop',
  androidPackageName: 'com.example.shop',
  defaultFallbackUrl: 'https://example.com/',
});
await strybok.apps.update(app.id, { alwaysShowLanding: true });
```

```python
app = strybok.apps.create(org_id, {"name": "Shop", "defaultFallbackUrl": "https://example.com/"})
strybok.apps.update(app["id"], {"alwaysShowLanding": True})
```

`update` changes only the fields you send. The workspace's plan limits how many applications it
may have (`403 PLAN_LIMIT_REACHED`).

## Links

```ts
const link = await strybok.links.create(appId, {
  routePath: '/invite/abc123',
  slug: 'spring-invite', // optional: 3-64 of A-Z a-z 0-9 _ -; 8 characters are generated otherwise
  tags: ['spring'],
  campaign: { source: 'newsletter' },
});
await strybok.links.update(link.id, { title: 'Spring invite' });
await strybok.links.disable(link.id); // switched off, kept
await strybok.links.enable(link.id);

// Up to 20 at once, each checked on its own; the answer reports every item.
const batch = await strybok.links.createBatch(appId, {
  links: [{ routePath: '/a' }, { routePath: '/b', slug: 'b' }],
  onConflict: 'skip',
});

// One action on up to 100 links: disable, enable, add_tags, remove_tags.
await strybok.links.bulk(appId, { action: 'add_tags', linkIds: [link.id], tags: ['vip'] });
```

```python
link = strybok.links.create(app_id, {"routePath": "/invite/abc123", "tags": ["spring"]})
strybok.links.update(link["id"], {"title": "Spring invite"})
strybok.links.disable(link["id"])
strybok.links.enable(link["id"])
strybok.links.create_batch(app_id, {"links": [{"routePath": "/a"}], "onConflict": "skip"})
strybok.links.bulk(app_id, {"action": "add_tags", "linkIds": [link["id"]], "tags": ["vip"]})
```

### Lists, filters and pages

`links.list` returns one page, newest first, with `nextCursor` for the next one. Every filter
given must hold: `q` (a part of the slug, route, title or description, 2–100 characters), `tag`
(links with every one of these tags, in any case), `status` (`active`, `disabled`, `expired`),
`source` (`management` or `client`). `limit` is 1–100, 20 by default. `listAll` (`list_all`)
walks every page for you, 100 links at a time:

```ts
const page = await strybok.links.list(appId, { tag: ['spring', 'vip'], status: 'active' });
for await (const link of strybok.links.listAll(appId, { q: 'invite' })) console.log(link.slug);
```

```python
page = strybok.links.list(app_id, tag=["spring", "vip"], status="active")
for link in strybok.links.list_all(app_id, q="invite"):
    print(link["slug"])
```

`tags.list(appId)` gives every tag of the application's links with how many links have it.

## The plan

```ts
const { plan, usage, state, newLinks } = await strybok.plan.get(orgId);
if (newLinks.blocked) console.warn(`New links are paused since ${newLinks.since}`);
```

Any API key of the workspace may read it. `state` is `ok`, `near` (from 80 % of the month's opens)
or `over`; links never stop working over the opens, but after two full months over, new links
are refused with `403 NEW_LINKS_BLOCKED` until the plan changes.

## Errors

An error answer of the API becomes an error with the API's `code` and `details`, the HTTP
`status`, and the request id from `X-Request-Id`; quote it when you write to support.

| Status        | Node.js                                      | Python                     | Typical codes                                                                          |
| ------------- | -------------------------------------------- | -------------------------- | -------------------------------------------------------------------------------------- |
| 400, 413, 422 | `StrybokValidationError`                     | `StrybokValidationError`   | `VALIDATION_ERROR` (`details.issues`), `DESTINATION_BLOCKED`, `IDEMPOTENCY_KEY_REUSED` |
| 401           | `StrybokUnauthorizedError`                   | `StrybokUnauthorizedError` | `UNAUTHENTICATED`: a wrong, revoked or expired key                                     |
| 403           | `StrybokForbiddenError`                      | `StrybokForbiddenError`    | `FORBIDDEN` (a scope), `PLAN_LIMIT_REACHED`, `NEW_LINKS_BLOCKED`                       |
| 404           | `StrybokNotFoundError`                       | `StrybokNotFoundError`     | `NOT_FOUND`: not in the key's workspace                                                |
| 409           | `StrybokConflictError`                       | `StrybokConflictError`     | `SLUG_CONFLICT`, `CONFLICT` (`details.reason`), `IDEMPOTENCY_KEY_IN_USE`               |
| 429           | `StrybokRateLimitedError`                    | `StrybokRateLimitedError`  | `RATE_LIMITED`, `NEW_ACCOUNT_LIMIT`; `retryAfterSeconds` / `retry_after`               |
| 5xx           | `StrybokServerError`                         | `StrybokServerError`       | `INTERNAL_ERROR`, or `code` null when a proxy answered                                 |
| no answer     | `StrybokNetworkError`, `StrybokTimeoutError` | the same                   | the transport's error is `cause` / `__cause__`                                         |

All of them extend `StrybokError`; the API errors also extend `StrybokApiError`. Every error of
a request carries its `method` and `path`, and those of a create the `Idempotency-Key` it sent.

```ts
try {
  await strybok.links.create(appId, { routePath: '/promo', slug: 'spring' });
} catch (error) {
  if (error instanceof StrybokConflictError && error.code === 'SLUG_CONFLICT') {
    // the slug is taken: pick another
  } else if (error instanceof StrybokApiError) {
    console.error(error.status, error.code, error.details, error.requestId);
  }
  throw error;
}
```

```python
try:
    strybok.links.create(app_id, {"routePath": "/promo", "slug": "spring"})
except StrybokConflictError as error:
    if error.code != "SLUG_CONFLICT":
        raise
except StrybokApiError as error:
    print(error.status, error.code, error.details, error.request_id)
    raise
```

## Retries and `Idempotency-Key`

A request can time out after the API did the work. Sent again, a create would make a second
link. So **every create sends an `Idempotency-Key`** ([how the API treats it](./idempotency.md)):
a new UUID for each call, the same one on every retry of that call. A retry after a lost answer
then gets the first answer again, and nothing is created twice. The creates are `apps.create`,
`links.create`, `links.createBatch` (`create_batch`) and `webhooks.create`.

Pass your own key to make retries safe across processes too — an order id, say, for the link of
that order:

```ts
await strybok.links.create(
  appId,
  { routePath: `/orders/${order.id}` },
  { idempotencyKey: `order-${order.id}` },
);
```

```python
strybok.links.create(app_id, {"routePath": f"/orders/{order.id}"}, idempotency_key=f"order-{order.id}")
```

A key is 1 to 255 printable ASCII characters; the API keeps the first answer for 24 hours and
answers the same key with another request with `422 IDEMPOTENCY_KEY_REUSED`. When a create fails
after its retries, the error carries the key it sent (`error.idempotencyKey`,
`error.idempotency_key`): call again later with it and you cannot create the thing twice.

The SDKs retry on their own, at most `maxRetries` (`max_retries`) times, 2 by default, waiting
0.25–0.5 s, then twice as long each time, at most 8 s, with some randomness:

| What happened                               | Retried for                                                                                                                                                       |
| ------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| No connection, a timeout, a 5xx             | Reads, `update`, `links.disable`, `links.enable`, `links.bulk` and the creates (with their key)                                                                   |
| `429` (`RATE_LIMITED`, `NEW_ACCOUNT_LIMIT`) | Every call: nothing was done. After `Retry-After` when it is at most `maxRetryAfterSeconds` (`max_retry_after`), 60 s by default; longer, the error comes at once |
| `409 IDEMPOTENCY_KEY_IN_USE`                | The creates: the first attempt is still running. After `Retry-After` (1 s)                                                                                        |
| Any other 4xx                               | Never: the request has to change                                                                                                                                  |

`webhooks.rotateSecret`, `webhooks.test`, `webhooks.retryDelivery` and `webhooks.delete` are
retried only after a `429`: after a lost answer a second rotation would drop the secret your
receiver still uses. A 5xx that says the server lacks a setting (`WEBHOOKS_NOT_CONFIGURED`) is
not retried either. Set `maxRetries: 0` to handle every failure yourself.

## Timeouts, cancelling and transports

- **Timeouts**: `timeoutMs` (Node.js, default 30,000, the whole exchange) and `timeout` (Python,
  default 30 seconds, for connecting and for each read), per attempt. Every call takes its own.
- **Cancelling** (Node.js): `{ signal }` stops a call, its retries included, with the signal's
  reason.
- **Redirects** are never followed: the API does not redirect, and a redirect would take the key
  somewhere else.
- **Transports**: Node.js takes `fetch` (any function with the shape of the global one); Python
  takes `transport`, a function from `HttpRequest` to `HttpResponse` that raises `OSError` when
  there is no answer — wrap `httpx` or `requests` in one if you need reused connections. The
  default transport takes a proxy from `HTTPS_PROXY`, as `urllib` does.
- In a **Cloudflare Worker**, create the client inside the handler with the key from `env`.

## Webhooks

### Verifying requests

Strybok signs every webhook request in the [Standard Webhooks](https://www.standardwebhooks.com/)
format ([webhooks guide](./webhooks.md)). Check every request before you trust it, with the raw
body — not JSON you parsed and wrote out again:

```ts
import express from 'express';
import { verifyWebhook, StrybokWebhookVerificationError } from '@strybok/node';

app.post('/webhooks/strybok', express.raw({ type: 'application/json' }), async (req, res) => {
  let event;
  try {
    event = await verifyWebhook({
      secret: process.env.STRYBOK_WEBHOOK_SECRET!, // whsec_…
      headers: req.headers,
      body: req.body, // a Buffer: the raw bytes
    });
  } catch (error) {
    if (error instanceof StrybokWebhookVerificationError) return res.status(400).end();
    throw error;
  }
  if (event.type === 'link.created') console.log(event.data.url);
  res.status(204).end();
});
```

```python
from flask import Flask, request
from strybok import StrybokWebhookVerificationError, verify_webhook

@app.post("/webhooks/strybok")
def strybok_webhook():
    try:
        event = verify_webhook(
            os.environ["STRYBOK_WEBHOOK_SECRET"], request.headers, request.get_data()
        )
    except StrybokWebhookVerificationError:
        return "", 400
    if event["type"] == "link.created":
        print(event["data"]["url"])
    return "", 204
```

Both refuse a `webhook-timestamp` more than five minutes from your clock (`toleranceSeconds`,
`tolerance=`), accept either signature during the 24 hours after a rotation, and take several
secrets at once if you keep the old and the new one. The error says why
(`reason`: `missing_headers`, `timestamp_out_of_range`, `invalid_secret`, `invalid_signature`,
`invalid_body`). Deliveries are at least once: drop repeats by the `webhook-id` header.

### Managing endpoints

`webhooks.list`, `create`, `get`, `update`, `delete`, `rotateSecret` (`rotate_secret`), `test`,
`listDeliveries` (`list_deliveries`) and `retryDelivery` (`retry_delivery`) need a client made with
a signed-in owner's or admin's access token (above). `create` shows the signing secret once; a
retry of it that got the first answer has `secret: null` — rotate the secret then.

## Path links

With path links switched on for an application (**Setup → Links without an API call**, or
`parameterLinks.paths`), any address whose path matches one of its route patterns opens that
route, with the values of its payload keys — no request to create anything
([path links](./parameter-links.md)). `buildPathLink` (`build_path_link`) writes one from what
`apps.get` returns, and refuses what the link host would not open as you meant it: a route no
pattern allows, a payload key the application does not read, a value that is too long. It never
calls the API.

```ts
const app = await strybok.apps.get(appId); // parameterLinks: routePatterns ['/product/*'], payloadKeys ['id']
const url = buildPathLink(app, {
  routePath: '/product/42',
  payload: { id: 7 },
  campaign: { source: 'newsletter' },
});
// https://<app>.strybok.link/product/42?id=7&utm_source=newsletter
```

```python
app = strybok.apps.get(app_id)
url = build_path_link(app, "/product/42", payload={"id": 7}, campaign={"source": "newsletter"})
```

A route that is also the slug of a link you created (`/promo`) opens that link instead. The
error's `reason` names the rule (`off`, `route_not_allowed`, `payload_key_not_allowed`, …). Both
SDKs write the same URL for the same input.

## What the SDKs do not do

- **Analytics**: link and application metrics are not in these SDKs.
- Custom domains, API keys, members and invitations, the activity log, the workspace export and
  deletion, diagnostics and the link simulator: use the dashboard or the API.
- Python has no async client yet.

## Limits

- **Not published, never run against the hosted API.** The Node.js SDK ran against the API
  Worker on the developer's machine (Node.js 26) and inside the local Workers runtime; the
  Python SDK only against fakes and a local HTTP server.
- **Runtimes not tried**: Node.js 18 (its missing global `crypto` is covered by a fallback that
  is tested by removing the global), Deno and Bun; Python 3.10 to 3.13.
- **Types are written by hand** from the API description. A field the API adds is in the JSON
  before it is in the types. A contract test checks that every request exists in the API
  description; it does not check fields.
- **Python opens a connection per request** (`urllib`); a long batch job pays a TLS handshake
  each time. Its timeout applies to connecting and to each read, not to the whole request.
- **Webhook endpoints need a person's access token**, which expires within the hour.
- A `Retry-After` longer than 60 seconds (the daily limit of a new workspace) is not waited for:
  the error comes at once.

## Reference

| API                                               | Node.js                            | Python                              |
| ------------------------------------------------- | ---------------------------------- | ----------------------------------- |
| `GET /v1/me`                                      | `me()`                             | `me()`                              |
| `GET /v1/organizations/{orgId}/apps`              | `apps.list(orgId)`                 | `apps.list(org_id)`                 |
| `POST /v1/organizations/{orgId}/apps`             | `apps.create(orgId, app)`          | `apps.create(org_id, app)`          |
| `GET /v1/apps/{appId}`                            | `apps.get(appId)`                  | `apps.get(app_id)`                  |
| `PATCH /v1/apps/{appId}`                          | `apps.update(appId, changes)`      | `apps.update(app_id, changes)`      |
| `GET /v1/apps/{appId}/links`                      | `links.list`, `links.listAll`      | `links.list`, `links.list_all`      |
| `POST /v1/apps/{appId}/links`                     | `links.create(appId, link)`        | `links.create(app_id, link)`        |
| `POST /v1/apps/{appId}/links/batch`               | `links.createBatch(appId, batch)`  | `links.create_batch(app_id, batch)` |
| `POST /v1/apps/{appId}/links/bulk`                | `links.bulk(appId, action)`        | `links.bulk(app_id, action)`        |
| `GET /v1/apps/{appId}/tags`                       | `tags.list(appId)`                 | `tags.list(app_id)`                 |
| `GET /v1/links/{linkId}`                          | `links.get(linkId)`                | `links.get(link_id)`                |
| `PATCH /v1/links/{linkId}`                        | `links.update`, `links.enable`     | `links.update`, `links.enable`      |
| `DELETE /v1/links/{linkId}`                       | `links.disable(linkId)`            | `links.disable(link_id)`            |
| `GET /v1/organizations/{orgId}/plan`              | `plan.get(orgId)`                  | `plan.get(org_id)`                  |
| `GET`, `POST /v1/organizations/{orgId}/webhooks`  | `webhooks.list`, `webhooks.create` | the same                            |
| `GET`, `PATCH`, `DELETE /v1/webhooks/{webhookId}` | `webhooks.get`, `update`, `delete` | the same                            |
| `POST /v1/webhooks/{webhookId}/rotate-secret`     | `webhooks.rotateSecret`            | `webhooks.rotate_secret`            |
| `POST /v1/webhooks/{webhookId}/test`              | `webhooks.test`                    | `webhooks.test`                     |
| `GET /v1/webhooks/{webhookId}/deliveries`         | `webhooks.listDeliveries`          | `webhooks.list_deliveries`          |
| `POST /v1/webhook-deliveries/{deliveryId}/retry`  | `webhooks.retryDelivery`           | `webhooks.retry_delivery`           |

`OPERATIONS` in both packages lists the method and path of every request the client can make.
