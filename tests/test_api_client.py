import json

import httpx
import pytest

from api.client import JournalApiClient
from api.exceptions import AuthenticationError, RateLimitOrBlockedError


@pytest.mark.asyncio
async def test_login_sets_token_and_sends_bearer_header():
    seen_requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen_requests.append(request)
        if request.url.path.endswith("/auth/login"):
            body = json.loads(request.content.decode())
            assert body == {
                "username": "student",
                "password": "secret",
                "application_key": "appkey123",
            }
            return httpx.Response(200, json={"access_token": "tok-abc", "token_type": "bearer"})
        if request.url.path.endswith("/settings/user-info"):
            assert request.headers["Authorization"] == "Bearer tok-abc"
            return httpx.Response(200, json={"full_name": "Иван Иванов"})
        return httpx.Response(404)

    async with JournalApiClient(transport=httpx.MockTransport(handler)) as client:
        auth = await client.login("student", "secret", "appkey123")
        assert auth.access_token == "tok-abc"
        info = await client.get_user_info()
        assert info == {"full_name": "Иван Иванов"}

    assert len(seen_requests) == 2


@pytest.mark.asyncio
async def test_get_schedule_validates_date_and_passes_query_param():
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.params["date_filter"] == "2026-12-06"
        return httpx.Response(200, json=[{"subject_name": "Python"}])

    async with JournalApiClient(token="tok", transport=httpx.MockTransport(handler)) as client:
        with pytest.raises(ValueError, match="YYYY-MM-DD"):
            await client.get_schedule("06.12.2026")
        schedule = await client.get_schedule("2026-12-06")
        assert schedule == [{"subject_name": "Python"}]


@pytest.mark.asyncio
async def test_api_maps_401_and_429_to_safe_exceptions():
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/settings/user-info"):
            return httpx.Response(401, json={"error": "unauthorized"})
        return httpx.Response(429, json={"error": "too many requests"})

    async with JournalApiClient(token="expired", transport=httpx.MockTransport(handler)) as client:
        with pytest.raises(AuthenticationError):
            await client.get_user_info()
        with pytest.raises(RateLimitOrBlockedError):
            await client.get_rating_group()


@pytest.mark.asyncio
async def test_get_homeworks_list_supports_list_and_dict_payloads():
    def handler(request: httpx.Request) -> httpx.Response:
        page = request.url.params.get("page")
        assert request.headers["Authorization"] == "Bearer tok"
        if page == "1":
            return httpx.Response(200, json=[{"id": 10, "theme": "HW 1"}])
        return httpx.Response(200, json={"homework_list": [{"id": 11, "theme": "HW 2"}]})

    async with JournalApiClient(token="tok", transport=httpx.MockTransport(handler)) as client:
        p1 = await client.get_homeworks_list(page=1)
        p2 = await client.get_homeworks_list(page=2)
        assert p1 == [{"id": 10, "theme": "HW 1"}]
        assert p2 == [{"id": 11, "theme": "HW 2"}]
