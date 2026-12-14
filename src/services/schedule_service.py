"""Schedule service with strict schema validation and explicit online/cache source."""

from __future__ import annotations

import asyncio
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime
from enum import Enum

from pydantic import ValidationError

from api.client import JournalApiClient
from api.exceptions import AuthenticationError, JournalApiError, ValidationResponseError
from api.schemas import ScheduleLesson
from services.auth_service import AuthService
from storage.cache import LocalCacheStore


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


@dataclass(frozen=True, slots=True)
class ScheduleRange:
    """Lessons for several dates; `stale` is True when any day came from fallback cache or failed."""

    days: dict[str, ScheduleResult]
    failed: list[str]
    stale: bool


class ScheduleService:
    """Fetches daily lessons and tracks online vs. local SQLite/in-memory cache freshness."""

    def __init__(
        self,
        client: JournalApiClient,
        *,
        auth_service: AuthService | None = None,
        cache: LocalCacheStore | None = None,
    ) -> None:
        self._client = client
        self._auth_service = auth_service
        self._cache_store = cache
        self._cache: dict[str, ScheduleResult] = {}

    def get_cached_schedule(self, date_str: str) -> ScheduleResult | None:
        """Return cached lessons for YYYY-MM-DD from memory or SQLite without network calls."""
        mem = self._cache.get(date_str)
        if mem is not None:
            return ScheduleResult(
                date_str=mem.date_str,
                lessons=list(mem.lessons),
                source=DataSource.CACHE,
                fetched_at=mem.fetched_at,
            )
        if self._cache_store is None:
            return None
        snapshot = self._cache_store.get("schedule", date_str)
        if snapshot is None or not isinstance(snapshot.payload, list):
            return None
        try:
            lessons = [ScheduleLesson.model_validate(item) for item in snapshot.payload]
        except ValidationError:
            self._cache_store.delete("schedule", date_str)
            return None
        result = ScheduleResult(
            date_str=date_str,
            lessons=lessons,
            source=DataSource.CACHE,
            fetched_at=snapshot.fetched_at,
        )
        self._cache[date_str] = result
        return result

    async def get_range(
        self,
        dates: Sequence[str],
        *,
        concurrency: int = 5,
        force: bool = False,
    ) -> ScheduleRange:
        """Load several days concurrently, reusing cached days unless force=True."""
        semaphore = asyncio.Semaphore(concurrency)
        today = date.today().isoformat()

        async def load(date_str: str) -> tuple[ScheduleResult, bool]:
            if not force or date_str < today:
                cached = self.get_cached_schedule(date_str)
                if cached is not None:
                    return cached, False
            async with semaphore:
                result = await self.get_schedule(date_str)
            return result, result.source == DataSource.CACHE

        outcomes = await asyncio.gather(*(load(d) for d in dates), return_exceptions=True)
        days: dict[str, ScheduleResult] = {}
        failed: list[str] = []
        stale = False
        for date_str, outcome in zip(dates, outcomes, strict=True):
            if isinstance(outcome, AuthenticationError):
                raise outcome
            if isinstance(outcome, JournalApiError):
                failed.append(date_str)
                stale = True
            elif isinstance(outcome, BaseException):
                raise outcome
            else:
                days[date_str] = outcome[0]
                stale = stale or outcome[1]
        return ScheduleRange(days=days, failed=failed, stale=stale)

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
            cached = self.get_cached_schedule(date_str) if allow_cache_fallback else None
            if cached is not None:
                return cached
            raise

        if not isinstance(payload, list):
            raise ValidationResponseError("Некорректный формат расписания: ожидался список.")
        try:
            lessons = [ScheduleLesson.model_validate(item) for item in payload]
        except ValidationError as exc:
            raise ValidationResponseError("Некорректный формат элемента расписания.") from exc

        fetched_at = datetime.now(UTC)
        result = ScheduleResult(
            date_str=date_str,
            lessons=lessons,
            source=DataSource.ONLINE,
            fetched_at=fetched_at,
        )
        self._cache[date_str] = result
        if self._cache_store is not None:
            self._cache_store.put(
                "schedule",
                date_str,
                [lesson.model_dump(mode="json") for lesson in lessons],
                fetched_at=fetched_at,
            )
        return result
