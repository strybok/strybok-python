import re
from typing import Iterator, List, Optional, Sequence, Union, cast

from ._http import Http, Transport, positive, urllib_transport, whole
from ._operations import OPERATIONS
from .types import (
    Application,
    ApplicationCreate,
    ApplicationUpdate,
    Identity,
    Link,
    LinkBatchCreate,
    LinkBatchResult,
    LinkBulk,
    LinkBulkResult,
    LinkCreate,
    LinkPage,
    LinkSource,
    LinkUpdate,
    TagCount,
    Webhook,
    WebhookCreate,
    WebhookCreated,
    WebhookDelivery,
    WebhookDeliveryPage,
    WebhookList,
    WebhookTestResult,
    WebhookUpdate,
    WebhookWithSecret,
    WorkspacePlan,
)

DEFAULT_BASE_URL = "https://api.strybok.com"

_BASE_URL = re.compile(r"https?://[^\s/?#]+(/[^\s?#]*)?", re.IGNORECASE)
_TOKEN = re.compile(r"[\x21-\x7e]+")


class Strybok:
    """A client of the Strybok management API. One instance can be shared; it keeps no state
    between calls.

    ``api_key`` is an API key of the workspace, ``lb_<prefix>_<secret>``; keep it on the server.
    Instead of it, ``access_token`` is the access token of a person signed in to Strybok:
    webhook endpoints need one (of an owner or admin), because API keys cannot manage them.

    ``timeout`` is per attempt, in seconds, for connecting and for each read (default 30).
    ``max_retries`` retries follow a failed attempt while a retry is safe (default 2).
    ``max_retry_after`` is the longest ``Retry-After`` the client waits for, in seconds
    (default 60); asked to wait longer, it raises at once. ``transport`` replaces ``urllib``.

    >>> strybok = Strybok(api_key=os.environ["STRYBOK_API_KEY"])
    >>> link = strybok.links.create(app_id, {"routePath": "/product/42"})
    """

    def __init__(
        self,
        api_key: Optional[str] = None,
        *,
        access_token: Optional[str] = None,
        base_url: str = DEFAULT_BASE_URL,
        timeout: float = 30.0,
        max_retries: int = 2,
        max_retry_after: float = 60.0,
        transport: Optional[Transport] = None,
    ) -> None:
        if (api_key is None) == (access_token is None):
            raise TypeError("Strybok: pass exactly one of api_key and access_token")
        token = api_key if api_key is not None else access_token
        if not isinstance(token, str) or not _TOKEN.fullmatch(token):
            name = "api_key" if api_key is not None else "access_token"
            raise ValueError(f"Strybok: {name} must be a non-empty string without spaces")
        if not isinstance(base_url, str) or not _BASE_URL.fullmatch(base_url):
            raise ValueError("Strybok: base_url must be an http(s) URL without query or fragment")
        if transport is not None and not callable(transport):
            raise TypeError("Strybok: transport must be callable")
        if (
            isinstance(max_retry_after, bool)
            or not isinstance(max_retry_after, (int, float))
            or max_retry_after < 0
        ):
            raise ValueError("Strybok: max_retry_after must be a number of seconds, 0 or more")
        self._http = Http(
            base_url=base_url.rstrip("/"),
            token=token,
            timeout=positive("timeout", timeout, 30.0),
            max_retries=whole("max_retries", max_retries, 2),
            max_retry_after=float(max_retry_after),
            transport=transport or urllib_transport,
        )
        self.apps = Apps(self._http)
        self.links = Links(self._http)
        self.tags = Tags(self._http)
        self.webhooks = Webhooks(self._http)
        self.plan = Plan(self._http)

    def me(self, *, timeout: Optional[float] = None, max_retries: Optional[int] = None) -> Identity:
        """``GET /v1/me``: who the credentials belong to, and the workspaces they reach."""
        return cast(
            Identity,
            self._http.request(
                OPERATIONS["getMe"], {}, timeout=timeout, max_retries=max_retries
            ),
        )


class Apps:
    """Applications. API keys need ``apps:read`` to read and ``apps:write`` to change."""

    def __init__(self, http: Http) -> None:
        self._http = http

    def list(
        self, org_id: str, *, timeout: Optional[float] = None, max_retries: Optional[int] = None
    ) -> List[Application]:
        """``GET /v1/organizations/{orgId}/apps``, newest first."""
        page = self._http.request(
            OPERATIONS["listApps"], {"orgId": org_id}, timeout=timeout, max_retries=max_retries
        )
        return cast(List[Application], page["data"])

    def get(
        self, app_id: str, *, timeout: Optional[float] = None, max_retries: Optional[int] = None
    ) -> Application:
        """``GET /v1/apps/{appId}``."""
        return cast(
            Application,
            self._http.request(
                OPERATIONS["getApp"], {"appId": app_id}, timeout=timeout, max_retries=max_retries
            ),
        )

    def create(
        self,
        org_id: str,
        app: ApplicationCreate,
        *,
        idempotency_key: Optional[str] = None,
        timeout: Optional[float] = None,
        max_retries: Optional[int] = None,
    ) -> Application:
        """``POST /v1/organizations/{orgId}/apps``, with an ``Idempotency-Key``: a retry gets the
        application created first, never a second one with another hostname."""
        return cast(
            Application,
            self._http.request(
                OPERATIONS["createApp"],
                {"orgId": org_id},
                body=app,
                idempotency_key=idempotency_key,
                timeout=timeout,
                max_retries=max_retries,
            ),
        )

    def update(
        self,
        app_id: str,
        changes: ApplicationUpdate,
        *,
        timeout: Optional[float] = None,
        max_retries: Optional[int] = None,
    ) -> Application:
        """``PATCH /v1/apps/{appId}``: only the keys given change; the hostname never does."""
        return cast(
            Application,
            self._http.request(
                OPERATIONS["updateApp"],
                {"appId": app_id},
                body=changes,
                timeout=timeout,
                max_retries=max_retries,
            ),
        )


class Links:
    """Links. API keys need ``links:read`` to read and ``links:write`` to change."""

    def __init__(self, http: Http) -> None:
        self._http = http

    def create(
        self,
        app_id: str,
        link: LinkCreate,
        *,
        idempotency_key: Optional[str] = None,
        timeout: Optional[float] = None,
        max_retries: Optional[int] = None,
    ) -> Link:
        """``POST /v1/apps/{appId}/links``, with an ``Idempotency-Key``: a retry gets the link
        created first instead of a second one."""
        return cast(
            Link,
            self._http.request(
                OPERATIONS["createLink"],
                {"appId": app_id},
                body=link,
                idempotency_key=idempotency_key,
                timeout=timeout,
                max_retries=max_retries,
            ),
        )

    def create_batch(
        self,
        app_id: str,
        batch: LinkBatchCreate,
        *,
        idempotency_key: Optional[str] = None,
        timeout: Optional[float] = None,
        max_retries: Optional[int] = None,
    ) -> LinkBatchResult:
        """``POST /v1/apps/{appId}/links/batch``: up to 20 links, each checked and created on its
        own; the answer reports every item. With the ``Idempotency-Key`` a retry creates none of
        them twice."""
        return cast(
            LinkBatchResult,
            self._http.request(
                OPERATIONS["createLinkBatch"],
                {"appId": app_id},
                body=batch,
                idempotency_key=idempotency_key,
                timeout=timeout,
                max_retries=max_retries,
            ),
        )

    def get(
        self, link_id: str, *, timeout: Optional[float] = None, max_retries: Optional[int] = None
    ) -> Link:
        """``GET /v1/links/{linkId}``."""
        return cast(
            Link,
            self._http.request(
                OPERATIONS["getLink"], {"linkId": link_id}, timeout=timeout, max_retries=max_retries
            ),
        )

    def list(
        self,
        app_id: str,
        *,
        limit: Optional[int] = None,
        cursor: Optional[str] = None,
        source: Optional[LinkSource] = None,
        q: Optional[str] = None,
        tag: Union[str, Sequence[str], None] = None,
        status: Optional[str] = None,
        timeout: Optional[float] = None,
        max_retries: Optional[int] = None,
    ) -> LinkPage:
        """``GET /v1/apps/{appId}/links``: one page, newest first. Every filter given must hold:
        ``q`` (a part of the slug, route, title or description), ``tag`` (every one of these
        tags), ``status`` (``active``, ``disabled``, ``expired``), ``source`` (``management`` or
        ``client``). ``limit`` is 1-100 (default 20); pass ``nextCursor`` as ``cursor``."""
        return cast(
            LinkPage,
            self._http.request(
                OPERATIONS["listLinks"],
                {"appId": app_id},
                query={
                    "limit": limit,
                    "cursor": cursor,
                    "source": source,
                    "q": q,
                    "tag": tag,
                    "status": status,
                },
                timeout=timeout,
                max_retries=max_retries,
            ),
        )

    def list_all(
        self,
        app_id: str,
        *,
        limit: int = 100,
        source: Optional[LinkSource] = None,
        q: Optional[str] = None,
        tag: Union[str, Sequence[str], None] = None,
        status: Optional[str] = None,
        timeout: Optional[float] = None,
        max_retries: Optional[int] = None,
    ) -> Iterator[Link]:
        """Every link that matches, page after page (``limit`` a page):
        ``for link in strybok.links.list_all(app_id, tag="spring"): ...``."""
        cursor: Optional[str] = None
        while True:
            page = self.list(
                app_id,
                limit=limit,
                cursor=cursor,
                source=source,
                q=q,
                tag=tag,
                status=status,
                timeout=timeout,
                max_retries=max_retries,
            )
            yield from page["data"]
            cursor = page["nextCursor"]
            if cursor is None:
                return

    def update(
        self,
        link_id: str,
        changes: LinkUpdate,
        *,
        timeout: Optional[float] = None,
        max_retries: Optional[int] = None,
    ) -> Link:
        """``PATCH /v1/links/{linkId}``: only the keys given change; the slug never does."""
        return cast(
            Link,
            self._http.request(
                OPERATIONS["updateLink"],
                {"linkId": link_id},
                body=changes,
                timeout=timeout,
                max_retries=max_retries,
            ),
        )

    def disable(
        self, link_id: str, *, timeout: Optional[float] = None, max_retries: Optional[int] = None
    ) -> Link:
        """``DELETE /v1/links/{linkId}``: switches the link off; it is kept and can be enabled
        again."""
        return cast(
            Link,
            self._http.request(
                OPERATIONS["disableLink"],
                {"linkId": link_id},
                timeout=timeout,
                max_retries=max_retries,
            ),
        )

    def enable(
        self, link_id: str, *, timeout: Optional[float] = None, max_retries: Optional[int] = None
    ) -> Link:
        """Switches a disabled link on again: ``PATCH /v1/links/{linkId}`` with
        ``status: active``."""
        return self.update(
            link_id, {"status": "active"}, timeout=timeout, max_retries=max_retries
        )

    def bulk(
        self,
        app_id: str,
        action: LinkBulk,
        *,
        timeout: Optional[float] = None,
        max_retries: Optional[int] = None,
    ) -> LinkBulkResult:
        """``POST /v1/apps/{appId}/links/bulk``: disable, enable, add or remove tags on up to 100
        links; the answer has a result per link."""
        return cast(
            LinkBulkResult,
            self._http.request(
                OPERATIONS["bulkUpdateLinks"],
                {"appId": app_id},
                body=action,
                timeout=timeout,
                max_retries=max_retries,
            ),
        )


class Tags:
    """Tags of an application's links (``links:read``)."""

    def __init__(self, http: Http) -> None:
        self._http = http

    def list(
        self, app_id: str, *, timeout: Optional[float] = None, max_retries: Optional[int] = None
    ) -> List[TagCount]:
        """``GET /v1/apps/{appId}/tags``: each tag once, with how many links have it."""
        page = self._http.request(
            OPERATIONS["listTags"], {"appId": app_id}, timeout=timeout, max_retries=max_retries
        )
        return cast(List[TagCount], page["data"])


class Webhooks:
    """Webhook endpoints. **API keys cannot manage them** (the API answers ``403 FORBIDDEN``):
    use a client made with the ``access_token`` of a signed-in owner or admin. To check the
    requests your endpoint receives, use :func:`strybok.verify_webhook`."""

    def __init__(self, http: Http) -> None:
        self._http = http

    def list(
        self, org_id: str, *, timeout: Optional[float] = None, max_retries: Optional[int] = None
    ) -> WebhookList:
        """``GET /v1/organizations/{orgId}/webhooks``: ``available``, ``limits``, endpoints."""
        return cast(
            WebhookList,
            self._http.request(
                OPERATIONS["listWebhooks"],
                {"orgId": org_id},
                timeout=timeout,
                max_retries=max_retries,
            ),
        )

    def create(
        self,
        org_id: str,
        webhook: WebhookCreate,
        *,
        idempotency_key: Optional[str] = None,
        timeout: Optional[float] = None,
        max_retries: Optional[int] = None,
    ) -> WebhookCreated:
        """``POST /v1/organizations/{orgId}/webhooks``. The answer holds the signing secret, this
        once. With the ``Idempotency-Key`` a retry adds no second endpoint; its answer has
        ``secret: None``, and :meth:`rotate_secret` gets a secret you can read."""
        return cast(
            WebhookCreated,
            self._http.request(
                OPERATIONS["createWebhook"],
                {"orgId": org_id},
                body=webhook,
                idempotency_key=idempotency_key,
                timeout=timeout,
                max_retries=max_retries,
            ),
        )

    def get(
        self,
        webhook_id: str,
        *,
        timeout: Optional[float] = None,
        max_retries: Optional[int] = None,
    ) -> Webhook:
        """``GET /v1/webhooks/{webhookId}``. Never the secret."""
        return cast(
            Webhook,
            self._http.request(
                OPERATIONS["getWebhook"],
                {"webhookId": webhook_id},
                timeout=timeout,
                max_retries=max_retries,
            ),
        )

    def update(
        self,
        webhook_id: str,
        changes: WebhookUpdate,
        *,
        timeout: Optional[float] = None,
        max_retries: Optional[int] = None,
    ) -> Webhook:
        """``PATCH /v1/webhooks/{webhookId}``: ``url``, ``eventTypes``, ``description``,
        ``enabled``."""
        return cast(
            Webhook,
            self._http.request(
                OPERATIONS["updateWebhook"],
                {"webhookId": webhook_id},
                body=changes,
                timeout=timeout,
                max_retries=max_retries,
            ),
        )

    def delete(
        self,
        webhook_id: str,
        *,
        timeout: Optional[float] = None,
        max_retries: Optional[int] = None,
    ) -> None:
        """``DELETE /v1/webhooks/{webhookId}``, with its deliveries. Not retried without an
        answer."""
        self._http.request(
            OPERATIONS["deleteWebhook"],
            {"webhookId": webhook_id},
            timeout=timeout,
            max_retries=max_retries,
        )

    def rotate_secret(
        self,
        webhook_id: str,
        *,
        timeout: Optional[float] = None,
        max_retries: Optional[int] = None,
    ) -> WebhookWithSecret:
        """``POST /v1/webhooks/{webhookId}/rotate-secret``: a new secret, in this answer only;
        the old one signs too for 24 hours. Not retried without an answer: a second rotation
        would drop the secret your receiver still uses."""
        return cast(
            WebhookWithSecret,
            self._http.request(
                OPERATIONS["rotateWebhookSecret"],
                {"webhookId": webhook_id},
                timeout=timeout,
                max_retries=max_retries,
            ),
        )

    def test(
        self,
        webhook_id: str,
        *,
        timeout: Optional[float] = None,
        max_retries: Optional[int] = None,
    ) -> WebhookTestResult:
        """``POST /v1/webhooks/{webhookId}/test``: sends ``webhook.test`` now, waits up to 10 s."""
        return cast(
            WebhookTestResult,
            self._http.request(
                OPERATIONS["testWebhook"],
                {"webhookId": webhook_id},
                timeout=timeout,
                max_retries=max_retries,
            ),
        )

    def list_deliveries(
        self,
        webhook_id: str,
        *,
        limit: Optional[int] = None,
        cursor: Optional[str] = None,
        timeout: Optional[float] = None,
        max_retries: Optional[int] = None,
    ) -> WebhookDeliveryPage:
        """``GET /v1/webhooks/{webhookId}/deliveries``: one page, newest first, kept 30 days."""
        return cast(
            WebhookDeliveryPage,
            self._http.request(
                OPERATIONS["listWebhookDeliveries"],
                {"webhookId": webhook_id},
                query={"limit": limit, "cursor": cursor},
                timeout=timeout,
                max_retries=max_retries,
            ),
        )

    def retry_delivery(
        self,
        delivery_id: str,
        *,
        timeout: Optional[float] = None,
        max_retries: Optional[int] = None,
    ) -> WebhookDelivery:
        """``POST /v1/webhook-deliveries/{deliveryId}/retry``: a failed delivery, attempted
        again now."""
        return cast(
            WebhookDelivery,
            self._http.request(
                OPERATIONS["retryWebhookDelivery"],
                {"deliveryId": delivery_id},
                timeout=timeout,
                max_retries=max_retries,
            ),
        )


class Plan:
    """The workspace's plan. Every API key of the workspace may read it, whatever its scopes."""

    def __init__(self, http: Http) -> None:
        self._http = http

    def get(
        self, org_id: str, *, timeout: Optional[float] = None, max_retries: Optional[int] = None
    ) -> WorkspacePlan:
        """``GET /v1/organizations/{orgId}/plan``: the plan, its limits and this month's use."""
        return cast(
            WorkspacePlan,
            self._http.request(
                OPERATIONS["getWorkspacePlan"],
                {"orgId": org_id},
                timeout=timeout,
                max_retries=max_retries,
            ),
        )
