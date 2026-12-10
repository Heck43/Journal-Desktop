# Архитектура Journal Desktop

Документация описывает планируемую архитектуру и модули десктопного приложения **Journal Desktop**.

## 1. Общие принципы
- **Разделение слоёв:** UI (PySide6) не выполняет сетевые запросы напрямую в главном потоке — вся работа с API идёт через сервисный/сетевой слой в фоне, чтобы интерфейс оставался отзывчивым.
- **Безопасность:** Пароль не сохраняется на диске. Токен (`access_token`) хранится в системном хранилище учётных данных через `keyring` и не логируется в открытом виде.
- **Отказоустойчивость:** Сетевой клиент использует явные таймауты, валидацию ответов через Pydantic-модели и корректную обработку ошибок (`401 Unauthorized`, сетевые сбои).

## 2. Структура модулей (`src/`)
- `src/core/` — конфигурация (`config.py`, `pydantic-settings`), безопасный разбор вложений (`file_ingest.py`) и локальная проверка уникальности (`uniqueness.py`).
- `src/api/` — единый асинхронный `httpx`-клиент для `https://msapi.top-academy.ru/api/v2` (`client.py`, `endpoints.py`, `schemas.py`, `exceptions.py`) и адаптер домашних заданий (`homework_adapter.py`) поверх единого `Bearer`-токена.
- `src/storage/` — безопасное хранение учётных данных (`secrets.py`, `vault.py` с `EncryptedCredentialsVault` на `Argon2id` + `AES-256-GCM` и атомарной записью в `vault.enc`, детали в [docs/SECURITY_VAULT_PLAN.md](SECURITY_VAULT_PLAN.md)) и кэш SQLite (`db.py`, `models.py`).
- `src/services/` — сервисный слой (`auth_service.py`, `schedule_service.py`, `progress_service.py`, `homework_service.py`) поверх `JournalApiClient` и `TopAcademyAdapter` с `access_token` только в RAM, переавторизацией при `401` и статусами источника данных (`online` / `cache`).
- `src/ui/` и `src/main.py` — слой десктопного GUI на PySide6 (`theme.py`, `workers.py` на `QThreadPool`, `controller.py`, `login_dialog.py`, `schedule_view.py`, `progress_view.py`, `homework_view.py`, `main_window.py`).
- `tests/` — модульные тесты API-клиента, адаптера ДЗ, `EncryptedCredentialsVault` и `keyring`, сервисного слоя, headless smoke-тесты PySide6 UI, разбора вложений и уникальности.

Поэтапный план развития до релиза `v1.0.0` зафиксирован в [docs/ROADMAP.md](ROADMAP.md).

## 3. Используемые эндпоинты API (`msapi.top-academy.ru/api/v2`)
Базовый набор эндпоинтов (по данным анализа `ittopjournal-Python-SDK`):
- `POST /auth/login` — получение `access_token` (требует `login`, `password`, `application_key`).
- `GET /settings/user-info` — профиль студента и группа.
- `GET /schedule/operations/get-by-date?date_filter=YYYY-MM-DD` — расписание на дату.
- `GET /progress/operations/student-visits` — посещения и оценки.
- `GET /dashboard/chart/average-progress` — динамика среднего балла.
- `GET /dashboard/chart/attendance` — статистика посещаемости.
- `GET /dashboard/progress/leader-group` — рейтинг в группе.
- `GET /dashboard/progress/leader-stream` — рейтинг на потоке.
- `GET /reviews/index/list` — отзывы о студенте.
- `GET /feedback/students/evaluate-lesson-list` — пары, ожидающие оценки.
