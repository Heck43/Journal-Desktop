"""Authentication service keeping access_token in RAM only with 401 re-auth."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import TypeVar

from pydantic import ValidationError

from api.client import JournalApiClient
from api.exceptions import AuthenticationError, ValidationResponseError
from api.schemas import AuthResponse, UserInfo

T = TypeVar("T")
ReauthCallback = Callable[[], Awaitable[str | None]]


class AuthService:
    """Manages in-memory Bearer session and optional 401 re-authentication."""

    def __init__(
        self,
        client: JournalApiClient,
        *,
        on_reauth: ReauthCallback | None = None,
    ) -> None:
        self._client = client
        self._on_reauth = on_reauth
        self._access_token: str | None = client.token
        self._application_key: str | None = None

    @property
    def access_token(self) -> str | None:
        return self._access_token

    @property
    def is_authenticated(self) -> bool:
        return bool(self._access_token)

    async def login(
        self,
        username: str,
        password: str,
        application_key: str | None = None,
    ) -> AuthResponse:
        """Authenticate against TOP Journal and retain the token in RAM only."""
        app_key = application_key or self._application_key
        if not app_key:
            app_key = await self._client.fetch_application_key()
        self._application_key = app_key
        auth = await self._client.login(username, password, app_key)
        self._access_token = auth.access_token
        return auth

    def logout(self) -> None:
        """Clear the in-memory session token."""
        self._access_token = None
        self._client.set_token(None)

    async def execute_with_reauth(self, operation: Callable[[], Awaitable[T]]) -> T:
        """Run an API operation, invoking on_reauth once if 401 occurs."""
        try:
            return await operation()
        except AuthenticationError:
            if self._on_reauth is None:
                raise
            new_token = await self._on_reauth()
            if new_token:
                self._access_token = new_token.strip()
                self._client.set_token(self._access_token)
            elif self._client.token and self._client.token != self._access_token:
                # Re-auth callback may have called client.login() directly.
                self._access_token = self._client.token
            else:
                raise
            return await operation()

    async def get_user_info(self) -> UserInfo:
        """Fetch and validate the authenticated student's profile."""
        payload = await self.execute_with_reauth(self._client.get_user_info)
        try:
            return UserInfo.model_validate(payload)
        except ValidationError as exc:
            raise ValidationResponseError("Некорректный формат профиля пользователя.") from exc
