---
name: git-feature-changelog
description: >-
  Use this skill whenever starting a new feature/fix (must create a new git
  branch), committing changes, or preparing a git push/release (must update
  CHANGELOG.md and verify release readiness).
---

# Git Feature Branch & Mandatory Changelog

Этот скилл обеспечивает строгую Git-дисциплину: **каждая фича — отдельная ветка**, а **каждая выкладка на Git — с обязательным обновлением `CHANGELOG.md`**.

## 1. Старт новой фичи или фикса
Никогда не пиши фичи прямо в `main` / `master`.
```bash
git checkout -b feat/<short-feature-name>
# или fix/<short-fix-name>, docs/<name>, chore/<name>
```

## 2. Перед коммитом / пушем
1. Обнови граф проекта (если менялись файлы или импорты):
   ```bash
   python .agents/skills/codebase-graph/scripts/build_graph.py --summary
   ```
2. Обязательно обнови [CHANGELOG.md](../../../CHANGELOG.md) — добавь описание изменений в секцию `## [Unreleased]` или новую версию `## [x.y.z] - YYYY-MM-DD` (подразделы `Added`, `Changed`, `Fixed`, `Removed`).
3. Запусти проверку готовности к выкладке:
   ```bash
   python .agents/skills/git-feature-changelog/scripts/check_release_ready.py
   ```
4. Сделай коммит по стандарту Conventional Commits и пуш:
   ```bash
   git add -A
   git commit -m "feat: краткое описание"
   git push -u origin <branch-name>
   ```
