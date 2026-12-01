# Project Agent Workspace

Шаблон проекта для работы с AI-агентом в Antigravity.

## Что внутри
- `AGENTS.md` — обязательные правила для агента (онбординг в новом чате, навигация по графу, ветки под каждую фичу, обязательный `CHANGELOG.md`).
- `PROJECT_IDEA.md` — описание идеи, цели и архитектуры проекта.
- `.agents/skills/project-onboarding/` — скилл обязательного анализа проекта при старте нового чата.
- `.agents/skills/codebase-graph/` — скилл и Python-скрипт (`build_graph.py`) для построения графа зависимостей проекта (файлы, импорты, символы, Mermaid-диаграмма и трассировка цепочек `--node`).
- `.agents/skills/git-feature-changelog/` — скилл для работы по веткам и проверки готовности к `git push` (`check_release_ready.py`).
- `.gitignore` — базовые исключения (секреты, кэши, окружения).
- `CHANGELOG.md` — история изменений в формате Keep a Changelog.

## Быстрый старт
1. Откройте папку `project` как активный workspace в Antigravity.
2. Заполните `PROJECT_IDEA.md` под свою задачу.
3. Для обновления графа зависимостей вручную:
   ```bash
   python .agents/skills/codebase-graph/scripts/build_graph.py --summary
   ```
4. Для проверки перед `git push`:
   ```bash
   python .agents/skills/git-feature-changelog/scripts/check_release_ready.py
   ```
