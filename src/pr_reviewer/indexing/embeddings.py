"""Embedding providers for codebase indexing and semantic retrieval."""

from __future__ import annotations

from typing import Protocol
from google import genai


class Embedder(Protocol):
    """Protocol for text-to-vector embedding providers."""

    dimension: int

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        """Embed a batch of strings into float vectors."""
        ...


class GeminiEmbedder:
    """Google Gemini embedding client using google-genai."""

    def __init__(self, api_key: str, model: str = "gemini-embedding-001", dimension: int = 3072) -> None:
        if not api_key:
            raise ValueError("GEMINI_API_KEY is required for GeminiEmbedder.")
        self.client = genai.Client(api_key=api_key)
        self.model = model
        self.dimension = dimension

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        """Embed texts in batches using Gemini embeddings API."""
        if not texts:
            return []

        vectors: list[list[float]] = []
        batch_size = 50
        for i in range(0, len(texts), batch_size):
            batch = texts[i : i + batch_size]
            response = self.client.models.embed_content(
                model=self.model,
                contents=batch,
            )
            for emb in response.embeddings:
                vectors.append(list(emb.values))
        return vectors
