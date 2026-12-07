"""CLI runner for Phase 5: test Groq generation on 2 scenarios."""

from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.generator import generate_recommendation_text

SCENARIO_1_RETRIEVAL = {
    "results": [
        {
            "title_id": "m_1726",
            "similarity": 0.84,
            "metadata": {
                "title": "Iron Man",
                "type": "Movie",
                "language": "English",
                "release_year": 2008,
                "runtime_min": 126.0,
                "certification_in": "UA",
                "rating": 7.7,
                "mood": "Epic",
                "themes": "Superheroes",
                "platform_groups": "JioHotstar, YouTube",
            },
            "availability": [
                {"platform_group": "JioHotstar", "access_type": "Subscription", "as_of": "2026-11-21"}
            ],
        }
    ],
    "message": "Found 1 matching title(s).",
}

SCENARIO_2_ZERO_MATCH = {
    "results": [],
    "message": "No matching titles were found in the 3,000-title dataset. Try relaxing a filter: Remove the 'free to watch' requirement.",
}


def main() -> None:
    print("=== Scenario 1: Grounded Match ===")
    res1 = generate_recommendation_text("Fun superhero action movie on JioHotstar", SCENARIO_1_RETRIEVAL)
    print(f"Model: {res1['model']} | Temp: {res1['temperature']} | Max tokens: {res1['max_tokens']} | Fallback: {res1['used_fallback']}")
    print(res1["text"])

    print("\n=== Scenario 2: Zero Match ===")
    res2 = generate_recommendation_text("Kannada silent horror from 1920s free to watch", SCENARIO_2_ZERO_MATCH)
    print(f"Model: {res2['model']} | Temp: {res2['temperature']} | Max tokens: {res2['max_tokens']} | Fallback: {res2['used_fallback']}")
    print(res2["text"])


if __name__ == "__main__":
    main()
