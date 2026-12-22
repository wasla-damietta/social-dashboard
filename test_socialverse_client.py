"""اختبارات عميل الباك اند: تعمل بلا شبكة ولا باك اند حقيقي."""
import json

import httpx
import pytest

from socialverse_client import SocialVerseClient, SocialVerseError


def client_with(handler, **kwargs):
    return SocialVerseClient(
        "http://backend.test", transport=httpx.MockTransport(handler), **kwargs
    )


def test_health_and_plugins_are_read():
    def handler(request):
        assert request.url.path in ("/health", "/api/v1/plugins")
        if request.url.path == "/health":
            return httpx.Response(200, json={"status": "ok", "plugins": 1})
        return httpx.Response(
            200,
            json={"plugins": [{"id": "telegram", "name": "Telegram", "enabled": False}]},
        )

    api = client_with(handler)
    assert api.health()["status"] == "ok"
    assert api.plugins()["plugins"][0]["id"] == "telegram"


def test_connect_sends_the_fields():
    seen = {}

    def handler(request):
        seen["body"] = json.loads(request.content)
        return httpx.Response(200, json={"id": "acc-1", "display_name": "@bot"})

    api = client_with(handler)
    api.connect("telegram", {"bot_token": "t", "chat_id": "@c"})
    assert seen["body"] == {"fields": {"bot_token": "t", "chat_id": "@c"}}


def test_publish_creates_then_publishes():
    paths = []

    def handler(request):
        paths.append(request.url.path)
        if request.url.path == "/api/v1/posts":
            return httpx.Response(201, json={"id": "p1", "status": "draft", "targets": []})
        return httpx.Response(
            200,
            json={"post": {"id": "p1", "status": "published", "targets": []}, "results": []},
        )

    api = client_with(handler)
    post = api.create_post("hello", ["acc-1"])
    api.publish(post["id"])
    assert paths == ["/api/v1/posts", "/api/v1/posts/p1/publish"]


def test_api_key_is_sent_only_when_set():
    seen = []

    def handler(request):
        seen.append(request.headers.get("x-api-key"))
        return httpx.Response(200, json={})

    client_with(handler).health()
    client_with(handler, api_key="k").health()
    assert seen == [None, "k"]


def test_backend_error_becomes_a_readable_message():
    def handler(request):
        return httpx.Response(
            400,
            json={"detail": {"code": "invalid_credentials", "message": "Unauthorized"}},
        )

    with pytest.raises(SocialVerseError) as error:
        client_with(handler).connect("telegram", {"bot_token": "x", "chat_id": "y"})
    assert error.value.message == "Unauthorized"
    assert error.value.code == "invalid_credentials"


def test_unauthorized_is_explained():
    with pytest.raises(SocialVerseError) as error:
        client_with(lambda request: httpx.Response(401, json={})).plugins()
    assert error.value.code == "unauthorized"


def test_offline_backend_is_explained():
    def handler(request):
        raise httpx.ConnectError("boom", request=request)

    with pytest.raises(SocialVerseError) as error:
        client_with(handler).health()
    assert error.value.code == "offline"
    assert "http://backend.test" in error.value.message


def test_validation_error_is_explained():
    def handler(request):
        return httpx.Response(422, json={"detail": [{"msg": "body must not be blank"}]})

    with pytest.raises(SocialVerseError) as error:
        client_with(handler).create_post("", [])
    assert error.value.message == "body must not be blank"
