"""Application service layer over JournalApiClient and TopAcademyAdapter."""

from services.auth_service import AuthService
from services.homework_service import HomeworkResult, HomeworkService
from services.progress_service import ProgressResult, ProgressService
from services.schedule_service import DataSource, ScheduleResult, ScheduleService

__all__ = [
    "AuthService",
    "DataSource",
    "HomeworkResult",
    "HomeworkService",
    "ProgressResult",
    "ProgressService",
    "ScheduleResult",
    "ScheduleService",
]
