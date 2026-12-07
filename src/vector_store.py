"""Phase 3: FastEmbed (BAAI/bge-small-en-v1.5 ONNX) + ChromaDB persistent vector store."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import chromadb
from chromadb.config import Settings
from fastembed import TextEmbedding

from src.chroma_compat import patch_hnswlib_on_windows

patch_hnswlib_on_windows()

MODEL_NAME = "BAAI/bge-small-en-v1.5"
COLLECTION_NAME = "movie_buddy_titles"
DEFAULT_CHUNKS_PATH = Path("data/processed/chunks.jsonl")
DEFAULT_CHROMA_DIR = Path("data/chroma")

_EMBEDDING_MODEL: TextEmbedding | None = None


def get_embedding_model() -> TextEmbedding:
    """Return a shared FastEmbed ONNX model instance to minimize RAM usage."""
    global _EMBEDDING_MODEL
    if _EMBEDDING_MODEL is None:
        _EMBEDDING_MODEL = TextEmbedding(model_name=MODEL_NAME, threads=1)
    return _EMBEDDING_MODEL


def get_chroma_collection(
    chroma_dir: Path = DEFAULT_CHROMA_DIR,
    collection_name: str = COLLECTION_NAME,
):
    """Open or create the persistent ChromaDB collection with cosine similarity."""
    chroma_dir.mkdir(parents=True, exist_ok=True)
    client = chromadb.PersistentClient(
        path=str(chroma_dir),
        settings=Settings(anonymized_telemetry=False),
    )
    return client.get_or_create_collection(
        name=collection_name,
        metadata={"hnsw:space": "cosine"},
    )


def load_chunks(chunks_path: Path = DEFAULT_CHUNKS_PATH) -> list[dict[str, Any]]:
    """Load chunk records from data/processed/chunks.jsonl."""
    with chunks_path.open("r", encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def build_vector_index(
    chunks_path: Path = DEFAULT_CHUNKS_PATH,
    chroma_dir: Path = DEFAULT_CHROMA_DIR,
    batch_size: int = 128,
) -> int:
    """Embed all chunks with FastEmbed ONNX and upsert into persistent ChromaDB."""
    chunks = load_chunks(chunks_path)
    model = get_embedding_model()
    collection = get_chroma_collection(chroma_dir=chroma_dir)

    total = len(chunks)
    for start in range(0, total, batch_size):
        batch = chunks[start : start + batch_size]
        ids = [c["id"] for c in batch]
        texts = [c["text"] for c in batch]
        metadatas = [
            {**c["metadata"], "title": c["display"]["title"]}
            for c in batch
        ]
        embeddings = [vec.tolist() for vec in model.embed(texts)]
        collection.upsert(
            ids=ids,
            embeddings=embeddings,
            documents=texts,
            metadatas=metadatas,
        )

    return collection.count()


def search_titles(
    query_text: str,
    n_results: int = 5,
    where: dict[str, Any] | None = None,
    chroma_dir: Path = DEFAULT_CHROMA_DIR,
) -> list[dict[str, Any]]:
    """Query ChromaDB with a FastEmbed ONNX query vector and optional metadata filter."""
    model = get_embedding_model()
    collection = get_chroma_collection(chroma_dir=chroma_dir)
    query_vec = next(model.embed([query_text])).tolist()

    kwargs: dict[str, Any] = {
        "query_embeddings": [query_vec],
        "n_results": n_results,
        "include": ["metadatas", "documents", "distances"],
    }
    if where:
        kwargs["where"] = where

    res = collection.query(**kwargs)
    hits: list[dict[str, Any]] = []
    for idx, title_id in enumerate(res["ids"][0]):
        distance = res["distances"][0][idx]
        hits.append(
            {
                "title_id": title_id,
                "similarity": round(1.0 - float(distance), 4),
                "metadata": res["metadatas"][0][idx],
                "document": res["documents"][0][idx],
            }
        )
    return hits
