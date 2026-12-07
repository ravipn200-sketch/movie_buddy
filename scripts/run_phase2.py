"""CLI runner for Phase 2: build and save chunks.jsonl in data/processed."""

import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.chunker import build_chunks


def main() -> None:
    chunks = build_chunks(ROOT / "data" / "processed")
    print(f"Total chunks saved: {len(chunks)}")

    # Show 2 sample chunks (1 movie, 1 series)
    movie_sample = next(c for c in chunks if c["id"].startswith("m_"))
    series_sample = next(c for c in chunks if c["id"].startswith("tv_"))

    print("\n=== Sample Chunk 1 (Movie) ===")
    print(json.dumps(movie_sample, ensure_ascii=False, indent=2))

    print("\n=== Sample Chunk 2 (Series) ===")
    print(json.dumps(series_sample, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
