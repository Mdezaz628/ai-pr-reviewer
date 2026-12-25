"""Tests for Tree-sitter code chunking and Qdrant semantic indexing/search."""

from __future__ import annotations

import hashlib
from pr_reviewer.indexing.chunker import chunk_source_code
from pr_reviewer.indexing.qdrant_store import QdrantCodeStore


class DeterministicMockEmbedder:
    """Fast deterministic embedder for testing Qdrant without external API calls."""

    dimension = 32

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        vectors: list[list[float]] = []
        for text in texts:
            vec = [0.0] * self.dimension
            for token in text.lower().split():
                idx = int(hashlib.md5(token.encode("utf-8")).hexdigest(), 16) % self.dimension
                vec[idx] += 1.0
            norm = sum(v * v for v in vec) ** 0.5 or 1.0
            vectors.append([v / norm for v in vec])
        return vectors


def test_python_treesitter_chunking() -> None:
    source = '''
class AuthService:
    def verify_token(self, token: str) -> bool:
        return token.startswith("Bearer ")

def hash_password(password: str) -> str:
    return password + "_salt"
'''
    chunks = chunk_source_code(repo="acme/app", file_path="auth.py", source=source)
    names = {c.symbol_name for c in chunks}
    assert "AuthService" in names
    assert "verify_token" in names
    assert "hash_password" in names
    assert all(c.language == "python" for c in chunks)


def test_fallback_chunking_for_unknown_extension() -> None:
    source = "line1\nline2\nline3\n"
    chunks = chunk_source_code(repo="acme/app", file_path="README.md", source=source)
    assert len(chunks) == 1
    assert chunks[0].node_type == "file_block"


def test_qdrant_in_memory_index_and_search() -> None:
    store = QdrantCodeStore(
        embedder=DeterministicMockEmbedder(),
        location=":memory:",
        collection_name="test_chunks",
    )
    py_code = '''
def get_user_by_id(db, user_id: int):
    return db.execute("SELECT * FROM users WHERE id = ?", (user_id,))

def calculate_invoice_total(items):
    return sum(i.price for i in items)
'''
    chunks = chunk_source_code(repo="acme/app", file_path="db.py", source=py_code)
    indexed = store.index_chunks(chunks)
    assert indexed == 2

    hits = store.search(query="get_user_by_id users", repo="acme/app", limit=2)
    assert len(hits) >= 1
    assert hits[0].symbol_name == "get_user_by_id"
    assert store.health_check() is True
