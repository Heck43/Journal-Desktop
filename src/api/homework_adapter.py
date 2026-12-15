"""TOP Journal homework adapter built on the unified JournalApiClient."""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import parse_qsl, urlencode, urljoin, urlsplit

import httpx

from api.client import JournalApiClient
from api.exceptions import (
    AttachmentSecurityError,
    JournalApiError,
    RateLimitOrBlockedError,
)
from api.schemas import DiaryAssignment, DiaryAttachment
from core.config import settings
from core.file_ingest import safe_filename

_URL_PATTERN = re.compile(r"https?://\S+", re.IGNORECASE)
REDIRECT_STATUSES = {301, 302, 303, 307, 308}
MAX_REDIRECTS = 4


class TopAcademyConnectorError(JournalApiError):
    """Safe, user-facing connector error without credential or URL details."""


def _get_field(item: Any, name: str) -> Any:
    if isinstance(item, dict):
        return item.get(name)
    return getattr(item, name, None)


def _to_url(value: Any) -> str | None:
    """Normalize absolute or relative attachment paths to the official journal host."""
    if value is None:
        return None
    candidate = str(value).strip()
    if not candidate:
        return None
    parsed = urlsplit(candidate)
    if parsed.scheme:
        return candidate if parsed.scheme.lower() in {"https", "http"} else None
    if candidate.startswith("//"):
        return None
    return urljoin("https://journal.top-academy.ru/", candidate)


def _attachment_from_fields(filename: Any, url_value: Any) -> DiaryAttachment | None:
    url = _to_url(url_value)
    raw_name = str(filename or "").strip()
    if url is None and raw_name.startswith(("https://", "http://", "/")):
        url = _to_url(raw_name)
        if url:
            raw_name = urlsplit(url).path.rsplit("/", 1)[-1]
    if not raw_name and url:
        raw_name = urlsplit(url).path.rsplit("/", 1)[-1]
    if not raw_name and not url:
        return None
    safe_name = safe_filename(raw_name or "attachment.bin")
    if url:
        parsed = urlsplit(url)
        volatile = {"token", "sig", "signature", "expires", "access_token", "auth"}
        stable_query = [
            (key, value)
            for key, value in parse_qsl(parsed.query, keep_blank_values=True)
            if key.lower() not in volatile
            and not key.lower().startswith(("x-amz-", "x-goog-"))
        ]
        identity = parsed._replace(query=urlencode(stable_query), fragment="").geturl()
    else:
        identity = f"missing-url:{safe_name}"
    source_key = hashlib.sha256(identity.encode("utf-8", errors="replace")).hexdigest()
    return DiaryAttachment(
        filename=safe_name,
        source_key=source_key,
        download_url=url,
        error="Ссылка на файл не получена из TOP Journal." if not url else None,
    )


def _normalise_item(item: Any) -> DiaryAssignment | None:
    """Convert API homework item and teacher-side attachment metadata."""
    raw_id = _get_field(item, "id")
    if raw_id is None:
        return None

    subject = str(_get_field(item, "name_spec") or "").strip()
    if not subject or subject.lower() in {"null", "none"}:
        subject = "Без предмета"
    raw_title = str(_get_field(item, "theme") or "").strip()
    title = (
        "Домашнее задание"
        if not raw_title or raw_title.lower() in {"null", "none"}
        else raw_title
    )
    instruction_parts: list[str] = []
    nested_comment = _get_field(item, "homework_comment")

    comment = _get_field(item, "comment") or _get_field(nested_comment, "text_comment")
    if comment:
        safe_comment = _URL_PATTERN.sub("[приватная ссылка скрыта]", str(comment))
        instruction_parts.append(safe_comment.strip())

    attachments: list[DiaryAttachment] = []
    top_attachment = _attachment_from_fields(
        _get_field(item, "filename"), _get_field(item, "file_path")
    )
    if top_attachment:
        attachments.append(top_attachment)

    nested_attachment = _attachment_from_fields(
        _get_field(nested_comment, "attachment"),
        _get_field(nested_comment, "attachment_path"),
    )
    if nested_attachment and all(a.source_key != nested_attachment.source_key for a in attachments):
        attachments.append(nested_attachment)

    if attachments:
        instruction_parts.append(
            "В задании есть вложение. Используйте кнопки «Просмотреть» или «Открыть файл» ниже."
        )

    raw_due_date = _get_field(item, "completion_time") or _get_field(item, "overdue_time")
    due_date = str(raw_due_date) if raw_due_date is not None else None
    instructions = "\n\n".join(part for part in instruction_parts if part)
    if not instructions:
        instructions = "В журнале есть задание, но текст комментария не заполнен."

    stud = _get_field(item, "homework_stud")
    has_existing_submission = stud is not None
    raw_mark = _get_field(stud, "mark") if stud is not None else None
    is_auto_mark = (_get_field(stud, "auto_mark") is True) if stud is not None else False
    stud_has_payload = bool(
        stud is not None
        and (
            _get_field(stud, "file_path")
            or _get_field(stud, "filename")
            or _get_field(stud, "stud_answer")
            or _get_field(stud, "comment")
        )
    )

    grade = ""
    status = "Активно"
    numeric_mark: int | None = None
    if raw_mark is not None and not isinstance(raw_mark, bool):
        try:
            numeric_mark = int(raw_mark)
        except (TypeError, ValueError):
            numeric_mark = None

    if numeric_mark is not None and numeric_mark >= 2:
        status = "Проверено"
        grade = str(numeric_mark)
    elif numeric_mark == 1 and not is_auto_mark and stud_has_payload:
        status = "Сдано"
        grade = "1"
    elif stud_has_payload or (has_existing_submission and not is_auto_mark):
        status = "Сдано"
    else:
        raw_status = _get_field(item, "status")
        if raw_status in (1, "1", "checked", "graded", "Проверено"):
            status = "Проверено"
        elif raw_status in (2, "2", "submitted", "Сдано"):
            status = "Сдано"

    teacher_comment_raw = _get_field(nested_comment, "text_comment") if stud is not None else None
    teacher_comment = str(teacher_comment_raw).strip() if teacher_comment_raw else ""

    submitted_answer = ""
    submitted_filename = ""
    if stud is not None:
        answer_raw = _get_field(stud, "stud_answer") or _get_field(stud, "comment")
        if answer_raw:
            submitted_answer = _URL_PATTERN.sub("[приватная ссылка скрыта]", str(answer_raw)).strip()
        submitted_filename = str(_get_field(stud, "filename") or "").strip()

    return DiaryAssignment(
        subject=str(subject).strip(),
        title=str(title).strip(),
        instructions=instructions,
        due_date=due_date,
        source_id=f"top-academy:{raw_id}",
        status=status,
        grade=grade,
        teacher_comment=teacher_comment,
        submitted_answer=submitted_answer,
        submitted_filename=submitted_filename,
        has_existing_submission=has_existing_submission,
        attachments=attachments,
    )


def _validate_download_url(url: str, allowed_hosts: set[str]) -> str:
    try:
        parsed = urlsplit(url)
        host = (parsed.hostname or "").lower().rstrip(".")
        port = parsed.port
    except ValueError as exc:
        raise AttachmentSecurityError("TOP Journal вернул некорректную ссылку на вложение.") from exc
    if (
        parsed.scheme != "https"
        or not host
        or host not in allowed_hosts
        or parsed.username
        or parsed.password
        or (port not in (None, 443))
    ):
        raise AttachmentSecurityError(
            "Домен или протокол ссылки на вложение не разрешён. Проверь TOP_ACADEMY_ATTACHMENT_ALLOWED_HOSTS."
        )
    return host


async def _read_limited_stream(
    http_client: httpx.AsyncClient,
    url: str,
    max_bytes: int,
    *,
    headers: dict[str, str] | None = None,
) -> tuple[int, dict[str, str], bytes]:
    async with http_client.stream(
        "GET", url, headers=headers, follow_redirects=False, timeout=30.0
    ) as response:
        resp_headers = {str(k).lower(): str(v) for k, v in response.headers.items()}
        if response.status_code in REDIRECT_STATUSES:
            return response.status_code, resp_headers, b""
        if response.status_code in (403, 429):
            raise RateLimitOrBlockedError(
                "TOP Journal ограничил скачивание вложения (403/429). Обход защиты отключён; скачай этот файл вручную."
            )
        if response.status_code != 200:
            raise TopAcademyConnectorError(
                f"TOP Journal не отдал вложение (HTTP {response.status_code}). Скачай его вручную."
            )
        content_length = resp_headers.get("content-length")
        if content_length and content_length.isdigit() and int(content_length) > max_bytes:
            raise AttachmentSecurityError("Вложение превышает настроенный лимит размера.")
        chunks: list[bytes] = []
        total = 0
        async for chunk in response.aiter_bytes():
            total += len(chunk)
            if total > max_bytes:
                raise AttachmentSecurityError("Вложение превышает настроенный лимит размера.")
            chunks.append(chunk)
        return response.status_code, resp_headers, b"".join(chunks)


async def _download_attachment_bytes(api_client: JournalApiClient, url: str) -> tuple[bytes, str]:
    allowed_hosts = settings.attachment_allowed_hosts
    initial_host = _validate_download_url(url, allowed_hosts)
    current_url = url
    http_client = await api_client.stream_get(url)

    for _ in range(MAX_REDIRECTS + 1):
        host = _validate_download_url(current_url, allowed_hosts)
        use_auth = host == initial_host and host in {"journal.top-academy.ru", "msapi.top-academy.ru"}
        req_headers = (
            {"Authorization": f"Bearer {api_client.token}"}
            if use_auth and api_client.token
            else None
        )
        status, headers, body = await _read_limited_stream(
            http_client,
            current_url,
            settings.max_assignment_attachment_bytes,
            headers=req_headers,
        )
        if status in REDIRECT_STATUSES:
            location = headers.get("location")
            if not location:
                raise TopAcademyConnectorError("Неполный редирект при скачивании вложения.")
            current_url = urljoin(current_url, location)
            continue
        return body, headers.get("content-type", "application/octet-stream")

    raise TopAcademyConnectorError("Слишком много перенаправлений при скачивании вложения.")


async def _download_entry_attachments(
    api_client: JournalApiClient, assignment: DiaryAssignment
) -> None:
    for attachment in assignment.attachments:
        if not attachment.download_url:
            continue
        try:
            data, content_type = await _download_attachment_bytes(api_client, attachment.download_url)
            attachment.content = data
            attachment.content_type = content_type
            attachment.error = None
        except JournalApiError as exc:
            attachment.error = str(exc)
        except (httpx.HTTPError, TimeoutError, OSError):
            attachment.error = (
                "Не удалось скачать вложение. Проверь доступ к дневнику или скачай файл вручную."
            )


async def fetch_assignments(
    api_client: JournalApiClient,
    *,
    max_pages: int = 20,
    group_id: int | None = None,
    include_attachments: bool = True,
) -> list[DiaryAssignment]:
    """Fetch homework assignments and optionally download teacher attachments."""
    result: list[DiaryAssignment] = []
    seen_ids: set[str] = set()

    for page in range(1, max_pages + 1):
        entries = await api_client.get_homeworks_list(page=page, group_id=group_id)
        if not entries:
            break
        for entry in entries:
            normalised = _normalise_item(entry)
            if normalised and normalised.source_id not in seen_ids:
                seen_ids.add(normalised.source_id)
                if include_attachments:
                    await _download_entry_attachments(api_client, normalised)
                result.append(normalised)
    return result


@dataclass(slots=True)
class TopAcademyAdapter:
    """TOP Journal homework adapter with guarded file and comment-only submission."""

    client: JournalApiClient

    async def fetch_assignments(
        self,
        *,
        group_id: int | None = None,
        include_attachments: bool = True,
    ) -> list[DiaryAssignment]:
        return await fetch_assignments(
            self.client,
            group_id=group_id,
            include_attachments=include_attachments,
        )

    async def submit_answer(
        self,
        source_id: str,
        answer: str,
        *,
        replace_mark_one: bool = False,
    ) -> dict[str, Any]:
        return await self.submit_comment(
            source_id,
            answer,
            replace_mark_one=replace_mark_one,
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
        if not str(comment or "").strip():
            raise TopAcademyConnectorError(
                "Текстовый ответ пуст. Для сдачи без файла нужен непустой комментарий/ответ."
            )
        return await self._submit_work(
            source_id,
            file_path=None,
            comment=comment,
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
        return await self._submit_work(
            source_id,
            file_path=file_path,
            comment=comment,
            spent_hour=spent_hour,
            spent_min=spent_min,
            replace_mark_one=replace_mark_one,
        )

    async def _submit_work(
        self,
        source_id: str,
        *,
        file_path: str | Path | None,
        comment: str,
        spent_hour: int,
        spent_min: int,
        replace_mark_one: bool,
    ) -> dict[str, Any]:
        if not source_id.startswith("top-academy:"):
            raise TopAcademyConnectorError("Некорректный ID задания TOP Journal.")
        raw_homework_id = source_id.split(":", 1)[1]
        if not raw_homework_id.isdigit():
            raise TopAcademyConnectorError("Некорректный ID задания TOP Journal.")
        homework_id = int(raw_homework_id)

        path: Path | None = None
        if file_path is not None:
            path = Path(file_path).expanduser().resolve()
            if not path.is_file() or path.stat().st_size <= 0:
                raise TopAcademyConnectorError("Файл для отправки не найден или пуст.")
        elif not str(comment or "").strip():
            raise TopAcademyConnectorError(
                "Нельзя отправить пустую сдачу. Укажи текст ответа или приложи файл."
            )

        if not (0 <= spent_hour <= 99 and 0 <= spent_min <= 59):
            raise ValueError("spent_hour должен быть 0..99, spent_min: 0..59")

        async def find_task() -> dict[str, Any] | None:
            for page in range(1, 21):
                entries = await self.client.get_homeworks_list(page=page)
                if not entries:
                    break
                for entry in entries:
                    try:
                        entry_id = int(_get_field(entry, "id"))
                    except (TypeError, ValueError):
                        continue
                    if entry_id == homework_id:
                        return entry
            return None

        def mark_is_one(submission: Any) -> bool:
            mark = _get_field(submission, "mark")
            try:
                return not isinstance(mark, bool) and int(mark) == 1
            except (TypeError, ValueError):
                return False

        def is_system_auto_mark(submission: Any) -> bool:
            return _get_field(submission, "auto_mark") is True

        auto_mark_create_attempted = False
        try:
            task = await find_task()
            if task is None:
                raise TopAcademyConnectorError("Задание не найдено в актуальном списке журнала.")

            previous_submission = _get_field(task, "homework_stud")
            replaced_submission_id: str | None = None
            auto_mark_submission_id: str | None = None
            if previous_submission is not None:
                if not mark_is_one(previous_submission):
                    mark = _get_field(previous_submission, "mark")
                    raise TopAcademyConnectorError(
                        f"У задания уже есть сдача (mark={mark!r}). Автозамена разрешена только для mark=1; "
                        "существующая работа не изменена."
                    )
                if not replace_mark_one:
                    if is_system_auto_mark(previous_submission):
                        replacement_note = (
                            "Это системная автооценка (auto_mark=True): старая запись не удаляется, "
                            "будет предпринята прямая отправка новой работы через create; журнал может её отклонить."
                        )
                    else:
                        replacement_note = (
                            "Старая пользовательская сдача будет удалена перед созданием новой. "
                            "Операция неатомарная."
                        )
                    raise TopAcademyConnectorError(
                        "У задания уже есть сдача с mark=1. Для её замены требуется отдельное явное "
                        "подтверждение: «Одобряю замену работы с оценкой 1, отправляй в журнал». "
                        + replacement_note
                    )
                previous_submission_id = _get_field(previous_submission, "id")
                if previous_submission_id is None:
                    raise TopAcademyConnectorError(
                        "У старой сдачи mark=1 нет ID. Безопасная замена невозможна; ничего не удалено."
                    )
                if is_system_auto_mark(previous_submission):
                    auto_mark_submission_id = str(previous_submission_id)
                else:
                    replaced_submission_id = str(previous_submission_id)

            if replaced_submission_id is not None:
                await self.client.delete_homework_submission(replaced_submission_id)
                task_after_delete = await find_task()
                still_submitted = (
                    _get_field(task_after_delete, "homework_stud") if task_after_delete else None
                )
                if still_submitted is not None:
                    raise TopAcademyConnectorError(
                        "Запрос удаления отправлен, но журнал всё ещё показывает старую сдачу. "
                        "Новая работа не отправлялась; проверь задание вручную."
                    )

            auto_mark_create_attempted = auto_mark_submission_id is not None
            payload = await self.client.create_homework_submission(
                homework_id=homework_id,
                answer_text=comment,
                spent_hour=spent_hour,
                spent_min=spent_min,
                file_path=path,
            )

            submitted_id = str(payload["id"])
            refreshed_task = await find_task()
            refreshed_submission = (
                _get_field(refreshed_task, "homework_stud") if refreshed_task else None
            )
            refreshed_id = (
                _get_field(refreshed_submission, "id")
                if refreshed_submission is not None
                else None
            )
            if refreshed_id is None or str(refreshed_id) != submitted_id:
                if auto_mark_submission_id is not None:
                    raise TopAcademyConnectorError(
                        "TOP Journal принял запрос, но повторное чтение не подтвердило новую сдачу поверх "
                        "системной автооценки (auto_mark=True). Старая автооценка не удалялась. "
                        "Проверь карточку задания вручную и не повторяй отправку вслепую."
                    )
                raise TopAcademyConnectorError(
                    "Ответ на отправку получен, но повторное чтение журнала не подтвердило тот же ID сдачи. "
                    "Не отправляй повторно; сначала проверь карточку задания в журнале."
                )

            result: dict[str, Any] = {
                **payload,
                "verified": True,
                "submission_type": "file" if path else "comment",
            }
            if replaced_submission_id is not None:
                result["replaced_submission_id"] = replaced_submission_id
            if auto_mark_submission_id is not None:
                result["replaced_auto_mark_id"] = auto_mark_submission_id
                result["replacement_mode"] = "create_over_system_auto_mark"
            return result
        except JournalApiError:
            raise
        except Exception as exc:
            if auto_mark_create_attempted:
                raise TopAcademyConnectorError(
                    "Не удалось подтвердить отправку поверх системной автооценки (auto_mark=True). "
                    "Автооценка не удалялась. Проверь карточку задания в TOP Journal; не повторяй запрос вслепую."
                ) from exc
            raise TopAcademyConnectorError(
                "Не удалось подтвердить отправку в TOP Journal. Проверь задание в журнале; не повторяй загрузку вслепую."
            ) from exc
