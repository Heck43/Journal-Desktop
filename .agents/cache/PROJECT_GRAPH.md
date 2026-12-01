# Project Dependency Graph

- **Files indexed:** 11
- **Internal dependency edges:** 8
- **Entry points / Rules / Skills:** 6

## Entry Points & Key Roots
- `.agents/skills/codebase-graph/SKILL.md` (skill)
- `.agents/skills/codebase-graph/scripts/build_graph.py` (entry-point)
- `.agents/skills/git-feature-changelog/SKILL.md` (skill)
- `.agents/skills/git-feature-changelog/scripts/check_release_ready.py` (entry-point)
- `.agents/skills/project-onboarding/SKILL.md` (skill)
- `AGENTS.md` (rule)

## Dependency Map (Mermaid)

```mermaid
flowchart LR
    N0["AGENTS.md"]
    N1["CHANGELOG.md"]
    N2["PROJECT_IDEA.md"]
    N3["README.md"]
    N4[".agents/skills/codebase-graph/SKILL.md"]
    N5[".agents/skills/codebase-graph/references/github-graph-tools.md"]
    N7[".agents/skills/git-feature-changelog/SKILL.md"]
    N9[".agents/skills/project-onboarding/SKILL.md"]
    N10["docs/ARCHITECTURE.md"]
    N0 --> N1
    N0 --> N2
    N0 --> N3
    N0 --> N10
    N4 --> N5
    N7 --> N1
    N9 --> N1
    N9 --> N2
```

## Nodes & Chains

### `AGENTS.md` (rule)
- **Depends on:** `CHANGELOG.md`, `PROJECT_IDEA.md`, `README.md`, `docs/ARCHITECTURE.md`

### `CHANGELOG.md` (doc)
- **Used by:** `.agents/skills/git-feature-changelog/SKILL.md`, `.agents/skills/project-onboarding/SKILL.md`, `AGENTS.md`

### `PROJECT_IDEA.md` (doc)
- **Used by:** `.agents/skills/project-onboarding/SKILL.md`, `AGENTS.md`

### `README.md` (doc)
- **Used by:** `AGENTS.md`

### `.agents/skills/codebase-graph/SKILL.md` (skill)
- **Depends on:** `.agents/skills/codebase-graph/references/github-graph-tools.md`

### `.agents/skills/codebase-graph/references/github-graph-tools.md` (doc)
- **Used by:** `.agents/skills/codebase-graph/SKILL.md`

### `.agents/skills/codebase-graph/scripts/build_graph.py` (entry-point)
- **Symbols:** `def find_repo_root`, `def iter_project_files`, `def resolve_rel_path`, `def parse_python_file`, `def parse_js_file`, `def parse_markdown_file`, `def build_graph`, `def render_markdown`, `def query_node`, `def main`
- **External:** `__future__`, `argparse`, `ast`, `json`, `os`, `pathlib`, `re`, `typing`

### `.agents/skills/git-feature-changelog/SKILL.md` (skill)
- **Depends on:** `CHANGELOG.md`

### `.agents/skills/git-feature-changelog/scripts/check_release_ready.py` (entry-point)
- **Symbols:** `def run_git`, `def find_root`, `def main`
- **External:** `__future__`, `pathlib`, `subprocess`, `sys`

### `.agents/skills/project-onboarding/SKILL.md` (skill)
- **Depends on:** `CHANGELOG.md`, `PROJECT_IDEA.md`

### `docs/ARCHITECTURE.md` (doc)
- **Used by:** `AGENTS.md`
