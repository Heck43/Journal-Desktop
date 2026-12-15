"""Application controller wiring MainWindow, LoginDialog, services, vault, and workers."""

from __future__ import annotations

import logging
import os
import time
from collections.abc import Callable, Coroutine
from datetime import date, datetime
from pathlib import Path
from typing import Any

from PySide6.QtCore import QObject, QThreadPool, QUrl
from PySide6.QtGui import QDesktopServices

from api.client import JournalApiClient
from api.exceptions import AuthenticationError, JournalApiError
from api.schemas import DiaryAssignment, DiaryAttachment, ScheduleLesson, UserInfo, VisitRecord
from core.file_ingest import AttachmentAnalysis
from services.auth_service import AuthService
from services.homework_service import HomeworkResult, HomeworkService
from services.progress_service import ProgressResult, ProgressService
from services.schedule_service import DataSource, ScheduleRange, ScheduleResult, ScheduleService
from storage.cache import LocalCacheStore, default_cache_db_path
from storage.secrets import SecretStorage, VaultDecryptionError, VaultError, VaultFormatError
from storage.vault import EncryptedCredentialsVault
from ui.homework_view import HomeworkEntry, _status_bucket
from ui.login_dialog import AuthMode, LoginDialog
from ui.main_window import MainWindow
from ui.progress_view import ProgressEntry
from ui.schedule_view import ScheduleEntry, SourceStatus
from ui.workers import AsyncWorker

logger = logging.getLogger(__name__)

_SCHEDULE_FRESH_SECONDS = 300.0


def default_vault_path() -> Path:
    """Return the default Windows LOCALAPPDATA path for vault.enc."""
    local_app_data = os.environ.get("LOCALAPPDATA")
    base_dir = Path(local_app_data) if local_app_data else Path.home() / "AppData" / "Local"
    return base_dir / "JournalDesktop" / "vault.enc"


def default_attachments_dir() -> Path:
    """Return the per-user folder for downloaded homework attachments."""
    return default_vault_path().parent / "attachments"


def _lesson_to_entry(lesson: ScheduleLesson) -> ScheduleEntry:
    return ScheduleEntry(
        time=f"{lesson.started_at} - {lesson.finished_at}",
        subject=lesson.subject_name,
        teacher=lesson.teacher_name or "",
        room=lesson.room_name or "",
        topic=lesson.theme or "",
    )


def _visit_to_entry(record: VisitRecord) -> ProgressEntry:
    marks = [
        str(m)
        for m in (
            record.class_work_mark,
            record.home_work_mark,
            record.control_work_mark,
            record.lab_work_mark,
        )
        if m is not None
    ]
    if record.status_was is None:
        attendance = "-"
    elif record.status_was == 1:
        attendance = "Присутствовал"
    elif record.status_was == 2:
        attendance = "Опоздал"
    else:
        attendance = "Пропуск"
    return ProgressEntry(
        date=record.date_visit,
        subject=record.spec_name,
        teacher=record.teacher_name or "",
        attendance=attendance,
        grade=", ".join(marks),
        comment=record.lesson_theme or "",
    )


def _assignment_to_entry(assignment: DiaryAssignment) -> HomeworkEntry:
    attachment_name = ", ".join(att.filename for att in assignment.attachments if att.filename)
    attachment_url = next(
        (att.download_url for att in assignment.attachments if att.download_url),
        "",
    )
    return HomeworkEntry(
        assignment_id=assignment.source_id or assignment.title,
        subject=assignment.subject,
        title=assignment.title,
        deadline=assignment.due_date or "Без срока",
        status=assignment.status or "Активно",
        description=assignment.instructions,
        attachment_name=attachment_name,
        attachment_url=attachment_url,
        has_existing_submission=assignment.has_existing_submission,
        grade=assignment.grade,
        teacher_comment=assignment.teacher_comment,
        submitted_answer=assignment.submitted_answer,
        submitted_filename=assignment.submitted_filename,
    )


def _demo_schedule_entries() -> list[ScheduleEntry]:
    return [
        ScheduleEntry(
            time="09:00 - 10:30",
            subject="Архитектура ПО на Python",
            teacher="Иванов И.И.",
            room="304",
            topic="Асинхронные клиенты и сервисный слой",
        ),
        ScheduleEntry(
            time="10:45 - 12:15",
            subject="Базы данных и SQL",
            teacher="Петрова Е.А.",
            room="208",
            topic="Индексы, транзакции и миграции SQLite",
        ),
        ScheduleEntry(
            time="12:45 - 14:15",
            subject="Разработка Desktop UI",
            teacher="Сидоров А.В.",
            room="412",
            topic="PySide6, сигналы и фоновые воркеры",
        ),
    ]


def _demo_visits() -> list[VisitRecord]:
    return [
        VisitRecord(
            date_visit="2026-12-08",
            spec_name="Архитектура ПО на Python",
            status_was=1,
            lesson_number=1,
            teacher_name="Иванов И.И.",
            lesson_theme="Слои приложения",
            class_work_mark=5,
            home_work_mark=5,
        ),
        VisitRecord(
            date_visit="2026-12-09",
            spec_name="Базы данных и SQL",
            status_was=1,
            lesson_number=2,
            teacher_name="Петрова Е.А.",
            lesson_theme="Нормализация",
            class_work_mark=4,
            lab_work_mark=5,
        ),
        VisitRecord(
            date_visit="2026-12-10",
            spec_name="Разработка Desktop UI",
            status_was=2,
            lesson_number=3,
            teacher_name="Сидоров А.В.",
            lesson_theme="Модели и представления",
            home_work_mark=4,
        ),
    ]


def _demo_assignments() -> list[DiaryAssignment]:
    return [
        DiaryAssignment(
            subject="Архитектура ПО на Python",
            title="Реализовать сервисный слой с ретраями",
            instructions="Подготовьте сервис расписания с валидацией Pydantic и тестами.",
            due_date="2026-12-14",
            source_id="demo-hw-1",
            attachments=[
                DiaryAttachment(
                    filename="architecture_checklist.pdf",
                    source_key="demo-att-1",
                    content_type="application/pdf",
                )
            ],
        ),
        DiaryAssignment(
            subject="Базы данных и SQL",
            title="Оптимизация запросов к SQLite",
            instructions="Добавьте составной индекс и сравните EXPLAIN QUERY PLAN.",
            due_date="2026-12-16",
            source_id="demo-hw-2",
        ),
    ]


class AppController(QObject):
    """Coordinates UI views, LoginDialog, EncryptedCredentialsVault, and API services."""

    def __init__(
        self,
        window: MainWindow,
        *,
        vault: EncryptedCredentialsVault | None = None,
        client: JournalApiClient | None = None,
        cache: LocalCacheStore | None = None,
        secret_storage: SecretStorage | None = None,
        auth_service: AuthService | None = None,
        schedule_service: ScheduleService | None = None,
        progress_service: ProgressService | None = None,
        homework_service: HomeworkService | None = None,
        thread_pool: QThreadPool | None = None,
    ) -> None:
        super().__init__(window)
        self._window = window
        self._vault = vault or EncryptedCredentialsVault(default_vault_path())
        self._client = client or JournalApiClient()
        self._cache = cache or LocalCacheStore(default_cache_db_path())
        self._cache.prune_expired()
        self._secret_storage = secret_storage
        self._auth_service = auth_service or AuthService(self._client, on_reauth=self._reauth_from_vault)
        self._schedule_service = schedule_service or ScheduleService(
            self._client, auth_service=self._auth_service, cache=self._cache
        )
        self._progress_service = progress_service or ProgressService(
            self._client, auth_service=self._auth_service, cache=self._cache
        )
        self._homework_service = homework_service or HomeworkService(
            self._client, auth_service=self._auth_service, cache=self._cache
        )
        self._thread_pool = thread_pool or QThreadPool.globalInstance()
        self._active_workers: set[AsyncWorker] = set()
        self._schedule_fresh_until: dict[str, float] = {}
        self._demo_mode = False
        self._current_user: UserInfo | None = None
        self._login_dialog: LoginDialog | None = None

        self._window.login_requested.connect(self.open_login_dialog)
        self._connect_view_signals()
        self.load_cached_views()

    @property
    def is_demo_mode(self) -> bool:
        return self._demo_mode

    @property
    def current_user(self) -> UserInfo | None:
        return self._current_user

    def _connect_view_signals(self) -> None:
        dash_view = getattr(self._window, "dashboard_view", lambda: None)()
        dash_refresh = getattr(dash_view, "refresh_requested", None)
        if dash_refresh is not None:
            dash_refresh.connect(self.refresh_all)

        schedule_view = self._window.schedule_view()
        schedule_view.refresh_requested.connect(lambda: self.refresh_schedule(force=True))
        date_signal = getattr(schedule_view, "date_changed", None)
        if date_signal is not None:
            date_signal.connect(self.refresh_schedule)
        mode_signal = getattr(schedule_view, "mode_changed", None)
        if mode_signal is not None:
            mode_signal.connect(lambda _mode: self.refresh_schedule())

        progress_view = self._window.progress_view()
        progress_refresh = getattr(progress_view, "refresh_requested", None)
        if progress_refresh is not None:
            progress_refresh.connect(self.refresh_progress)

        homework_view = self._window.homework_view()
        homework_refresh = getattr(homework_view, "refresh_requested", None)
        if homework_refresh is not None:
            homework_refresh.connect(self.refresh_homework)

        submit_signal = getattr(homework_view, "submit_requested", None)
        if submit_signal is not None:
            submit_signal.connect(self._handle_submit_homework)

        draft_signal = getattr(homework_view, "draft_changed", None)
        if draft_signal is not None:
            draft_signal.connect(self._handle_draft_changed)

        preview_signal = getattr(homework_view, "attachment_preview_requested", None)
        if preview_signal is not None:
            preview_signal.connect(self._handle_preview_attachment)

        open_signal = getattr(homework_view, "attachment_open_requested", None)
        if open_signal is not None:
            open_signal.connect(self._handle_open_attachment)

    async def _reauth_from_vault(self) -> str | None:
        if self._vault.is_unlocked:
            username, password = self._vault.load()
        elif self._secret_storage is not None:
            saved = self._secret_storage.get_credentials()
            if saved is None:
                return None
            username, password = saved
        else:
            return None
        auth = await self._auth_service.login(username, password)
        return auth.access_token

    def startup_auth(self) -> None:
        """Auto-login using saved OS credentials when available, else open login dialog."""
        if self._secret_storage is not None:
            saved = self._secret_storage.get_credentials()
            if saved is not None:
                username, password = saved
                self._set_status("Автоматический вход...")

                async def task() -> UserInfo:
                    try:
                        await self._auth_service.login(username, password)
                        return await self._auth_service.get_user_info()
                    except (AuthenticationError, JournalApiError) as exc:
                        raise RuntimeError(format_exception_message(exc)) from exc

                def on_success(user: object) -> None:
                    assert isinstance(user, UserInfo)
                    self._on_authenticated(user)

                def on_error(message: str) -> None:
                    self._set_status(f"Автовход не удался: {message}", 5000)
                    self.open_login_dialog()

                self._run_async(task, on_result=on_success, on_error=on_error)
                return

        self.open_login_dialog()

    def open_login_dialog(self) -> LoginDialog:
        if self._login_dialog is not None and self._login_dialog.isVisible():
            self._login_dialog.raise_()
            self._login_dialog.activateWindow()
            return self._login_dialog

        vault_exists = self._vault.exists
        mode: AuthMode = "unlock" if vault_exists else "login"
        dialog = self._window.create_login_dialog(mode, vault_exists=vault_exists)
        dialog.unlock_requested.connect(
            lambda master_pw: self._handle_unlock(dialog, master_pw)
        )
        dialog.login_requested.connect(
            lambda username, pw: self._handle_login(dialog, username, pw)
        )
        dialog.demo_requested.connect(lambda: self._handle_demo_mode(dialog))
        dialog.finished.connect(lambda _code: self._clear_login_dialog(dialog))
        self._login_dialog = dialog
        dialog.open()
        return dialog

    def _clear_login_dialog(self, dialog: LoginDialog) -> None:
        if self._login_dialog is dialog:
            self._login_dialog = None

    def enable_demo_mode(self) -> None:
        self._demo_mode = True
        self._current_user = None
        self._window.set_profile_status("[DEMO] Режим просмотра", "Демонстрационные данные")
        self._set_status("[DEMO] Активен демонстрационный режим")
        self._apply_demo_schedule()
        self._apply_demo_progress()
        self._apply_demo_homework()

    def _handle_demo_mode(self, dialog: LoginDialog) -> None:
        self.enable_demo_mode()
        dialog.accept()

    def _handle_unlock(self, dialog: LoginDialog, master_password: str) -> None:
        if not self._vault.exists:
            dialog.set_mode("login")
            dialog.show_error(
                "Хранилище vault.enc ещё не создано. Войдите по логину и паролю."
            )
            return

        dialog.set_loading(True, "Расшифровка vault.enc и вход...")

        async def task() -> UserInfo:
            try:
                self._vault.unlock(master_password)
                username, password = self._vault.load()
                await self._auth_service.login(username, password)
                return await self._auth_service.get_user_info()
            except (VaultError, AuthenticationError, JournalApiError) as exc:
                raise RuntimeError(format_exception_message(exc)) from exc

        def on_success(user: object) -> None:
            assert isinstance(user, UserInfo)
            self._on_authenticated(user, dialog)

        def on_error(message: str) -> None:
            dialog.set_loading(False)
            dialog.show_error(message)
            self._set_status(f"Ошибка разблокировки: {message}", 5000)

        self._run_async(task, on_result=on_success, on_error=on_error)

    def _handle_login(self, dialog: LoginDialog, username: str, password: str) -> None:
        remember = dialog.remember_me()
        dialog.set_loading(True, "Выполняется вход...")

        async def task() -> UserInfo:
            try:
                await self._auth_service.login(username, password)
                user = await self._auth_service.get_user_info()
                if self._vault.is_unlocked:
                    self._vault.save(username, password)
                if self._secret_storage is not None:
                    if remember:
                        self._secret_storage.set_credentials(username, password)
                    else:
                        self._secret_storage.delete_credentials()
                return user
            except (VaultError, AuthenticationError, JournalApiError) as exc:
                raise RuntimeError(format_exception_message(exc)) from exc

        def on_success(user: object) -> None:
            assert isinstance(user, UserInfo)
            self._on_authenticated(user, dialog)

        def on_error(message: str) -> None:
            dialog.set_loading(False)
            dialog.show_error(message)
            self._set_status(f"Ошибка входа: {message}", 5000)

        self._run_async(task, on_result=on_success, on_error=on_error)

    def _on_authenticated(self, user: UserInfo, dialog: LoginDialog | None = None) -> None:
        self._demo_mode = False
        self._current_user = user
        subtitle = user.group_name or user.email or "Авторизован"
        self._window.set_profile_status(user.full_name, subtitle)
        self._set_status(f"Выполнен вход: {user.full_name}", 4000)
        if dialog is not None:
            dialog.set_loading(False)
            dialog.accept()
        self.refresh_all()

    def load_cached_views(self) -> None:
        """Populate views immediately from local SQLite cache when snapshots exist."""
        if self._demo_mode:
            return
        loaded_any = False

        cached_schedule = self._schedule_service.get_cached_schedule(self._selected_schedule_date())
        if cached_schedule is not None:
            entries = [_lesson_to_entry(lesson) for lesson in cached_schedule.lessons]
            updated_at = cached_schedule.fetched_at.astimezone().strftime("%H:%M")
            self._window.schedule_view().set_schedule(
                entries, source="cache", updated_at=updated_at
            )
            loaded_any = True

        cached_progress = self._progress_service.get_cached_visits()
        if cached_progress is not None:
            entries = [_visit_to_entry(r) for r in cached_progress.records]
            updated_at = cached_progress.fetched_at.astimezone().strftime("%H:%M")
            self._call_if_present(
                self._window.progress_view(),
                "set_entries",
                entries,
                source="cache",
                updated_at=updated_at,
            )
            loaded_any = True

        cached_hw = self._homework_service.get_cached_assignments()
        if cached_hw is not None:
            entries = [_assignment_to_entry(a) for a in cached_hw.assignments]
            updated_at = cached_hw.fetched_at.astimezone().strftime("%H:%M")
            hw_view = self._window.homework_view()
            self._call_if_present(
                hw_view,
                "set_entries",
                entries,
                source="cache",
                updated_at=updated_at,
            )
            self._restore_homework_drafts(entries)
            loaded_any = True

        if loaded_any:
            self._set_status("Показаны сохранённые данные из локального кэша", 4000)

    def refresh_all(self) -> None:
        self.refresh_schedule(force=True)
        self.refresh_progress()
        self.refresh_homework()

    def refresh_schedule(self, date_str: str | None = None, *, force: bool = False) -> None:
        """Refresh the schedule: show cached data instantly, then update it in the background."""
        if self._demo_mode:
            self._apply_demo_schedule()
            return

        view = self._window.schedule_view()
        if view.view_mode() != "day":
            self._refresh_schedule_period(view, force=force)
            return

        target_date = date_str or self._selected_schedule_date()
        cached = self._schedule_service.get_cached_schedule(target_date)
        is_fresh = self._auth_service.is_authenticated and self._is_fresh(target_date)
        if cached is not None:
            self._show_cached_day(view, cached, source="online" if is_fresh else "cache")
        if not self._auth_service.is_authenticated:
            if cached is None:
                view.set_error("Требуется авторизация для загрузки расписания.")
            return
        if cached is not None and not force and is_fresh:
            return
        if cached is None:
            view.set_loading("Загрузка расписания...")

        async def task() -> ScheduleResult:
            return await self._schedule_service.get_schedule(target_date)

        def on_success(result: object) -> None:
            assert isinstance(result, ScheduleResult)
            if result.source == DataSource.ONLINE:
                self._mark_fresh([target_date])
            if target_date != self._selected_schedule_date() or view.view_mode() != "day":
                return
            entries = [_lesson_to_entry(lesson) for lesson in result.lessons]
            source: SourceStatus = "online" if result.source == DataSource.ONLINE else "cache"
            updated_at = result.fetched_at.astimezone().strftime("%H:%M")
            view.set_schedule(entries, source=source, updated_at=updated_at)
            self._sync_dashboard_schedule(entries, source, updated_at)
            if source == "cache":
                self._set_status(f"Расписание загружено из кэша ({updated_at})", 4000)

        def on_error(message: str) -> None:
            if cached is None:
                view.set_error(message)
            self._set_status(f"Расписание: {message}", 5000)

        self._run_async(task, on_result=on_success, on_error=on_error)

    def _show_cached_day(
        self,
        view: Any,
        cached: ScheduleResult,
        *,
        source: SourceStatus = "cache",
    ) -> None:
        entries = [_lesson_to_entry(lesson) for lesson in cached.lessons]
        updated_at = cached.fetched_at.astimezone().strftime("%H:%M")
        view.set_schedule(entries, source=source, updated_at=updated_at)
        self._sync_dashboard_schedule(entries, source, updated_at)

    def _is_fresh(self, *date_strs: str) -> bool:
        now = time.monotonic()
        return all(self._schedule_fresh_until.get(d, 0.0) > now for d in date_strs)

    def _mark_fresh(self, date_strs: list[str]) -> None:
        deadline = time.monotonic() + _SCHEDULE_FRESH_SECONDS
        for d in date_strs:
            self._schedule_fresh_until[d] = deadline

    def _refresh_schedule_period(self, view: Any, *, force: bool = False) -> None:
        dates = view.visible_dates()
        fetch_dates = [d for d in dates if date.fromisoformat(d).weekday() != 6]

        cached_days = {
            d: result
            for d in fetch_dates
            if (result := self._schedule_service.get_cached_schedule(d)) is not None
        }
        covered = view.has_period(dates)
        is_fresh = self._auth_service.is_authenticated and self._is_fresh(*fetch_dates)
        period_source: SourceStatus = "online" if is_fresh else "cache"
        if not covered and len(cached_days) == len(fetch_dates):
            entries = {
                d: [_lesson_to_entry(lesson) for lesson in cached_days[d].lessons]
                if d in cached_days
                else []
                for d in dates
            }
            view.set_period(entries, source=period_source)
            covered = True

        if not self._auth_service.is_authenticated:
            if not covered:
                if cached_days:
                    entries = {
                        d: [_lesson_to_entry(lesson) for lesson in cached_days[d].lessons]
                        if d in cached_days
                        else []
                        for d in dates
                    }
                    view.set_period(entries, source="cache")
                else:
                    view.set_error("Требуется авторизация для загрузки расписания.")
            return

        if covered and not force and is_fresh:
            latest = max((c.fetched_at for c in cached_days.values()), default=None)
            updated_at = latest.astimezone().strftime("%H:%M") if latest is not None else None
            view.set_source_status("online", updated_at)
            return
        if not covered:
            view.set_loading("Загрузка расписания периода...")

        async def task() -> ScheduleRange:
            return await self._schedule_service.get_range(fetch_dates, force=force)

        def on_success(result: object) -> None:
            assert isinstance(result, ScheduleRange)
            entries: dict[str, list[ScheduleEntry]] = {d: [] for d in dates}
            for day, day_result in result.days.items():
                entries[day] = [_lesson_to_entry(lesson) for lesson in day_result.lessons]
            if not result.stale:
                self._mark_fresh(fetch_dates)
            source: SourceStatus = "cache" if result.stale else "online"
            view.set_period(entries, source=source, updated_at=datetime.now().strftime("%H:%M"))
            if result.failed:
                self._set_status(
                    f"Расписание: не удалось загрузить дней: {len(result.failed)}", 6000
                )

        def on_error(message: str) -> None:
            if not covered:
                view.set_error(message)
            self._set_status(f"Расписание: {message}", 5000)

        self._run_async(task, on_result=on_success, on_error=on_error)

    def refresh_progress(self) -> None:
        if self._demo_mode:
            self._apply_demo_progress()
            return

        view = self._window.progress_view()
        if not self._auth_service.is_authenticated:
            cached = self._progress_service.get_cached_visits()
            if cached is not None:
                entries = [_visit_to_entry(r) for r in cached.records]
                updated_at = cached.fetched_at.astimezone().strftime("%H:%M")
                self._call_if_present(
                    view, "set_entries", entries, source="cache", updated_at=updated_at
                )
                self._sync_dashboard_progress(entries, "cache", updated_at)
                return
            self._call_if_present(view, "set_error", "Требуется авторизация для загрузки оценок.")
            return

        self._call_if_present(view, "set_loading", "Загрузка оценок и посещаемости...")

        async def task() -> ProgressResult:
            return await self._progress_service.get_visits_with_source()

        def on_success(result: object) -> None:
            assert isinstance(result, ProgressResult)
            entries = [_visit_to_entry(r) for r in result.records]
            source: SourceStatus = "online" if result.source == DataSource.ONLINE else "cache"
            updated_at = result.fetched_at.astimezone().strftime("%H:%M")
            self._call_if_present(view, "set_entries", entries, source=source, updated_at=updated_at)
            self._sync_dashboard_progress(entries, source, updated_at)
            if source == "cache":
                self._set_status(f"Оценки загружены из кэша ({updated_at})", 4000)

        def on_error(message: str) -> None:
            self._call_if_present(view, "set_error", message)
            self._set_status(f"Оценки: {message}", 5000)

        self._run_async(task, on_result=on_success, on_error=on_error)

    def refresh_homework(self) -> None:
        if self._demo_mode:
            self._apply_demo_homework()
            return

        view = self._window.homework_view()
        if not self._auth_service.is_authenticated:
            cached = self._homework_service.get_cached_assignments()
            if cached is not None:
                entries = [_assignment_to_entry(a) for a in cached.assignments]
                updated_at = cached.fetched_at.astimezone().strftime("%H:%M")
                self._call_if_present(
                    view, "set_entries", entries, source="cache", updated_at=updated_at
                )
                self._sync_dashboard_homework(entries, "cache", updated_at)
                return
            self._call_if_present(
                view, "set_error", "Требуется авторизация для загрузки домашних заданий."
            )
            return

        self._call_if_present(view, "set_loading", "Загрузка списка домашних заданий...")
        self._set_status("Загрузка списка домашних заданий...")

        async def task() -> HomeworkResult:
            return await self._homework_service.fetch_assignments_with_source(
                include_attachments=False
            )

        def on_success(result: object) -> None:
            assert isinstance(result, HomeworkResult)
            entries = [_assignment_to_entry(a) for a in result.assignments]
            source: SourceStatus = "online" if result.source == DataSource.ONLINE else "cache"
            updated_at = result.fetched_at.astimezone().strftime("%H:%M")
            self._call_if_present(view, "set_entries", entries, source=source, updated_at=updated_at)
            self._sync_dashboard_homework(entries, source, updated_at)
            self._restore_homework_drafts(entries)
            if source == "cache":
                self._set_status(f"Домашние задания: из кэша ({len(entries)}, {updated_at})", 4000)
            else:
                self._set_status(f"Домашние задания: загружено {len(entries)}", 4000)

        def on_error(message: str) -> None:
            self._call_if_present(view, "set_error", message)
            self._set_status(f"Домашние задания: {message}", 5000)

        self._run_async(task, on_result=on_success, on_error=on_error)

    def _handle_submit_homework(
        self,
        assignment_id: str,
        comment: str,
        file_path: str,
        allow_overwrite: bool,
    ) -> None:
        if self._demo_mode:
            self._set_status("[DEMO] Отправка ответа отключена в демо-режиме", 4000)
            return

        async def task() -> dict[str, Any]:
            if file_path.strip():
                return await self._homework_service.upload_file(
                    assignment_id,
                    file_path,
                    comment=comment,
                    replace_mark_one=allow_overwrite,
                )
            return await self._homework_service.submit_comment(
                assignment_id,
                comment,
                replace_mark_one=allow_overwrite,
            )

        def on_success(_result: object) -> None:
            self._cache.delete("hw_draft", assignment_id)
            self._call_if_present(self._window.homework_view(), "clear_draft", assignment_id)
            self._set_status("Решение по домашнему заданию отправлено", 4000)
            self.refresh_homework()

        def on_error(message: str) -> None:
            self._set_status(f"Ошибка отправки ДЗ: {message}", 5000)

        self._run_async(task, on_result=on_success, on_error=on_error)

    def _restore_homework_drafts(self, entries: list[HomeworkEntry]) -> None:
        drafts: dict[str, tuple[str, str]] = {}
        for entry in entries:
            snap = self._cache.get("hw_draft", entry.assignment_id)
            if snap is not None and isinstance(snap.payload, dict):
                comment = str(snap.payload.get("comment") or "")
                file_path = str(snap.payload.get("file_path") or "")
                if comment.strip() or file_path.strip():
                    drafts[entry.assignment_id] = (comment, file_path)
        self._call_if_present(self._window.homework_view(), "set_drafts", drafts)

    def _handle_draft_changed(self, assignment_id: str, comment: str, file_path: str) -> None:
        if self._demo_mode or not assignment_id:
            return
        if not comment.strip() and not file_path.strip():
            self._cache.delete("hw_draft", assignment_id)
            return
        self._cache.put(
            "hw_draft",
            assignment_id,
            {"comment": comment, "file_path": file_path},
            ttl_days=90,
        )

    def _handle_preview_attachment(
        self,
        _assignment_id: str,
        filename: str,
        download_url: str,
    ) -> None:
        view = self._window.homework_view()
        if self._demo_mode:
            self._call_if_present(
                view,
                "show_attachment_preview",
                filename,
                f"[DEMO] Предпросмотр вложения «{filename}».\n\n"
                "В реальном режиме файл скачивается по требованию и разбирается через core.file_ingest.",
            )
            return

        if not download_url.strip():
            self._call_if_present(
                view,
                "show_attachment_preview",
                filename,
                "У этого вложения нет прямой ссылки для скачивания из API.",
            )
            return

        self._call_if_present(view, "set_attachment_loading", True)
        self._set_status(f"Загрузка вложения {filename}...")

        async def task() -> AttachmentAnalysis:
            return await self._homework_service.inspect_attachment(filename, download_url)

        def on_success(analysis: object) -> None:
            assert isinstance(analysis, AttachmentAnalysis)
            self._call_if_present(view, "set_attachment_loading", False)
            if analysis.extracted_text:
                body = analysis.extracted_text
            elif analysis.error_message:
                body = f"Не удалось извлечь текст: {analysis.error_message}"
            else:
                body = (
                    f"Тип файла: {analysis.content_type} ({analysis.extraction_status}).\n"
                    "Текстовое содержимое отсутствует."
                )
            self._call_if_present(view, "show_attachment_preview", filename, body)
            self._set_status(f"Вложение «{filename}» загружено", 3000)

        def on_error(message: str) -> None:
            self._call_if_present(view, "set_attachment_loading", False)
            self._set_status(f"Ошибка загрузки вложения: {message}", 5000)

        self._run_async(task, on_result=on_success, on_error=on_error)

    def _handle_open_attachment(
        self,
        _assignment_id: str,
        filename: str,
        download_url: str,
    ) -> None:
        view = self._window.homework_view()
        if self._demo_mode:
            self._call_if_present(
                view,
                "show_attachment_preview",
                filename,
                f"[DEMO] Вложение «{filename}» недоступно для скачивания в демо-режиме.",
            )
            return

        if not download_url.strip():
            self._call_if_present(
                view,
                "show_attachment_preview",
                filename,
                "Ссылка на скачивание вложения появится после обновления списка ДЗ онлайн (F5).",
            )
            return

        self._call_if_present(view, "set_attachment_loading", True)
        self._set_status(f"Скачивание файла {filename}...")

        async def task() -> Path:
            try:
                return await self._homework_service.download_attachment_to_disk(
                    filename,
                    download_url,
                    default_attachments_dir(),
                )
            except (JournalApiError, OSError, ValueError) as exc:
                raise RuntimeError(str(exc)) from exc

        def on_success(saved_path: object) -> None:
            assert isinstance(saved_path, Path)
            self._call_if_present(view, "set_attachment_loading", False)
            opened = QDesktopServices.openUrl(QUrl.fromLocalFile(str(saved_path)))
            if opened:
                self._set_status(f"Открыт файл: {saved_path.name}", 5000)
            else:
                self._set_status(f"Файл сохранён: {saved_path}", 6000)

        def on_error(message: str) -> None:
            self._call_if_present(view, "set_attachment_loading", False)
            self._set_status(f"Ошибка скачивания файла: {message}", 5000)

        self._run_async(task, on_result=on_success, on_error=on_error)

    def _apply_demo_schedule(self) -> None:
        view = self._window.schedule_view()
        demo_entries = _demo_schedule_entries()
        self._sync_dashboard_schedule(demo_entries, "cache", "[DEMO]", is_demo=True)
        if view.view_mode() == "day":
            view.set_schedule(demo_entries, source="cache", updated_at="[DEMO]")
            return
        entries = {
            d: demo_entries if date.fromisoformat(d).weekday() < 5 else []
            for d in view.visible_dates()
        }
        view.set_period(entries, source="cache", updated_at="[DEMO]")

    def _apply_demo_progress(self) -> None:
        view = self._window.progress_view()
        entries = [_visit_to_entry(r) for r in _demo_visits()]
        self._call_if_present(view, "set_entries", entries, source="cache", updated_at="[DEMO]")
        self._sync_dashboard_progress(entries, "cache", "[DEMO]", is_demo=True)

    def _apply_demo_homework(self) -> None:
        view = self._window.homework_view()
        entries = [_assignment_to_entry(a) for a in _demo_assignments()]
        self._call_if_present(view, "set_entries", entries, source="cache", updated_at="[DEMO]")
        self._sync_dashboard_homework(entries, "cache", "[DEMO]", is_demo=True)

    def _sync_dashboard_schedule(
        self,
        entries: list[ScheduleEntry],
        source: SourceStatus,
        updated_at: str | None = None,
        *,
        is_demo: bool = False,
    ) -> None:
        dash = getattr(self._window, "dashboard_view", lambda: None)()
        if dash is not None:
            self._call_if_present(dash, "set_schedule_data", entries)
            self._call_if_present(dash, "set_source_status", source, updated_at, is_demo=is_demo)

    def _sync_dashboard_progress(
        self,
        entries: list[ProgressEntry],
        source: SourceStatus,
        updated_at: str | None = None,
        *,
        is_demo: bool = False,
    ) -> None:
        dash = getattr(self._window, "dashboard_view", lambda: None)()
        if dash is not None:
            self._call_if_present(dash, "set_progress_data", entries)
            self._call_if_present(dash, "set_source_status", source, updated_at, is_demo=is_demo)

    def _sync_dashboard_homework(
        self,
        entries: list[HomeworkEntry],
        source: SourceStatus,
        updated_at: str | None = None,
        *,
        is_demo: bool = False,
    ) -> None:
        active_count = sum(1 for e in entries if _status_bucket(e) == "active")
        self._call_if_present(self._window, "set_homework_badge", active_count)
        dash = getattr(self._window, "dashboard_view", lambda: None)()
        if dash is not None:
            self._call_if_present(dash, "set_homework_data", entries)
            self._call_if_present(dash, "set_source_status", source, updated_at, is_demo=is_demo)

    def _selected_schedule_date(self) -> str:
        view = self._window.schedule_view()
        getter = getattr(view, "selected_date", None)
        if callable(getter):
            selected = getter()
            if isinstance(selected, str) and selected:
                return selected
        return date.today().isoformat()

    def _set_status(self, message: str, timeout_ms: int = 0) -> None:
        status_bar = self._window.statusBar()
        if status_bar is not None:
            status_bar.showMessage(message, timeout_ms)

    @staticmethod
    def _call_if_present(target: Any, method_name: str, *args: Any, **kwargs: Any) -> bool:
        method = getattr(target, method_name, None)
        if callable(method):
            method(*args, **kwargs)
            return True
        return False

    def _run_async(
        self,
        coro_fn: Callable[[], Coroutine[Any, Any, Any]],
        *,
        on_result: Callable[[object], None],
        on_error: Callable[[str], None],
    ) -> AsyncWorker:
        worker = AsyncWorker(coro_fn)
        self._active_workers.add(worker)
        worker.signals.result.connect(on_result)
        worker.signals.error.connect(lambda msg: on_error(self._format_error(msg)))
        worker.signals.finished.connect(lambda: self._active_workers.discard(worker))
        self._thread_pool.start(worker)
        return worker

    @staticmethod
    def _format_error(message: str) -> str:
        if not message:
            return "Неизвестная ошибка."
        return message


def format_exception_message(exc: Exception) -> str:
    """Convert storage/API exceptions into concise user-facing Russian messages."""
    if isinstance(exc, VaultDecryptionError):
        return "Неверный мастер-пароль или повреждён vault.enc."
    if isinstance(exc, VaultFormatError) and "does not exist" in str(exc).lower():
        return "Хранилище vault.enc ещё не создано. Войдите по логину и паролю."
    if isinstance(exc, (VaultFormatError, VaultError)):
        return f"Ошибка хранилища: {exc}"
    if isinstance(exc, AuthenticationError):
        return "Неверный логин или пароль."
    if isinstance(exc, JournalApiError):
        return str(exc)
    logger.warning("Unexpected controller error: %s", exc)
    return str(exc) or exc.__class__.__name__
