"""Tests for LocalCacheStore SQLite persistence and offline fallback across services and UI."""

from __future__ import annotations

import os
import sqlite3
from datetime import UTC, datetime, timedelta
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import httpx
import pytest
from PySide6.QtWidgets import QApplication

from api.client import JournalApiClient
from api.schemas import DiaryAssignment, DiaryAttachment, ScheduleLesson, VisitRecord
from services.homework_service import HomeworkService
from services.progress_service import ProgressService
from services.schedule_service import DataSource, ScheduleService
from storage.cache import SCHEMA_VERSION, LocalCacheStore
from storage.vault import EncryptedCredentialsVault
from ui.controller import AppController
from ui.main_window import MainWindow


def test_local_cache_store_persists_across_restarts_and_prunes_expired(tmp_path: Path) -> None:
    db_path = tmp_path / "journal.db"
    store = LocalCacheStore(db_path)

    now = datetime.now(UTC)
    store.put("schedule", "2026-12-10", [{"subject_name": "Python"}], fetched_at=now, ttl_days=7)
    store.put(
        "schedule",
        "2026-01-01",
        [{"subject_name": "Old"}],
        fetched_at=now - timedelta(days=30),
        ttl_days=1,
    )

    with sqlite3.connect(db_path) as conn:
        assert conn.execute("PRAGMA user_version;").fetchone()[0] == SCHEMA_VERSION

    reopened = LocalCacheStore(db_path)
    fresh = reopened.get("schedule", "2026-12-10")
    assert fresh is not None
    assert fresh.payload == [{"subject_name": "Python"}]
    assert not fresh.is_expired

    assert reopened.get("schedule", "2026-01-01") is None
    stale = reopened.get("schedule", "2026-01-01", allow_expired=True)
    assert stale is not None and stale.is_expired

    removed = reopened.prune_expired()
    assert removed == 1
    assert reopened.get("schedule", "2026-01-01", allow_expired=True) is None


def test_local_cache_store_recovers_from_corrupt_json(tmp_path: Path) -> None:
    db_path = tmp_path / "journal.db"
    store = LocalCacheStore(db_path)
    store.put("progress", "visits", [{"spec_name": "SQL"}])

    with sqlite3.connect(db_path) as conn:
        conn.execute(
            "UPDATE cache_entries SET payload_json = ? WHERE namespace = 'progress';",
            ("{broken-json",),
        )

    assert store.get("progress", "visits") is None


@pytest.mark.asyncio
async def test_services_persist_to_sqlite_and_fallback_offline(tmp_path: Path) -> None:
    db_path = tmp_path / "journal.db"
    cache = LocalCacheStore(db_path)
    fail_network = False

    def handler(request: httpx.Request) -> httpx.Response:
        if fail_network:
            return httpx.Response(503, json={"message": "offline"})
        if request.url.path.endswith("/schedule/operations/get-by-date"):
            return httpx.Response(
                200,
                json=[
                    {
                        "date": "2026-12-10",
                        "lesson": 1,
                        "started_at": "09:00",
                        "finished_at": "10:30",
                        "subject_name": "Python",
                        "teacher_name": "Иванов И.И.",
                        "room_name": "304",
                    }
                ],
            )
        if request.url.path.endswith("/progress/operations/student-visits"):
            return httpx.Response(
                200,
                json=[
                    {
                        "date_visit": "2026-12-10",
                        "spec_name": "Python",
                        "status_was": 1,
                        "class_work_mark": 12,
                    }
                ],
            )
        if request.url.path.endswith("/homework/operations/list"):
            return httpx.Response(
                200,
                json=[
                    {
                        "id": 77,
                        "name_spec": "Python",
                        "theme": "SQLite cache",
                        "comment": "Реализуйте оффлайн-кэш",
                        "completion_time": "2026-12-15",
                    }
                ],
            )
        return httpx.Response(404, json={"message": "not found"})

    client = JournalApiClient(transport=httpx.MockTransport(handler))
    client.set_token("tok-cache-test")

    try:
        schedule_svc = ScheduleService(client, cache=cache)
        progress_svc = ProgressService(client, cache=cache)
        homework_svc = HomeworkService(client, cache=cache)

        s_online = await schedule_svc.get_schedule("2026-12-10")
        p_online = await progress_svc.get_visits_with_source()
        h_online = await homework_svc.fetch_assignments_with_source(include_attachments=False)

        assert s_online.source == DataSource.ONLINE and len(s_online.lessons) == 1
        assert p_online.source == DataSource.ONLINE and len(p_online.records) == 1
        assert h_online.source == DataSource.ONLINE and len(h_online.assignments) == 1

        # Simulate full app restart with network outage: fresh services reading from SQLite
        fail_network = True
        reopened_cache = LocalCacheStore(db_path)
        s_offline = await ScheduleService(client, cache=reopened_cache).get_schedule("2026-12-10")
        p_offline = await ProgressService(client, cache=reopened_cache).get_visits_with_source()
        h_offline = await HomeworkService(client, cache=reopened_cache).fetch_assignments_with_source()

        assert s_offline.source == DataSource.CACHE
        assert s_offline.lessons[0].subject_name == "Python"
        assert p_offline.source == DataSource.CACHE
        assert p_offline.records[0].class_work_mark == 12
        assert h_offline.source == DataSource.CACHE
        assert h_offline.assignments[0].title == "SQLite cache"
    finally:
        await client.aclose()


def test_homework_cache_strips_attachment_raw_bytes(tmp_path: Path) -> None:
    cache = LocalCacheStore(tmp_path / "journal.db")
    hw = DiaryAssignment(
        subject="Python",
        title="Binary test",
        instructions="Check stripping",
        source_id="hw-99",
        attachments=[
            DiaryAttachment(
                filename="task.pdf",
                source_key="k1",
                raw_bytes=b"%PDF-1.7-secret-binary",
            )
        ],
    )
    from services.homework_service import _serialize_assignment_for_cache

    serialized = _serialize_assignment_for_cache(hw)
    cache.put("homework", "list", [serialized])
    raw_row = cache.get("homework", "list")
    assert raw_row is not None
    assert "raw_bytes" not in raw_row.payload[0]["attachments"][0]


def test_controller_warm_loads_cached_views_on_startup(tmp_path: Path) -> None:
    app = QApplication.instance() or QApplication([])
    assert isinstance(app, QApplication)

    cache = LocalCacheStore(tmp_path / "journal.db")
    window = MainWindow()
    target_date = window.schedule_view().selected_date()

    cache.put(
        "schedule",
        target_date,
        [
            ScheduleLesson(
                date=target_date,
                lesson=1,
                started_at="09:00",
                finished_at="10:30",
                subject_name="Оффлайн пара",
                room_name="101",
            ).model_dump(mode="json")
        ],
    )
    cache.put(
        "progress",
        "visits",
        [
            VisitRecord(
                date_visit=target_date,
                spec_name="Оффлайн предмет",
                status_was=1,
                class_work_mark=11,
            ).model_dump(mode="json")
        ],
    )
    cache.put(
        "homework",
        "list",
        [
            DiaryAssignment(
                subject="Оффлайн ДЗ",
                title="Задача из кэша",
                instructions="Доступно без сети",
                source_id="cached-1",
            ).model_dump(mode="json", exclude={"attachments": {"__all__": {"raw_bytes"}}})
        ],
    )

    controller = AppController(
        window,
        vault=EncryptedCredentialsVault(tmp_path / "vault.enc"),
        cache=cache,
    )
    try:
        assert window.schedule_view().source_status() == "cache"
        assert window.schedule_view().row_count() == 1
        assert window.progress_view().source_status() == "cache"
        assert window.progress_view().visible_row_count() == 1
        assert window.homework_view().source_status() == "cache"
        assert window.homework_view().visible_count() == 1
        assert not controller.is_demo_mode
    finally:
        window.close()
