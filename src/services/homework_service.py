"""Thin homework service delegating to TopAcademyAdapter."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from api.client import JournalApiClient
from api.homework_adapter import TopAcademyAdapter
from api.schemas import DiaryAssignment
from services.auth_service import AuthService


class HomeworkService:
    """Coordinates homework fetching and submission via TopAcademyAdapter."""

    def __init__(
        self,
        client: JournalApiClient,
        *,
        adapter: TopAcademyAdapter | None = None,
        auth_service: AuthService | None = None,
    ) -> None:
        self._adapter = adapter or TopAcademyAdapter(client)
        self._auth_service = auth_service

    async def fetch_assignments(
        self,
        *,
        group_id: int | None = None,
        include_attachments: bool = False,
    ) -> list[DiaryAssignment]:
        """Fetch normalized homework assignments (skips attachment bytes by default)."""
        if self._auth_service is not None:
            return await self._auth_service.execute_with_reauth(
                lambda: self._adapter.fetch_assignments(
                    group_id=group_id,
                    include_attachments=include_attachments,
                )
            )
        return await self._adapter.fetch_assignments(
            group_id=group_id,
            include_attachments=include_attachments,
        )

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
