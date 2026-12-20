"""SQLite-backed engineering document store with source-aware cosine retrieval."""

import hashlib
import json
import math
import os
import re
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Protocol

from agents.client import OpenAICompatibleClient
from rag.categories import ENGINEERING_CATEGORIES, PROJECT_NETWORK


class EmbeddingClient(Protocol):
    """Minimal interface required by the knowledge store."""

    def embed(self, texts: list[str]) -> list[list[float]]:
        ...


class FeatureHashEmbeddingClient:
    """Create deterministic local token and bigram vectors without a model download."""

    model_name = "local-feature-hashing-2048-v1"
    dimensions = 2048
    _token_pattern = re.compile(r"[a-z0-9]+", re.IGNORECASE)

    def embed(self, texts: list[str]) -> list[list[float]]:
        vectors = []
        for text in texts:
            tokens = [token.lower() for token in self._token_pattern.findall(text)]
            features = tokens + [
                f"{left}_{right}" for left, right in zip(tokens, tokens[1:])
            ]
            vector = [0.0] * self.dimensions
            for feature in features:
                digest = hashlib.blake2b(feature.encode("utf-8"), digest_size=8).digest()
                index = int.from_bytes(digest[:4], "big") % self.dimensions
                vector[index] += 1.0 if digest[4] & 1 else -1.0
            vectors.append(vector)
        return vectors


class KnowledgeStore:
    """Index local engineering documents and retrieve relevant, attributed chunks."""

    SUPPORTED_SUFFIXES = {".txt", ".md", ".csv", ".json", ".pdf"}
    CHUNK_SIZE = 1200
    CHUNK_OVERLAP = 150
    _FRONTMATTER = re.compile(r"\A---\s*\r?\n(.*?)\r?\n---\s*\r?\n", re.DOTALL)
    _METADATA_FIELDS = (
        "title",
        "source_url",
        "author",
        "organization",
        "publication_date",
        "category",
        "filename",
    )

    def __init__(
        self,
        database_path: Path | None = None,
        client: EmbeddingClient | None = None,
        *,
        top_k: int | None = None,
        similarity_threshold: float | None = None,
    ):
        root = Path(__file__).resolve().parents[1]
        self.database_path = Path(database_path) if database_path else root / "data" / "rag.sqlite3"
        provider = os.getenv("RAG_EMBEDDING_PROVIDER", "local").strip().lower()
        if client is not None:
            self.client = client
            self.embedding_model = getattr(
                client, "model_name", f"custom:{client.__class__.__name__}"
            )
        elif provider == "local":
            self.client = FeatureHashEmbeddingClient()
            self.embedding_model = self.client.model_name
        elif provider in {"api", "remote"}:
            self.client = OpenAICompatibleClient()
            self.embedding_model = f"api:{self.client.settings.embedding_model}"
        else:
            raise ValueError(
                "RAG_EMBEDDING_PROVIDER must be 'local', 'api', or 'remote'"
            )

        self.top_k = self._positive_int(
            top_k if top_k is not None else os.getenv("RAG_TOP_K", "4"),
            "RAG_TOP_K",
        )
        self.similarity_threshold = self._threshold(
            similarity_threshold
            if similarity_threshold is not None
            else os.getenv("RAG_SIMILARITY_THRESHOLD", "0.08")
        )
        self.database_path.parent.mkdir(parents=True, exist_ok=True)
        self._ensure_schema()

    @staticmethod
    def _positive_int(value: int | str, name: str) -> int:
        try:
            parsed = int(value)
        except (TypeError, ValueError) as exc:
            raise ValueError(f"{name} must be a positive integer") from exc
        if (
            isinstance(value, bool)
            or (isinstance(value, float) and not value.is_integer())
            or parsed < 1
        ):
            raise ValueError(f"{name} must be a positive integer")
        return parsed

    @staticmethod
    def _threshold(value: float | str) -> float:
        try:
            parsed = float(value)
        except (TypeError, ValueError) as exc:
            raise ValueError("RAG_SIMILARITY_THRESHOLD must be between 0 and 1") from exc
        if isinstance(value, bool) or not math.isfinite(parsed) or not 0 <= parsed <= 1:
            raise ValueError("RAG_SIMILARITY_THRESHOLD must be between 0 and 1")
        return parsed

    @contextmanager
    def _connect(self):
        connection = sqlite3.connect(self.database_path)
        connection.execute("PRAGMA foreign_keys = ON")
        try:
            yield connection
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def _ensure_schema(self) -> None:
        with self._connect() as connection:
            connection.execute(
                """CREATE TABLE IF NOT EXISTS knowledge_documents (
                    source TEXT PRIMARY KEY,
                    title TEXT NOT NULL,
                    source_url TEXT,
                    author TEXT,
                    organization TEXT,
                    publication_date TEXT,
                    category TEXT NOT NULL,
                    filename TEXT NOT NULL,
                    content_hash TEXT NOT NULL,
                    embedding_model TEXT NOT NULL,
                    indexed_at TEXT NOT NULL
                )"""
            )
            connection.execute(
                """CREATE TABLE IF NOT EXISTS knowledge_chunks (
                    source TEXT NOT NULL,
                    chunk_index INTEGER NOT NULL,
                    content TEXT NOT NULL,
                    embedding TEXT NOT NULL,
                    page_number INTEGER,
                    PRIMARY KEY (source, chunk_index),
                    FOREIGN KEY (source) REFERENCES knowledge_documents(source)
                )"""
            )
            columns = {
                row[1] for row in connection.execute("PRAGMA table_info(knowledge_chunks)")
            }
            if "page_number" not in columns:
                connection.execute(
                    "ALTER TABLE knowledge_chunks ADD COLUMN page_number INTEGER"
                )

            old_sources = connection.execute(
                """SELECT DISTINCT c.source
                   FROM knowledge_chunks c
                   LEFT JOIN knowledge_documents d ON d.source = c.source
                   WHERE d.source IS NULL"""
            ).fetchall()
            now = datetime.now(timezone.utc).isoformat(timespec="seconds")
            connection.executemany(
                """INSERT OR IGNORE INTO knowledge_documents
                   (source, title, source_url, author, organization, publication_date,
                    category, filename, content_hash, embedding_model, indexed_at)
                   VALUES (?, ?, NULL, NULL, NULL, NULL, 'other', ?, '', 'legacy', ?)""",
                [
                    (source, Path(source).stem or source, Path(source).name, now)
                    for (source,) in old_sources
                ],
            )
            connection.execute(
                "CREATE INDEX IF NOT EXISTS knowledge_chunks_source_idx "
                "ON knowledge_chunks(source)"
            )
            connection.execute(
                "CREATE INDEX IF NOT EXISTS knowledge_documents_category_idx "
                "ON knowledge_documents(category)"
            )

    @classmethod
    def _frontmatter(cls, text: str) -> tuple[dict, str]:
        match = cls._FRONTMATTER.match(text)
        if not match:
            return {}, text
        metadata = {}
        for line in match.group(1).splitlines():
            key, separator, value = line.partition(":")
            if separator and key.strip() in cls._METADATA_FIELDS:
                metadata[key.strip()] = value.strip().strip("\"'")
        return metadata, text[match.end():]

    @staticmethod
    def _clean_text(text: str) -> str:
        text = text.replace("\x00", "").replace("\r\n", "\n").replace("\r", "\n")
        text = re.sub(r"<script\b[^>]*>.*?</script>", " ", text, flags=re.IGNORECASE | re.DOTALL)
        text = re.sub(r"<style\b[^>]*>.*?</style>", " ", text, flags=re.IGNORECASE | re.DOTALL)
        text = re.sub(r"<[^>]+>", " ", text)
        return "\n".join(line.strip() for line in text.splitlines()).strip()

    @classmethod
    def _chunks(
        cls, text: str, size: int = CHUNK_SIZE, overlap: int = CHUNK_OVERLAP
    ) -> list[str]:
        if size <= 0 or overlap < 0 or overlap >= size:
            raise ValueError("Chunk overlap must be non-negative and smaller than chunk size")
        normalized = " ".join(text.split())
        if not normalized:
            return []
        chunks = []
        start = 0
        while start < len(normalized):
            end = min(start + size, len(normalized))
            if end < len(normalized):
                boundary = normalized.rfind(" ", start, end)
                if boundary > start:
                    end = boundary
            chunk = normalized[start:end].strip()
            if chunk:
                chunks.append(chunk)
            if end >= len(normalized):
                break
            start = max(start + 1, end - overlap)
        return chunks

    @classmethod
    def _metadata(cls, source: str, values: dict | None) -> dict:
        supplied = values or {}
        filename = str(supplied.get("filename") or Path(source).name)
        metadata = {
            "title": str(supplied.get("title") or Path(filename).stem or source),
            "source_url": supplied.get("source_url") or None,
            "author": supplied.get("author") or None,
            "organization": supplied.get("organization") or None,
            "publication_date": supplied.get("publication_date") or None,
            "category": str(supplied.get("category") or "other").strip(),
            "filename": filename,
        }
        for key in ("source_url", "author", "organization", "publication_date"):
            if metadata[key] is not None:
                metadata[key] = str(metadata[key]).strip() or None
        if not metadata["category"]:
            metadata["category"] = "other"
        return metadata

    def _ingest_pages(
        self,
        source: str,
        pages: list[tuple[int | None, str]],
        metadata: dict | None = None,
    ) -> int:
        prepared_metadata = self._metadata(source, metadata)
        clean_pages = []
        for page, text in pages:
            cleaned = self._clean_text(text)
            if cleaned:
                clean_pages.append((page, cleaned))
        chunks_with_pages = [
            (page, chunk)
            for page, text in clean_pages
            for chunk in self._chunks(text)
        ]
        if not chunks_with_pages:
            self.remove_document(source)
            return 0

        content_hash = hashlib.sha256(
            json.dumps(clean_pages, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        ).hexdigest()
        with self._connect() as connection:
            existing = connection.execute(
                """SELECT content_hash, embedding_model FROM knowledge_documents
                   WHERE source = ?""",
                (source,),
            ).fetchone()
            if existing == (content_hash, self.embedding_model):
                chunk_count = connection.execute(
                    "SELECT COUNT(*) FROM knowledge_chunks WHERE source = ?", (source,)
                ).fetchone()[0]
                connection.execute(
                    """UPDATE knowledge_documents SET title = ?, source_url = ?, author = ?,
                       organization = ?, publication_date = ?, category = ?, filename = ?,
                       indexed_at = ? WHERE source = ?""",
                    (
                        prepared_metadata["title"],
                        prepared_metadata["source_url"],
                        prepared_metadata["author"],
                        prepared_metadata["organization"],
                        prepared_metadata["publication_date"],
                        prepared_metadata["category"],
                        prepared_metadata["filename"],
                        datetime.now(timezone.utc).isoformat(timespec="seconds"),
                        source,
                    ),
                )
                return chunk_count

        chunks = [chunk for _, chunk in chunks_with_pages]
        embeddings = self.client.embed(chunks)
        self._validate_embeddings(embeddings, len(chunks))
        now = datetime.now(timezone.utc).isoformat(timespec="seconds")
        with self._connect() as connection:
            connection.execute(
                """INSERT INTO knowledge_documents
                   (source, title, source_url, author, organization, publication_date,
                    category, filename, content_hash, embedding_model, indexed_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                   ON CONFLICT(source) DO UPDATE SET
                    title = excluded.title,
                    source_url = excluded.source_url,
                    author = excluded.author,
                    organization = excluded.organization,
                    publication_date = excluded.publication_date,
                    category = excluded.category,
                    filename = excluded.filename,
                    content_hash = excluded.content_hash,
                    embedding_model = excluded.embedding_model,
                    indexed_at = excluded.indexed_at""",
                (
                    source,
                    prepared_metadata["title"],
                    prepared_metadata["source_url"],
                    prepared_metadata["author"],
                    prepared_metadata["organization"],
                    prepared_metadata["publication_date"],
                    prepared_metadata["category"],
                    prepared_metadata["filename"],
                    content_hash,
                    self.embedding_model,
                    now,
                ),
            )
            connection.execute("DELETE FROM knowledge_chunks WHERE source = ?", (source,))
            connection.executemany(
                """INSERT INTO knowledge_chunks
                   (source, chunk_index, content, embedding, page_number)
                   VALUES (?, ?, ?, ?, ?)""",
                [
                    (source, index, chunk, json.dumps(vector), chunks_with_pages[index][0])
                    for index, (chunk, vector) in enumerate(zip(chunks, embeddings))
                ],
            )
        return len(chunks)

    @staticmethod
    def _validate_embeddings(embeddings: list[list[float]], expected_count: int) -> None:
        if len(embeddings) != expected_count or any(not vector for vector in embeddings):
            raise RuntimeError("Embedding provider returned an invalid number of vectors")
        dimension = len(embeddings[0])
        if any(len(vector) != dimension for vector in embeddings):
            raise RuntimeError("Embedding provider returned inconsistent vector dimensions")
        if any(not math.isfinite(value) for vector in embeddings for value in vector):
            raise RuntimeError("Embedding provider returned non-finite vector values")

    def ingest_text(
        self, source: str, text: str, metadata: dict | None = None
    ) -> int:
        frontmatter, content = self._frontmatter(text)
        merged_metadata = {**frontmatter, **(metadata or {})}
        return self._ingest_pages(source, [(None, content)], merged_metadata)

    def extract_pdf_pages(self, path: Path) -> tuple[list[tuple[int, str]], dict]:
        try:
            from pypdf import PdfReader
            from pypdf.errors import PdfReadError
        except ImportError as exc:
            raise RuntimeError("PDF ingestion requires pypdf; install project requirements.") from exc

        try:
            reader = PdfReader(str(path))
            if reader.is_encrypted:
                raise ValueError(f"Encrypted PDF documents are not supported: {path.name}")
            pages = [
                (index, page.extract_text() or "")
                for index, page in enumerate(reader.pages, start=1)
            ]
        except PdfReadError as exc:
            raise ValueError(f"Could not read PDF document: {path.name}") from exc
        document_info = reader.metadata
        pdf_metadata = {}
        if document_info:
            pdf_metadata = {
                "title": document_info.title or None,
                "author": document_info.author or None,
                "publication_date": str(document_info.creation_date)
                if document_info.creation_date
                else None,
            }
        if not any(self._clean_text(text) for _, text in pages):
            raise ValueError(f"PDF contains no extractable text: {path.name}")
        return pages, pdf_metadata

    def ingest_file(self, path: Path, source: str, metadata: dict | None = None) -> int:
        path = Path(path)
        if path.suffix.lower() == ".pdf":
            pages, document_metadata = self.extract_pdf_pages(path)
            frontmatter = {}
        else:
            raw = path.read_text(encoding="utf-8")
            if path.suffix.lower() == ".json":
                try:
                    parsed = json.loads(raw)
                except json.JSONDecodeError:
                    parsed = None
                if isinstance(parsed, dict) and isinstance(
                    parsed.get("content", parsed.get("text")), str
                ):
                    raw = parsed.get("content", parsed.get("text"))
                    document_metadata = {
                        key: parsed[key]
                        for key in self._METADATA_FIELDS
                        if key in parsed
                    }
                else:
                    document_metadata = {}
            else:
                document_metadata = {}
            frontmatter, raw = self._frontmatter(raw)
            pages = [(None, raw)]

        merged_metadata = {**frontmatter, **document_metadata, **(metadata or {})}
        merged_metadata.setdefault("filename", path.name)
        if (
            not merged_metadata.get("category")
            and path.parent.name in ENGINEERING_CATEGORIES
        ):
            merged_metadata["category"] = path.parent.name
        return self._ingest_pages(source, pages, merged_metadata)

    def ingest_directory(
        self,
        directory: Path,
        *,
        source_prefix: str | None = None,
        prune: bool = False,
    ) -> dict:
        directory = Path(directory).resolve()
        if not directory.exists() or not directory.is_dir():
            raise ValueError(f"Knowledge directory does not exist: {directory}")
        prefix = (source_prefix or directory.name).strip("/\\")
        files = sorted(
            path
            for path in directory.rglob("*")
            if path.is_file() and path.suffix.lower() in self.SUPPORTED_SUFFIXES
        )
        indexed = {}
        for path in files:
            relative = path.relative_to(directory).as_posix()
            source = f"{prefix}/{relative}" if prefix else relative
            indexed[source] = self.ingest_file(path, source)

        removed = 0
        if prune:
            active_sources = set(indexed)
            for document in self.list_documents():
                source = document["source"]
                if (source == prefix or source.startswith(f"{prefix}/")) and (
                    source not in active_sources
                ):
                    removed += int(self.remove_document(source))
        return {
            "documents": sum(count > 0 for count in indexed.values()),
            "chunks": sum(indexed.values()),
            "indexed": indexed,
            "removed": removed,
        }

    def remove_document(self, source: str) -> bool:
        with self._connect() as connection:
            connection.execute("DELETE FROM knowledge_chunks WHERE source = ?", (source,))
            cursor = connection.execute(
                "DELETE FROM knowledge_documents WHERE source = ?", (source,)
            )
            return cursor.rowcount > 0

    def list_documents(self) -> list[dict]:
        with self._connect() as connection:
            rows = connection.execute(
                """SELECT source, title, source_url, author, organization,
                          publication_date, category, filename, indexed_at
                   FROM knowledge_documents ORDER BY source"""
            ).fetchall()
        keys = (
            "source",
            "title",
            "source_url",
            "author",
            "organization",
            "publication_date",
            "category",
            "filename",
            "indexed_at",
        )
        return [dict(zip(keys, row)) for row in rows]

    def sync_project_network(self, network, limits=None, scenarios=None) -> int:
        from rag.project import project_network_snapshot
        from simulation.scenarios import SCENARIOS

        snapshot = project_network_snapshot(
            network,
            limits=limits,
            scenarios=scenarios if scenarios is not None else SCENARIOS,
        )
        entries = [
            (
                "Network summary",
                {
                    "name": snapshot["name"],
                    "base_mva": snapshot["base_mva"],
                    "topology_summary": snapshot["topology_summary"],
                    "configured_operating_limits": snapshot[
                        "configured_operating_limits"
                    ],
                    "available_simulation_scenarios": snapshot[
                        "available_simulation_scenarios"
                    ],
                },
            )
        ]
        for section, label in (
            ("buses", "Bus"),
            ("lines", "Line"),
            ("transformers", "Transformer"),
            ("loads", "Load"),
            ("switches", "Switch"),
            ("external_grids", "External grid"),
        ):
            entries.extend(
                (label, record) for record in snapshot[section]
            )
        pages = [
            (
                None,
                f"{section}: {json.dumps(record, sort_keys=True, allow_nan=False)}",
            )
            for section, record in entries
        ]
        return self._ingest_pages(
            "project/network.json",
            pages,
            {
                "title": f"{snapshot['name']} - simulated network configuration",
                "organization": "Local pandapower project configuration",
                "category": PROJECT_NETWORK,
                "filename": "project-network.json",
            },
        )

    @staticmethod
    def _similarity(left: list[float], right: list[float]) -> float:
        if len(left) != len(right):
            raise RuntimeError("Stored and query embeddings have different dimensions")
        left_norm = math.sqrt(sum(value * value for value in left))
        right_norm = math.sqrt(sum(value * value for value in right))
        if left_norm == 0 or right_norm == 0:
            return 0.0
        return sum(a * b for a, b in zip(left, right)) / (left_norm * right_norm)

    def retrieve(
        self,
        query: str,
        top_k: int | None = None,
        *,
        categories: tuple[str, ...] | list[str] | set[str] | None = None,
        similarity_threshold: float | None = None,
    ) -> list[dict]:
        result_limit = self.top_k if top_k is None else self._positive_int(top_k, "top_k")
        threshold = (
            self.similarity_threshold
            if similarity_threshold is None
            else self._threshold(similarity_threshold)
        )
        selected_categories = sorted(set(categories)) if categories is not None else None
        if selected_categories == [] or not query.strip():
            return []

        sql = """SELECT c.source, c.chunk_index, c.content, c.embedding, c.page_number,
                        d.title, d.source_url, d.author, d.organization,
                        d.publication_date, d.category, d.filename
                 FROM knowledge_chunks c
                 JOIN knowledge_documents d ON d.source = c.source
                 WHERE d.embedding_model = ?"""
        parameters: list = [self.embedding_model]
        if selected_categories is not None:
            placeholders = ",".join("?" for _ in selected_categories)
            sql += f" AND d.category IN ({placeholders})"
            parameters.extend(selected_categories)
        with self._connect() as connection:
            rows = connection.execute(sql, parameters).fetchall()
        if not rows:
            return []

        query_vector = self.client.embed([query])[0]
        if not any(query_vector):
            return []
        ranked = []
        for row in rows:
            (
                source,
                chunk_index,
                content,
                embedding,
                page_number,
                title,
                source_url,
                author,
                organization,
                publication_date,
                category,
                filename,
            ) = row
            score = self._similarity(query_vector, json.loads(embedding))
            if score < threshold:
                continue
            ranked.append(
                {
                    "source": source,
                    "chunk_index": chunk_index,
                    "content": content,
                    "page_number": page_number,
                    "title": title,
                    "source_url": source_url,
                    "author": author,
                    "organization": organization,
                    "publication_date": publication_date,
                    "category": category,
                    "filename": filename,
                    "score": score,
                }
            )
        return sorted(ranked, key=lambda row: row["score"], reverse=True)[:result_limit]

    def document_count(self) -> int:
        with self._connect() as connection:
            return connection.execute(
                "SELECT COUNT(*) FROM knowledge_documents"
            ).fetchone()[0]

    def chunk_count(self) -> int:
        with self._connect() as connection:
            return connection.execute(
                "SELECT COUNT(*) FROM knowledge_chunks"
            ).fetchone()[0]
