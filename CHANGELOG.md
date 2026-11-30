## 0.1.0 (unreleased)

- First version: a synchronous client of the Strybok management API for servers.
  `Strybok(api_key=...)`, or `access_token=...` of a signed-in person for webhook endpoints,
  which API keys cannot manage. Python 3.9 and later, standard library only (`urllib`); typed
  (`py.typed`), with the API's requests and answers as `TypedDict`.
- `me()`; `apps.list`, `get`, `create`, `update`; `links.create`, `create_batch`, `get`, `list`
  (`limit`, `cursor`, `source`, `q`, `tag`, `status`), `list_all` (every page, as an iterator),
  `update`, `disable`, `enable`, `bulk`; `tags.list`; `plan.get`; `webhooks.list`, `create`,
  `get`, `update`, `delete`, `rotate_secret`, `test`, `list_deliveries`, `retry_delivery`.
  `OPERATIONS` lists the method and path of every request the client makes.
- Errors: `StrybokApiError` with the API's `code` and `details`, the HTTP `status`, the
  `request_id` (`X-Request-Id`), `retry_after`, the `method`, `path` and, for creates, the
  `idempotency_key`; subclasses by status (`StrybokValidationError`, `StrybokUnauthorizedError`,
  `StrybokForbiddenError`, `StrybokNotFoundError`, `StrybokConflictError`,
  `StrybokRateLimitedError`, `StrybokServerError`); `StrybokNetworkError` and
  `StrybokTimeoutError` when there was no answer (the transport's exception is `__cause__`). All
  extend `StrybokError`.
- Creates send an `Idempotency-Key`: a new UUID per call, the same on every retry of the call,
  or the caller's own (`idempotency_key=`).
- Retries (`max_retries`, default 2) with growing waits and jitter: after network errors,
  timeouts and 5xx when a second attempt cannot do more than the first, after `429` honouring
  `Retry-After` up to `max_retry_after` (default 60 seconds), and after
  `409 IDEMPOTENCY_KEY_IN_USE` for creates. Rotating a webhook secret, testing an endpoint,
  retrying a delivery and deleting an endpoint are retried only after `429`. Redirects are never
  followed.
- `timeout` per attempt (default 30 seconds), for connecting and for each read.
- `verify_webhook(secret, headers, body)`: checks the Standard Webhooks signature of a request
  Strybok sent, refuses timestamps more than five minutes away, returns the event.
- `build_path_link(app, route_path, payload=..., campaign=...)`: a path link written without an
  API call, checked against the application's route patterns and payload keys.
- Tested with pytest on Python 3.9 and 3.14 (a fake transport, and `urllib` against a local
  HTTP server); not against the Strybok API, local or hosted.
