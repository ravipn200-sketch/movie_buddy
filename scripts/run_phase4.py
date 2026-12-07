"""CLI runner for Phase 4: test 3 retrieval queries and display top-5 scores."""

from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.retriever import retrieve_titles

TEST_QUESTIONS = [
    "Something light about friendship, Kannada or Hindi, under 2 hours, free to watch",
    "Suspenseful thriller movie on Netflix after 2018",
    "Kannada silent horror documentary from 1920s under 10 minutes free to watch",
]


def main() -> None:
    for idx, q in enumerate(TEST_QUESTIONS, 1):
        print(f"\n=== Question {idx}: {q} ===")
        out = retrieve_titles(q, top_k=5)
        print(f"Message: {out['message']}")
        for rank, item in enumerate(out["results"], 1):
            m = item["metadata"]
            print(
                f"  {rank}. {m.get('title')} ({m.get('release_year')}) | {m.get('language')} | "
                f"Runtime: {m.get('runtime_min')}m | Free: {m.get('free_to_watch')} | "
                f"Platforms: {m.get('platform_groups')} | Score: {item['similarity']}"
            )


if __name__ == "__main__":
    main()
