"""Student visits and grades service."""

from __future__ import annotations

from pydantic import ValidationError

from api.client import JournalApiClient
from api.exceptions import ValidationResponseError
from api.schemas import VisitRecord
from services.auth_service import AuthService


class ProgressService:
    """Fetches and validates student attendance and mark records."""

    def __init__(
        self,
        client: JournalApiClient,
        *,
        auth_service: AuthService | None = None,
    ) -> None:
        self._client = client
        self._auth_service = auth_service

    async def get_visits(self) -> list[VisitRecord]:
        """Fetch student visits/grades and validate them into VisitRecord models."""
        if self._auth_service is not None:
            payload = await self._auth_service.execute_with_reauth(
                self._client.get_student_visits
            )
        else:
            payload = await self._client.get_student_visits()

        if not isinstance(payload, list):
            raise ValidationResponseError("Некорректный формат посещаемости: ожидался список.")
        try:
            return [VisitRecord.model_validate(item) for item in payload]
        except ValidationError as exc:
            raise ValidationResponseError("Некорректный формат записи посещаемости.") from exc
