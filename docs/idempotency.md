# Retrying create requests safely (`Idempotency-Key`)

A request that creates something can time out after the server already did the work. Sent again,
it creates a second link — with a generated slug nothing tells the two apart — a second
application with another hostname, or a second webhook endpoint that receives every event twice.
Send an `Idempotency-Key` with the request, and a retry with the same key gets the first answer
again instead (decision 0037). It follows the IETF HTTPAPI
draft [The Idempotency-Key HTTP Header Field](https://datatracker.ietf.org/doc/draft-ietf-httpapi-idempotency-key-header/)
and behaves as developers know it from Stripe.

> **Status:** built and covered by automated tests (2026-11-28) — API tests against the local
> D1, unit tests, and browser tests in which the dashboard loses an answer the local API did
> send. Deployed on 2026-11-28; on production only a first request with a key was tried, not a
> replay, a `409` or a `422`. The SDKs send a key from their next release (not released yet,
> 2026-11-30). Read [the limits](#limits).

## Sending a key

Make a new key for each thing you mean to create — a UUID is right — and send it with the request
and with **every retry of that same request**:

```sh
KEY=$(uuidgen)
curl -X POST "https://api.strybok.com/v1/apps/$APP_ID/links" \
  -H "Authorization: Bearer $STRYBOK_API_KEY" \
  -H "Content-Type: application/json" \
  -H "Idempotency-Key: \"$KEY\"" \
  -d '{"routePath":"/invite/abc123"}'
```

- A key is 1 to 255 printable ASCII characters (space to `~`). The draft defines the header as a
  Structured Field String, `"…"` with `\"` and `\\` as escapes; a bare key, as Stripe's clients
  send it, is read too. `"abc"` and `abc` are the same key. Anything else — an empty or longer
  value, other characters, a string with parameters after it — is `400 VALIDATION_ERROR` with an
  issue on `Idempotency-Key`, and nothing is created.
- Do not put personal data into keys. Only a SHA-256 of the key is stored, but there is no reason
  for a key to mean anything.
- Operations that do not take the header ignore it, malformed or not.

## What the API answers

| The request                                                  | The answer                                                                                                                |
| ------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------- |
| A new key                                                    | Handled as always. A 2xx answer is kept for 24 hours                                                                      |
| The same key, method, path and body again within 24 hours    | The first answer — status and body, as they were then — with `Idempotent-Replayed: true`. Nothing is done again           |
| The same key with another method, path or body               | `422 IDEMPOTENCY_KEY_REUSED`. The first answer stays kept                                                                 |
| The same key while the first request still runs              | `409 IDEMPOTENCY_KEY_IN_USE` with `Retry-After: 1`: send the same request again in a moment                               |
| The same key after the first request failed (any 4xx or 5xx) | Handled as a new request: errors are never kept, so a retry after a 5xx — or a corrected request after a 4xx — runs again |
| The same key more than 24 hours after its first request      | Handled as a new request                                                                                                  |

The body is compared in a canonical form: object keys in any order and any spacing are the same
body (`{"a":1,"b":2}` and `{ "b": 2, "a": 1 }`); the order of array items and every value count.
The path counts in full, so the same key for another application is another request (`422`).

A replay is the answer as it was given the first time, not the resource as it is now: a link
disabled since then is replayed as it was created.

## Which operations take it

| Operation                                 | Who                              | What a retry gets                                                                                                                              |
| ----------------------------------------- | -------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------- |
| `POST /v1/apps/{appId}/links`             | Members, keys with `links:write` | The link created first                                                                                                                         |
| `POST /v1/apps/{appId}/links/batch`       | Members, keys with `links:write` | The whole first answer, failed items included (it is a 200): no link of the batch is created twice. Send the failed items again with a new key |
| `POST /v1/organizations/{orgId}/apps`     | Admins, keys with `apps:write`   | The application created first, not a second one with another hostname                                                                          |
| `POST /v1/apps/{appId}/domains`           | Admins, keys with `apps:write`   | The domain claimed first, instead of `409 CONFLICT` with `hostname_taken`                                                                      |
| `POST /v1/organizations/{orgId}/webhooks` | Signed-in owners and admins      | The endpoint added first, with `secret: null` (below)                                                                                          |
| `POST /v1/organizations/{orgId}/api-keys` | Signed-in owners and admins      | The key created first, with `key: null` (below)                                                                                                |
| `POST /v1/public/links`                   | An app, with its client key      | The first answer, 201 or 200, also while two requests with the same content race                                                               |

Not covered, and the header is ignored there: creating a workspace (there is no workspace yet to
keep the answer in, and only people create them, in the dashboard); invitations (a second
invitation to the same address replaces the first and gives a working link, which a replay could
not: the link exists only in the first answer); `PATCH`, `DELETE` and the actions that change what
exists (bulk actions, rotations, tests), which repeat harmlessly or are meant to happen again.

## Secrets that are shown once

An API key and a webhook signing secret are in the answer that creates them and nowhere else:
Strybok keeps only a hash of the key and the secret encrypted for signing. A stored answer never
holds them. A replay therefore says what the first request created, with the secret as `null`:

- **API key**: `"key": null`. If the first answer was lost, revoke that key
  (`DELETE /v1/api-keys/{keyId}`, the id is in the replay) and create a new one.
- **Webhook endpoint**: `"secret": null`. Rotate its secret
  (`POST /v1/webhooks/{webhookId}/rotate-secret`) to get one you can read.

## Keys belong to whoever sends them

A key is kept per workspace and per caller: the signed-in user, the API key, or — for
`POST /v1/public/links` — the application of the client key. Two API keys of one workspace, two
members, two workspaces and two applications never share keys, even when the values are the same,
and nobody ever gets an answer that was given to someone else. Every request is authorised as
always before its key is looked at: a revoked API key gets `401`, a member who left `404`, a
request over a rate limit `429` — never a replay.

## Handling the answers

- **Timeout, connection lost, 5xx:** send the same request with the same key. If the first one
  went through, you get its answer; if not, it runs now.
- **`409 IDEMPOTENCY_KEY_IN_USE`:** the first request is still running. Wait `Retry-After`
  seconds and send the same request again; nothing needs to change.
- **`422 IDEMPOTENCY_KEY_REUSED`:** the key was used for a different request. That is a bug in
  the client: make a new key for every new request.
- **Any other 4xx:** fix the request. The key is free again; a new key for the changed request is
  clearer.
- **`Idempotent-Replayed: true`:** this answer is the first one again; whatever it describes was
  created once. Browsers can read the header (it is in `Access-Control-Expose-Headers`).

## Links from an app

`POST /v1/public/links` takes the header too, scoped to the application, after the rate limits,
the client key and attestation; the CORS preflight of WebView apps allows it. Creating the same
content twice already returns the same link (200), so retries after a lost answer are safe; a key
adds the case where the first request is still running when the retry arrives, which otherwise
can create the link twice.

Every SDK's `createLink` sends a key from its next release (amended
decision 0037; **not released yet**, 2026-11-30 — the
versions in the registries send none). The app does nothing; the SDK:

- makes one random UUID v4 per `createLink` call and sends it as `Idempotency-Key: "<uuid>"` with
  every attempt of that call: the first one, every retry after a timeout, a network error or a
  5xx, and the request sent again after a new attestation. Another call, also with the same
  content, gets another key;
- retries `409 IDEMPOTENCY_KEY_IN_USE` like a 5xx, within the same `maxRetries`: it waits the
  usual pause, or the answer's `Retry-After` when that is longer, at most 5 seconds. When the
  attempts run out, the app gets the server error with status 409 and can let the user try again;
- reports `422 IDEMPOTENCY_KEY_REUSED` as a validation error. It cannot happen unless the SDK has
  a bug: every attempt of one call sends the same body.

The details are in the [SDK contract](./sdk-contract.md#creating-links). Covered by each SDK's
unit tests only; no SDK has sent a key to the production API or from a device.

## AI agents (MCP)

The tools `create_link` and `create_links` of the [MCP server](./mcp.md) take an optional
`idempotencyKey` argument and send it as this header with the tool's API request. A repeated call
with the same key and arguments returns the first result, with a second text block saying that
nothing was created this time.

## The dashboard

The dashboard sends a key with its forms that create links, applications, custom domains, webhook
endpoints and API keys. Pressing the button again with the same content — after a network error,
say — sends the same key, so it creates nothing twice; other content gets another key, and after a
success the same content is a new request. The CSV import sends every batch of 20 links with a key
of its own; when the answer to a batch is lost it waits 2, 4 and then 8 seconds and sends the same
batch with the same key again ([CSV guide](./csv.md#importing)).

## What is kept

Per key: the workspace, the caller (the user's or API key's id, or the application's), the key's
SHA-256, a SHA-256 of the method, path and canonical body, the status and body of a 2xx answer
without its secrets, and when the key was first used. It is deleted 24 hours later by the daily
job, at once with the workspace, and with the user by "Leave and delete my data". It is not in the
workspace export: the export holds the links, applications and the rest themselves. Neither the
key nor the body is logged. See privacy.md.

## Limits

- **Barely tried on production.** Deployed on 2026-11-28, where the dashboard's link form sent
  one key and its answer was stored. Replays, `409` and `422` ran against the local Workers
  runtime and D1 only.
- **A key holds for 60 seconds a request that never answered.** If the Worker stops in the middle
  of a request — it ran out of CPU time, it was moved — nobody records its answer. A retry within
  60 seconds gets `409`; after that the key is free again, as after a 5xx, and a retry runs the
  request again. If the stopped request had already created something, that is then created a
  second time. The same holds for a 5xx after the database wrote but its reply was lost, which a
  client cannot tell apart from a 5xx before. A client that disconnects should not cause this:
  the request is finished in the background (Cloudflare allows up to 30 seconds) and its answer
  kept — as Cloudflare documents it; not tried.
- **24 hours**, then a key is forgotten and a retry runs again.
- **SDKs:** the key comes with their next release, which is not out yet; released versions retry
  without one (above). In a browser or WebView `fetch` the `Retry-After` of a `409` cannot be
  read (the API does not expose it to other origins), so the JavaScript SDK there waits only its
  usual pause before the retry. Native HTTP (the Capacitor plugin, React Native, the other SDKs)
  reads it.
- Each request with a key costs two more database queries and writes three rows (one that fails,
  three as well); a replay costs one query instead of the request's own and writes nothing.
  Requests without a key cost nothing more.
