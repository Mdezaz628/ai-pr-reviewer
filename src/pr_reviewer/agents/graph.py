"""LangGraph 3-agent workflow: Context Retriever -> Bug/Security Auditor -> Reviewer."""

from __future__ import annotations

import re
from typing import TypedDict

from langgraph.graph import END, START, StateGraph
from pydantic import BaseModel, Field

from pr_reviewer.agents.llm import LLMClient
from pr_reviewer.indexing.qdrant_store import QdrantCodeStore
from pr_reviewer.models import (
    AuditFinding,
    DiffFile,
    RetrievedContext,
    ReviewComment,
    ReviewResult,
)

SYMBOL_RE = re.compile(r"\b([A-Za-z_][A-Za-z0-9_]{2,})\b")

AUDITOR_SYSTEM_PROMPT = """You are a senior Staff Security & Reliability Engineer reviewing a GitHub Pull Request.
Your ONLY job is to find REAL bugs, security vulnerabilities, data-loss risks, concurrency issues, or broken edge cases.

Rules:
- NEVER report style nitpicks, formatting, naming preferences, missing docstrings, or speculative micro-optimizations.
- Only report issues that have concrete evidence in the diff and retrieved codebase context.
- Every finding MUST reference an exact `file_path` and `line` number from the changed files.
- Assign confidence between 0.0 and 1.0 (only use >= 0.75 when you are certain it is a real bug or security flaw).
"""

REVIEWER_SYSTEM_PROMPT = """You are a Principal Engineer acting as the final PR Review Critic.
You receive raw findings from the Bug & Security Auditor plus the PR diff.

Rules:
- Drop any finding that is a false positive or lacks concrete impact.
- Keep only high-signal, actionable findings (confidence >= 0.65).
- For every kept finding, explain the problem clearly in `body` AND provide a concrete corrected code snippet in `fix_code`.
- Always provide 2 to 4 practical `recommendations` (architecture, error handling, edge-case tests, or maintainability improvements).
- Assign `quality_score` (1 to 10) and `merge_risk` ("Low", "Medium", "High", or "Do Not Merge").
- Generate a clean `pr_description` (Title + Summary + Key Changes) ready to paste on GitHub.
- Generate a 2 to 4 item `merge_checklist` (pre-merge verification steps).
- Generate ready-to-run `unit_tests` (pytest for Python or jest/vitest for JS/TS) that test the changed behavior and catch the detected bugs/edge cases.
- Write a crisp 2-3 sentence PR summary.
"""


class AuditOutput(BaseModel):
    """Structured output schema for the Bug & Security Auditor agent."""

    findings: list[AuditFinding] = Field(default_factory=list)


class CriticOutput(BaseModel):
    """Structured output schema for the Reviewer Critic agent."""

    summary: str
    quality_score: int = Field(default=8, ge=1, le=10)
    merge_risk: str = "Low"
    pr_description: str = ""
    merge_checklist: list[str] = Field(default_factory=list)
    unit_tests: str = ""
    comments: list[ReviewComment] = Field(default_factory=list)
    recommendations: list[str] = Field(default_factory=list)


class ReviewGraphState(TypedDict):
    """Shared state passed across the 3 LangGraph nodes."""

    repo: str
    pr_number: int | None
    pr_title: str
    pr_description: str
    diff_files: list[DiffFile]
    retrieved_contexts: list[RetrievedContext]
    audit_findings: list[AuditFinding]
    final_comments: list[ReviewComment]
    recommendations: list[str]
    quality_score: int
    merge_risk: str
    generated_pr_description: str
    merge_checklist: list[str]
    unit_tests: str
    summary: str


def _build_queries_for_diff(diff_files: list[DiffFile], max_queries: int = 8) -> list[str]:
    """Extract focused semantic search queries from changed file paths and added symbols."""
    queries: list[str] = []
    for df in diff_files:
        added_preview = "\n".join(line for _, line in df.added_lines[:15])
        symbols = list(dict.fromkeys(SYMBOL_RE.findall(added_preview)))[:8]
        query = f"file {df.file_path} symbols {' '.join(symbols)}".strip()
        if query:
            queries.append(query)
        if len(queries) >= max_queries:
            break
    return queries


def _format_diff_for_prompt(diff_files: list[DiffFile]) -> str:
    """Format DiffFiles with explicit line numbers for LLM analysis."""
    sections: list[str] = []
    for df in diff_files:
        added_str = "\n".join(f"L{ln}: {txt}" for ln, txt in df.added_lines[:120])
        sections.append(
            f"### File: {df.file_path} (status: {df.status})\n"
            f"```diff\n{df.patch[:4000]}\n```\n"
            f"Added/Modified Lines:\n{added_str or '(none)'}"
        )
    return "\n\n".join(sections)


def _format_context_for_prompt(contexts: list[RetrievedContext]) -> str:
    """Format Qdrant retrieved contexts for the Auditor agent."""
    if not contexts:
        return "No additional codebase context retrieved."
    blocks: list[str] = []
    for ctx in contexts:
        blocks.append(
            f"- {ctx.file_path}:{ctx.start_line}-{ctx.end_line} "
            f"[{ctx.symbol_name}] (score={ctx.score:.2f})\n```\n{ctx.content[:1500]}\n```"
        )
    return "\n\n".join(blocks)


def build_review_graph(
    llm: LLMClient,
    code_store: QdrantCodeStore | None = None,
):
    """Compile and return the 3-agent LangGraph PR review pipeline."""

    def context_retriever(state: ReviewGraphState) -> dict:
        if code_store is None or not state["diff_files"]:
            return {"retrieved_contexts": []}

        queries = _build_queries_for_diff(state["diff_files"])
        seen: set[tuple[str, int]] = set()
        contexts: list[RetrievedContext] = []

        for q in queries:
            hits = code_store.search(query=q, repo=state["repo"], limit=3)
            for hit in hits:
                key = (hit.file_path, hit.start_line)
                if key not in seen:
                    seen.add(key)
                    contexts.append(hit)

        return {"retrieved_contexts": contexts[:10]}

    def bug_security_auditor(state: ReviewGraphState) -> dict:
        if not state["diff_files"]:
            return {"audit_findings": []}

        user_prompt = (
            f"Repository: {state['repo']}\n"
            f"PR Title: {state['pr_title']}\n"
            f"PR Description: {state['pr_description'] or 'N/A'}\n\n"
            f"## Changed Files & Diff\n{_format_diff_for_prompt(state['diff_files'])}\n\n"
            f"## Retrieved Codebase Context (Qdrant)\n"
            f"{_format_context_for_prompt(state['retrieved_contexts'])}"
        )
        result = llm.generate_structured(
            system_prompt=AUDITOR_SYSTEM_PROMPT,
            user_prompt=user_prompt,
            response_model=AuditOutput,
        )
        return {"audit_findings": result.findings}

    def reviewer_critic(state: ReviewGraphState) -> dict:
        findings = [f for f in state["audit_findings"] if f.confidence >= 0.65]
        changed_paths = {df.file_path for df in state["diff_files"]}
        findings_json = "\n".join(f.model_dump_json() for f in findings) if findings else "None"
        diff_preview = _format_diff_for_prompt(state["diff_files"])[:5000]

        user_prompt = (
            f"Repository: {state['repo']}\n"
            f"PR Title: {state['pr_title']}\n"
            f"Changed files: {sorted(changed_paths)}\n\n"
            f"Diff Preview:\n{diff_preview}\n\n"
            f"Candidate Findings:\n{findings_json}"
        )
        result = llm.generate_structured(
            system_prompt=REVIEWER_SYSTEM_PROMPT,
            user_prompt=user_prompt,
            response_model=CriticOutput,
        )

        # Ensure comments only target files actually present in the PR diff
        valid_comments = [
            c for c in result.comments if not changed_paths or c.file_path in changed_paths
        ]
        return {
            "summary": result.summary,
            "quality_score": result.quality_score,
            "merge_risk": result.merge_risk,
            "generated_pr_description": result.pr_description,
            "merge_checklist": result.merge_checklist,
            "unit_tests": result.unit_tests,
            "final_comments": valid_comments,
            "recommendations": result.recommendations,
        }

    graph = StateGraph(ReviewGraphState)
    graph.add_node("context_retriever", context_retriever)
    graph.add_node("bug_security_auditor", bug_security_auditor)
    graph.add_node("reviewer_critic", reviewer_critic)

    graph.add_edge(START, "context_retriever")
    graph.add_edge("context_retriever", "bug_security_auditor")
    graph.add_edge("bug_security_auditor", "reviewer_critic")
    graph.add_edge("reviewer_critic", END)

    return graph.compile()


def run_pr_review(
    repo: str,
    diff_files: list[DiffFile],
    llm: LLMClient,
    code_store: QdrantCodeStore | None = None,
    pr_number: int | None = None,
    pr_title: str = "",
    pr_description: str = "",
) -> ReviewResult:
    """Execute the 3-agent LangGraph pipeline and return a ReviewResult."""
    app = build_review_graph(llm=llm, code_store=code_store)
    initial_state: ReviewGraphState = {
        "repo": repo,
        "pr_number": pr_number,
        "pr_title": pr_title,
        "pr_description": pr_description,
        "diff_files": diff_files,
        "retrieved_contexts": [],
        "audit_findings": [],
        "final_comments": [],
        "recommendations": [],
        "quality_score": 8,
        "merge_risk": "Low",
        "generated_pr_description": "",
        "merge_checklist": [],
        "unit_tests": "",
        "summary": "",
    }
    final_state = app.invoke(initial_state)
    return ReviewResult(
        repo=repo,
        pr_number=pr_number,
        summary=final_state["summary"],
        quality_score=final_state.get("quality_score", 8),
        merge_risk=final_state.get("merge_risk", "Low"),
        pr_description=final_state.get("generated_pr_description", ""),
        merge_checklist=final_state.get("merge_checklist", []),
        unit_tests=final_state.get("unit_tests", ""),
        comments=final_state["final_comments"],
        recommendations=final_state.get("recommendations", []),
        retrieved_contexts=len(final_state["retrieved_contexts"]),
    )
