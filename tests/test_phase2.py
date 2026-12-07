"""Phase 2 tests: verify One-Title-One-Chunk output in data/processed/chunks.jsonl."""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CHUNKS_PATH = ROOT / "data" / "processed" / "chunks.jsonl"


def test_chunks_count_and_uniqueness():
    """Verify exactly 3,000 chunks exist with unique title_ids and non-empty text."""
    assert CHUNKS_PATH.is_file()
    lines = CHUNKS_PATH.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 3000

    chunks = [json.loads(line) for line in lines]
    ids = [c["id"] for c in chunks]
    assert len(set(ids)) == 3000
    assert all(c["text"].strip() != "" for c in chunks)


def test_chunk_metadata_types_and_rules():
    """Verify ChromaDB-safe flat metadata types and Unknown certificate rule."""
    lines = CHUNKS_PATH.read_text(encoding="utf-8").splitlines()
    chunks = [json.loads(line) for line in lines]

    for chunk in chunks:
        meta = chunk["metadata"]
        assert meta["certification_in"] != ""
        for k, v in meta.items():
            assert isinstance(v, (str, int, float, bool)), f"Invalid metadata type for {k}: {type(v)}"
