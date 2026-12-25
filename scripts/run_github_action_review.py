"""Zero-server entrypoint for running AI PR review inside GitHub Actions."""

from __future__ import annotations

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from pr_reviewer.agents.graph import run_pr_review
from pr_reviewer.agents.llm import GeminiLLMClient
from pr_reviewer.github.client import GitHubClient
from pr_reviewer.indexing.chunker import chunk_directory
from pr_reviewer.indexing.embeddings import GeminiEmbedder
from pr_reviewer.indexing.qdrant_store import QdrantCodeStore


def main() -> None:
    repo = os.environ["GITHUB_REPOSITORY"]
    pr_number = int(os.environ["PR_NUMBER"])
    github_token = os.environ["GITHUB_TOKEN"]
    gemini_api_key = os.environ.get("GEMINI_API_KEY", "")
    if not gemini_api_key:
        raise SystemExit("GEMINI_API_KEY secret is required in GitHub Actions.")

    gemini_model = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")
    embedding_model = os.getenv("GEMINI_EMBEDDING_MODEL", "gemini-embedding-001")

    gh = GitHubClient(token=github_token)
    meta = gh.fetch_pr_metadata(repo=repo, pr_number=pr_number)
    diff_files = gh.fetch_pr_files(repo=repo, pr_number=pr_number)
    if not diff_files:
        print(f"No diff files found for {repo}#{pr_number}; skipping.")
        return

    embedder = GeminiEmbedder(api_key=gemini_api_key, model=embedding_model)
    store = QdrantCodeStore(embedder=embedder, location=":memory:")
    chunks = chunk_directory(repo=repo, root_dir=".")
    indexed = store.index_chunks(chunks)
    print(f"Indexed {indexed} chunks into in-memory Qdrant.")

    llm = GeminiLLMClient(api_key=gemini_api_key, model=gemini_model)
    result = run_pr_review(
        repo=repo,
        diff_files=diff_files,
        llm=llm,
        code_store=store,
        pr_number=pr_number,
        pr_title=meta.get("title", ""),
        pr_description=meta.get("body") or "",
    )

    commit_id = (meta.get("head") or {}).get("sha")
    gh.post_pr_review(repo=repo, pr_number=pr_number, review=result, commit_id=commit_id)
    print(f"Posted review on {repo}#{pr_number} with {len(result.comments)} comments.")


if __name__ == "__main__":
    main()
