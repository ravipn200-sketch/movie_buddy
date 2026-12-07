"""CLI runner for Phase 3: embed chunks, persist to data/chroma, and test a family thriller search."""

from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.vector_store import build_vector_index, search_titles


def main() -> None:
    t0 = time.perf_counter()
    count = build_vector_index(
        chunks_path=ROOT / "data" / "processed" / "chunks.jsonl",
        chroma_dir=ROOT / "data" / "chroma",
    )
    elapsed = time.perf_counter() - t0
    print(f"Indexed {count} chunks into data/chroma in {elapsed:.2f}s")

    print("\n=== Sample Search: Family Thriller (filtered to Family + Thriller) ===")
    # Fetch top 40 semantic matches for 'family thriller suspense mystery', then filter cleanly
    raw_hits = search_titles(
        query_text="suspenseful family thriller mystery safe to watch with family",
        n_results=40,
        chroma_dir=ROOT / "data" / "chroma",
    )
    family_thrillers = [
        h
        for h in raw_hits
        if "Thriller" in h["metadata"].get("genres", "")
        and "Family" in h["metadata"].get("watch_with", "")
        and h["metadata"].get("certification_in", "") != "A"
    ][:5]

    for i, hit in enumerate(family_thrillers, 1):
        m = hit["metadata"]
        print(
            f"{i}. {m['title']} ({m['release_year']}) | {m['type']} | {m['language']} | "
            f"Cert: {m['certification_in']} | Genres: {m['genres']} | "
            f"Watch with: {m['watch_with']} | Platforms: {m['platform_groups'] or 'N/A'} | "
            f"Rating: {m['rating']} | Sim: {hit['similarity']}"
        )


if __name__ == "__main__":
    main()
