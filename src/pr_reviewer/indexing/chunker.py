"""Tree-sitter based semantic code chunker with fallback splitting."""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Iterable

from tree_sitter import Language, Node, Parser
import tree_sitter_javascript as ts_js
import tree_sitter_python as ts_py
import tree_sitter_typescript as ts_ts

from pr_reviewer.models import CodeChunk

SKIP_DIRS = {
    ".git",
    ".venv",
    "venv",
    "node_modules",
    "__pycache__",
    ".pytest_cache",
    "dist",
    "build",
    "qdrant_data",
}

LANGUAGE_MAP: dict[str, str] = {
    ".py": "python",
    ".js": "javascript",
    ".jsx": "javascript",
    ".ts": "typescript",
    ".tsx": "tsx",
}

TARGET_NODE_TYPES: dict[str, set[str]] = {
    "python": {"function_definition", "class_definition"},
    "javascript": {"function_declaration", "class_declaration", "method_definition", "arrow_function"},
    "typescript": {"function_declaration", "class_declaration", "method_definition", "interface_declaration"},
    "tsx": {"function_declaration", "class_declaration", "method_definition", "interface_declaration"},
}


def _build_parsers() -> dict[str, Parser]:
    """Initialize Tree-sitter parsers for supported languages."""
    langs: dict[str, Language] = {
        "python": Language(ts_py.language()),
        "javascript": Language(ts_js.language()),
        "typescript": Language(ts_ts.language_typescript()),
        "tsx": Language(ts_ts.language_tsx()),
    }
    return {name: Parser(lang) for name, lang in langs.items()}


_PARSERS = _build_parsers()


def _make_chunk_id(repo: str, file_path: str, symbol_name: str, start_line: int) -> str:
    """Create a deterministic chunk identifier."""
    raw = f"{repo}:{file_path}:{symbol_name}:{start_line}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:24]


def _extract_symbol_name(node: Node, source_bytes: bytes) -> str:
    """Extract the identifier name from a Tree-sitter AST node."""
    name_node = node.child_by_field_name("name")
    if name_node is not None:
        return source_bytes[name_node.start_byte : name_node.end_byte].decode("utf-8", errors="replace")
    return f"<{node.type}>"


def _walk_target_nodes(node: Node, target_types: set[str]) -> Iterable[Node]:
    """Yield top-level and class-method AST nodes matching target_types."""
    if node.type in target_types:
        yield node
        # Still recurse into classes so methods are individually searchable
        if "class" not in node.type:
            return
    for child in node.children:
        yield from _walk_target_nodes(child, target_types)


def chunk_source_code(
    repo: str,
    file_path: str,
    source: str,
    max_fallback_lines: int = 80,
) -> list[CodeChunk]:
    """Split a source file into function/class CodeChunks using Tree-sitter.

    Falls back to line-window chunking if the file has no extracted symbols or
    uses an unsupported extension.
    """
    if not source.strip():
        return []

    ext = Path(file_path).suffix.lower()
    language = LANGUAGE_MAP.get(ext)
    chunks: list[CodeChunk] = []

    if language and language in _PARSERS:
        source_bytes = source.encode("utf-8")
        tree = _PARSERS[language].parse(source_bytes)
        target_types = TARGET_NODE_TYPES[language]

        for node in _walk_target_nodes(tree.root_node, target_types):
            content = source_bytes[node.start_byte : node.end_byte].decode("utf-8", errors="replace").strip()
            if not content:
                continue
            start_line = node.start_point[0] + 1
            end_line = node.end_point[0] + 1
            symbol_name = _extract_symbol_name(node, source_bytes)
            chunks.append(
                CodeChunk(
                    chunk_id=_make_chunk_id(repo, file_path, symbol_name, start_line),
                    repo=repo,
                    file_path=file_path,
                    language=language,
                    symbol_name=symbol_name,
                    node_type=node.type,
                    start_line=start_line,
                    end_line=end_line,
                    content=content,
                )
            )

    if not chunks:
        lines = source.splitlines()
        lang_label = language or ext.lstrip(".") or "text"
        for i in range(0, len(lines), max_fallback_lines):
            window = "\n".join(lines[i : i + max_fallback_lines]).strip()
            if not window:
                continue
            start_line = i + 1
            end_line = min(i + max_fallback_lines, len(lines))
            symbol_name = f"block_{start_line}_{end_line}"
            chunks.append(
                CodeChunk(
                    chunk_id=_make_chunk_id(repo, file_path, symbol_name, start_line),
                    repo=repo,
                    file_path=file_path,
                    language=lang_label,
                    symbol_name=symbol_name,
                    node_type="file_block",
                    start_line=start_line,
                    end_line=end_line,
                    content=window,
                )
            )

    return chunks


def chunk_directory(repo: str, root_dir: str | Path) -> list[CodeChunk]:
    """Walk a local repository directory and chunk all supported source files."""
    root = Path(root_dir).resolve()
    all_chunks: list[CodeChunk] = []

    for path in root.rglob("*"):
        if any(part in SKIP_DIRS for part in path.parts):
            continue
        if not path.is_file() or path.suffix.lower() not in LANGUAGE_MAP:
            continue
        try:
            content = path.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        rel_path = path.relative_to(root).as_posix()
        all_chunks.extend(chunk_source_code(repo=repo, file_path=rel_path, source=content))

    return all_chunks
