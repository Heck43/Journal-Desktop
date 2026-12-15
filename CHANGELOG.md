# Changelog

Все заметные изменения в этом проекте документируются в этом файле.
Формат основан на [Keep a Changelog](https://keepachangelog.com/ru/1.1.0/),
и проект придерживается [Semantic Versioning](https://semver.org/).

## [Unreleased]

### Fixed
- Повторный аудит и исправления `anti-slop-4.1.0` (`anti-slop/audit-001-2026-12-15.md`):
  - `src/ui/theme.py`: повышен контраст до WCAG AA (>= 4.5:1) для `#hwInfoBtn` (`#5C6B7A`), `#calendarDay` (`#1E293B` на `#9BBDB7` и `#FFFFFF` на `#007A8C`), `success_fg` (`#006974`), `error_fg` (`#B91C1C`), `rail_muted` (`#9FB3C3`), `text_muted` (`#57667A`) и `hwBucket="submitted"` (`#0369A1`); добавлены `:focus`-индикаторы для списков, таблиц, комбобокса, `_HomeworkCard` и `_DropZoneFrame`; унифицирован `border-radius: 8px` для `QLineEdit` и `QComboBox`; убраны декоративные `/* ---- ... ---- */` разделители.
  - `src/ui/controller.py`, `src/ui/dashboard_view.py`, `src/ui/homework_view.py`, `src/ui/progress_view.py`, `src/ui/schedule_view.py`: заменено длинное тире (`—`) на `-` в плейсхолдерах и пустых значениях UI, удалены декоративные `# ----` комментарии.
  - `src/ui/homework_view.py`, `src/ui/main_window.py`, `src/ui/schedule_view.py`, `src/ui/dashboard_view.py`, `src/ui/login_dialog.py`, `src/ui/progress_view.py`: добавлена клавиатурная активация (`StrongFocus`, `Enter`/`Space`) для `_HomeworkCard` и `_DropZoneFrame`, `PointingHandCursor` для всех `QPushButton` (`apply_pointing_cursors`) и `setAccessibleName` для иконочных кнопок.
- Визуальные и UX-дефекты PySide6 GUI по правилам `anti-slop-4.1.0`:
  - `src/ui/progress_view.py`, `src/ui/theme.py`: устранена вертикальная обрезка строк предметов в левом списке `ProgressView` (убран конфликт `padding` элемента списка и отступов виджета, добавлен расчёт `sizeHint`).
  - `src/ui/homework_view.py`: убрана обрезка 2-й строки темы на карточках `_HomeworkCard`, заменён декоративный эмодзи `📄` на векторную иконку документа (`_make_doc_pixmap`), кнопка отмены в `HomeworkSubmitDialog` переименована в «Закрыть», длинные имена вложений сокращаются с полным именем в tooltip; сетка карточек отслеживает изменение размера viewport и расширяет карточки (`200–280px`) на всю ширину окна; hover-оверлей карточки смещён ниже шапки (не перекрывает кнопку `i`) и использует подписанные кнопки `↓ Задание` и `↑ Сдать` / `↑ Открыть`.
  - `src/ui/schedule_view.py`, `src/ui/theme.py`: исправлены кнопки навигации `‹` / `›` (`#iconNavBtn`), которые раньше обрезались горизонтальным padding до пустых белых квадратов; подпись «Окно» в сводке дня заменена на «Время занятий».
  - `src/ui/dashboard_view.py`: исправлена ось Y графиков (`0..5` без пропуска `3`), отступы оси X от `0` и даунсэмплинг плотных серий (>45 точек), чтобы графики оставались читаемыми.
  - `src/ui/main_window.py`: заменён нечитаемый символ `⎆` в свёрнутом сайдбаре на векторную иконку аккаунта (`_make_nav_icon("account")`), бейдж активных ДЗ перенесён поверх кнопки без сжатия иконки, скрыты дублирующие кнопки «Обновить» внутри разделов (оставлена единая кнопка `Обновить  F5` в верхней панели).
  - `src/ui/theme.py`: повышен контраст бейджей (`warning_fg`, `demo_fg`), метаданных на мятном фоне (`#headerMetaText`), кнопок `#secondaryMutedButton` и `#primaryButton:disabled` до WCAG AA, добавлены видимые `:focus`-индикаторы для клавиатурной навигации.
  - `src/api/homework_adapter.py`: убраны длинные тире (`—`) из пользовательских сообщений и исправлена неточная подсказка о кнопках вложения («Просмотреть» / «Открыть файл» ниже).

### Added
- GitHub Actions CI (`.github/workflows/ci.yml`): автоматический запуск `ruff check`, `pytest` (в `offscreen`-режиме) и сборки `dist/JournalDesktop.exe` на `windows-latest`.
- `DESIGN.md`: зафиксировано направление дизайна (`Dial: ENERGY 1 / RHYTHM 2 / MOTION 1`), палитра, иерархия радиусов, политика иконок и обоснование светлой темы.
- Экран «Главная» (`src/ui/dashboard_view.py` — `DashboardView`): сводка реальных данных из журнала (средний балл с плавным графиком динамики, процент посещаемости с графиком, счётчики ДЗ по статусам «Текущие / Проверено / На проверке / Просрочено» и ближайшие пары).

## [1.0.0] - 2026-12-16

### Added
>>>>>>> 5e94db9 (chore: add GitHub Actions CI and prepare v1.0.0 release)
- Модуль анимаций и плавной прокрутки `src/ui/motion.py` (`SmoothScroller` / `install_smooth_scroll` и `StackFadeTransition`) и тесты `tests/test_motion.py`:
  - Попиксельная плавная прокрутка с easing (`OutCubic`) и поддержкой тачпада подключена к спискам, таблицам и областям прокрутки в «Расписании», «Оценках» и «Домашних заданиях».
  - Плавные fade-переходы между разделами в `MainWindow` и режимами «День / Неделя / Месяц» в `ScheduleView` с автоматической очисткой `QGraphicsOpacityEffect` после завершения или прерывания анимации.

### Removed
- Кнопка и шкала «Проверить уникальность» (`#uniquenessBar`), модуль `core/uniqueness.py` и его тесты: список ответов для сравнения нигде не заполнялся, поэтому проверка всегда показывала «100% уникально», а файлы не анализировала.

### Changed
- Полный редизайн PySide6 GUI под светлую палитру веб-версии **Journal Mint Light** (`src/ui/theme.py`, `main_window.py`, `schedule_view.py`, `progress_view.py`, `homework_view.py`, `controller.py`):
  - Мятно-бирюзовый фон (`#91BCB4`), белые карточки (`#FFFFFF`), бирюзовые акценты (`#00838F`) и тёмный сине-графитовый сайдбар (`#1F2D3A`) с кнопкой сворачивания/разворачивания и красным бейджем количества активных ДЗ.
  - Белая верхняя панель (`#topBar`) с профилем студента справа и навигацией по 4 разделам (`Главная`, `Расписание`, `Оценки`, `Домашние задания`, хоткеи `Alt+1–4`).
  - Календарь месяца в `ScheduleView` оформлен в белом контейнере с тёмно-бирюзовыми заголовками `пн–вс`, голубыми днями с парами (`#00B4D8`) и мятными пустыми днями.
  - Экран «Домашние задания» (`src/ui/homework_view.py`) переделан в адаптивную сетку вертикальных карточек, сгруппированных по секциям (`Просрочено`, `Текущие`, `На проверке`, `Проверено`), с круглыми бейджами оценок, цветными футерами, подсказками `(i)`, hover-оверлеем действий и модальным окном сдачи `HomeworkSubmitDialog` с drag-and-drop зоной.
- Экран «Оценки» (`src/ui/progress_view.py`): переделан в 2-колоночный мастер-деталь — слева все предметы со средним баллом, прогресс-баром, количеством оценок и пропусков и живым поиском по предмету (без обрезки до топ-6); справа журнал выбранного предмета (или всех предметов) с пилюлями фильтров «Все / С оценкой / Пропуски» со счётчиками, компактными строками, цветовой подсветкой оценок и пропусков, датами в формате `ДД.ММ.ГГГГ` и пересчётом верхних карточек под выбранный предмет. В `src/ui/controller.py` добавлен статус посещаемости «Опоздал» (`status_was == 2`).
- Экран «Домашние задания» (`src/ui/homework_view.py`): активные задания сверху (ближайший срок, затем просроченные красным), сданные и проверенные приглушены и ниже; в строке списка первым идёт название, затем предмет и срок («просрочено», «сегодня», «завтра»); на пилюлях фильтров показаны счётчики; поиск объединён с выбором предмета через автодополнение по подстроке (`QCompleter` + кнопка `#subjectsToggleBtn`).
- Форма сдачи: основной способ — «Выбрать файл», комментарий необязателен, «Отправить решение» активна только при наличии файла или текста.
- У сданных и проверенных заданий отображается «Ваша сдача» (файл и текст из журнала); `DiaryAssignment` получил поля `submitted_answer` и `submitted_filename`.
- Полностью переписан интерфейс PySide6 с нуля в единой тёмной архитектуре **Linear Precision Dark** (`src/ui/theme.py`, `main_window.py`, `schedule_view.py`, `progress_view.py`, `homework_view.py`, `login_dialog.py`):
  - Новая оболочка `MainWindow`: узкий навигационный rail (`#navRail`) с кнопками разделов и хоткеями `G S / G P / G H`, док аккаунта с монограммой (`#avatarBadge`), единая верхняя полоса с хлебными крошками (`#topBar`), командная палитра `Ctrl+K` (`CommandPaletteDialog`) и горячие клавиши `Alt+1–3`, `F5`.
  - 2-колоночный экран расписания (`src/ui/schedule_view.py`): 7-дневная полоса недели (`#weekToolbar`), плоский таймлайн пар с разделителями (`#timelineSurface`) и правая панель сводки дня (`#daySummaryPanel`).
  - Экран успеваемости (`src/ui/progress_view.py`): 3 метрики (`#metricTile`), панель шкал прогресса по предметам с авто-масштабированием 5/12 (`#subjectMasteryPanel`) и таблица журнала без сетки.
  - Трекер домашних заданий (`src/ui/homework_view.py`): сегментированные пилюли фильтров (`#filterPill`), лента задач, инспектор (`#hwInspectorCard`, `#hwStatusBadge`, `#hwFeedbackCard`) и composer-панель с визуальной шкалой уникальности (`#uniquenessBar`).
  - Стековый тёмный диалог входа/разблокировки (`src/ui/login_dialog.py`, `#loginCard`).
  - Добавлено 13 новых offscreen PySide6-тестов (`tests/test_ui_smoke.py`, `tests/test_progress_view.py`, `tests/test_homework_view.py`).

### Added
- Режимы расписания «Месяц / Неделя / День» (`src/ui/schedule_view.py`): календарная сетка месяца с подсветкой дней с парами и числом пар, недельный вид по колонкам Пн–Вс, навигация `‹ ДЕКАБРЬ 2026 ›`, переход в день по клику. Данные месяца/недели загружаются через `ScheduleService.get_range` (параллельно по дням, прошедшие дни берутся из SQLite-кэша, воскресенья не запрашиваются) и подключены в `AppController` вместе с демо-режимом. Режим по умолчанию — «День». Тесты: `tests/test_schedule_modes.py`.
- Автовход без повторного ввода логина и пароля:
  - Чекбокс «Запомнить вход (автовход)» в `LoginDialog` (`src/ui/login_dialog.py`), сохранение учётных данных в системном хранилище Windows Credential Manager через `SecretStorage` (`src/storage/secrets.py`) и автоматический вход при запуске (`AppController.startup_auth` в `src/ui/controller.py` и `src/main.py`).
- Открытие вложений ДЗ во внешней программе:
  - Кнопка «Открыть файл» в `HomeworkView` (`src/ui/homework_view.py`), скачивание файла в `%LOCALAPPDATA%\JournalDesktop\attachments\` с автоопределением расширения (`HomeworkService.download_attachment_to_disk`) и открытие через `QDesktopServices.openUrl` в приложении по умолчанию (PDF, код, архивы, изображения).
- Автосохранение черновиков ДЗ и ленивый предпросмотр вложений:
  - Автоматическое сохранение и восстановление черновика ответа (текст + путь к файлу) по каждому заданию в `LocalCacheStore` (`namespace="hw_draft"`) с автоочисткой после успешной отправки (`src/ui/homework_view.py`, `src/ui/controller.py`).
  - Кнопка «Просмотреть» для вложений ДЗ с ленивой загрузкой по требованию (`HomeworkService.inspect_attachment`) и разбором текста через `core.file_ingest.analyze_attachment`.
  - Набор тестов в `tests/test_homework_drafts_attachments.py`.
- Локальный SQLite оффлайн-кэш (`src/storage/cache.py` — `LocalCacheStore` в `%LOCALAPPDATA%\JournalDesktop\journal.db`):
  - Версионирование схемы (`PRAGMA user_version = 1`), режим `WAL`, политика TTL (`14` / `30` дней), автоочистка `prune_expired()` и самовосстановление при повреждённом JSON без хранения паролей, токенов и бинарных `raw_bytes`.
  - Интеграция в `ScheduleService`, `ProgressService` (`ProgressResult`, `get_visits_with_source`), `HomeworkService` (`HomeworkResult`, `fetch_assignments_with_source`) и `AppController` (мгновенная загрузка из кэша при старте и оффлайн-фолбэк с бейджем `Кэш` и временем обновления).
  - Набор тестов в `tests/test_cache.py`.
- Сборка автономного Windows-приложения `dist/JournalDesktop.exe` на базе PyInstaller:
  - Скрипт `scripts/build_exe.py` (режимы `--onefile` по умолчанию и `--onedir`, генерация иконки `J`, исключение неиспользуемых модулей PySide6, hidden import `keyring.backends.Windows`).
  - Поддержка Windows `AppUserModelID` и флага `--smoke-check` в `src/main.py`, optional-зависимость `build` (`pyinstaller>=6.10.0`) в `pyproject.toml`, инструкция сборки в `docs/DEVELOPMENT.md`.
- Полноценный интерактивный прототип PySide6 GUI:
  - Навигация по датам (`<`, `QDateEdit`, `Сегодня`, `>`) в `src/ui/schedule_view.py`.
  - Экран «Оценки и посещаемость» (`src/ui/progress_view.py`) со сводкой среднего балла/посещаемости и живыми фильтрами (`tests/test_progress_view.py`).
  - Экран «Домашние задания» (`src/ui/homework_view.py`) в формате master-detail со списком, фильтрами, черновиком, проверкой уникальности и подтверждением `mark=1` (`tests/test_homework_view.py`).
  - `AppController` (`src/ui/controller.py`), профиль студента и `QStatusBar` в `src/ui/main_window.py`, связка с `EncryptedCredentialsVault` и сервисами, плюс явный `[DEMO]`-режим в `LoginDialog` (`tests/test_app_controller.py`).
- Скилл `.agents/skills/anti-ai-slop/SKILL.md` для контроля качества Python/PySide6 кода и UI.
- `EncryptedCredentialsVault` (`src/storage/vault.py`, примитивы `Argon2id` + `AES-256-GCM` в `src/storage/secrets.py`) с атомарной записью `vault.enc` (`os.replace`), привязкой заголовка через AAD и тестами в `tests/test_vault.py`.
- Сервисный слой `src/services/` (`AuthService`, `ScheduleService`, `ProgressService`, `HomeworkService`) и строгие Pydantic v2 модели `UserInfo`, `ScheduleLesson`, `VisitRecord` (`extra="ignore"`) в `src/api/schemas.py` с тестами в `tests/test_services.py`.
- Каркас десктопного UI на PySide6 (`src/main.py`, `src/ui/theme.py`, `src/ui/workers.py`, `src/ui/login_dialog.py`, `src/ui/schedule_view.py`, `src/ui/main_window.py`) с offscreen smoke-тестами в `tests/test_ui_smoke.py`.
- Документация планирования и разработки: созданы [docs/ROADMAP.md](docs/ROADMAP.md) (6-недельный план, P0/P1/P2, вертикальный срез UI, GitHub Projects как единый источник статусов) и [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md).
- Спецификация безопасности [docs/SECURITY_VAULT_PLAN.md](docs/SECURITY_VAULT_PLAN.md): модель угроз и план реализации `EncryptedCredentialsVault` (`Argon2id` + `AES-256-GCM`, хранение `access_token` только в RAM, опциональный режим `dpapi_auto`).
- Единое асинхронное ядро в `src/` на ветке `feat/merge-cores`:
  - `src/api/` (`JournalApiClient`, `TopAcademyAdapter`, `endpoints.py`, `schemas.py`, `exceptions.py`) на базе `httpx` + Pydantic v2 с единым `Bearer`-токеном для всех эндпоинтов, включая список ДЗ, загрузку файлов (`multipart`) и удаление/переотправку с `mark=1`.
  - `src/storage/` (`SecretStorage` на `keyring` и SQLAlchemy/SQLite модели в `db.py`, `models.py`).
  - `src/core/` (`Settings` на `pydantic-settings`, `file_ingest.py`, `uniqueness.py`).
- Набор модульных тестов в `tests/` (`test_api_client.py`, `test_homework_adapter.py`, `test_file_ingest.py`, `test_secrets.py`, `test_uniqueness.py`).
- Документация проекта: создан `docs/ARCHITECTURE.md` с описанием архитектуры, модулей и эндпоинтов API.

### Changed
- Оптимизирована загрузка входа и домашних заданий:
  - `AuthService` (`src/services/auth_service.py`) кэширует `application_key` в рамках сессии вместо повторного скачивания JS-бандла.
  - `fetch_assignments` (`src/api/homework_adapter.py`) и `HomeworkService` (`src/services/homework_service.py`) поддерживают `include_attachments=False` — список ДЗ больше не скачивает все бинарные вложения заранее.
  - В `LoginDialog`, `ScheduleView`, `ProgressView` и `HomeworkView` добавлен анимированный `QProgressBar` на экранах загрузки и статус количества загруженных ДЗ в `statusBar`.
- Полностью переработан интерфейс (`src/ui/theme.py`, `schedule_view.py`, `progress_view.py`, `homework_view.py`):
  - Расписание переведено с таблицы на вертикальный таймлайн пар (`#lessonRow`), убрана перекрывающая стрелка `QDateEdit`.
  - Оценки и посещаемость получили 3 KPI-карточки (`#statCard`) с прогресс-баром посещаемости.
  - Домашние задания переведены на 2-строчный список (`#hwList`) слева и прокручиваемую (`QScrollArea`) панель деталей справа без наложений.
- Доработан дизайн PySide6 UI (`src/ui/theme.py`, `main_window.py`, `schedule_view.py`, `progress_view.py`, `homework_view.py`): добавлена тёмная тема по умолчанию и переключатель Тёмная/Светлая в сайдбаре, убраны сетка и фокус-рамки ячеек таблиц, увеличены отступы и ширина колонок дат/времени (`QDateEdit`, `Время`, `Дата`, `Срок`) и сбалансирован сплиттер в ДЗ.
- `cli.py` переведён на единый `JournalApiClient` и `SecretStorage` (`keyring`), добавлена команда просмотра ДЗ (`get_homeworks_list`).
- `pyproject.toml` обновлён под `journal-desktop` (`Python >=3.11`, `httpx`, `pydantic`, `pydantic-settings`, `sqlalchemy`, `keyring`, `pytest`, `ruff`).

### Removed
- Удалены устаревший пакет `ittopjournal/`, шаблон `homework-cycle-core/` и зависимость от `top-journal-sdk`.
- В `README.md` добавлена ссылка на оригинальный репозиторий SDK ([ittopjournal-Python-SDK](https://github.com/neitan001/ittopjournal-Python-SDK)).
- Определены суть проекта и стек (`Python 3.11+`, `PySide6`, `httpx`, `pydantic`, `keyring`, `PyInstaller`) в `README.md` и `PROJECT_IDEA.md`.
- Обновлён `AGENTS.md`: добавлены правила ведения документации в `docs/`, атомарных коммитов на подзадачи и слияния ветки задачи в `main` по завершении.
- Расширен `.gitignore` правилами для артефактов сборки (`.exe`, `.msi`, `*.spec`) и локальных БД (`*.db`, `*.sqlite*`).

### Fixed
- `AppController` (`src/ui/controller.py`): бейдж источника в расписании сохраняет статус «Онлайн» при повторном переходе на уже загруженные в текущей сессии дни/периоды вместо переключения на «Кэш».
- `ScheduleView` и `ScheduleService` (`src/ui/schedule_view.py`, `src/services/schedule_service.py`, `src/ui/controller.py`): добавлен `has_period()`, слияние кэша периодов в `set_period()` и повторное использование кэша в `get_range()`, чтобы переключение между «Месяц / Неделя / День» не вызывало повторный экран загрузки.
- `HomeworkView` (`src/ui/homework_view.py`): блок ответа («Ваш ответ», «Выбрать файл», «Проверить уникальность», «Отправить решение») показывается только для активных заданий и скрыт для «Сдано» и «Проверено».
- Вкладки «Сдано» и «Проверено» в разделе ДЗ (`src/api/homework_adapter.py`, `src/api/schemas.py`, `src/ui/controller.py`): статус задания, оценка, комментарий преподавателя и признак существующей сдачи теперь определяются из `homework_stud` / `homework_comment` ответа API (раньше всем заданиям принудительно ставился статус «Активно»).
- Поиск в `HomeworkView` (`src/ui/homework_view.py`): поиск идёт по названию предмета (и названию ДЗ) по подстроке в любом месте с устойчивостью к опечаткам (`филосовия` → «Основы философии»), в списке предмет показан первой строкой.
- `MainWindow` и `HomeworkView` (`src/ui/main_window.py`, `src/ui/homework_view.py`): увеличен стартовый размер окна до `1320×840` (с адаптацией под экран), расширены отступы и высота полей инспектора ДЗ для более свободной компоновки.
- `HomeworkView` и `TopAcademyAdapter` (`src/ui/homework_view.py`, `src/api/homework_adapter.py`): вложение с кнопками «Текст» и «Открыть файл» вынесено на отдельную строку с сокращением длинных имён (`ElideMiddle`), исправлено горизонтальное распирание правой панели и кнопки «Отправить решение» при длинных названиях предметов/файлов, а также заменено буквальное `"null"` в названии ДЗ на «Домашнее задание».
- `LoginDialog` и `AppController` (`src/ui/login_dialog.py`, `src/ui/controller.py`): при отсутствии `vault.enc` скрыта кнопка переключения в режим разблокировки мастер-паролем и добавлена понятная обработка отсутствующего хранилища вместо ошибки `Vault file does not exist`.
- `AsyncWorker` (`src/ui/workers.py`): переведён на единый постоянный фоновый `asyncio` event loop (`run_coroutine_threadsafe`), что устранило `RuntimeError: Event loop is closed` при последовательных запросах через `JournalApiClient` / `httpx.AsyncClient`.
- `VisitRecord` (`src/api/schemas.py`) и `_visit_to_entry` (`src/ui/controller.py`): `status_was` сделан опциональным (`int | None = None`), так как живой API возвращает `null` в части записей посещаемости.
- `ProgressView.set_error` (`src/ui/progress_view.py`): сбрасывает устаревшие KPI-счётчики при отображении ошибки.

## [0.1.0] - 2026-12-01

### Added
- Инициализация проекта-агента: структура правил (`AGENTS.md`), идея (`PROJECT_IDEA.md`), `.gitignore` и `README.md`.
- Скилл `codebase-graph` со скриптом `build_graph.py` для построения графа зависимостей и цепочек импортов без чтения всех файлов подряд.
- Справочник open-source MCP/графовых решений с GitHub (`references/github-graph-tools.md`).
- Скилл `project-onboarding` для обязательного анализа проекта в каждом новом чате.
- Скилл `git-feature-changelog` со скриптом `check_release_ready.py` для контроля веток и обязательного обновления `CHANGELOG.md`.
