"""Schedule service with strict schema validation and explicit online/cache source."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from enum import Enum

from pydantic import ValidationError

from api.client import JournalApiClient
from api.exceptions import AuthenticationError, JournalApiError, ValidationResponseError
from api.schemas import ScheduleLesson
from services.auth_service import AuthService


class DataSource(str, Enum):
    """Origin of returned schedule data."""

    ONLINE = "online"
    CACHE = "cache"


@dataclass(frozen=True, slots=True)
class ScheduleResult:
    """Validated schedule lessons paired with freshness metadata."""

    date_str: str
    lessons: list[ScheduleLesson]
    source: DataSource
    fetched_at: datetime


class ScheduleService:
    """Fetches daily lessons and tracks online vs. in-memory cache freshness."""

    def __init__(
        self,
        client: JournalApiClient,
        *,
        auth_service: AuthService | None = None,
    ) -> None:
        self._client = client
        self._auth_service = auth_service
        self._cache: dict[str, ScheduleResult] = {}

    async def get_schedule(
        self,
        date_str: str,
        *,
        allow_cache_fallback: bool = True,
    ) -> ScheduleResult:
        """Fetch and validate lessons for YYYY-MM-DD, falling back to cache on transient errors."""
        try:
            if self._auth_service is not None:
                payload = await self._auth_service.execute_with_reauth(
                    lambda: self._client.get_schedule(date_str)
                )
            else:
                payload = await self._client.get_schedule(date_str)
        except (AuthenticationError, ValidationResponseError):
            raise
        except JournalApiError:
            cached = self._cache.get(date_str) if allow_cache_fallback else None
            if cached is not None:
                return ScheduleResult(
                    date_str=cached.date_str,
                    lessons=list(cached.lessons),
                    source=DataSource.CACHE,
                    fetched_at=cached.fetched_at,
                )
            raise

        if not isinstance(payload, list):
            raise ValidationResponseError("Некорректный формат расписания: ожидался список.")
        try:
            lessons = [ScheduleLesson.model_validate(item) for item in payload]
        except ValidationError as exc:
            raise ValidationResponseError("Некорректный формат элемента расписания.") from exc

        result = ScheduleResult(
            date_str=date_str,
            lessons=lessons,
            source=DataSource.ONLINE,
            fetched_at=datetime.now(UTC),
        )
        self._cache[date_str] = result
        return result
