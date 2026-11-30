"""The shapes of the management API's requests and answers, as ``docs/api/openapi.yaml`` of the
Strybok API describes them, as ``TypedDict``. Keys are the API's own field names (camelCase): what
you pass is what is sent. Answers contain every key listed for them (``None`` when there is no
value); requests take only the keys you set.

Timestamps are UTC ISO-8601 strings with milliseconds, for example ``2026-11-30T10:15:30.120Z``.
"""

from typing import Any, Dict, List, Literal, Optional, TypedDict

# ---------------------------------------------------------------------------
# Shared pieces
# ---------------------------------------------------------------------------


class ApiErrorObject(TypedDict):
    """The error object of an API answer: ``{"error": {code, message, details}}``."""

    code: str
    message: str
    details: Dict[str, Any]


class GeoFallbackUrls(TypedDict, total=False):
    """Destinations by platform, used when a link opens in a browser. In a request, ``None``
    drops a platform."""

    ios: Optional[str]
    android: Optional[str]
    desktop: Optional[str]


#: ISO 3166-1 alpha-2 country code (upper case in answers) -> destinations by platform. The
#: whole map is replaced on update.
GeoFallbacks = Dict[str, GeoFallbackUrls]

RoutingDeviceType = Literal["phone", "tablet", "desktop"]
RoutingOperatingSystem = Literal[
    "ios", "ipados", "android", "windows", "macos", "linux", "chromeos"
]


class IosVersionRange(TypedDict, total=False):
    """``atLeast`` <= version < ``below``, as ``major.minor``."""

    atLeast: Optional[str]
    below: Optional[str]


class _RoutingRuleUrl(TypedDict):
    url: str


class RoutingRule(_RoutingRuleUrl, total=False):
    """Where a visitor goes when every condition of the rule holds. Answers leave unset
    conditions out; in a request ``None`` and ``[]`` mean no condition."""

    deviceTypes: Optional[List[RoutingDeviceType]]
    operatingSystems: Optional[List[RoutingOperatingSystem]]
    iosVersion: Optional[IosVersionRange]
    languages: Optional[List[str]]
    countries: Optional[List[str]]


class Campaign(TypedDict, total=False):
    """Campaign values (``utm_*``): 1-64 characters of ``A-Z a-z 0-9 . _ ~ -``."""

    source: Optional[str]
    medium: Optional[str]
    campaign: Optional[str]
    term: Optional[str]
    content: Optional[str]


# ---------------------------------------------------------------------------
# Identity
# ---------------------------------------------------------------------------

ApiKeyScope = Literal["apps:read", "apps:write", "links:read", "links:write"]


class IdentityUser(TypedDict):
    id: str


class IdentityApiKey(TypedDict):
    id: str
    scopes: List[ApiKeyScope]


class IdentityOrganization(TypedDict):
    id: str
    name: str
    #: An API key reaches exactly one workspace, with the role ``api_key``.
    role: Literal["owner", "admin", "member", "viewer", "api_key"]


class _Identity(TypedDict):
    user: Optional[IdentityUser]
    apiKey: Optional[IdentityApiKey]
    organizations: List[IdentityOrganization]


class Identity(_Identity, total=False):
    """``GET /v1/me``: who the credentials belong to and the workspaces they reach."""

    #: Present, and True, only for Strybok's operators.
    operator: bool


# ---------------------------------------------------------------------------
# Applications
# ---------------------------------------------------------------------------

ClientAttestationMode = Literal["off", "preferred", "required"]


class WebBanner(TypedDict, total=False):
    """The "open in the app" banner for the owner's own website. Answers have every key; a
    request replaces it as a whole (keys left out take their defaults)."""

    enabled: bool
    title: Optional[str]
    subtitle: Optional[str]
    buttonText: str
    iconUrl: Optional[str]
    defaultLinkSlug: Optional[str]
    platforms: List[Literal["ios", "android"]]
    position: Literal["top", "bottom"]
    dismissDays: int
    campaign: Campaign


class QrStyle(TypedDict, total=False):
    """The default style of the application's QR codes. Answers have every key; a request
    replaces it as a whole."""

    foreground: str
    background: str
    modules: Literal["square", "rounded", "dots"]
    finders: Literal["square", "rounded"]
    logo: Optional[str]
    logoSize: int


class ParameterLinks(TypedDict, total=False):
    """Links without an API call: path links and Firebase long links (both off by default).
    Answers have every key; a request replaces it as a whole, so ``{}`` switches all off."""

    paths: bool
    firebase: bool
    routePatterns: List[str]
    payloadKeys: List[str]
    # Webhooks name these links by SHA-256 hashes of the route and payload values.
    secretRoutes: bool
    webUrl: Optional[str]
    # Phones without the app that go to webUrl like desktops: "ios", "android" or both.
    webOnPhones: List[Literal["ios", "android"]]
    webDomains: List[str]
    destinationPatterns: List[str]
    previewFromUrl: bool
    previewImageHosts: List[str]


class Application(TypedDict):
    """An application (``GET /v1/apps/{appId}``)."""

    id: str
    organizationId: str
    name: str
    slug: str
    hostname: str
    linkHostname: str
    alternateHostname: Optional[str]
    iosTeamId: Optional[str]
    iosBundleId: Optional[str]
    iosStoreUrl: Optional[str]
    androidPackageName: Optional[str]
    androidSha256Fingerprints: List[str]
    androidStoreUrl: Optional[str]
    defaultFallbackUrl: Optional[str]
    geoFallbacks: GeoFallbacks
    routingRules: List[RoutingRule]
    clientLinksEnabled: bool
    clientKey: Optional[str]
    clientRoutePatterns: List[str]
    clientAttestation: ClientAttestationMode
    clientAttestationAllowDevelopment: bool
    alwaysShowLanding: bool
    forwardCampaignParams: bool
    deferredLinksEnabled: bool
    iosDeferredClipboard: bool
    iosDeferredMatching: bool
    iosMatchingWindowMinutes: Literal[15, 60, 360]
    iosDeferredMatchingAvailable: bool
    banner: WebBanner
    qrStyle: QrStyle
    desktopLandingQr: bool
    iosInAppOpenButton: bool
    parameterLinks: ParameterLinks
    status: Literal["active", "disabled"]
    createdAt: str
    updatedAt: str


class _ApplicationName(TypedDict):
    name: str


class _ApplicationFields(TypedDict, total=False):
    iosTeamId: Optional[str]
    iosBundleId: Optional[str]
    iosStoreUrl: Optional[str]
    androidPackageName: Optional[str]
    androidSha256Fingerprints: List[str]
    androidStoreUrl: Optional[str]
    defaultFallbackUrl: Optional[str]
    geoFallbacks: GeoFallbacks
    routingRules: List[RoutingRule]


class ApplicationCreate(_ApplicationName, _ApplicationFields, total=False):
    """``POST /v1/organizations/{orgId}/apps``: ``name`` and any of the other keys."""


class ApplicationUpdate(_ApplicationFields, total=False):
    """``PATCH /v1/apps/{appId}``: at least one key. The hostname cannot change."""

    name: str
    clientLinksEnabled: bool
    clientRoutePatterns: List[str]
    clientAttestation: ClientAttestationMode
    clientAttestationAllowDevelopment: bool
    alwaysShowLanding: bool
    forwardCampaignParams: bool
    deferredLinksEnabled: bool
    iosDeferredClipboard: bool
    iosDeferredMatching: bool
    iosMatchingWindowMinutes: Literal[15, 60, 360]
    iosInAppOpenButton: bool
    banner: WebBanner
    qrStyle: QrStyle
    desktopLandingQr: bool
    parameterLinks: ParameterLinks


# ---------------------------------------------------------------------------
# Links
# ---------------------------------------------------------------------------

LinkStatus = Literal["active", "disabled"]
LinkSource = Literal["management", "client"]


class Link(TypedDict):
    """A link (``GET /v1/links/{linkId}``)."""

    id: str
    appId: str
    url: str
    slug: str
    routePath: str
    payload: Dict[str, Any]
    title: Optional[str]
    description: Optional[str]
    imageUrl: Optional[str]
    iosFallbackUrl: Optional[str]
    androidFallbackUrl: Optional[str]
    desktopFallbackUrl: Optional[str]
    geoFallbacks: GeoFallbacks
    routingRules: List[RoutingRule]
    campaign: Campaign
    tags: List[str]
    allowProbabilisticMatch: bool
    source: LinkSource
    status: LinkStatus
    expiresAt: Optional[str]
    createdAt: str
    updatedAt: str


class _LinkFields(TypedDict, total=False):
    payload: Dict[str, Any]
    title: Optional[str]
    description: Optional[str]
    imageUrl: Optional[str]
    iosFallbackUrl: Optional[str]
    androidFallbackUrl: Optional[str]
    desktopFallbackUrl: Optional[str]
    geoFallbacks: GeoFallbacks
    routingRules: List[RoutingRule]
    campaign: Campaign
    allowProbabilisticMatch: bool
    expiresAt: Optional[str]
    tags: List[str]


class _LinkRoute(TypedDict):
    routePath: str


class LinkCreate(_LinkRoute, _LinkFields, total=False):
    """``POST /v1/apps/{appId}/links``: ``routePath`` and any of the other keys. Without
    ``slug`` an 8-character slug is generated."""

    slug: str


class LinkUpdate(_LinkFields, total=False):
    """``PATCH /v1/links/{linkId}``: at least one key. The slug cannot change."""

    routePath: str
    status: LinkStatus


class _LinkBatchLinks(TypedDict):
    links: List[LinkCreate]


class LinkBatchCreate(_LinkBatchLinks, total=False):
    """``POST /v1/apps/{appId}/links/batch``: 1-20 links, each checked and created on its own."""

    onConflict: Literal["error", "skip"]


class _LinkBatchItem(TypedDict):
    index: int
    status: Literal["created", "skipped", "error"]


class LinkBatchItem(_LinkBatchItem, total=False):
    link: Link
    error: ApiErrorObject


class LinkBatchResult(TypedDict):
    results: List[LinkBatchItem]
    created: int
    skipped: int
    failed: int


class _LinkBulk(TypedDict):
    action: Literal["disable", "enable", "add_tags", "remove_tags"]
    linkIds: List[str]


class LinkBulk(_LinkBulk, total=False):
    """``POST /v1/apps/{appId}/links/bulk``: one action on up to 100 links. ``tags`` with
    ``add_tags`` and ``remove_tags`` only, and required there."""

    tags: List[str]


class _LinkBulkItem(TypedDict):
    id: str
    status: Literal["updated", "unchanged", "error"]


class LinkBulkItem(_LinkBulkItem, total=False):
    link: Link
    error: ApiErrorObject


class LinkBulkResult(TypedDict):
    results: List[LinkBulkItem]
    updated: int
    unchanged: int
    failed: int


class LinkPage(TypedDict):
    data: List[Link]
    #: Pass as ``cursor`` for the next page; ``None`` on the last one.
    nextCursor: Optional[str]


class TagCount(TypedDict):
    tag: str
    count: int


# ---------------------------------------------------------------------------
# Webhook endpoints
# ---------------------------------------------------------------------------

WebhookEventType = Literal[
    "link.created", "link.updated", "link.disabled", "link.clicked", "link.app_opened"
]


class Webhook(TypedDict):
    """A webhook endpoint. Never contains the signing secret."""

    id: str
    organizationId: str
    url: str
    description: Optional[str]
    eventTypes: List[WebhookEventType]
    enabled: bool
    status: Literal["active", "failing", "disabled"]
    disabledReason: Optional[Literal["manual", "failing"]]
    disabledAt: Optional[str]
    failingSince: Optional[str]
    lastSuccessAt: Optional[str]
    lastFailureAt: Optional[str]
    secretRotatedAt: Optional[str]
    previousSecretExpiresAt: Optional[str]
    createdAt: str
    updatedAt: str


class WebhookCreated(Webhook):
    """The answer that creates an endpoint. ``secret`` (``whsec_...``) is in the first answer
    only; it is ``None`` when a retry with the same ``Idempotency-Key`` got the first answer
    again: rotate the secret to get one."""

    secret: Optional[str]


class WebhookWithSecret(Webhook):
    """An endpoint with its new signing secret, shown in this answer only."""

    secret: str


class _WebhookCreate(TypedDict):
    url: str
    eventTypes: List[WebhookEventType]


class WebhookCreate(_WebhookCreate, total=False):
    """``POST /v1/organizations/{orgId}/webhooks``."""

    description: Optional[str]


class WebhookUpdate(TypedDict, total=False):
    """``PATCH /v1/webhooks/{webhookId}``: at least one key."""

    url: str
    eventTypes: List[WebhookEventType]
    description: Optional[str]
    enabled: bool


class WebhookLimits(TypedDict):
    perWorkspace: int
    descriptionMaxLength: int


class WebhookList(TypedDict):
    #: False when the server cannot keep signing secrets: nothing can be added then.
    available: bool
    limits: WebhookLimits
    data: List[Webhook]


class WebhookDelivery(TypedDict):
    id: str
    webhookId: str
    eventId: str
    eventType: str
    status: Literal["pending", "succeeded", "failed"]
    attempts: int
    lastStatusCode: Optional[int]
    lastError: Optional[str]
    lastDurationMs: Optional[int]
    lastAttemptAt: Optional[str]
    nextAttemptAt: Optional[str]
    createdAt: str


class WebhookDeliveryPage(TypedDict):
    data: List[WebhookDelivery]
    nextCursor: Optional[str]


class WebhookTestResult(TypedDict):
    delivered: bool
    statusCode: Optional[int]
    durationMs: Optional[int]
    error: Optional[str]
    deliveryId: str


class WebhookEvent(TypedDict):
    """An event as Strybok sends it: ``type`` (``link.created``, ``link.updated``,
    ``link.disabled``, ``link.clicked``, ``link.app_opened``, ``webhook.test``), ``timestamp`` and
    ``data``, which the API description documents per type. New types and new keys in ``data``
    may come: ignore what you do not know."""

    type: str
    timestamp: str
    data: Dict[str, Any]


# ---------------------------------------------------------------------------
# Plan
# ---------------------------------------------------------------------------

PlanId = Literal["free", "pro", "business", "enterprise"]

#: For display only; nothing is charged yet. (``from`` is a Python keyword, hence this form.)
PlanPrice = TypedDict(
    "PlanPrice",
    {
        "currency": Literal["USD"],
        "monthly": int,
        "yearly": Optional[int],
        "from": bool,
        "billedYearly": bool,
        "label": str,
    },
)


class PlanLimits(TypedDict):
    """What a plan includes; ``None`` is no limit."""

    opensPerMonth: int
    applications: Optional[int]
    customDomains: Optional[int]
    members: Optional[int]


class PlanDetails(TypedDict):
    id: PlanId
    name: str
    price: PlanPrice
    support: str
    custom: bool
    limits: PlanLimits
    since: str


PlanUsage = TypedDict(
    "PlanUsage",
    {
        "month": str,
        "from": str,
        "to": str,
        "timezone": Literal["UTC"],
        "opens": int,
        "applications": int,
        "customDomains": int,
        "members": int,
        "pendingInvitations": int,
    },
)


class PlanMonth(TypedDict):
    month: str
    opens: int
    over: bool


class NewLinks(TypedDict):
    blocked: bool
    since: Optional[str]


class PlanUpgrade(TypedDict):
    contact: str
    selfServe: bool


class WorkspacePlan(TypedDict):
    """``GET /v1/organizations/{orgId}/plan``: the plan, its limits and this month's use."""

    organizationId: str
    plan: PlanDetails
    usage: PlanUsage
    #: This month's opens against the plan: below 80 %, from 80 % up to the limit, beyond it.
    state: Literal["ok", "near", "over"]
    previousMonths: List[PlanMonth]
    #: Whether new links are paused (two full months over the opens) and since when.
    newLinks: NewLinks
    upgrade: PlanUpgrade

