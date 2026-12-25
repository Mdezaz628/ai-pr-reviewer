"""Evaluation harness to benchmark the multi-agent PR reviewer on sample buggy PRs."""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from pr_reviewer.agents.diff_parser import parse_unified_diff
from pr_reviewer.agents.graph import AuditOutput, CriticOutput, run_pr_review
from pr_reviewer.agents.llm import GeminiLLMClient
from pr_reviewer.models import AuditFinding, ReviewComment, Severity

BENCHMARK_PRS = [
    {
        "name": "sql_injection_pr",
        "expected_category": "security",
        "diff": """diff --git a/api/users.py b/api/users.py
--- a/api/users.py
+++ b/api/users.py
@@ -15,2 +15,3 @@ def get_user(db, email: str):
-    return db.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
+    return db.execute(f"SELECT * FROM users WHERE email = '{email}'").fetchone()
""",
    },
    {
        "name": "null_deref_pr",
        "expected_category": "bug",
        "diff": """diff --git a/services/billing.py b/services/billing.py
--- a/services/billing.py
+++ b/services/billing.py
@@ -20,2 +20,4 @@ def get_customer_plan(customer_repo, user_id: int) -> str:
     customer = customer_repo.find(user_id)
+    # Assume customer always exists
+    return customer.subscription.plan_name
""",
    },
]


class OfflineMockLLM:
    """Offline mock LLM for smoke-testing the evaluation harness without API keys."""

    def generate_structured(self, system_prompt, user_prompt, response_model):
        if response_model is AuditOutput:
            if "SELECT * FROM users WHERE email" in user_prompt:
                return AuditOutput(
                    findings=[
                        AuditFinding(
                            file_path="api/users.py",
                            line=16,
                            severity=Severity.CRITICAL,
                            category="security",
                            title="SQL Injection via f-string",
                            description="Unsanitized email interpolated into SQL query.",
                            confidence=0.96,
                        )
                    ]
                )
            return AuditOutput(
                findings=[
                    AuditFinding(
                        file_path="services/billing.py",
                        line=22,
                        severity=Severity.HIGH,
                        category="bug",
                        title="Potential AttributeError on None customer",
                        description="customer_repo.find(user_id) may return None.",
                        confidence=0.88,
                    )
                ]
            )
        if response_model is CriticOutput:
            file_path = "api/users.py" if "api/users.py" in user_prompt else "services/billing.py"
            category = "security" if file_path == "api/users.py" else "bug"
            return CriticOutput(
                summary=f"Detected 1 {category} issue in {file_path}.",
                comments=[
                    ReviewComment(
                        file_path=file_path,
                        line=16 if file_path == "api/users.py" else 22,
                        severity=Severity.HIGH,
                        category=category,
                        title=f"Verified {category} issue",
                        body="Fix before merging.",
                    )
                ],
            )
        raise ValueError(f"Unsupported schema: {response_model}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Evaluate PR reviewer on benchmark diffs.")
    parser.add_argument("--live", action="store_true", help="Use live Gemini API (requires GEMINI_API_KEY).")
    args = parser.parse_args()

    if args.live:
        api_key = os.getenv("GEMINI_API_KEY", "")
        if not api_key:
            raise SystemExit("GEMINI_API_KEY environment variable is required for --live mode.")
        llm = GeminiLLMClient(
            api_key=api_key,
            model=os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite"),
        )
    else:
        llm = OfflineMockLLM()

    passed = 0
    for case in BENCHMARK_PRS:
        diff_files = parse_unified_diff(case["diff"])
        result = run_pr_review(
            repo="benchmark/repo",
            diff_files=diff_files,
            llm=llm,
            pr_title=case["name"],
        )
        matched = any(c.category == case["expected_category"] for c in result.comments)
        passed += int(matched)
        print(f"[{ 'PASS' if matched else 'FAIL' }] {case['name']}: {len(result.comments)} comments | {result.summary}")

    print(f"\nBenchmark Score: {passed}/{len(BENCHMARK_PRS)} cases matched expected category.")


if __name__ == "__main__":
    main()
