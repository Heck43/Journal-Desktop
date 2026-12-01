# Changelog

Все заметные изменения в этом проекте документируются в этом файле.
Формат основан на [Keep a Changelog](https://keepachangelog.com/ru/1.1.0/),
и проект придерживается [Semantic Versioning](https://semver.org/).

## [Unreleased]

### Added
- Документация проекта: создан `docs/ARCHITECTURE.md` с описанием планируемой архитектуры, модулей и эндпоинтов API.

### Changed
- В `README.md` добавлена ссылка на оригинальный репозиторий SDK ([ittopjournal-Python-SDK](https://github.com/neitan001/ittopjournal-Python-SDK)).
- Определены суть проекта и стек (`Python 3.11+`, `PySide6`, `httpx`, `pydantic`, `keyring`, `PyInstaller`) в `README.md` и `PROJECT_IDEA.md`.
- Обновлён `AGENTS.md`: добавлены правила ведения документации в `docs/`, атомарных коммитов на подзадачи и слияния ветки задачи в `main` по завершении.
- Расширен `.gitignore` правилами для артефактов сборки (`.exe`, `.msi`, `*.spec`) и локальных БД (`*.db`, `*.sqlite*`).

## [0.1.0] - 2026-12-01

### Added
- Инициализация проекта-агента: структура правил (`AGENTS.md`), идея (`PROJECT_IDEA.md`), `.gitignore` и `README.md`.
- Скилл `codebase-graph` со скриптом `build_graph.py` для построения графа зависимостей и цепочек импортов без чтения всех файлов подряд.
- Справочник open-source MCP/графовых решений с GitHub (`references/github-graph-tools.md`).
- Скилл `project-onboarding` для обязательного анализа проекта в каждом новом чате.
- Скилл `git-feature-changelog` со скриптом `check_release_ready.py` для контроля веток и обязательного обновления `CHANGELOG.md`.
