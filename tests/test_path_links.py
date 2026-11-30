import urllib.parse
from typing import Any, Dict

import pytest

from strybok import StrybokPathLinkError, build_path_link

APP: Dict[str, Any] = {
    "linkHostname": "go.example.com",
    "parameterLinks": {
        "paths": True,
        "firebase": False,
        # Patterns are written as URL paths: /café/* is /caf%C3%A9/*.
        "routePatterns": ["/product/*", "/docs/**", "/", "/caf%C3%A9/*"],
        "payloadKeys": ["id", "ref", "link"],
    },
}


def with_settings(**settings: Any) -> Dict[str, Any]:
    return {**APP, "parameterLinks": {**APP["parameterLinks"], **settings}}


def reason(route_path: str, app: Dict[str, Any] = APP, **options: Any) -> str:
    with pytest.raises(StrybokPathLinkError) as raised:
        build_path_link(app, route_path, **options)
    return raised.value.reason


# The Node.js SDK's tests expect the same URLs for the same input.


def test_writes_the_route_the_payload_in_key_order_then_the_campaign() -> None:
    assert (
        build_path_link(
            APP,
            "/product/42",
            payload={"ref": "mail", "id": 7},
            campaign={"campaign": "spring", "source": "newsletter"},
        )
        == "https://go.example.com/product/42?id=7&ref=mail&utm_source=newsletter&utm_campaign=spring"
    )


def test_writes_just_the_route_without_values() -> None:
    assert build_path_link(APP, "/docs/a/b") == "https://go.example.com/docs/a/b"
    assert build_path_link(APP, "/") == "https://go.example.com/"


def test_encodes_values_as_urlsearchparams_and_routes_as_a_url_parser() -> None:
    assert build_path_link(
        APP, "/café/crème brûlée", payload={"id": "a b&c=d~e!f'(g)*h", "ref": "Київ"}
    ) == (
        "https://go.example.com/caf%C3%A9/cr%C3%A8me%20br%C3%BBl%C3%A9e"
        "?id=a+b%26c%3Dd%7Ee%21f%27%28g%29*h&ref=%D0%9A%D0%B8%D1%97%D0%B2"
    )
    url = urllib.parse.urlsplit(build_path_link(APP, "/product/a b", payload={"id": "x y"}))
    assert url.path == "/product/a%20b"
    assert urllib.parse.parse_qs(url.query) == {"id": ["x y"]}


def test_keeps_percent_escapes_and_writes_booleans_as_text() -> None:
    assert (
        build_path_link(APP, "/product/caf%C3%A9", payload={"id": True, "ref": False})
        == "https://go.example.com/product/caf%C3%A9?id=true&ref=false"
    )


def test_uses_another_host_of_the_application_when_told() -> None:
    assert (
        build_path_link(APP, "/product/1", host="acme-x7k2p9--alt.strybok.link")
        == "https://acme-x7k2p9--alt.strybok.link/product/1"
    )


@pytest.mark.parametrize(
    "route_path",
    [
        "product/1",
        "/product/1?id=2",
        "/product/1#top",
        "/product\\1",
        "/product//1",
        "/product/../admin",
        "/product/%2e%2E",
        "/product/50%",
        "/product/\ud800",
        "/product/" + "x" * 510,
    ],
)
def test_refuses_routes_that_are_not_paths(route_path: str) -> None:
    assert reason(route_path) == "invalid_route"


def test_refuses_what_the_link_host_would_not_open_as_meant() -> None:
    assert reason("/product/1", with_settings(paths=False)) == "off"
    assert reason("/product/1", host="https://go.example.com") == "invalid_host"
    assert reason("/product/1", host="GO.example.com") == "invalid_host"
    assert reason("/.well-known/apple-app-site-association") == "reserved_path"
    assert reason("/favicon.ico") == "reserved_path"
    assert reason("/product/1/2") == "route_not_allowed"
    assert reason("/product/") == "route_not_allowed"
    assert reason("/docs") == "route_not_allowed"
    assert reason("/product/1", payload={"utm_source": "x"}) == "payload_key_not_allowed"
    assert reason("/product/1", payload={"id": ""}) == "invalid_payload_value"
    assert reason("/product/1", payload={"id": "a\nb"}) == "invalid_payload_value"
    assert reason("/product/1", payload={"id": "x" * 257}) == "invalid_payload_value"
    assert reason("/product/1", payload={"id": {}}) == "invalid_payload_value"
    assert reason("/product/1", payload={"id": "\ud800"}) == "invalid_payload_value"
    many = with_settings(payloadKeys=[f"k{i}" for i in range(20)])
    big = {f"k{i}": "x" * 200 for i in range(20)}
    assert reason("/product/1", many, payload=big) == "payload_too_large"
    assert reason("/product/1", campaign={"source": "news letter"}) == "invalid_campaign_value"
    assert reason("/", with_settings(firebase=True), payload={"link": "x"}) == (
        "looks_like_firebase_link"
    )
    assert build_path_link(APP, "/", payload={"link": "x"}) == "https://go.example.com/?link=x"
    long_values = {"id": "é" * 256, "ref": "é" * 256, "link": "é" * 256}
    wide = with_settings(routePatterns=["/**"])
    assert reason("/" + "a" * 400, wide, payload=long_values) == "too_long"


def test_counts_characters_as_the_link_host_does() -> None:
    # 128 emoji are 256 UTF-16 code units, the most a payload value may have.
    assert build_path_link(APP, "/product/1", payload={"id": "😀" * 128})
    assert reason("/product/1", payload={"id": "😀" * 129}) == "invalid_payload_value"
