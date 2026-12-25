"""Repository-wide security & secrets scanner for GitHub repositories."""

from __future__ import annotations

import re
from pr_reviewer.agents.llm import LLMClient
from pr_reviewer.github.client import GitHubClient
from pr_reviewer.models import RepoSecurityReport, SecurityIssue, Severity

SCAN_EXTENSIONS = (".py", ".js", ".ts", ".tsx", ".jsx", ".env", ".yml", ".yaml", ".json")

SECRET_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("Google API Key", re.compile(r"AIza[0-9A-Za-z\-_]{35}")),
    ("GitHub Token", re.compile(r"gh[pousr]_[A-Za-z0-9_]{20,}")),
    ("OpenAI / Stripe Key", re.compile(r"sk-[A-Za-z0-9]{20,}")),
    ("AWS Access Key", re.compile(r"AKIA[0-9A-Z]{16}")),
]

SECURITY_SYSTEM_PROMPT = """You are a Principal Application Security Engineer.
Analyze the provided repository files and any pre-detected secret-pattern alerts.

Rules:
- Assign an overall `security_grade` from "A" (excellent) to "F" (critical vulnerabilities/exposed secrets).
- Report concrete `issues` with exact `file_path`, `severity` (critical/high/medium), `category` (secrets, injection, auth, config, rce), `title`, `description`, and actionable `fix`.
- Provide 3 to 5 practical `recommendations` to harden the repository.
"""


def scan_repo_security(
    repo: str,
    llm: LLMClient,
    gh: GitHubClient,
    max_files: int = 12,
) -> RepoSecurityReport:
    """Fetch key files from a GitHub repo and run a secrets + security audit."""
    paths = gh.fetch_repo_tree(repo=repo, max_paths=200)
    candidate_paths = [
        p for p in paths
        if p.endswith(SCAN_EXTENSIONS) and not p.startswith(("tests/", "node_modules/", ".venv/"))
    ][:max_files]

    excerpts: list[str] = []
    regex_alerts: list[SecurityIssue] = []

    for path in candidate_paths:
        content = gh.fetch_file_text(repo=repo, path=path, max_chars=2500)
        if not content:
            continue
        excerpts.append(f"### {path}\n```\n{content}\n```")
        for label, pattern in SECRET_PATTERNS:
            if pattern.search(content):
                regex_alerts.append(
                    SecurityIssue(
                        file_path=path,
                        severity=Severity.CRITICAL,
                        category="secrets",
                        title=f"Potential exposed {label}",
                        description=f"Pattern matching {label} was found in {path}.",
                        fix="Revoke the exposed credential immediately and load it from environment variables.",
                    )
                )

    user_prompt = (
        f"Repository: {repo}\n"
        f"Files scanned ({len(excerpts)}):\n" + "\n\n".join(excerpts)
    )
    report = llm.generate_structured(
        system_prompt=SECURITY_SYSTEM_PROMPT,
        user_prompt=user_prompt,
        response_model=RepoSecurityReport,
    )
    report.repo = repo
    report.files_scanned = len(excerpts)
    # Merge deterministic secret alerts without duplicates
    existing_titles = {(i.file_path, i.title) for i in report.issues}
    for alert in regex_alerts:
        if (alert.file_path, alert.title) not in existing_titles:
            report.issues.insert(0, alert)
    return report
