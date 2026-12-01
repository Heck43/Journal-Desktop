---
name: codebase-graph
description: >-
  Use this skill whenever you need to understand the project structure, trace
  file/module dependency chains, find what breaks before editing a file (blast
  radius), or regenerate the project's structural graph instead of reading all
  files one by one.
---

# Codebase Graph Skill

Этот скилл позволяет AI-агенту видеть весь проект как связный граф (модули, импорты, символы, точки входа и цепочки зависимостей), не тратя контекст на чтение каждого файла.

## Когда использовать
1. В начале каждого нового чата (вместе с `project-onboarding`).
2. Перед изменением любого модуля — чтобы увидеть, кто от него зависит (`used_by` / blast radius).
3. После добавления, удаления, переименования файлов или изменения импортов.

## Как пользоваться

### 1. Обновить и посмотреть сводку графа
```bash
python .agents/skills/codebase-graph/scripts/build_graph.py --summary
```
Скрипт сканирует проект (игнорируя `.git`, `node_modules`, `__pycache__`, `.venv` и т.д.) и обновляет:
- [PROJECT_GRAPH.md](../../cache/PROJECT_GRAPH.md) — человекочитаемый отчёт + Mermaid-граф связей.
- [PROJECT_GRAPH.json](../../cache/PROJECT_GRAPH.json) — машиночитаемый граф для точных запросов.

### 2. Найти цепочку связей для конкретного файла или символа
```bash
python .agents/skills/codebase-graph/scripts/build_graph.py --node <имя_файла_или_символа>
```
Команда покажет:
- **Symbols**: классы и функции внутри файла.
- **Depends on**: от каких внутренних файлов и внешних пакетов зависит узел.
- **Used by**: какие файлы зависят от этого узла (что может сломаться при правке).

### 3. Внешние MCP-инструменты с GitHub (для крупных проектов)
Если проект вырастет до сотен/тысяч файлов или потребует Tree-sitter AST по 20+ языкам через MCP, смотри подборку готовых open-source решений в [github-graph-tools.md](./references/github-graph-tools.md).
