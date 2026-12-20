"""SQLite-backed cosine-similarity store for locally supplied engineering documents."""

import json
import math
import sqlite3
from contextlib import contextmanager
from pathlib import Path

from agents.client import OpenAICompatibleClient


class KnowledgeStore:
    """Index supported local documents and retrieve relevant chunks by embeddings."""

    SUPPORTED_SUFFIXES = {".txt", ".md", ".csv", ".json"}

    def __init__(self, database_path: Path | None = None,
                 client: OpenAICompatibleClient | None = None):
        root = Path(__file__).resolve().parents[1]
        self.database_path = database_path or root / "data" / "rag.sqlite3"
        self.client = client or OpenAICompatibleClient()
        self.database_path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as connection:
            connection.execute(
                """CREATE TABLE IF NOT EXISTS knowledge_chunks (
                    source TEXT NOT NULL,
                    chunk_index INTEGER NOT NULL,
                    content TEXT NOT NULL,
                    embedding TEXT NOT NULL,
                    PRIMARY KEY (source, chunk_index)
                )"""
            )

    @contextmanager
    def _connect(self):
        connection = sqlite3.connect(self.database_path)
        try:
            yield connection
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    @staticmethod
    def _chunks(text: str, size: int = 1200, overlap: int = 150) -> list[str]:
        if size <= 0 or overlap < 0 or overlap >= size:
            raise ValueError("Chunk overlap must be non-negative and smaller than chunk size")
        normalized = " ".join(text.split())
        if not normalized:
            return []
        step = size - overlap
        return [normalized[start:start + size] for start in range(0, len(normalized), step)]

    def ingest_text(self, source: str, text: str) -> int:
        chunks = self._chunks(text)
        if not chunks:
            return 0
        embeddings = self.client.embed(chunks)
        with self._connect() as connection:
            connection.execute("DELETE FROM knowledge_chunks WHERE source = ?", (source,))
            connection.executemany(
                """INSERT INTO knowledge_chunks
                   (source, chunk_index, content, embedding) VALUES (?, ?, ?, ?)""",
                [
                    (source, index, chunk, json.dumps(vector))
                    for index, (chunk, vector) in enumerate(zip(chunks, embeddings))
                ],
            )
        return len(chunks)

    def ingest_directory(self, directory: Path) -> dict:
        directory = directory.resolve()
        if not directory.exists() or not directory.is_dir():
            raise ValueError(f"Knowledge directory does not exist: {directory}")
        files = sorted(
            path for path in directory.rglob("*")
            if path.is_file() and path.suffix.lower() in self.SUPPORTED_SUFFIXES
        )
        indexed = {}
        for path in files:
            source = str(path.relative_to(directory))
            count = self.ingest_text(source, path.read_text(encoding="utf-8"))
            indexed[source] = count
        if not indexed:
            return {"documents": 0, "chunks": 0, "indexed": {}}
        return {"documents": len(indexed), "chunks": sum(indexed.values()), "indexed": indexed}

    @staticmethod
    def _similarity(left: list[float], right: list[float]) -> float:
        if len(left) != len(right):
            raise RuntimeError("Stored and query embeddings have different dimensions")
        left_norm = math.sqrt(sum(value * value for value in left))
        right_norm = math.sqrt(sum(value * value for value in right))
        if left_norm == 0 or right_norm == 0:
            return 0.0
        return sum(a * b for a, b in zip(left, right)) / (left_norm * right_norm)

    def retrieve(self, query: str, top_k: int = 4) -> list[dict]:
        if not isinstance(top_k, int) or top_k < 1:
            raise ValueError("top_k must be at least one")
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT source, chunk_index, content, embedding FROM knowledge_chunks"
            ).fetchall()
        if not rows:
            return []
        query_vector = self.client.embed([query])[0]
        ranked = [
            {
                "source": source,
                "chunk_index": chunk_index,
                "content": content,
                "score": self._similarity(query_vector, json.loads(embedding)),
            }
            for source, chunk_index, content, embedding in rows
        ]
        return sorted(ranked, key=lambda row: row["score"], reverse=True)[:top_k]

    def document_count(self) -> int:
        with self._connect() as connection:
            return connection.execute(
                "SELECT COUNT(DISTINCT source) FROM knowledge_chunks"
            ).fetchone()[0]
