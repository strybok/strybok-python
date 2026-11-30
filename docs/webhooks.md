# Webhooks

Strybok can tell your server when something happens to your workspace's links: a link is created,
changed or switched off, someone opens one in a browser, or your app opens one. You register an
HTTPS endpoint, choose the events, and Strybok sends each event as a signed JSON `POST`
(decision 0025).

> **Status:** built and covered by automated tests (API tests with a fake receiver, a browser
> test with a real receiver on the developer's machine). Deployed on 2026-11-27 and tried
> with a temporary receiver inside Cloudflare's network; **no receiver outside it has been tried,
> and no retry has happened in production**. `link.clicked` for path links and Firebase long
> links, with `parameterLink` (2026-11-28), was deployed on 2026-11-28 and
> delivered on production to the same kind of temporary receiver.
> Read [the limits](#limits) before you rely on it.

## Setting up an endpoint

In the dashboard: **Webhooks** (owners and admins only). Or with the API, signed in as an owner or
admin — API keys cannot manage webhooks:

```http
POST /v1/organizations/{orgId}/webhooks
Content-Type: application/json

{
  "url": "https://example.com/webhooks/strybok",
  "eventTypes": ["link.created", "link.clicked"],
  "description": "CRM sync"
}
```

The answer contains the **signing secret** (`"secret": "whsec_…"`). It is shown this once: store
it where your receiver can read it. Strybok keeps it encrypted, because it has to sign with it,
and cannot show it again; if it is lost, [rotate it](#rotating-the-secret).

- At most **5 endpoints** per workspace; a description of at most 200 characters; at least one
  event type.
- **The URL** must be `https://`, without a user name or password, on the standard port (443),
  with a public domain name: no IP address, no `localhost`, `.local`, `.internal`, `.home.arpa`,
  `.test`, `.invalid`, `.example` or name without a dot. It cannot point at Strybok itself (its
  link domains, the API, the dashboard, or a custom domain registered with Strybok), so an event
  can never call back into the service. At most 2048 characters.
- Changing the URL, the events or the description (`PATCH /v1/webhooks/{id}`) applies to the next
  event. Strybok remembers for up to a minute which events each workspace subscribes to, so a new
  or changed endpoint may miss events, or still get them, for up to a minute.
- **Adding it again by accident** — a retry after a timeout — would give a second endpoint that
  receives every event twice. Send an `Idempotency-Key` with the request
  ([guide](./idempotency.md)): a retry with the same key gets the endpoint added the first time,
  with `"secret": null`, since the secret is never kept for a repeat. Rotate it to get one you can
  read. The dashboard does this for you.

## What a request looks like

Requests follow [Standard Webhooks](https://www.standardwebhooks.com/):

```http
POST /webhooks/strybok HTTP/1.1
Host: example.com
Content-Type: application/json
User-Agent: Strybok-Webhooks/1
webhook-id: evt_3f6b1c0e9d8a47b2a5c4e3f2d1b0a998
webhook-timestamp: 1795776930
webhook-signature: v1,K5oZfzN95Z9UVu1EsfQmfVNQhnkZ2pj9o9NDN/H/pI4=

{"type":"link.created","timestamp":"2026-11-27T10:15:30.120Z","data":{…}}
```

| Header              | Meaning                                                                                                                             |
| ------------------- | ----------------------------------------------------------------------------------------------------------------------------------- |
| `webhook-id`        | The event's id. The same on every retry of the event and for every endpoint that gets it: use it to drop duplicates                 |
| `webhook-timestamp` | When this attempt was made, in Unix seconds. New on every attempt                                                                   |
| `webhook-signature` | `v1,<signature>`: base64 HMAC-SHA256 over `<webhook-id>.<webhook-timestamp>.<body>`. Two of them, space-separated, after a rotation |

The body is `{"type", "timestamp", "data"}`: the event type, when it happened (UTC, ISO 8601) and
the event's data, described [below](#events).

## Verifying the signature

Verify every request before you trust it. The key is the part of your secret after `whsec_`,
base64-decoded. Sign exactly the bytes you received: parsing the JSON and serialising it again
changes them. Refuse a request whose `webhook-timestamp` is more than **five minutes** away from
your clock: someone may be replaying a request they saw. In Node.js, with nothing but
`node:crypto`:

```js
import crypto from 'node:crypto';

// secret: the whsec_… value Strybok showed once. rawBody: the request body exactly as
// received (a string), not JSON parsed and serialised again.
export function verifyStrybokWebhook(secret, headers, rawBody) {
  const id = headers['webhook-id'];
  const timestamp = headers['webhook-timestamp'];
  const signatures = String(headers['webhook-signature'] ?? '').split(' ');
  if (!id || !timestamp) return false;
  // Refuse requests older (or newer) than five minutes: a replayed request.
  if (Math.abs(Date.now() / 1000 - Number(timestamp)) > 5 * 60) return false;
  const key = Buffer.from(secret.slice('whsec_'.length), 'base64');
  const expected = crypto
    .createHmac('sha256', key)
    .update(`${id}.${timestamp}.${rawBody}`)
    .digest();
  // Two signatures while a rotated secret overlaps: either one is enough.
  return signatures.some((signature) => {
    const [version, value] = signature.split(',');
    if (version !== 'v1' || !value) return false;
    const given = Buffer.from(value, 'base64');
    return given.length === expected.length && crypto.timingSafeEqual(given, expected);
  });
}
```

A unit test runs this exact code against the Standard Webhooks test vector. With Express, read the
body raw (`express.raw({ type: 'application/json' })`) and pass `req.body.toString('utf8')`.
The libraries of Standard Webhooks (for example `standardwebhooks` on npm, with counterparts for
other languages) are written for these headers and `whsec_…` secrets; none of them has been tried
against Strybok yet.

Answer with any **2xx** status as soon as you have stored the event, within **10 seconds**; do the
work afterwards. Strybok never reads what you answer.

## Events

| Type              | Sent when                                                                                                                                                                                                |
| ----------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `link.created`    | A link is created: in the dashboard, with the API (also many at once: CSV import, `POST /v1/apps/:appId/links/batch`), or by your app with its client key (not when the app gets an existing link again) |
| `link.updated`    | A link is changed (`PATCH /v1/links/{id}`, the dashboard, a bulk action that enables links or adds or removes tags), or Strybok's abuse handling switches it on again                                    |
| `link.disabled`   | A link is switched off: by your team (`DELETE /v1/links/{id}`, a change of `status`, a bulk "disable"), or by Strybok's abuse handling                                                                   |
| `link.clicked`    | Someone opened a link in a browser and Strybok answered: once per visit, also of a [path link or Firebase long link](./parameter-links.md)                                                               |
| `link.app_opened` | Your app reported opening a link, or a deferred link was restored after an install                                                                                                                       |
| `webhook.test`    | You pressed "Send test event" (or called `POST /v1/webhooks/{id}/test`); sent whatever the endpoint subscribes to                                                                                        |

No event is sent when a link expires, when an application or workspace is suspended or deleted,
or for preview crawlers (link previews in chat apps).

### `link.created`, `link.updated`, `link.disabled`

`data` is the link exactly as `GET /v1/links/{id}` shows it, after the change, plus
`organizationId` and `applicationId`. A change that switches a link off sends `link.updated` and
`link.disabled`. The reason an operator gave for a takedown is never sent.

**`tags`** (added 2026-11-27, decision 0029): the link's
tags, each once and sorted, `[]` when it has none. More fields may be added to `data` the same
way: ignore the ones you do not know. A bulk action
(`POST /v1/apps/{appId}/links/bulk`) sends one event per link it changed — `link.disabled` when it
disables, `link.updated` otherwise — and none for a link that was already so.

```json
{
  "type": "link.created",
  "timestamp": "2026-11-27T10:15:30.120Z",
  "data": {
    "id": "link_5d1e…",
    "appId": "app_9a2e…",
    "url": "https://acme-x7k2p9.strybok.link/spring",
    "slug": "spring",
    "routePath": "/promo/spring",
    "payload": { "offer": "SPRING25" },
    "title": "Spring sale",
    "description": null,
    "imageUrl": null,
    "iosFallbackUrl": null,
    "androidFallbackUrl": null,
    "desktopFallbackUrl": "https://shop.acme.example/spring",
    "geoFallbacks": {},
    "routingRules": [
      { "deviceTypes": ["tablet"], "url": "https://shop.acme.example/spring/tablet" }
    ],
    "campaign": { "source": "newsletter" },
    "tags": ["newsletter", "spring"],
    "allowProbabilisticMatch": false,
    "source": "management",
    "status": "active",
    "expiresAt": null,
    "createdAt": "2026-11-27T10:15:30.118Z",
    "updatedAt": "2026-11-27T10:15:30.118Z",
    "organizationId": "org_1b7d…",
    "applicationId": "app_9a2e…"
  }
}
```

### `link.clicked`

One event per visit the server answered, after the answer: the visit never waits for it.
`outcome` is what the visitor got, named like the analytics events:

| `outcome`             | The visitor…                                                                  |
| --------------------- | ----------------------------------------------------------------------------- |
| `fallback_visit`      | was redirected to a fallback page (the link's, a country rule's or the app's) |
| `store_redirect`      | was redirected to the App Store or Google Play                                |
| `landing_view`        | got the hosted landing page (or the iOS "copy link" page)                     |
| `in_app_browser_view` | got the landing page because the link was opened inside another app's browser |

`platform` is `ios`, `android` or `web`. `campaign` holds the link's default values overridden by
the visit's own `utm_*` parameters; nothing else of the query string. **Never** an IP address,
User-Agent, country, referrer or device identifier — the same minimisation as analytics.
`parameterLink` is `null` for a link you created (added 2026-11-28; see below).

```json
{
  "type": "link.clicked",
  "timestamp": "2026-11-27T10:20:04.512Z",
  "data": {
    "organizationId": "org_1b7d…",
    "applicationId": "app_9a2e…",
    "linkId": "link_5d1e…",
    "slug": "spring",
    "url": "https://acme-x7k2p9.strybok.link/spring",
    "platform": "ios",
    "occurredAt": "2026-11-27T10:20:04.512Z",
    "outcome": "store_redirect",
    "parameterLink": null,
    "campaign": { "source": "newsletter", "medium": "email" }
  }
}
```

**Links without an API call** ([path links and Firebase long links](./parameter-links.md), added
2026-11-28) send a `link.clicked` for every visit too, with the same outcomes and fields, and:

- `linkId` is the hidden link that counts the opens of the kind (the `linkId` that `resolve`
  returns for such a URL); `slug` is `null`.
- `url` is the link as Strybok read it, on your link hostname, with only its route and the payload
  keys that were read: `https://<host><route>?<payload keys>` for a path link, and for a long link
  `https://<host>/?link=<deep link>`, the deep link rebuilt as `scheme://host/route` with those
  keys only — none of its other query keys and no fragment. Nothing else of the long link (`apn`,
  `ibi`, `afl`, `ifl`, `ofl`, `st`, `sd`, `si`) and nothing else of the visit's query string;
  campaign values are in `campaign`.
- `parameterLink` holds what was read: `kind` (`path` or `firebase`), `routePath` and `payload`
  (the values of your payload keys, as text), and `routePathSha256` and `payloadSha256`, which
  are `null` unless your routes are secret (below).

These values are the one exception to "nothing of the query string": they are what your app gets
from `resolve` and your web page in its URL. Whoever writes such a URL chooses them, so treat them
as untrusted, and do not ask for personal data in payload keys. With `id` as a payload key, a
visit of `https://go.example.com/?link=https%3A%2F%2Fexample.com%2Fdocs%2Fa%3Fid%3D1%26note%3Dx&apn=com.example.app`
is sent as `"url": "https://go.example.com/?link=https%3A%2F%2Fexample.com%2Fdocs%2Fa%3Fid%3D1"`.

```json
{
  "type": "link.clicked",
  "timestamp": "2026-11-28T09:12:44.031Z",
  "data": {
    "organizationId": "org_1b7d…",
    "applicationId": "app_9a2e…",
    "linkId": "link_7c03…",
    "slug": null,
    "url": "https://acme-x7k2p9.strybok.link/product/42?id=7",
    "platform": "web",
    "occurredAt": "2026-11-28T09:12:44.031Z",
    "outcome": "fallback_visit",
    "parameterLink": {
      "kind": "path",
      "routePath": "/product/42",
      "payload": { "id": "7" },
      "routePathSha256": null,
      "payloadSha256": null
    },
    "campaign": { "source": "mail" }
  }
}
```

**Secret routes** (decision 0050, added 2026-11-30). When the
route or a payload value carries a secret — a gallery's access token in `/g/<token>`, say —
switch on "Routes and payload values are secret" (`parameterLinks.secretRoutes`). Events then
name these links by hashes only: `url` is `null`, `routePath` and `payload` are `null`, and
`routePathSha256` and `payloadSha256` hold the SHA-256 of the route (exactly as `resolve` returns
it, percent-encoded) and of each payload value, of their UTF-8 bytes, in lowercase hex. Strybok
keeps each delivery's body for 30 days; with secret routes it holds no route or payload value,
only their hashes. To find the link, hash your own: `sha256("/g/" + token)`. A hash protects only values that
cannot be guessed, such as random tokens; your app and your web page still get the route and the
payload. With `id` as a payload key, a visit of `https://go.example.com/g/Zq3x_9-AbC?id=7` is
sent with `"url": null` and:

```json
{
  "parameterLink": {
    "kind": "path",
    "routePath": null,
    "payload": null,
    "routePathSha256": "5552b19287bd6ebe27ecd78dd4544d9e9ed2e509378d6ce6d383fb1c4fc9743b",
    "payloadSha256": { "id": "7902699be42c8a8e46fbbb4501726517e86b22c56a189f7625a6da49081b2451" }
  }
}
```

An app open of such a link sends no `link.app_opened`: the SDK reports only the hidden link's
id, not which route it opened. A deferred link of such a link that an app redeems after an install
does send one, with the same `parameterLink` (below).

A link opened in a browser is not a person, an install or a sale, and the same person can open a
link many times. A popular link sends many events: subscribe to `link.clicked` only if you need
each visit. With "Open in the app" for iPhone switched on (decision
0034), a tap on that button that does not open the app — kept
by an in-app browser, or in Safari with "Always show the landing page" when the app is not
installed — is a second visit on the app's alternate hostname: it sends a second `link.clicked`
with the link's usual `url` and nothing that marks it (link analytics count it as
`alternate_host_visit`).

### `link.app_opened`

| `reportedBy` | `deferred` | `deferredMatch` | Sent when                                                                                                                                        |
| ------------ | ---------- | --------------- | ------------------------------------------------------------------------------------------------------------------------------------------------ |
| `app`        | `false`    | `null`          | The SDK in your app reported an app open (`POST /v1/public/events`). **Self-reported and unverified**: anyone who knows a link's id can send one |
| `server`     | `true`     | `click_id`      | A freshly installed app redeemed a deferred link's single-use click id (Android referrer, iOS copied link)                                       |
| `server`     | `true`     | `probabilistic` | A first launch was matched to a tap by iOS probabilistic matching: a guess, possibly about another person                                        |

`platform` is what the SDK reported (`ios`, `android`, `unknown`) or the deferred link's
platform. An app open the SDK reports twice with the same event id is one event (one
`webhook-id`).

`parameterLink` is `null`, except for a redeemed deferred link of a path link or a Firebase long
link (decision 0045, added 2026-11-30, not
deployed): then the event names the link as its `link.clicked` does — `linkId` the hidden link of
the kind, `slug` `null`, `url` the link with only its route and the payload keys that were read —
and `parameterLink` holds the `kind`, `routePath` and `payload` the app got — with secret routes,
`url` `null` and the hashes instead. Your app's own report of such a link still sends nothing.

```json
{
  "type": "link.app_opened",
  "timestamp": "2026-11-27T10:31:12.004Z",
  "data": {
    "organizationId": "org_1b7d…",
    "applicationId": "app_9a2e…",
    "linkId": "link_5d1e…",
    "slug": "spring",
    "url": "https://acme-x7k2p9.strybok.link/spring",
    "platform": "android",
    "occurredAt": "2026-11-27T10:31:12.004Z",
    "deferred": false,
    "reportedBy": "app",
    "deferredMatch": null,
    "parameterLink": null,
    "campaign": { "source": "newsletter" }
  }
}
```

### `webhook.test`

```json
{
  "type": "webhook.test",
  "timestamp": "2026-11-27T10:05:00.000Z",
  "data": {
    "organizationId": "org_1b7d…",
    "webhookId": "whk_8c4a…",
    "message": "A test event from Strybok. Nothing happened to your links."
  }
}
```

Expect new event types and new fields in `data` over time: ignore what you do not know.

## Delivery, retries and order

- **When.** An event is queued right after the request that caused it has been answered, and the
  first attempt is made at once. One action that causes more than 10 deliveries (a workspace with
  several endpoints, a bulk import) sends the first 10 at once; the rest go out with the retries,
  40 every five minutes for the whole service — a bulk import of a thousand links reaches an
  endpoint over about two hours.
- **Success** is a 2xx answer within 10 seconds. Anything else is a failure: another status, no
  answer in time (`timeout`), no connection (`connection`), and also a redirect (`redirect`) —
  redirects are never followed, so point the endpoint at its final address.
- **Retries** after a failure: 5 minutes, 30 minutes, 2 hours, 6 hours, 12 hours and 24 hours
  later — 7 attempts over about 45 hours — then the delivery is `failed`. Retries are made by a
  job that runs every 5 minutes and takes at most 40 due deliveries a run, for the whole service:
  a retry can be up to 5 minutes later than its time, and later still when many are waiting.
- **At least once, in no particular order.** A delivery whose answer was lost, or whose attempt
  was cut short, is sent again with the same `webhook-id`: store the ids you have handled and
  ignore repeats. Events can arrive in another order than they happened (a retry of an older
  one after a newer one): use `timestamp` and the data (`updatedAt` of a link), not the arrival
  order.
- **Failing endpoints are switched off.** An endpoint whose every attempt failed for **3 days**
  (no success since) is disabled; its waiting deliveries end as `failed`, the dashboard says why,
  and nothing is kept for it while it is off. Fix the endpoint, send a test event, and enable it
  (`PATCH /v1/webhooks/{id}` with `{"enabled": true}`). Switching an endpoint off yourself ends its
  waiting deliveries the same way. The workspace's activity log records it (`webhook.disabled`, by
  Strybok), like every change of an endpoint made by your team — never its URL beyond the host,
  never a secret (decision 0038, not
  deployed yet).
- **Deliveries** are listed newest first (`GET /v1/webhooks/{id}/deliveries`, and in the dashboard)
  with their status, attempts, last status code, a short error and the next attempt — never your
  answer's body. A `failed` delivery can be retried (`POST /v1/webhook-deliveries/{id}/retry`,
  "Retry" in the dashboard): it is attempted at once and, if that fails, follows the retry
  schedule again. Test events are tried once only. Deliveries, with the body that was sent, are
  deleted 30 days after the event (by a daily job, so up to a day later), and at once when you
  delete the endpoint or the workspace.
- **Where requests come from.** Cloudflare's network, from addresses that are neither fixed nor
  published for this purpose: do not allow-list IP addresses; verify the signature.

## Rotating the secret

`POST /v1/webhooks/{id}/rotate-secret` (or "Rotate secret") answers with a new secret, shown once.
For **24 hours** every request carries two signatures — the new secret's first, then the old
one's — so you can deploy the new secret without losing events; then only the new one signs.
Rotating again within those 24 hours drops the oldest secret at once.

## Limits

- **Tried once, inside Cloudflare.** On 2026-11-27 production delivered a test event, a visit
  and two created links to a temporary receiver on `workers.dev`, each on its first attempt. A
  receiver elsewhere on the internet, retries and automatic disabling have not been tried.
- **Workers Free.** Production runs on Cloudflare's Workers Free plan: requests (link visits, API
  calls) and their webhooks share 100,000 requests a day and 10 ms of CPU per request, and one
  invocation may make 50 outbound requests, D1 calls included. The numbers above (10 at once, 40
  per run) come from that budget; they have not been measured under load.
- **Unverified `link.app_opened`** from the SDK: treat it as a hint, never as proof that an app was
  installed or opened.
- No event for expiry, suspension or deletion; no per-application filter; no way to replay all
  events of a period; a delivery's payload is not shown in the dashboard.
- Strybok's own outage (D1, the Worker) can lose events that were not queued yet: webhooks are
  for keeping a system in step, not a ledger. Use the API to reconcile when it matters.

## API

All for signed-in owners and admins (members get 403, API keys 403, other workspaces 404); see
[`docs/api/openapi.yaml`](../api/openapi.yaml).

| Method and path                                  | What it does                                                                 |
| ------------------------------------------------ | ---------------------------------------------------------------------------- |
| `GET /v1/organizations/{orgId}/webhooks`         | `available` (false when the server cannot keep secrets), `limits`, endpoints |
| `POST /v1/organizations/{orgId}/webhooks`        | A new endpoint; the secret is in this answer only                            |
| `GET`, `PATCH`, `DELETE /v1/webhooks/{id}`       | Read, change (`url`, `eventTypes`, `description`, `enabled`), delete         |
| `POST /v1/webhooks/{id}/rotate-secret`           | A new secret, shown once; the old one signs too for 24 hours                 |
| `POST /v1/webhooks/{id}/test`                    | Sends `webhook.test` now: `delivered`, `statusCode`, `durationMs`, `error`   |
| `GET /v1/webhooks/{id}/deliveries?limit&cursor`  | Deliveries, newest first                                                     |
| `POST /v1/webhook-deliveries/{deliveryId}/retry` | A failed delivery, queued again and attempted at once                        |
