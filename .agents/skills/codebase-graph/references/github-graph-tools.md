# Open-Source Code Graph & Repo-Map Tools (GitHub)

Если проект станет очень большим (много языков, тысячи файлов) и встроенного `build_graph.py` будет недостаточно, можно подключить один из проверенных open-source MCP-серверов / скиллов с GitHub:

1. **`@colbymchenry/codegraph`** (TypeScript / Tree-sitter MCP)
   - Строит локальный граф знаний по 20+ языкам (вызовы, импорты, наследование).
   - Подключение: `npx @colbymchenry/codegraph` и `codegraph init`.
2. **`SylphxAI/repomap`** (Tree-sitter + MCP)
   - Генерирует карту репозитория и оценивает blast radius (*«что сломается, если изменить функцию»*).
   - Подключение: `npx -y @sylphx/repomap mcp`.
3. **`Graphify-Labs/graphify`** (`/graphify` skill)
   - Превращает код, документацию и схемы БД в граф знаний на базе Tree-sitter.
4. **`sdsrss/code-graph-mcp`** (SQLite + Tree-sitter)
   - Индексирует код в AST-граф с трассировкой вызовов (callers/callees) и HTTP-роутов.
5. **`agentralabs/agentic-codebase`**
   - Компилирует репозиторий в бинарный граф `.acb` для сохранения памяти архитектуры между сессиями.
