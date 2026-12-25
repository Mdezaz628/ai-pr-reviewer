"""Architecture analyzer that generates Mermaid diagrams from a GitHub repo."""

from __future__ import annotations

from pr_reviewer.agents.llm import LLMClient
from pr_reviewer.github.client import GitHubClient
from pr_reviewer.models import ArchitectureAnalysis

ARCH_SYSTEM_PROMPT = """You are a Principal Software Architect.
Given a repository's file tree and key manifest/README excerpts, produce a clean architectural breakdown.

Rules for `mermaid_diagram`:
- Output ONLY valid Mermaid syntax starting with `flowchart TD` or `flowchart LR`.
- Do NOT include markdown code fences (no ```mermaid).
- Quote node labels with special characters, e.g. `API["FastAPI Server (api.py)"]`.
- Keep it clean and readable (6 to 14 nodes showing entrypoints, core services/agents, data stores, and external APIs).
- Provide practical `recommendations` for scaling, testing, security, or code organization.
"""

KEY_FILES = ("README.md", "package.json", "pyproject.toml", "requirements.txt", "Dockerfile")


def analyze_repo_architecture(
    repo: str,
    llm: LLMClient,
    gh: GitHubClient,
) -> ArchitectureAnalysis:
    """Fetch repo structure from GitHub and generate an ArchitectureAnalysis."""
    paths = gh.fetch_repo_tree(repo=repo, max_paths=200)
    excerpts: list[str] = []
    for candidate in KEY_FILES:
        if candidate in paths:
            text = gh.fetch_file_text(repo=repo, path=candidate, max_chars=2500)
            if text:
                excerpts.append(f"### {candidate}\n{text}")

    user_prompt = (
        f"Repository: {repo}\n\n"
        f"File Tree ({len(paths)} files shown):\n" + "\n".join(paths) + "\n\n"
        f"Key Files:\n" + ("\n\n".join(excerpts) if excerpts else "None available")
    )
    analysis = llm.generate_structured(
        system_prompt=ARCH_SYSTEM_PROMPT,
        user_prompt=user_prompt,
        response_model=ArchitectureAnalysis,
    )
    analysis.repo = repo
    # Strip accidental markdown fences if model included them
    diagram = analysis.mermaid_diagram.strip()
    if diagram.startswith("```"):
        lines = [ln for ln in diagram.splitlines() if not ln.strip().startswith("```")]
        analysis.mermaid_diagram = "\n".join(lines).strip()
    return analysis
