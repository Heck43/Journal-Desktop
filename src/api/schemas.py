"""Pydantic v2 schemas for Journal Desktop API responses and local models."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class AuthResponse(BaseModel):
    """Response from POST /auth/login."""

    model_config = ConfigDict(extra="ignore")

    access_token: str
    token_type: str = "bearer"
    refresh_token: str | None = None
    expires_in_access: int | None = None


class ApiErrorPayload(BaseModel):
    """Structured error payload returned by msapi.top-academy.ru."""

    model_config = ConfigDict(extra="ignore")

    error: str | None = None
    message: str | None = None
    details: dict[str, Any] | list[Any] | None = None


class DiaryAttachment(BaseModel):
    """Attachment discovered in a diary entry.

    URLs and raw bytes stay inside the local application and are never exposed
    in serialized UI/API responses.
    """

    filename: str
    source_key: str
    download_url: str | None = Field(default=None, exclude=True, repr=False)
    content_type: str | None = None
    content: bytes | None = Field(default=None, exclude=True, repr=False)
    error: str | None = None


class DiaryAssignment(BaseModel):
    """Normalized homework assignment from TOP Journal."""

    subject: str
    title: str
    instructions: str
    due_date: str | None = None
    source_id: str | None = None
    status: str = "Активно"
    grade: str = ""
    teacher_comment: str = ""
    submitted_answer: str = ""
    submitted_filename: str = ""
    has_existing_submission: bool = False
    attachments: list[DiaryAttachment] = Field(default_factory=list)


class AssignmentInput(BaseModel):
    subject: str = "Без предмета"
    title: str
    instructions: str
    due_date: str | None = None
    source_id: str | None = None


class AssignmentPatch(BaseModel):
    draft: str | None = None
    final_answer: str | None = None
    explanation: str | None = None


class ApproveRequest(BaseModel):
    final_answer: str | None = None
    reviewed: bool = False


class AssignmentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    subject: str
    title: str
    instructions: str
    due_date: str | None
    source_id: str | None
    status: str
    draft: str | None
    final_answer: str | None
    explanation: str | None
    similarity_score: float | None
    similarity_warning: str | None
    approved_at: datetime | None
    created_at: datetime
    updated_at: datetime


class UserInfo(BaseModel):
    """Student profile from GET /settings/user-info."""

    model_config = ConfigDict(extra="ignore")

    full_name: str = Field(min_length=1)
    student_id: int | None = None
    group_name: str | None = None
    email: str | None = None
    photo: str | None = None


class ScheduleLesson(BaseModel):
    """Single lesson item from GET /schedule/operations/get-by-date."""

    model_config = ConfigDict(extra="ignore")

    lesson: int = Field(ge=1)
    started_at: str = Field(min_length=1)
    finished_at: str = Field(min_length=1)
    subject_name: str = Field(min_length=1)
    date: str | None = None
    teacher_name: str | None = None
    room_name: str | None = None
    theme: str | None = None


class VisitRecord(BaseModel):
    """Attendance and grade record from GET /progress/operations/student-visits."""

    model_config = ConfigDict(extra="ignore")

    date_visit: str = Field(min_length=1)
    spec_name: str = Field(min_length=1)
    status_was: int | None = None
    lesson_number: int | None = None
    teacher_name: str | None = None
    lesson_theme: str | None = None
    class_work_mark: int | None = None
    home_work_mark: int | None = None
    control_work_mark: int | None = None
    lab_work_mark: int | None = None

