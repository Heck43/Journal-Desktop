# Changelog

Все заметные изменения в этом проекте документируются в этом файле.
Формат основан на [Keep a Changelog](https://keepachangelog.com/ru/1.1.0/),
и проект придерживается [Semantic Versioning](https://semver.org/).

## [Unreleased]

### Added
- Шаблон для будущих фич (обновляется перед каждым `git push`).

## [0.1.0] - 2026-12-01

### Added
- Инициализация проекта-агента: структура правил (`AGENTS.md`), идея (`PROJECT_IDEA.md`), `.gitignore` и `README.md`.
- Скилл `codebase-graph` со скриптом `build_graph.py` для построения графа зависимостей и цепочек импортов без чтения всех файлов подряд.
- Справочник open-source MCP/графовых решений с GitHub (`references/github-graph-tools.md`).
- Скилл `project-onboarding` для обязательного анализа проекта в каждом новом чате.
- Скилл `git-feature-changelog` со скриптом `check_release_ready.py` для контроля веток и обязательного обновления `CHANGELOG.md`.
