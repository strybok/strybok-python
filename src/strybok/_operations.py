"""Every operation of the management API this SDK calls, by its ``operationId`` in the API
description (``docs/api/openapi.yaml``). The client builds every request from this table, so it
is also the list a contract test checks against the API description; the Node.js SDK keeps the
same table, with the same ``retry`` for each operation.

``retry`` says what a retry after a failure without an answer (or a 5xx) could do:

- ``safe``: reads, and changes that repeat harmlessly (``PATCH``, disabling, bulk actions);
- ``create``: sends an ``Idempotency-Key``, so a retry gets the first answer instead of a second
  resource;
- ``once``: a second request could do something more (a second rotation drops the secret your
  receiver still uses), so only refusals that did nothing (``429``) are retried.
"""

from typing import Dict, NamedTuple


class Operation(NamedTuple):
    method: str
    path: str
    retry: str


# One line per operation: the contract test of the monorepo reads this table as text.
OPERATIONS: Dict[str, Operation] = {
    "getMe": Operation("GET", "/v1/me", "safe"),
    "listApps": Operation("GET", "/v1/organizations/{orgId}/apps", "safe"),
    "createApp": Operation("POST", "/v1/organizations/{orgId}/apps", "create"),
    "getApp": Operation("GET", "/v1/apps/{appId}", "safe"),
    "updateApp": Operation("PATCH", "/v1/apps/{appId}", "safe"),
    "listLinks": Operation("GET", "/v1/apps/{appId}/links", "safe"),
    "createLink": Operation("POST", "/v1/apps/{appId}/links", "create"),
    "createLinkBatch": Operation("POST", "/v1/apps/{appId}/links/batch", "create"),
    "bulkUpdateLinks": Operation("POST", "/v1/apps/{appId}/links/bulk", "safe"),
    "listTags": Operation("GET", "/v1/apps/{appId}/tags", "safe"),
    "getLink": Operation("GET", "/v1/links/{linkId}", "safe"),
    "updateLink": Operation("PATCH", "/v1/links/{linkId}", "safe"),
    "disableLink": Operation("DELETE", "/v1/links/{linkId}", "safe"),
    "getWorkspacePlan": Operation("GET", "/v1/organizations/{orgId}/plan", "safe"),
    "listWebhooks": Operation("GET", "/v1/organizations/{orgId}/webhooks", "safe"),
    "createWebhook": Operation("POST", "/v1/organizations/{orgId}/webhooks", "create"),
    "getWebhook": Operation("GET", "/v1/webhooks/{webhookId}", "safe"),
    "updateWebhook": Operation("PATCH", "/v1/webhooks/{webhookId}", "safe"),
    "deleteWebhook": Operation("DELETE", "/v1/webhooks/{webhookId}", "once"),
    "rotateWebhookSecret": Operation("POST", "/v1/webhooks/{webhookId}/rotate-secret", "once"),
    "testWebhook": Operation("POST", "/v1/webhooks/{webhookId}/test", "once"),
    "listWebhookDeliveries": Operation("GET", "/v1/webhooks/{webhookId}/deliveries", "safe"),
    "retryWebhookDelivery": Operation("POST", "/v1/webhook-deliveries/{deliveryId}/retry", "once"),
}
