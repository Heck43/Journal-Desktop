"""Thin homework service delegating to TopAcademyAdapter with optional SQLite cache."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from api.client import JournalApiClient
from api.exceptions import AuthenticationError, JournalApiError, ValidationResponseError
from api.homework_adapter import TopAcademyAdapter, _download_attachment_bytes
from api.schemas import DiaryAssignment
from core.file_ingest import (
    AttachmentAnalysis,
    _sniff_file_type,
    analyze_attachment,
    safe_filename,
)
from services.auth_service import AuthService
from services.schedule_service import DataSource
from storage.cache import LocalCacheStore


@dataclass(frozen=True, slots=True)
class HomeworkResult:
    """Validated homework assignments paired with freshness metadata."""

    assignments: list[DiaryAssignment]
    source: DataSource
    fetched_at: datetime


def _serialize_assignment_for_cache(assignment: DiaryAssignment) -> dict[str, Any]:
    data = assignment.model_dump(mode="json", exclude={"attachments": {"__all__": {"raw_bytes"}}})
    return data


class HomeworkService:
    """Coordinates homework fetching, offline caching, and submission via TopAcademyAdapter."""

    def __init__(
        self,
        client: JournalApiClient,
        *,
        adapter: TopAcademyAdapter | None = None,
        auth_service: AuthService | None = None,
        cache: LocalCacheStore | None = None,
    ) -> None:
        self._client = client
        self._adapter = adapter or TopAcademyAdapter(client)
        self._auth_service = auth_service
        self._cache_store = cache
        self._cached_result: HomeworkResult | None = None

    def get_cached_assignments(self) -> HomeworkResult | None:
        """Return cached homework assignments from memory or SQLite without network calls."""
        if self._cached_result is not None:
            return HomeworkResult(
                assignments=list(self._cached_result.assignments),
                source=DataSource.CACHE,
                fetched_at=self._cached_result.fetched_at,
            )
        if self._cache_store is None:
            return None
        snapshot = self._cache_store.get("homework", "list")
        if snapshot is None or not isinstance(snapshot.payload, list):
            return None
        try:
            assignments = [DiaryAssignment.model_validate(item) for item in snapshot.payload]
        except ValidationError:
            self._cache_store.delete("homework", "list")
            return None
        result = HomeworkResult(
            assignments=assignments,
            source=DataSource.CACHE,
            fetched_at=snapshot.fetched_at,
        )
        self._cached_result = result
        return result

    async def fetch_assignments_with_source(
        self,
        *,
        group_id: int | None = None,
        include_attachments: bool = False,
        allow_cache_fallback: bool = True,
    ) -> HomeworkResult:
        """Fetch homework assignments with explicit online/cache source and offline fallback."""
        try:
            if self._auth_service is not None:
                assignments = await self._auth_service.execute_with_reauth(
                    lambda: self._adapter.fetch_assignments(
                        group_id=group_id,
                        include_attachments=include_attachments,
                    )
                )
            else:
                assignments = await self._adapter.fetch_assignments(
                    group_id=group_id,
                    include_attachments=include_attachments,
                )
        except (AuthenticationError, ValidationResponseError):
            raise
        except JournalApiError:
            cached = self.get_cached_assignments() if allow_cache_fallback else None
            if cached is not None:
                return cached
            raise

        fetched_at = datetime.now(UTC)
        result = HomeworkResult(
            assignments=assignments,
            source=DataSource.ONLINE,
            fetched_at=fetched_at,
        )
        self._cached_result = result
        if self._cache_store is not None:
            self._cache_store.put(
                "homework",
                "list",
                [_serialize_assignment_for_cache(a) for a in assignments],
                fetched_at=fetched_at,
            )
        return result

    async def fetch_assignments(
        self,
        *,
        group_id: int | None = None,
        include_attachments: bool = False,
    ) -> list[DiaryAssignment]:
        """Fetch normalized homework assignments (skips attachment bytes by default)."""
        result = await self.fetch_assignments_with_source(
            group_id=group_id,
            include_attachments=include_attachments,
            allow_cache_fallback=False,
        )
        return result.assignments

    async def submit_comment(
        self,
        source_id: str,
        comment: str,
        *,
        spent_hour: int = 0,
        spent_min: int = 30,
        replace_mark_one: bool = False,
    ) -> dict[str, Any]:
        """Submit a text-only homework answer."""
        return await self._adapter.submit_comment(
            source_id,
            comment,
            spent_hour=spent_hour,
            spent_min=spent_min,
            replace_mark_one=replace_mark_one,
        )

    async def inspect_attachment(
        self,
        filename: str,
        download_url: str,
        *,
        content_type: str | None = None,
    ) -> AttachmentAnalysis:
        """Download a single attachment on demand and extract preview text via file_ingest."""
        if not download_url.strip():
            return AttachmentAnalysis(
                content_type or "application/octet-stream",
                "error",
                None,
                "Ссылка на скачивание вложения отсутствует.",
            )
        data, detected_ct = await self._fetch_attachment_bytes(download_url)
        return analyze_attachment(filename, detected_ct or content_type, data)

    async def download_attachment_to_disk(
        self,
        filename: str,
        download_url: str,
        target_dir: Path,
    ) -> Path:
        """Download an attachment to target_dir with sanitized filename and return its Path."""
        if not download_url.strip():
            raise ValueError("Ссылка на скачивание вложения отсутствует.")
        data, _ = await self._fetch_attachment_bytes(download_url)
        clean_name = safe_filename(filename)
        if Path(clean_name).suffix.lower() in {"", ".bin", ".dat"}:
            sniffed = _sniff_file_type(data)
            if sniffed is not None:
                ext, _ = sniffed
                clean_name = f"{Path(clean_name).stem}{ext}"
        target_dir.mkdir(parents=True, exist_ok=True)
        target_path = target_dir / clean_name
        target_path.write_bytes(data)
        return target_path

    async def _fetch_attachment_bytes(self, download_url: str) -> tuple[bytes, str]:
        if self._auth_service is not None:
            return await self._auth_service.execute_with_reauth(
                lambda: _download_attachment_bytes(self._client, download_url)
            )
        return await _download_attachment_bytes(self._client, download_url)

    async def upload_file(
        self,
        source_id: str,
        file_path: str | Path,
        *,
        comment: str = "",
        spent_hour: int = 0,
        spent_min: int = 30,
        replace_mark_one: bool = False,
    ) -> dict[str, Any]:
        """Upload a file homework submission."""
        return await self._adapter.upload_file(
            source_id,
            file_path,
            comment=comment,
            spent_hour=spent_hour,
            spent_min=spent_min,
            replace_mark_one=replace_mark_one,
        )
