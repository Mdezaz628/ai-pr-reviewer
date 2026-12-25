"""Unified diff parser for extracting changed files and added line numbers."""

from __future__ import annotations

import re
from pr_reviewer.models import DiffFile

HUNK_HEADER_RE = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,\d+)? @@")


def extract_added_lines(patch: str) -> list[tuple[int, str]]:
    """Return (new_line_number, line_content) tuples for added lines in a unified patch."""
    added: list[tuple[int, str]] = []
    current_line = 0

    for raw_line in patch.splitlines():
        hunk_match = HUNK_HEADER_RE.match(raw_line)
        if hunk_match:
            current_line = int(hunk_match.group(1))
            continue

        if raw_line.startswith("+++") or raw_line.startswith("---"):
            continue

        if raw_line.startswith("+"):
            added.append((current_line, raw_line[1:]))
            current_line += 1
        elif raw_line.startswith("-"):
            continue
        elif current_line > 0:
            current_line += 1

    return added


def parse_unified_diff(diff_text: str) -> list[DiffFile]:
    """Parse a full git unified diff string into a list of DiffFile objects."""
    files: list[DiffFile] = []
    current_path: str | None = None
    current_lines: list[str] = []

    def _flush() -> None:
        if current_path is not None:
            patch = "\n".join(current_lines)
            files.append(
                DiffFile(
                    file_path=current_path,
                    status="modified",
                    patch=patch,
                    added_lines=extract_added_lines(patch),
                )
            )

    for line in diff_text.splitlines():
        if line.startswith("diff --git "):
            _flush()
            current_lines = []
            parts = line.split(" b/", 1)
            current_path = parts[1].strip() if len(parts) == 2 else None
        elif line.startswith("+++ b/") and current_path is None:
            current_path = line[6:].strip()
        elif current_path is not None:
            current_lines.append(line)

    _flush()
    return files
