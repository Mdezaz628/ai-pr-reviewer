"""FastAPI server for GitHub PR webhooks, manual reviews, and codebase indexing."""

from __future__ import annotations

import logging
import re
from fastapi import BackgroundTasks, FastAPI, Header, HTTPException, Request
from fastapi.responses import HTMLResponse
from pydantic import BaseModel

from pr_reviewer.agents.architecture import analyze_repo_architecture
from pr_reviewer.agents.diff_parser import parse_unified_diff
from pr_reviewer.agents.graph import run_pr_review
from pr_reviewer.agents.llm import GeminiLLMClient
from pr_reviewer.config import Settings, get_settings
from pr_reviewer.github.client import GitHubClient, verify_webhook_signature
from pr_reviewer.indexing.chunker import chunk_directory
from pr_reviewer.indexing.embeddings import GeminiEmbedder
from pr_reviewer.indexing.qdrant_store import QdrantCodeStore
from pr_reviewer.models import ArchitectureAnalysis, ReviewResult
from pr_reviewer.ui import INDEX_HTML

PR_URL_RE = re.compile(r"github\.com/([^/]+/[^/]+)/pull/(\d+)")
REPO_URL_RE = re.compile(r"github\.com/([^/]+/[^/#?]+)")

logger = logging.getLogger(__name__)

app = FastAPI(
    title="Autonomous Multi-Agent GitHub PR Reviewer",
    version="0.1.0",
    description="LangGraph + Gemini + Qdrant + Tree-sitter automated PR review service.",
)


class IndexRequest(BaseModel):
    """Request body for indexing a local repository directory into Qdrant."""

    repo: str
    local_path: str


class IndexResponse(BaseModel):
    """Response returned after indexing a repository."""

    repo: str
    chunks_indexed: int


class ManualReviewRequest(BaseModel):
    """Request body for manually triggering a PR or raw diff review."""

    repo: str = ""
    pr_number: int | None = None
    pr_url: str | None = None
    pr_title: str = ""
    pr_description: str = ""
    diff: str | None = None
    post_to_github: bool = False


def parse_pr_url(pr_url: str) -> tuple[str, int]:
    """Extract (owner/repo, pr_number) from a GitHub Pull Request URL."""
    match = PR_URL_RE.search(pr_url)
    if not match:
        raise HTTPException(status_code=400, detail="Invalid GitHub PR URL. Expected https://github.com/owner/repo/pull/123")
    return match.group(1), int(match.group(2))


def parse_repo_identifier(repo_or_url: str) -> str:
    """Extract owner/repo from a GitHub URL or validate owner/repo string."""
    cleaned = repo_or_url.strip().rstrip("/")
    if cleaned.endswith(".git"):
        cleaned = cleaned[:-4]
    match = REPO_URL_RE.search(cleaned)
    if match:
        return match.group(1)
    if "/" in cleaned and len(cleaned.split("/")) == 2:
        return cleaned
    raise HTTPException(status_code=400, detail="Invalid GitHub repo URL. Expected https://github.com/owner/repo")


class ArchitectureRequest(BaseModel):
    """Request body for generating a repository architecture diagram."""

    repo_url: str


def _build_code_store(settings: Settings) -> QdrantCodeStore | None:
    """Create a QdrantCodeStore if Gemini API key is configured."""
    if not settings.gemini_api_key:
        return None
    embedder = GeminiEmbedder(
        api_key=settings.gemini_api_key,
        model=settings.gemini_embedding_model,
    )
    return QdrantCodeStore(
        embedder=embedder,
        location=settings.qdrant_location,
        api_key=settings.qdrant_api_key,
        collection_name=settings.qdrant_collection,
    )


def _process_pr_review(
    repo: str,
    pr_number: int,
    pr_title: str,
    pr_description: str,
    commit_id: str | None,
    settings: Settings,
) -> None:
    """Background task to fetch PR diff, run multi-agent review, and post to GitHub."""
    try:
        gh = GitHubClient(token=settings.github_token)
        diff_files = gh.fetch_pr_files(repo=repo, pr_number=pr_number)
        if not diff_files:
            logger.info("PR %s#%s has no diff files; skipping.", repo, pr_number)
            return

        llm = GeminiLLMClient(api_key=settings.gemini_api_key, model=settings.gemini_model)
        store = _build_code_store(settings)
        result = run_pr_review(
            repo=repo,
            diff_files=diff_files,
            llm=llm,
            code_store=store,
            pr_number=pr_number,
            pr_title=pr_title,
            pr_description=pr_description,
        )
        gh.post_pr_review(repo=repo, pr_number=pr_number, review=result, commit_id=commit_id)
        logger.info("Posted review for %s#%s with %d comments.", repo, pr_number, len(result.comments))
    except Exception:
        logger.exception("Failed to process PR review for %s#%s", repo, pr_number)


@app.get("/", response_class=HTMLResponse)
def home() -> HTMLResponse:
    """Serve the 1-click Web UI."""
    return HTMLResponse(content=INDEX_HTML)


@app.get("/health")
def health() -> dict:
    """Basic health check endpoint."""
    settings = get_settings()
    return {
        "status": "ok",
        "gemini_configured": bool(settings.gemini_api_key),
        "github_configured": bool(settings.github_token),
        "qdrant_location": settings.qdrant_location,
    }


@app.post("/index", response_model=IndexResponse)
def index_repository(req: IndexRequest) -> IndexResponse:
    """Chunk a local repository with Tree-sitter and index it in Qdrant."""
    settings = get_settings()
    store = _build_code_store(settings)
    if store is None:
        raise HTTPException(status_code=400, detail="GEMINI_API_KEY is required for embeddings.")

    chunks = chunk_directory(repo=req.repo, root_dir=req.local_path)
    count = store.index_chunks(chunks)
    return IndexResponse(repo=req.repo, chunks_indexed=count)


@app.post("/review", response_model=ReviewResult)
def review_pr(req: ManualReviewRequest) -> ReviewResult:
    """Manually run the 3-agent PR review on a unified diff or live GitHub PR."""
    settings = get_settings()
    if not settings.gemini_api_key:
        raise HTTPException(status_code=400, detail="GEMINI_API_KEY is required to run review.")

    repo = req.repo
    pr_number = req.pr_number
    if req.pr_url:
        repo, pr_number = parse_pr_url(req.pr_url)

    gh = GitHubClient(token=settings.github_token)
    commit_id: str | None = None
    pr_title = req.pr_title
    pr_description = req.pr_description

    if req.diff:
        diff_files = parse_unified_diff(req.diff)
    elif pr_number is not None and repo:
        meta = gh.fetch_pr_metadata(repo=repo, pr_number=pr_number)
        pr_title = pr_title or meta.get("title", "")
        pr_description = pr_description or (meta.get("body") or "")
        commit_id = (meta.get("head") or {}).get("sha")
        diff_files = gh.fetch_pr_files(repo=repo, pr_number=pr_number)
    else:
        raise HTTPException(status_code=400, detail="Provide 'pr_url', 'diff', or both 'repo' and 'pr_number'.")

    llm = GeminiLLMClient(api_key=settings.gemini_api_key, model=settings.gemini_model)
    store = _build_code_store(settings)
    result = run_pr_review(
        repo=repo or "manual/diff",
        diff_files=diff_files,
        llm=llm,
        code_store=store,
        pr_number=pr_number,
        pr_title=pr_title,
        pr_description=pr_description,
    )

    if req.post_to_github and pr_number is not None and repo:
        gh.post_pr_review(repo=repo, pr_number=pr_number, review=result, commit_id=commit_id)

    return result


@app.post("/architecture", response_model=ArchitectureAnalysis)
def generate_architecture(req: ArchitectureRequest) -> ArchitectureAnalysis:
    """Analyze any GitHub repository URL and return an ArchitectureAnalysis with Mermaid diagram."""
    settings = get_settings()
    if not settings.gemini_api_key:
        raise HTTPException(status_code=400, detail="GEMINI_API_KEY is required.")

    repo = parse_repo_identifier(req.repo_url)
    gh = GitHubClient(token=settings.github_token)
    llm = GeminiLLMClient(api_key=settings.gemini_api_key, model=settings.gemini_model)
    return analyze_repo_architecture(repo=repo, llm=llm, gh=gh)


@app.post("/webhook")
async def github_webhook(
    request: Request,
    background_tasks: BackgroundTasks,
    x_github_event: str | None = Header(default=None),
    x_hub_signature_256: str | None = Header(default=None),
) -> dict:
    """Receive GitHub pull_request webhook events and trigger async review."""
    settings = get_settings()
    body = await request.body()

    if not verify_webhook_signature(body, x_hub_signature_256, settings.github_webhook_secret):
        raise HTTPException(status_code=401, detail="Invalid webhook signature.")

    if x_github_event == "ping":
        return {"status": "pong"}

    if x_github_event != "pull_request":
        return {"status": "ignored", "event": x_github_event}

    payload = await request.json()
    action = payload.get("action")
    if action not in {"opened", "synchronize", "reopened"}:
        return {"status": "ignored", "action": action}

    pr = payload.get("pull_request") or {}
    repo_full_name = (payload.get("repository") or {}).get("full_name")
    pr_number = pr.get("number")

    if not repo_full_name or not pr_number:
        raise HTTPException(status_code=400, detail="Missing repository or PR number in payload.")

    background_tasks.add_task(
        _process_pr_review,
        repo=repo_full_name,
        pr_number=int(pr_number),
        pr_title=pr.get("title", ""),
        pr_description=pr.get("body") or "",
        commit_id=(pr.get("head") or {}).get("sha"),
        settings=settings,
    )
    return {"status": "queued", "repo": repo_full_name, "pr_number": pr_number}
