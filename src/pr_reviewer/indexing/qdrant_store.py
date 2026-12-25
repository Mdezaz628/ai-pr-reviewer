"""Qdrant vector store for indexing and searching CodeChunks."""

from __future__ import annotations

import uuid
from qdrant_client import QdrantClient
from qdrant_client.models import Distance, FieldCondition, Filter, MatchValue, PointStruct, VectorParams

from pr_reviewer.indexing.embeddings import Embedder
from pr_reviewer.models import CodeChunk, RetrievedContext


class QdrantCodeStore:
    """Manages code chunk storage and semantic retrieval in Qdrant."""

    def __init__(
        self,
        embedder: Embedder,
        location: str = "./qdrant_data",
        api_key: str = "",
        collection_name: str = "codebase_chunks",
    ) -> None:
        self.embedder = embedder
        self.collection_name = collection_name

        if location == ":memory:":
            self.client = QdrantClient(location=":memory:")
        elif location.startswith("http://") or location.startswith("https://"):
            self.client = QdrantClient(url=location, api_key=api_key or None)
        else:
            self.client = QdrantClient(path=location)

        self._ensure_collection()

    def _ensure_collection(self) -> None:
        """Create the Qdrant collection if it does not already exist."""
        existing = {col.name for col in self.client.get_collections().collections}
        if self.collection_name not in existing:
            self.client.create_collection(
                collection_name=self.collection_name,
                vectors_config=VectorParams(
                    size=self.embedder.dimension,
                    distance=Distance.COSINE,
                ),
            )

    @staticmethod
    def _chunk_uuid(chunk_id: str) -> str:
        """Convert arbitrary chunk_id string to a deterministic UUID5 for Qdrant."""
        return str(uuid.uuid5(uuid.NAMESPACE_DNS, chunk_id))

    @staticmethod
    def _format_chunk_for_embedding(chunk: CodeChunk) -> str:
        """Build rich text representation for semantic embedding."""
        return (
            f"File: {chunk.file_path}\n"
            f"Symbol: {chunk.symbol_name} ({chunk.node_type})\n"
            f"Language: {chunk.language}\n"
            f"{chunk.content}"
        )

    def index_chunks(self, chunks: list[CodeChunk]) -> int:
        """Embed and upsert CodeChunks into Qdrant. Returns number of indexed chunks."""
        if not chunks:
            return 0

        texts = [self._format_chunk_for_embedding(c) for c in chunks]
        vectors = self.embedder.embed_texts(texts)

        points = [
            PointStruct(
                id=self._chunk_uuid(chunk.chunk_id),
                vector=vector,
                payload=chunk.model_dump(),
            )
            for chunk, vector in zip(chunks, vectors, strict=True)
        ]

        batch_size = 100
        for i in range(0, len(points), batch_size):
            self.client.upsert(
                collection_name=self.collection_name,
                points=points[i : i + batch_size],
            )
        return len(points)

    def search(
        self,
        query: str,
        repo: str | None = None,
        limit: int = 5,
        score_threshold: float = 0.0,
    ) -> list[RetrievedContext]:
        """Semantic search for relevant code chunks."""
        query_vector = self.embedder.embed_texts([query])[0]
        query_filter = None
        if repo:
            query_filter = Filter(
                must=[FieldCondition(key="repo", match=MatchValue(value=repo))]
            )

        response = self.client.query_points(
            collection_name=self.collection_name,
            query=query_vector,
            query_filter=query_filter,
            limit=limit,
            score_threshold=score_threshold if score_threshold > 0 else None,
        )

        results: list[RetrievedContext] = []
        for hit in response.points:
            payload = hit.payload or {}
            results.append(
                RetrievedContext(
                    query=query,
                    file_path=payload.get("file_path", ""),
                    symbol_name=payload.get("symbol_name", ""),
                    start_line=int(payload.get("start_line", 0)),
                    end_line=int(payload.get("end_line", 0)),
                    score=float(hit.score),
                    content=payload.get("content", ""),
                )
            )
        return results

    def health_check(self) -> bool:
        """Return True if Qdrant collection is accessible."""
        try:
            self.client.get_collection(self.collection_name)
            return True
        except Exception:
            return False
