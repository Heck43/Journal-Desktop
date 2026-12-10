# Руководство разработчика (`DEVELOPMENT.md`)

## 1. Настройка окружения

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e ".[ingest,dev]"
```

## 2. Повседневные команды

- **Запуск тестов:**
  ```powershell
  pytest -v
  ```
- **Проверка линтера:**
  ```powershell
  ruff check src tests cli.py
  ```
- **Список методов CLI:**
  ```powershell
  python cli.py --list
  ```
- **Обновление графа проекта (после добавления/удаления файлов или импортов):**
  ```powershell
  python .agents/skills/codebase-graph/scripts/build_graph.py --summary
  ```
- **Сборка Windows `.exe` (PyInstaller):**
  ```powershell
  python -m pip install -e ".[build]"
  python scripts/build_exe.py            # единый файл dist/JournalDesktop.exe
  python scripts/build_exe.py --onedir   # папка dist/JournalDesktop/
  ```
- **Проверка готовности ветки к слиянию / пушу:**
  ```powershell
  python .agents/skills/git-feature-changelog/scripts/check_release_ready.py
  ```

## 3. Git-дисциплина и Definition of Done

1. Работа ведётся в отдельной ветке (`feat/...`, `fix/...`, `docs/...`), не напрямую в `main`.
2. Задача считается завершённой (**Definition of Done**), когда:
   - выполнены критерии готовности задачи;
   - пройдены `pytest` и `ruff check`;
   - обновлены `docs/` (если менялась архитектура) и `CHANGELOG.md`;
   - изменения зафиксированы атомарным коммитом в стиле Conventional Commits.
