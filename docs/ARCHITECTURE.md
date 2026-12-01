# Архитектура Journal Desktop

Документация описывает планируемую архитектуру и модули десктопного приложения **Journal Desktop**.

## 1. Общие принципы
- **Разделение слоёв:** UI (PySide6) не выполняет сетевые запросы напрямую в главном потоке — вся работа с API идёт через сервисный/сетевой слой в фоне, чтобы интерфейс оставался отзывчивым.
- **Безопасность:** Пароль не сохраняется на диске. Токен (`access_token`) хранится в системном хранилище учётных данных через `keyring` и не логируется в открытом виде.
- **Отказоустойчивость:** Сетевой клиент использует явные таймауты, валидацию ответов через Pydantic-модели и корректную обработку ошибок (`401 Unauthorized`, сетевые сбои).

## 2. Планируемая структура модулей (`src/`)
- `src/main.py` — точка входа, инициализация приложения PySide6 и главного окна.
- `src/api/` — клиент для `https://msapi.top-academy.ru/api/v2`, схемы Pydantic, работа с заголовками и токеном.
- `src/storage/` — обёртка над `keyring` и локальными настройками пользователя (без секретов).
- `src/ui/` — окна, виджеты и экраны приложения (авторизация, расписание, оценки и посещаемость, статистика, рейтинг, отзывы).
- `tests/` — модульные тесты API-клиента и бизнес-логики (с моками HTTP-ответов).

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
