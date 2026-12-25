"""Tests for diff parsing, LangGraph multi-agent pipeline, and FastAPI webhook server."""

from __future__ import annotations

import hashlib
import hmac
import json
from fastapi.testclient import TestClient

from pr_reviewer.agents.architecture import analyze_repo_architecture
from pr_reviewer.agents.diff_parser import parse_unified_diff
from pr_reviewer.agents.graph import AuditOutput, CriticOutput, run_pr_review
from pr_reviewer.api import app, parse_pr_url, parse_repo_identifier
from pr_reviewer.config import get_settings
from pr_reviewer.github.client import verify_webhook_signature
from pr_reviewer.models import ArchitectureAnalysis, ArchitectureModule, AuditFinding, ReviewComment, Severity


class MockLLMClient:
    """Mock LLM returning deterministic AuditOutput and CriticOutput."""

    def generate_structured(self, system_prompt, user_prompt, response_model):
        if response_model is AuditOutput:
            return AuditOutput(
                findings=[
                    AuditFinding(
                        file_path="app/db.py",
                        line=12,
                        severity=Severity.CRITICAL,
                        category="security",
                        title="SQL Injection vulnerability",
                        description="User input is interpolated directly into SQL string.",
                        suggestion="Use parameterized queries.",
                        confidence=0.95,
                    ),
                    AuditFinding(
                        file_path="app/db.py",
                        line=14,
                        severity=Severity.MEDIUM,
                        category="style",
                        title="Low confidence nitpick",
                        description="Minor naming preference.",
                        confidence=0.40,
                    ),
                ]
            )
        if response_model is CriticOutput:
            return CriticOutput(
                summary="Found 1 critical SQL injection vulnerability in app/db.py.",
                comments=[
                    ReviewComment(
                        file_path="app/db.py",
                        line=12,
                        severity=Severity.CRITICAL,
                        category="security",
                        title="SQL Injection vulnerability",
                        body="Avoid f-strings in SQL queries; use parameterized bindings instead.",
                    )
                ],
            )
        raise ValueError(f"Unexpected response_model: {response_model}")


def test_parse_unified_diff() -> None:
    diff = """diff --git a/app/db.py b/app/db.py
index 1111111..2222222 100644
--- a/app/db.py
+++ b/app/db.py
@@ -10,2 +10,3 @@ def fetch_user(cursor, username):
     query = "SELECT * FROM users"
+    cursor.execute(f"SELECT * FROM users WHERE name = '{username}'")
     return cursor.fetchall()
"""
    files = parse_unified_diff(diff)
    assert len(files) == 1
    assert files[0].file_path == "app/db.py"
    assert files[0].added_lines == [
        (11, '    cursor.execute(f"SELECT * FROM users WHERE name = \'{username}\'")')
    ]


def test_langgraph_multi_agent_review() -> None:
    diff = """diff --git a/app/db.py b/app/db.py
--- a/app/db.py
+++ b/app/db.py
@@ -10,2 +10,3 @@ def fetch_user(cursor, username):
     pass
+    cursor.execute(f"SELECT * FROM users WHERE name = '{username}'")
"""
    diff_files = parse_unified_diff(diff)
    result = run_pr_review(
        repo="acme/app",
        diff_files=diff_files,
        llm=MockLLMClient(),
        code_store=None,
        pr_number=42,
        pr_title="Fix user lookup",
    )
    assert result.pr_number == 42
    assert len(result.comments) == 1
    assert result.comments[0].severity == Severity.CRITICAL
    assert result.comments[0].file_path == "app/db.py"


def test_webhook_signature_verification() -> None:
    secret = "supersecret"
    payload = b'{"action":"opened"}'
    sig = "sha256=" + hmac.new(secret.encode(), payload, hashlib.sha256).hexdigest()

    assert verify_webhook_signature(payload, sig, secret) is True
    assert verify_webhook_signature(payload, "sha256=bad", secret) is False
    assert verify_webhook_signature(payload, None, secret) is False


def test_fastapi_health_and_webhook_ping(monkeypatch) -> None:
    monkeypatch.setenv("GITHUB_WEBHOOK_SECRET", "test-secret")
    get_settings.cache_clear()
    try:
        client = TestClient(app)
        resp = client.get("/health")
        assert resp.status_code == 200
        assert resp.json()["status"] == "ok"

        body = json.dumps({"zen": "Keep it logically awesome."}).encode("utf-8")
        sig = "sha256=" + hmac.new(b"test-secret", body, hashlib.sha256).hexdigest()
        ping_resp = client.post(
            "/webhook",
            headers={"X-GitHub-Event": "ping", "X-Hub-Signature-256": sig},
            content=body,
        )
        assert ping_resp.status_code == 200
        assert ping_resp.json()["status"] == "pong"

        home_resp = client.get("/")
        assert home_resp.status_code == 200
        assert "Autonomous Multi-Agent PR Reviewer" in home_resp.text
    finally:
        get_settings.cache_clear()


def test_parse_pr_url() -> None:
    repo, pr_num = parse_pr_url("https://github.com/Mdezaz628/ai-pr-reviewer/pull/1")
    assert repo == "Mdezaz628/ai-pr-reviewer"
    assert pr_num == 1
    assert parse_repo_identifier("https://github.com/Mdezaz628/ai-pr-reviewer") == "Mdezaz628/ai-pr-reviewer"


def test_architecture_analyzer() -> None:
    class FakeGH:
        def fetch_repo_tree(self, repo: str, max_paths: int = 200):
            return ["src/api.py", "README.md"]

        def fetch_file_text(self, repo: str, path: str, max_chars: int = 4000):
            return "# Demo Repo"

    class FakeArchLLM:
        def generate_structured(self, system_prompt, user_prompt, response_model):
            return ArchitectureAnalysis(
                repo="acme/demo",
                overview="FastAPI service",
                tech_stack=["Python", "FastAPI"],
                mermaid_diagram='flowchart TD\n  A["API"] --> B["DB"]',
                modules=[ArchitectureModule(name="API", path="src/api.py", role="HTTP server")],
                recommendations=["Add rate limiting."],
            )

    res = analyze_repo_architecture(repo="acme/demo", llm=FakeArchLLM(), gh=FakeGH())
    assert res.repo == "acme/demo"
    assert res.mermaid_diagram.startswith("flowchart TD")
    assert len(res.recommendations) == 1
