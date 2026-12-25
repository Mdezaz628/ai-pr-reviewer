"""Pydantic data models shared across indexing, agents, and API."""

from enum import Enum
from pydantic import BaseModel, Field


class Severity(str, Enum):
    """Severity levels for code review findings."""

    CRITICAL = "critical"
    HIGH = "high"
    MEDIUM = "medium"


class CodeChunk(BaseModel):
    """A semantically meaningful unit of source code (function, class, method)."""

    chunk_id: str
    repo: str
    file_path: str
    language: str
    symbol_name: str
    node_type: str
    start_line: int
    end_line: int
    content: str


class DiffFile(BaseModel):
    """A changed file parsed from a PR diff."""

    file_path: str
    status: str = "modified"
    patch: str = ""
    added_lines: list[tuple[int, str]] = Field(default_factory=list)


class RetrievedContext(BaseModel):
    """Context retrieved from Qdrant for a changed file or symbol."""

    query: str
    file_path: str
    symbol_name: str
    start_line: int
    end_line: int
    score: float
    content: str


class AuditFinding(BaseModel):
    """Raw finding produced by the Bug & Security Auditor agent."""

    file_path: str
    line: int
    severity: Severity
    category: str = Field(description="e.g. bug, security, edge_case, concurrency")
    title: str
    description: str
    suggestion: str = ""
    confidence: float = Field(ge=0.0, le=1.0, default=0.8)


class ReviewComment(BaseModel):
    """Final validated review comment ready to post to GitHub."""

    file_path: str
    line: int
    severity: Severity
    category: str
    title: str
    body: str
    fix_code: str = Field(
        default="",
        description="Concrete corrected code snippet showing how to fix the issue.",
    )


class ReviewResult(BaseModel):
    """Complete review output for a pull request or diff."""

    repo: str
    pr_number: int | None = None
    summary: str
    quality_score: int = Field(default=8, ge=1, le=10)
    merge_risk: str = Field(default="Low", description="Low, Medium, High, or Do Not Merge")
    pr_description: str = Field(default="", description="Ready-to-paste GitHub PR title and description.")
    merge_checklist: list[str] = Field(default_factory=list, description="Pre-merge QA checklist.")
    unit_tests: str = Field(default="", description="Ready-to-run unit tests covering the diff/bugs.")
    comments: list[ReviewComment] = Field(default_factory=list)
    recommendations: list[str] = Field(
        default_factory=list,
        description="Actionable architectural, performance, or testing improvements.",
    )
    retrieved_contexts: int = 0


class SecurityIssue(BaseModel):
    """A security or secret-leak finding in a repository."""

    file_path: str
    severity: Severity
    category: str
    title: str
    description: str
    fix: str


class RepoSecurityReport(BaseModel):
    """Security & secrets audit report for a GitHub repository."""

    repo: str
    security_grade: str = Field(description="Grade A, B, C, D, or F")
    summary: str
    files_scanned: int = 0
    issues: list[SecurityIssue] = Field(default_factory=list)
    recommendations: list[str] = Field(default_factory=list)
