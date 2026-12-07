"""CLI runner for Phase 1: load, clean, and save workbook sheets to data/processed."""

from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.data_loader import load_and_clean_workbook


def main() -> None:
    results = load_and_clean_workbook(
        workbook_path=ROOT / "data" / "movie_buddy_starter_3000.xlsx",
        output_dir=ROOT / "data" / "processed",
    )

    print("=== Phase 1 Row Counts ===")
    for name in ("titles", "where_to_watch", "data_dictionary", "sources_and_credits"):
        print(f"{name}: {len(results[name])} rows")
    print(f"availability_lookup: {len(results['availability_lookup'])} unique title_ids")

    print("\n=== Sample Rows: Titles (first 5) ===")
    cols = ["title_id", "type", "title", "language", "release_year", "certification_in", "free_to_watch", "streaming_in"]
    print(results["titles"][cols].head(5).to_string(index=False))

    print("\n=== Sample Rows: Where to watch (first 5) ===")
    print(results["where_to_watch"].head(5).to_string(index=False))

    print("\n=== Sample Rows: Data dictionary (first 5) ===")
    print(results["data_dictionary"].head(5).to_string(index=False))

    print("\n=== Sample Rows: Sources and credits (all 5) ===")
    print(results["sources_and_credits"].to_string(index=False))


if __name__ == "__main__":
    main()
