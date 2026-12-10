"""Student visits and grades service with optional SQLite offline cache."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime

from pydantic import ValidationError

from api.client import JournalApiClient
from api.exceptions import AuthenticationError, JournalApiError, ValidationResponseError
from api.schemas import VisitRecord
from services.auth_service import AuthService
from services.schedule_service import DataSource
from storage.cache import LocalCacheStore


@dataclass(frozen=True, slots=True)
class ProgressResult:
    """Validated visit/grade records paired with freshness metadata."""

    records: list[VisitRecord]
    source: DataSource
    fetched_at: datetime


class ProgressService:
    """Fetches and validates student attendance and mark records."""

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
        self._cached_result: ProgressResult | None = None

    def get_cached_visits(self) -> ProgressResult | None:
        """Return cached visits/grades from memory or SQLite without network calls."""
        if self._cached_result is not None:
            return ProgressResult(
                records=list(self._cached_result.records),
                source=DataSource.CACHE,
                fetched_at=self._cached_result.fetched_at,
            )
        if self._cache_store is None:
            return None
        snapshot = self._cache_store.get("progress", "visits")
        if snapshot is None or not isinstance(snapshot.payload, list):
            return None
        try:
            records = [VisitRecord.model_validate(item) for item in snapshot.payload]
        except ValidationError:
            self._cache_store.delete("progress", "visits")
            return None
        result = ProgressResult(
            records=records,
            source=DataSource.CACHE,
            fetched_at=snapshot.fetched_at,
        )
        self._cached_result = result
        return result

    async def get_visits_with_source(
        self,
        *,
        allow_cache_fallback: bool = True,
    ) -> ProgressResult:
        """Fetch visits/grades with explicit online/cache source and offline fallback."""
        try:
            if self._auth_service is not None:
                payload = await self._auth_service.execute_with_reauth(
                    self._client.get_student_visits
                )
            else:
                payload = await self._client.get_student_visits()
        except (AuthenticationError, ValidationResponseError):
            raise
        except JournalApiError:
            cached = self.get_cached_visits() if allow_cache_fallback else None
            if cached is not None:
                return cached
            raise

        if not isinstance(payload, list):
            raise ValidationResponseError("Некорректный формат посещаемости: ожидался список.")
        try:
            records = [VisitRecord.model_validate(item) for item in payload]
        except ValidationError as exc:
            raise ValidationResponseError("Некорректный формат записи посещаемости.") from exc

        fetched_at = datetime.now(UTC)
        result = ProgressResult(records=records, source=DataSource.ONLINE, fetched_at=fetched_at)
        self._cached_result = result
        if self._cache_store is not None:
            self._cache_store.put(
                "progress",
                "visits",
                [record.model_dump(mode="json") for record in records],
                fetched_at=fetched_at,
            )
        return result

    async def get_visits(self) -> list[VisitRecord]:
        """Fetch student visits/grades and validate them into VisitRecord models."""
        result = await self.get_visits_with_source(allow_cache_fallback=False)
        return result.records
