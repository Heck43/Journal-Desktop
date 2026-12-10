"""Unified async httpx client for msapi.top-academy.ru/api/v2."""

from __future__ import annotations

import mimetypes
import re
from datetime import datetime
from pathlib import Path
from typing import Any, Self

import httpx
from pydantic import ValidationError

from api import endpoints
from api.exceptions import (
    AuthenticationError,
    JournalApiError,
    RateLimitOrBlockedError,
    ValidationResponseError,
)
from api.schemas import AuthResponse
from core.config import settings


class JournalApiClient:
    """Async API client using a single Bearer access_token across all endpoints."""

    def __init__(
        self,
        token: str | None = None,
        *,
        base_url: str | None = None,
        timeout: float | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._token = token.strip() if token else None
        self._base_url = (base_url or settings.api_base_url).rstrip("/")
        self._timeout = timeout if timeout is not None else settings.request_timeout_seconds
        self._transport = transport
        self._client: httpx.AsyncClient | None = None

    @property
    def token(self) -> str | None:
        return self._token

    def set_token(self, token: str | None) -> None:
        self._token = token.strip() if token else None

    def _default_headers(self, *, include_auth: bool = True, json_content: bool = True) -> dict[str, str]:
        headers = {
            "User-Agent": settings.user_agent,
            "Accept": "application/json",
            "Origin": settings.origin_url,
            "Referer": settings.referer_url,
        }
        if json_content:
            headers["Content-Type"] = "application/json"
        if include_auth and self._token:
            headers["Authorization"] = f"Bearer {self._token}"
        return headers

    async def __aenter__(self) -> Self:
        self._client = httpx.AsyncClient(
            base_url=self._base_url,
            timeout=self._timeout,
            transport=self._transport,
        )
        return self

    async def __aexit__(self, exc_type: object, exc: object, tb: object) -> None:
        await aclose_result(self._client)
        self._client = None

    def _ensure_client(self) -> httpx.AsyncClient:
        if self._client is None:
            self._client = httpx.AsyncClient(
                base_url=self._base_url,
                timeout=self._timeout,
                transport=self._transport,
            )
        return self._client

    async def aclose(self) -> None:
        await aclose_result(self._client)
        self._client = None

    def _raise_for_status(self, response: httpx.Response) -> None:
        if response.status_code == 401:
            raise AuthenticationError("Сессия истекла или токен отклонён (401 Unauthorized).")
        if response.status_code in (403, 429):
            raise RateLimitOrBlockedError(
                f"TOP Journal ограничил запрос (HTTP {response.status_code})."
            )
        if response.is_error:
            raise JournalApiError(f"Ошибка API TOP Journal (HTTP {response.status_code}).")

    async def _request_json(
        self,
        method: str,
        path: str,
        *,
        include_auth: bool = True,
        params: dict[str, Any] | None = None,
        json_body: dict[str, Any] | None = None,
    ) -> Any:
        if include_auth and not self._token:
            raise AuthenticationError("Отсутствует access_token. Выполните вход в аккаунт.")
        client = self._ensure_client()
        try:
            response = await client.request(
                method,
                path,
                headers=self._default_headers(include_auth=include_auth, json_content=True),
                params=params,
                json=json_body,
            )
        except httpx.HTTPError as exc:
            raise JournalApiError("Сетевая ошибка при обращении к TOP Journal API.") from exc

        self._raise_for_status(response)
        try:
            return response.json()
        except (ValueError, TypeError) as exc:
            raise ValidationResponseError("TOP Journal вернул некорректный JSON.") from exc

    async def fetch_application_key(self) -> str:
        """Extract application_key from the public frontend bundle."""
        client = self._ensure_client()
        try:
            page = await client.get(settings.origin_url, timeout=15.0)
            self._raise_for_status(page)
            scripts = re.findall(
                r'<script[^>]+src=["\']([^"\']*app\.[^"\']+\.js)["\']',
                page.text,
            )
            if not scripts:
                raise JournalApiError("Не найден скрипт приложения на journal.top-academy.ru.")
            app_js_url = (
                scripts[0]
                if scripts[0].startswith("http")
                else f"{settings.origin_url.rstrip('/')}/{scripts[0].lstrip('/')}"
            )
            bundle = await client.get(app_js_url, timeout=20.0)
            self._raise_for_status(bundle)
            match = re.search(r'AuthModel\("([a-fA-F0-9]{32,128})"\)', bundle.text)
            if not match:
                raise JournalApiError("Не удалось извлечь application_key из фронтенда.")
            return match.group(1)
        except JournalApiError:
            raise
        except httpx.HTTPError as exc:
            raise JournalApiError("Не удалось загрузить application_key.") from exc

    async def login(
        self,
        username: str,
        password: str,
        application_key: str,
    ) -> AuthResponse:
        """Authenticate and store the resulting access_token in this client."""
        payload = await self._request_json(
            "POST",
            endpoints.AUTH_LOGIN,
            include_auth=False,
            json_body={
                "username": username,
                "password": password,
                "application_key": application_key,
            },
        )
        try:
            auth = AuthResponse.model_validate(payload)
        except ValidationError as exc:
            raise ValidationResponseError("Некорректный формат ответа авторизации.") from exc
        self._token = auth.access_token
        return auth

    async def get_user_info(self) -> Any:
        return await self._request_json("GET", endpoints.USER_INFO)

    async def get_schedule(self, date_str: str) -> Any:
        try:
            datetime.strptime(date_str, "%Y-%m-%d")
        except ValueError as exc:
            raise ValueError(f"Некорректный формат даты '{date_str}'. Ожидается YYYY-MM-DD.") from exc
        return await self._request_json(
            "GET",
            endpoints.SCHEDULE_BY_DATE,
            params={"date_filter": date_str},
        )

    async def get_student_visits(self) -> Any:
        return await self._request_json("GET", endpoints.STUDENT_VISITS)

    async def get_metric_grade(self) -> Any:
        return await self._request_json("GET", endpoints.METRIC_GRADE)

    async def get_metric_attendance(self) -> Any:
        return await self._request_json("GET", endpoints.METRIC_ATTENDANCE)

    async def get_rating_group(self) -> Any:
        return await self._request_json("GET", endpoints.RATING_GROUP)

    async def get_rating_stream(self) -> Any:
        return await self._request_json("GET", endpoints.RATING_STREAM)

    async def get_feedback_info(self) -> Any:
        return await self._request_json("GET", endpoints.FEEDBACK_LIST)

    async def get_evaluation_lessons(self) -> Any:
        return await self._request_json("GET", endpoints.EVALUATION_LESSONS_LIST)

    async def evaluate_lesson(self, evaluation_payload: dict[str, Any]) -> Any:
        return await self._request_json(
            "POST",
            endpoints.EVALUATION_LESSONS_SUBMIT,
            json_body=evaluation_payload,
        )

    async def get_homeworks_list(
        self,
        *,
        page: int = 1,
        group_id: int | None = None,
        status: int | None = None,
        homework_type: int | None = None,
    ) -> list[dict[str, Any]]:
        """Fetch one page of homework assignments using Bearer auth."""
        params: dict[str, Any] = {"page": page}
        if group_id is not None:
            params["group_id"] = group_id
        if status is not None:
            params["status"] = status
        if homework_type is not None:
            params["type"] = homework_type

        payload = await self._request_json("GET", endpoints.HOMEWORK_LIST, params=params)
        if isinstance(payload, list):
            return [item for item in payload if isinstance(item, dict)]
        if isinstance(payload, dict):
            entries = payload.get("homework_list") or payload.get("data") or []
            if isinstance(entries, list):
                return [item for item in entries if isinstance(item, dict)]
        raise ValidationResponseError("Некорректный формат списка домашних заданий.")

    async def delete_homework_submission(self, submission_id: str | int) -> None:
        if not self._token:
            raise AuthenticationError("Отсутствует access_token. Выполните вход в аккаунт.")
        client = self._ensure_client()
        try:
            response = await client.post(
                endpoints.HOMEWORK_DELETE,
                headers=self._default_headers(include_auth=True, json_content=True),
                json={"id": str(submission_id)},
            )
        except httpx.HTTPError as exc:
            raise JournalApiError("Сетевая ошибка при удалении старой сдачи.") from exc
        self._raise_for_status(response)

    async def create_homework_submission(
        self,
        *,
        homework_id: int,
        answer_text: str = "",
        spent_hour: int = 0,
        spent_min: int = 30,
        file_path: Path | None = None,
    ) -> dict[str, Any]:
        """Submit a homework file or text answer via multipart/form-data."""
        if not self._token:
            raise AuthenticationError("Отсутствует access_token. Выполните вход в аккаунт.")
        client = self._ensure_client()
        form_data = {
            "id": str(homework_id),
            "answerText": str(answer_text or ""),
            "spentTimeHour": f"{spent_hour:02d}",
            "spentTimeMin": f"{spent_min:02d}",
        }
        headers = self._default_headers(include_auth=True, json_content=False)

        try:
            if file_path is not None:
                mime = mimetypes.guess_type(file_path.name)[0] or "application/octet-stream"
                with file_path.open("rb") as stream:
                    response = await client.post(
                        endpoints.HOMEWORK_CREATE,
                        headers=headers,
                        data=form_data,
                        files={"file": (file_path.name, stream, mime)},
                    )
            else:
                text_parts = [(key, (None, value)) for key, value in form_data.items()]
                response = await client.post(
                    endpoints.HOMEWORK_CREATE,
                    headers=headers,
                    files=text_parts,
                )
        except httpx.HTTPError as exc:
            raise JournalApiError("Сетевая ошибка при отправке домашнего задания.") from exc

        self._raise_for_status(response)
        try:
            payload = response.json()
        except (ValueError, TypeError) as exc:
            raise ValidationResponseError(
                "Журнал ответил без читаемого JSON. Проверь задание вручную; повторная отправка запрещена."
            ) from exc
        if not isinstance(payload, dict) or payload.get("id") is None:
            raise ValidationResponseError(
                "Ответ журнала не содержит ID отправленной работы; проверь задание вручную и не повторяй запрос."
            )
        return payload

    async def stream_get(self, url: str) -> httpx.AsyncClient:
        """Return underlying client for controlled streaming downloads."""
        return self._ensure_client()


async def aclose_result(client: httpx.AsyncClient | None) -> None:
    if client is not None:
        await client.aclose()
