"""GitHub REST API client and HMAC webhook verification."""

from __future__ import annotations

import hashlib
import hmac
import httpx

from pr_reviewer.agents.diff_parser import extract_added_lines
from pr_reviewer.models import DiffFile, ReviewResult


def verify_webhook_signature(payload_body: bytes, signature_header: str | None, secret: str) -> bool:
    """Verify GitHub X-Hub-Signature-256 HMAC-SHA256 signature."""
    if not secret:
        return True
    if not signature_header or not signature_header.startswith("sha256="):
        return False

    expected_sig = "sha256=" + hmac.new(
        secret.encode("utf-8"),
        payload_body,
        hashlib.sha256,
    ).hexdigest()
    return hmac.compare_digest(expected_sig, signature_header)


def format_review_markdown(review: ReviewResult) -> str:
    """Format a ReviewResult into a clean Markdown PR summary."""
    lines = ["## 🤖 Autonomous Multi-Agent Code Review", "", review.summary, ""]
    if not review.comments:
        lines.append("✅ No high-confidence bugs or security vulnerabilities found.")
        return "\n".join(lines)

    lines.append(f"### Findings ({len(review.comments)})")
    for idx, c in enumerate(review.comments, start=1):
        lines.append(
            f"{idx}. **[{c.severity.value.upper()}] `{c.file_path}:{c.line}` — {c.title}** (`{c.category}`)\n"
            f"   {c.body}"
        )
    return "\n".join(lines)


class GitHubClient:
    """Async/sync GitHub REST API wrapper for fetching PR diffs and posting reviews."""

    def __init__(self, token: str, base_url: str = "https://api.github.com") -> None:
        self.token = token
        self.base_url = base_url.rstrip("/")

    def _headers(self) -> dict[str, str]:
        headers = {
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
        }
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        return headers

    def fetch_pr_metadata(self, repo: str, pr_number: int) -> dict:
        """Fetch PR title, body, and head commit SHA."""
        url = f"{self.base_url}/repos/{repo}/pulls/{pr_number}"
        with httpx.Client(timeout=20.0) as client:
            resp = client.get(url, headers=self._headers())
            resp.raise_for_status()
            return resp.json()

    def fetch_repo_tree(self, repo: str, max_paths: int = 200) -> list[str]:
        """Fetch the file tree of a GitHub repository's default branch."""
        with httpx.Client(timeout=20.0) as client:
            meta_resp = client.get(f"{self.base_url}/repos/{repo}", headers=self._headers())
            meta_resp.raise_for_status()
            default_branch = meta_resp.json().get("default_branch", "main")

            tree_resp = client.get(
                f"{self.base_url}/repos/{repo}/git/trees/{default_branch}",
                headers=self._headers(),
                params={"recursive": "1"},
            )
            tree_resp.raise_for_status()
            tree_items = tree_resp.json().get("tree", [])
            paths = [item["path"] for item in tree_items if item.get("type") == "blob"]
            return paths[:max_paths]

    def fetch_file_text(self, repo: str, path: str, max_chars: int = 4000) -> str:
        """Fetch a raw text file (e.g. README.md, package.json) from a GitHub repo."""
        url = f"{self.base_url}/repos/{repo}/contents/{path}"
        headers = {**self._headers(), "Accept": "application/vnd.github.raw+json"}
        with httpx.Client(timeout=20.0) as client:
            resp = client.get(url, headers=headers)
            if resp.status_code != 200:
                return ""
            return resp.text[:max_chars]

    def fetch_pr_files(self, repo: str, pr_number: int) -> list[DiffFile]:
        """Fetch changed files and patches for a PR."""
        url = f"{self.base_url}/repos/{repo}/pulls/{pr_number}/files"
        diff_files: list[DiffFile] = []
        page = 1

        with httpx.Client(timeout=20.0) as client:
            while True:
                resp = client.get(
                    url,
                    headers=self._headers(),
                    params={"per_page": 100, "page": page},
                )
                resp.raise_for_status()
                items = resp.json()
                if not items:
                    break
                for item in items:
                    patch = item.get("patch") or ""
                    diff_files.append(
                        DiffFile(
                            file_path=item["filename"],
                            status=item.get("status", "modified"),
                            patch=patch,
                            added_lines=extract_added_lines(patch),
                        )
                    )
                if len(items) < 100:
                    break
                page += 1

        return diff_files

    def post_pr_review(
        self,
        repo: str,
        pr_number: int,
        review: ReviewResult,
        commit_id: str | None = None,
    ) -> dict:
        """Post inline review comments + summary to a GitHub PR."""
        if not self.token:
            raise ValueError("GITHUB_TOKEN is required to post PR reviews.")

        url = f"{self.base_url}/repos/{repo}/pulls/{pr_number}/reviews"
        inline_comments = [
            {
                "path": c.file_path,
                "line": max(1, c.line),
                "side": "RIGHT",
                "body": f"**[{c.severity.value.upper()}] {c.title}** (`{c.category}`)\n\n{c.body}",
            }
            for c in review.comments
        ]

        payload: dict = {
            "body": format_review_markdown(review),
            "event": "COMMENT",
        }
        if commit_id:
            payload["commit_id"] = commit_id
        if inline_comments:
            payload["comments"] = inline_comments

        with httpx.Client(timeout=20.0) as client:
            resp = client.post(url, headers=self._headers(), json=payload)
            if resp.status_code == 422 and inline_comments:
                # Fallback to summary-only review if any line number is outside GitHub's diff hunk
                payload.pop("comments", None)
                resp = client.post(url, headers=self._headers(), json=payload)
            resp.raise_for_status()
            return resp.json()
