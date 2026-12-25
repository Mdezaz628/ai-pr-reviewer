# Autonomous Multi-Agent GitHub PR & Code Reviewer

An autonomous, RAG-powered GitHub Pull Request reviewer built with **LangGraph**, **Google Gemini**, **Qdrant**, **Tree-sitter**, and **FastAPI**.

## Architecture

```mermaid
flowchart LR
    GH[GitHub PR Webhook] -->|HMAC Verified| API[FastAPI Server]
    API --> Diff[Unified Diff Parser]
    Diff --> A1[Agent 1: Context Retriever]
    A1 <-->|Semantic Search| Q[(Qdrant Vector DB)]
    TS[Tree-sitter Chunker] -->|Index Repo| Q
    A1 --> A2[Agent 2: Bug & Security Auditor]
    A2 -->|Gemini Structured Output| A3[Agent 3: Reviewer Critic]
    A3 -->|Inline & Summary Review| GHAPI[GitHub REST API]
    GHAPI --> GH
```

## Features

- **AST-Aware Code Chunking (`Tree-sitter`)**: Splits Python, JavaScript, TypeScript, and TSX repositories into functions, classes, and methods with deterministic IDs and line-window fallback.
- **Semantic Codebase RAG (`Qdrant` + `Gemini Embeddings`)**: Supports local persistent Qdrant (`./qdrant_data`), in-memory (`:memory:`), or Qdrant Cloud/Docker.
- **3-Agent LangGraph Workflow (`Gemini 2.5 Flash`)**:
  1. **Context Retriever**: Queries Qdrant for related functions/classes impacted by the PR diff.
  2. **Bug & Security Auditor**: Hunts for real bugs, security vulnerabilities (SQLi, auth flaws, null derefs), and edge cases using structured Pydantic outputs.
  3. **Reviewer Critic**: Filters out low-confidence noise/nitpicks and formats actionable GitHub PR comments.
- **FastAPI Webhook & Manual Review Endpoints**:
  - `POST /webhook` — GitHub `pull_request` webhook with `X-Hub-Signature-256` HMAC verification and async background processing.
  - `POST /index` — Index a local repository into Qdrant.
  - `POST /review` — Manually review a raw unified diff or a live GitHub PR.
  - `GET /health` — Service & configuration status.

## Quickstart

### 1. Setup Environment

```bash
python -m venv .venv
# Windows
.venv\Scripts\activate
# Linux/macOS
source .venv/bin/activate

pip install -r requirements.txt
cp .env.example .env
```

Fill in `.env` with your `GEMINI_API_KEY`, `GITHUB_TOKEN`, and `GITHUB_WEBHOOK_SECRET`.

### 2. Run Tests & Evaluation

```bash
pytest -v
python scripts/evaluate_prs.py
```

To run the evaluation benchmark against live Gemini:

```bash
python scripts/evaluate_prs.py --live
```

### 3. Start the FastAPI Server

```bash
uvicorn pr_reviewer.api:app --app-dir src --host 0.0.0.0 --port 8000 --reload
```

### 4. Index a Repository & Test a PR Review

```bash
# Index a local repo into Qdrant
curl -X POST http://localhost:8000/index \
  -H "Content-Type: application/json" \
  -d '{"repo": "owner/repo", "local_path": "./path/to/repo"}'

# Trigger a manual PR review
curl -X POST http://localhost:8000/review \
  -H "Content-Type: application/json" \
  -d '{"repo": "owner/repo", "pr_number": 1, "post_to_github": false}'
```
