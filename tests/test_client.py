import pathlib
import re
from typing import Any, Callable, Dict, List, Optional

import pytest

from helpers import API_KEY, BASE_URL, FakeApi, answer, make_client
from strybok import OPERATIONS, Strybok, __version__

LINK = {"id": "link_1", "appId": "app_1", "slug": "abc", "status": "active"}

#: Every method of the client, the operation it must call and the path it must build.
CALLS: List[Dict[str, Any]] = [
    {"name": "me", "op": "getMe", "path": "/v1/me", "call": lambda s: s.me()},
    {
        "name": "apps.list",
        "op": "listApps",
        "path": "/v1/organizations/org_1/apps",
        "call": lambda s: s.apps.list("org_1"),
        "answer": {"data": []},
    },
    {"name": "apps.get", "op": "getApp", "path": "/v1/apps/app_1", "call": lambda s: s.apps.get("app_1")},
    {
        "name": "apps.create",
        "op": "createApp",
        "path": "/v1/organizations/org_1/apps",
        "call": lambda s: s.apps.create("org_1", {"name": "Shop"}),
        "body": {"name": "Shop"},
    },
    {
        "name": "apps.update",
        "op": "updateApp",
        "path": "/v1/apps/app_1",
        "call": lambda s: s.apps.update("app_1", {"alwaysShowLanding": True}),
        "body": {"alwaysShowLanding": True},
    },
    {
        "name": "links.create",
        "op": "createLink",
        "path": "/v1/apps/app_1/links",
        "call": lambda s: s.links.create("app_1", {"routePath": "/product/42", "tags": ["spring"]}),
        "body": {"routePath": "/product/42", "tags": ["spring"]},
    },
    {
        "name": "links.create_batch",
        "op": "createLinkBatch",
        "path": "/v1/apps/app_1/links/batch",
        "call": lambda s: s.links.create_batch(
            "app_1", {"links": [{"routePath": "/a"}], "onConflict": "skip"}
        ),
        "body": {"links": [{"routePath": "/a"}], "onConflict": "skip"},
    },
    {"name": "links.get", "op": "getLink", "path": "/v1/links/link_1", "call": lambda s: s.links.get("link_1")},
    {
        "name": "links.list",
        "op": "listLinks",
        "path": "/v1/apps/app_1/links",
        "call": lambda s: s.links.list("app_1"),
        "answer": {"data": [], "nextCursor": None},
    },
    {
        "name": "links.update",
        "op": "updateLink",
        "path": "/v1/links/link_1",
        "call": lambda s: s.links.update("link_1", {"title": "Spring"}),
        "body": {"title": "Spring"},
    },
    {
        "name": "links.disable",
        "op": "disableLink",
        "path": "/v1/links/link_1",
        "call": lambda s: s.links.disable("link_1"),
    },
    {
        "name": "links.enable",
        "op": "updateLink",
        "path": "/v1/links/link_1",
        "call": lambda s: s.links.enable("link_1"),
        "body": {"status": "active"},
    },
    {
        "name": "links.bulk",
        "op": "bulkUpdateLinks",
        "path": "/v1/apps/app_1/links/bulk",
        "call": lambda s: s.links.bulk(
            "app_1", {"action": "add_tags", "linkIds": ["link_1"], "tags": ["x"]}
        ),
        "body": {"action": "add_tags", "linkIds": ["link_1"], "tags": ["x"]},
    },
    {
        "name": "tags.list",
        "op": "listTags",
        "path": "/v1/apps/app_1/tags",
        "call": lambda s: s.tags.list("app_1"),
        "answer": {"data": []},
    },
    {
        "name": "plan.get",
        "op": "getWorkspacePlan",
        "path": "/v1/organizations/org_1/plan",
        "call": lambda s: s.plan.get("org_1"),
    },
    {
        "name": "webhooks.list",
        "op": "listWebhooks",
        "path": "/v1/organizations/org_1/webhooks",
        "call": lambda s: s.webhooks.list("org_1"),
    },
    {
        "name": "webhooks.create",
        "op": "createWebhook",
        "path": "/v1/organizations/org_1/webhooks",
        "call": lambda s: s.webhooks.create(
            "org_1", {"url": "https://example.com/hook", "eventTypes": ["link.created"]}
        ),
        "body": {"url": "https://example.com/hook", "eventTypes": ["link.created"]},
    },
    {
        "name": "webhooks.get",
        "op": "getWebhook",
        "path": "/v1/webhooks/whk_1",
        "call": lambda s: s.webhooks.get("whk_1"),
    },
    {
        "name": "webhooks.update",
        "op": "updateWebhook",
        "path": "/v1/webhooks/whk_1",
        "call": lambda s: s.webhooks.update("whk_1", {"enabled": False}),
        "body": {"enabled": False},
    },
    {
        "name": "webhooks.delete",
        "op": "deleteWebhook",
        "path": "/v1/webhooks/whk_1",
        "call": lambda s: s.webhooks.delete("whk_1"),
        "status": 204,
    },
    {
        "name": "webhooks.rotate_secret",
        "op": "rotateWebhookSecret",
        "path": "/v1/webhooks/whk_1/rotate-secret",
        "call": lambda s: s.webhooks.rotate_secret("whk_1"),
    },
    {
        "name": "webhooks.test",
        "op": "testWebhook",
        "path": "/v1/webhooks/whk_1/test",
        "call": lambda s: s.webhooks.test("whk_1"),
    },
    {
        "name": "webhooks.list_deliveries",
        "op": "listWebhookDeliveries",
        "path": "/v1/webhooks/whk_1/deliveries",
        "call": lambda s: s.webhooks.list_deliveries("whk_1"),
        "answer": {"data": [], "nextCursor": None},
    },
    {
        "name": "webhooks.retry_delivery",
        "op": "retryWebhookDelivery",
        "path": "/v1/webhook-deliveries/whd_1/retry",
        "call": lambda s: s.webhooks.retry_delivery("whd_1"),
    },
]


@pytest.mark.parametrize("case", CALLS, ids=[case["name"] for case in CALLS])
def test_every_method_calls_its_operation(case: Dict[str, Any]) -> None:
    status = case.get("status", 200)
    api = FakeApi(answer(None if status == 204 else case.get("answer", {"id": "x"}), status))
    call: Callable[[Strybok], Any] = case["call"]
    call(make_client(api))
    assert len(api.requests) == 1
    request = api.requests[0]
    assert request.method == OPERATIONS[case["op"]].method
    assert api.paths() == [case["path"]]
    assert api.bodies() == [case.get("body")]
    expected_type: Optional[str] = None if case.get("body") is None else "application/json"
    assert request.headers.get("Content-Type") == expected_type


def test_every_operation_of_the_table_is_used() -> None:
    assert sorted({case["op"] for case in CALLS}) == sorted(OPERATIONS)


def test_sends_the_credentials_json_and_the_sdk_version() -> None:
    api = FakeApi(answer({"id": "app_1"}))
    make_client(api).apps.get("app_1")
    assert api.requests[0].headers == {
        "Accept": "application/json",
        "Authorization": f"Bearer {API_KEY}",
        "User-Agent": f"strybok-python/{__version__}",
    }


def test_sends_an_access_token_instead_of_an_api_key() -> None:
    api = FakeApi(answer({"available": True, "limits": {}, "data": []}))
    make_client(api, access_token="eyJhbGciOi.token").webhooks.list("org_1")
    assert api.requests[0].headers["Authorization"] == "Bearer eyJhbGciOi.token"


def test_unwraps_the_lists_of_apps_and_tags() -> None:
    api = FakeApi(
        answer({"data": [{"id": "app_1"}]}), answer({"data": [{"tag": "spring", "count": 2}]})
    )
    client = make_client(api)
    assert client.apps.list("org_1") == [{"id": "app_1"}]
    assert client.tags.list("app_1") == [{"tag": "spring", "count": 2}]


def test_returns_the_json_and_nothing_for_a_204() -> None:
    api = FakeApi(answer(LINK, 201), answer(None, 204))
    client = make_client(api)
    assert client.links.create("app_1", {"routePath": "/a"}) == LINK
    assert client.webhooks.delete("whk_1") is None  # type: ignore[func-returns-value]


def test_sends_utf8_json() -> None:
    api = FakeApi(answer(LINK, 201))
    make_client(api).links.create("app_1", {"routePath": "/a", "title": "Київ"})
    body = api.requests[0].body
    assert body == '{"routePath":"/a","title":"Київ"}'.encode("utf-8")


def test_percent_encodes_ids_so_an_id_cannot_change_the_path() -> None:
    api = FakeApi(answer(LINK))
    make_client(api).links.get("link_1/../../v1/me?x=1")
    assert api.requests[0].url == f"{BASE_URL}/v1/links/link_1%2F..%2F..%2Fv1%2Fme%3Fx%3D1"


def test_refuses_an_empty_id_before_sending() -> None:
    api = FakeApi()
    client = make_client(api)
    with pytest.raises(TypeError, match="link_id must be a non-empty string"):
        client.links.get("")
    with pytest.raises(TypeError, match="org_id must be a non-empty string"):
        client.apps.list(None)  # type: ignore[arg-type]
    assert api.requests == []


def test_carries_the_link_filters_a_tag_per_value_and_spaces_as_20() -> None:
    api = FakeApi(answer({"data": [], "nextCursor": None}))
    make_client(api).links.list(
        "app_1",
        limit=50,
        q="red shoes",
        tag=["Black Friday", "spring"],
        status="active",
        source="management",
    )
    assert api.requests[0].url == (
        f"{BASE_URL}/v1/apps/app_1/links?limit=50&source=management&q=red%20shoes"
        "&tag=Black%20Friday&tag=spring&status=active"
    )


def test_keeps_a_path_prefix_of_the_base_url_and_drops_its_trailing_slash() -> None:
    api = FakeApi(answer({"id": "app_1"}))
    make_client(api, base_url="http://localhost:8791/api/").apps.get("app_1")
    assert api.requests[0].url == "http://localhost:8791/api/v1/apps/app_1"


def test_uses_api_strybok_com_unless_told_otherwise() -> None:
    api = FakeApi(answer({"id": "app_1"}))
    Strybok(api_key=API_KEY, transport=api).apps.get("app_1")
    assert api.requests[0].url == "https://api.strybok.com/v1/apps/app_1"


def test_list_all_follows_next_cursor_with_the_same_filters() -> None:
    api = FakeApi(
        answer({"data": [{"id": "link_1"}, {"id": "link_2"}], "nextCursor": "c1"}),
        answer({"data": [{"id": "link_3"}], "nextCursor": None}),
    )
    ids = [link["id"] for link in make_client(api).links.list_all("app_1", tag="spring")]
    assert ids == ["link_1", "link_2", "link_3"]
    assert api.queries() == [
        [("limit", "100"), ("tag", "spring")],
        [("limit", "100"), ("cursor", "c1"), ("tag", "spring")],
    ]


def test_list_all_stops_when_the_caller_stops() -> None:
    api = FakeApi(answer({"data": [{"id": "link_1"}, {"id": "link_2"}], "nextCursor": "c1"}))
    for link in make_client(api).links.list_all("app_1", limit=2):
        assert link["id"] == "link_1"
        break
    assert len(api.requests) == 1


@pytest.mark.parametrize(
    "options,error,message",
    [
        ({}, TypeError, "exactly one of api_key and access_token"),
        ({"api_key": API_KEY, "access_token": "t"}, TypeError, "exactly one of"),
        ({"api_key": ""}, ValueError, "api_key must be a non-empty string without spaces"),
        ({"api_key": "lb_x y"}, ValueError, "api_key must be"),
        ({"api_key": API_KEY + "\n"}, ValueError, "api_key must be"),
        ({"api_key": API_KEY, "base_url": "api.strybok.com"}, ValueError, "base_url must be"),
        ({"api_key": API_KEY, "base_url": "https://a.b/?x=1"}, ValueError, "base_url must be"),
        ({"api_key": API_KEY, "transport": "urllib"}, TypeError, "transport must be callable"),
        ({"api_key": API_KEY, "timeout": 0}, ValueError, "timeout"),
        ({"api_key": API_KEY, "timeout": float("nan")}, ValueError, "timeout"),
        ({"api_key": API_KEY, "max_retries": -1}, ValueError, "max_retries"),
        ({"api_key": API_KEY, "max_retries": 1.5}, ValueError, "max_retries"),
        ({"api_key": API_KEY, "max_retry_after": -1}, ValueError, "max_retry_after"),
    ],
)
def test_refuses_bad_options(options: Dict[str, Any], error: type, message: str) -> None:
    with pytest.raises(error, match=re.escape(message)) as raised:
        Strybok(**options)
    assert API_KEY not in str(raised.value)


def test_version_matches_the_changelog() -> None:
    changelog = pathlib.Path(__file__).resolve().parent.parent / "CHANGELOG.md"
    first = changelog.read_text(encoding="utf-8").splitlines()[0]
    assert first.startswith(f"## {__version__}")
    assert re.fullmatch(r"\d+\.\d+\.\d+", __version__)


def test_the_operations_table_matches_its_text_form() -> None:
    """The monorepo's contract test reads ``_operations.py`` as text, one operation a line."""
    source = (
        pathlib.Path(__file__).resolve().parent.parent / "src" / "strybok" / "_operations.py"
    ).read_text(encoding="utf-8")
    lines = re.findall(r'^    "(\w+)": Operation\("(\w+)", "([^"]+)", "(\w+)"\),$', source, re.M)
    assert len(lines) == len(OPERATIONS)
    assert {name: (method, path, retry) for name, method, path, retry in lines} == {
        name: tuple(operation) for name, operation in OPERATIONS.items()
    }
