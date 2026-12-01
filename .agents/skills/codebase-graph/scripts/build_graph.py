#!/usr/bin/env python3
"""Build and query a lightweight codebase dependency graph.

Zero external dependencies (Python 3.10+ stdlib only).
Outputs:
  - .agents/cache/PROJECT_GRAPH.md
  - .agents/cache/PROJECT_GRAPH.json
"""

from __future__ import annotations

import argparse
import ast
import json
import os
import re
from pathlib import Path
from typing import Any

IGNORE_DIRS = {
    ".git",
    "node_modules",
    "__pycache__",
    ".venv",
    "venv",
    "env",
    "dist",
    "build",
    ".next",
    ".nuxt",
    ".idea",
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
    "coverage",
    "cache",
}

CODE_EXTS = {".py", ".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs"}
DOC_EXTS = {".md"}
CONFIG_NAMES = {"package.json", "pyproject.toml", "tsconfig.json", "AGENTS.md", "GEMINI.md"}

JS_IMPORT_RE = re.compile(
    r"""(?:import\s+.*?\s+from\s+['"]([^'"]+)['"]|import\s*\(\s*['"]([^'"]+)['"]\s*\)|require\s*\(\s*['"]([^'"]+)['"]\s*\))"""
)
JS_SYMBOL_RE = re.compile(
    r"""export\s+(?:default\s+)?(?:async\s+)?(?:function|class|const|let|type|interface)\s+([A-Za-z0-9_]+)"""
)
MD_LINK_RE = re.compile(r"""\[[^\]]+\]\(([^)#\s]+)(?:#[^)]*)?\)""")


def find_repo_root(start: Path) -> Path:
    """Walk upward to locate .git or AGENTS.md, fallback to start."""
    cur = start.resolve()
    for parent in [cur, *cur.parents]:
        if (parent / ".git").exists() or (parent / "AGENTS.md").exists():
            return parent
    return cur


def iter_project_files(root: Path) -> list[Path]:
    """Collect tracked/relevant project files while skipping ignored directories."""
    files: list[Path] = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in IGNORE_DIRS)
        rel_dir = Path(dirpath).relative_to(root)
        # Skip .agents/cache to avoid self-referencing generated artifacts
        if rel_dir.parts[:2] == (".agents", "cache"):
            continue
        for name in sorted(filenames):
            p = Path(dirpath) / name
            if p.suffix.lower() in CODE_EXTS | DOC_EXTS or p.name in CONFIG_NAMES:
                files.append(p)
    return files


def resolve_rel_path(source: Path, target_str: str, root: Path, all_rels: set[str]) -> str | None:
    """Resolve a relative file path or JS/Python module import to a repo-relative POSIX path."""
    if target_str.startswith(("http://", "https://", "mailto:", "file://")):
        return None
    base_dir = source.parent
    candidate = (base_dir / target_str).resolve()
    try:
        rel = candidate.relative_to(root).as_posix()
        if rel in all_rels:
            return rel
    except ValueError:
        pass

    for ext in (".py", ".ts", ".tsx", ".js", ".jsx", ".md"):
        cand_ext = (base_dir / f"{target_str}{ext}").resolve()
        try:
            rel_ext = cand_ext.relative_to(root).as_posix()
            if rel_ext in all_rels:
                return rel_ext
        except ValueError:
            pass
        cand_idx = (base_dir / target_str / f"index{ext}").resolve()
        try:
            rel_idx = cand_idx.relative_to(root).as_posix()
            if rel_idx in all_rels:
                return rel_idx
        except ValueError:
            pass
    return None


def parse_python_file(path: Path, root: Path, all_rels: set[str]) -> dict[str, Any]:
    """Parse Python AST for symbols, internal/external imports, and entry-point status."""
    text = path.read_text(encoding="utf-8", errors="replace")
    symbols: list[str] = []
    internal_deps: set[str] = set()
    external_deps: set[str] = set()
    is_entry = '__name__ == "__main__"' in text or "__name__ == '__main__'" in text

    try:
        tree = ast.parse(text, filename=str(path))
    except SyntaxError:
        return {
            "role": "python-syntax-error",
            "symbols": symbols,
            "depends_on": [],
            "external_deps": [],
            "is_entry": is_entry,
        }

    for node in ast.iter_child_nodes(tree):
        if isinstance(node, ast.ClassDef):
            symbols.append(f"class {node.name}")
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            symbols.append(f"def {node.name}")

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                mod = alias.name
                mod_path = mod.replace(".", "/")
                resolved = resolve_rel_path(root / "__dummy__", mod_path, root, all_rels)
                if resolved:
                    internal_deps.add(resolved)
                else:
                    external_deps.add(mod.split(".")[0])
        elif isinstance(node, ast.ImportFrom):
            mod = node.module or ""
            if node.level > 0:
                base = path.parent
                for _ in range(node.level - 1):
                    base = base.parent
                mod_path = mod.replace(".", "/") if mod else ""
                target = (base / mod_path) if mod_path else base
                resolved = resolve_rel_path(target / "__dummy__", ".", root, all_rels)
                if not resolved and mod_path:
                    resolved = resolve_rel_path(base / "__dummy__", mod_path, root, all_rels)
                if resolved:
                    internal_deps.add(resolved)
            elif mod:
                mod_path = mod.replace(".", "/")
                resolved = resolve_rel_path(root / "__dummy__", mod_path, root, all_rels)
                if resolved:
                    internal_deps.add(resolved)
                else:
                    external_deps.add(mod.split(".")[0])

    return {
        "role": "entry-point" if is_entry else "python-module",
        "symbols": symbols,
        "depends_on": sorted(internal_deps),
        "external_deps": sorted(external_deps),
        "is_entry": is_entry,
    }


def parse_js_file(path: Path, root: Path, all_rels: set[str]) -> dict[str, Any]:
    """Parse JS/TS file for exports and imports."""
    text = path.read_text(encoding="utf-8", errors="replace")
    symbols = JS_SYMBOL_RE.findall(text)
    internal_deps: set[str] = set()
    external_deps: set[str] = set()

    for match in JS_IMPORT_RE.findall(text):
        spec = next((m for m in match if m), "")
        if not spec:
            continue
        if spec.startswith("."):
            resolved = resolve_rel_path(path, spec, root, all_rels)
            if resolved:
                internal_deps.add(resolved)
        else:
            external_deps.add(spec.split("/")[0])

    is_entry = path.name in {"index.ts", "index.js", "main.ts", "main.js", "app.ts", "app.js"}
    return {
        "role": "entry-point" if is_entry else "js-ts-module",
        "symbols": symbols,
        "depends_on": sorted(internal_deps),
        "external_deps": sorted(external_deps),
        "is_entry": is_entry,
    }


def parse_markdown_file(path: Path, root: Path, all_rels: set[str]) -> dict[str, Any]:
    """Parse Markdown file for relative links to code, scripts, or other docs."""
    text = path.read_text(encoding="utf-8", errors="replace")
    internal_deps: set[str] = set()
    for target in MD_LINK_RE.findall(text):
        resolved = resolve_rel_path(path, target, root, all_rels)
        if resolved and resolved != path.relative_to(root).as_posix():
            internal_deps.add(resolved)

    role = "rule" if path.name in {"AGENTS.md", "GEMINI.md"} else "skill" if path.name == "SKILL.md" else "doc"
    return {
        "role": role,
        "symbols": [],
        "depends_on": sorted(internal_deps),
        "external_deps": [],
        "is_entry": role in {"rule", "skill"},
    }


def build_graph(root: Path) -> dict[str, Any]:
    """Build the complete project dependency graph."""
    files = iter_project_files(root)
    all_rels = {f.relative_to(root).as_posix() for f in files}
    nodes: dict[str, dict[str, Any]] = {}

    for f in files:
        rel = f.relative_to(root).as_posix()
        ext = f.suffix.lower()
        if ext == ".py":
            info = parse_python_file(f, root, all_rels)
        elif ext in {".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs"}:
            info = parse_js_file(f, root, all_rels)
        elif ext == ".md":
            info = parse_markdown_file(f, root, all_rels)
        else:
            info = {
                "role": "config",
                "symbols": [],
                "depends_on": [],
                "external_deps": [],
                "is_entry": False,
            }
        info["used_by"] = []
        nodes[rel] = info

    for src, data in nodes.items():
        for dst in data["depends_on"]:
            if dst in nodes and src not in nodes[dst]["used_by"]:
                nodes[dst]["used_by"].append(src)

    for data in nodes.values():
        data["used_by"].sort()

    edge_count = sum(len(d["depends_on"]) for d in nodes.values())
    entry_points = sorted(k for k, v in nodes.items() if v["is_entry"])

    return {
        "root": str(root),
        "stats": {
            "files": len(nodes),
            "edges": edge_count,
            "entry_points": len(entry_points),
        },
        "entry_points": entry_points,
        "nodes": nodes,
    }


def render_markdown(graph: dict[str, Any]) -> str:
    """Render PROJECT_GRAPH.md with summary, Mermaid diagram, and node table."""
    stats = graph["stats"]
    nodes: dict[str, dict[str, Any]] = graph["nodes"]

    lines = [
        "# Project Dependency Graph",
        "",
        f"- **Files indexed:** {stats['files']}",
        f"- **Internal dependency edges:** {stats['edges']}",
        f"- **Entry points / Rules / Skills:** {stats['entry_points']}",
        "",
        "## Entry Points & Key Roots",
    ]
    for ep in graph["entry_points"]:
        lines.append(f"- `{ep}` ({nodes[ep]['role']})")

    lines.extend(["", "## Dependency Map (Mermaid)", "", "```mermaid", "flowchart LR"])
    id_map = {path: f"N{idx}" for idx, path in enumerate(nodes.keys())}
    for path, nid in id_map.items():
        if nodes[path]["depends_on"] or nodes[path]["used_by"]:
            lines.append(f'    {nid}["{path}"]')
    for src, data in nodes.items():
        for dst in data["depends_on"]:
            if dst in id_map:
                lines.append(f"    {id_map[src]} --> {id_map[dst]}")
    lines.extend(["```", "", "## Nodes & Chains", ""])

    for path, data in nodes.items():
        lines.append(f"### `{path}` ({data['role']})")
        if data["symbols"]:
            lines.append(f"- **Symbols:** {', '.join(f'`{s}`' for s in data['symbols'][:15])}")
        if data["depends_on"]:
            lines.append(f"- **Depends on:** {', '.join(f'`{d}`' for d in data['depends_on'])}")
        if data["used_by"]:
            lines.append(f"- **Used by:** {', '.join(f'`{u}`' for u in data['used_by'])}")
        if data["external_deps"]:
            lines.append(f"- **External:** {', '.join(f'`{e}`' for e in data['external_deps'])}")
        lines.append("")

    return "\n".join(lines).rstrip() + "\n"


def query_node(graph: dict[str, Any], query: str) -> str:
    """Return dependency chain details for files or symbols matching query."""
    q = query.lower()
    matches = []
    for path, data in graph["nodes"].items():
        if q in path.lower() or any(q in sym.lower() for sym in data["symbols"]):
            matches.append((path, data))

    if not matches:
        return f"No nodes or symbols matching '{query}'."

    out: list[str] = []
    for path, data in matches:
        out.append(f"[{data['role']}] {path}")
        if data["symbols"]:
            out.append(f"  Symbols   : {', '.join(data['symbols'])}")
        out.append(f"  Depends on: {', '.join(data['depends_on']) or '(none)'}")
        out.append(f"  Used by   : {', '.join(data['used_by']) or '(none)'}")
        if data["external_deps"]:
            out.append(f"  External  : {', '.join(data['external_deps'])}")
    return "\n".join(out)


def main() -> None:
    parser = argparse.ArgumentParser(description="Build and query project dependency graph.")
    parser.add_argument("--root", type=Path, default=None, help="Project root path")
    parser.add_argument("--summary", action="store_true", help="Print compact graph summary")
    parser.add_argument("--node", type=str, default=None, help="Query chains for a file or symbol")
    args = parser.parse_args()

    root = args.root.resolve() if args.root else find_repo_root(Path.cwd())
    graph = build_graph(root)

    cache_dir = root / ".agents" / "cache"
    cache_dir.mkdir(parents=True, exist_ok=True)
    (cache_dir / "PROJECT_GRAPH.json").write_text(
        json.dumps(graph, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    (cache_dir / "PROJECT_GRAPH.md").write_text(render_markdown(graph), encoding="utf-8")

    if args.node:
        print(query_node(graph, args.node))
    elif args.summary:
        s = graph["stats"]
        print(f"Graph updated: {s['files']} files, {s['edges']} internal edges, {s['entry_points']} entry points.")
        print("Entry points:", ", ".join(graph["entry_points"]) or "(none)")
    else:
        print(f"Generated .agents/cache/PROJECT_GRAPH.md and PROJECT_GRAPH.json ({graph['stats']['files']} files).")


if __name__ == "__main__":
    main()
