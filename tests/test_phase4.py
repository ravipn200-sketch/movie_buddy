"""Phase 4 unit tests: preference extraction, Chroma where builder, and zero-match handling."""

from unittest.mock import patch

from src.retriever import build_chroma_where, extract_preferences, retrieve_titles


def test_extract_preferences_facts_free_runtime():
    """Verify multi-language OR, free, runtime, and intensity extraction."""
    prefs = extract_preferences(
        "Something light about friendship, Kannada or Hindi, under 2 hours, free to watch"
    )
    assert prefs["languages"] == ["Kannada", "Hindi"]
    assert prefs["free_to_watch"] is True
    assert prefs["max_runtime_min"] == 120.0
    assert prefs["intensity"] == "Light"


def test_build_chroma_where_clause():
    """Verify ChromaDB where-clause structure for facts, free, and runtime."""
    prefs = extract_preferences("Hindi movie under 90 minutes free to watch on Netflix")
    where = build_chroma_where(prefs)
    assert where is not None
    assert "$and" in where
    clauses = where["$and"]
    assert {"type": {"$eq": "Movie"}} in clauses
    assert {"language": {"$eq": "Hindi"}} in clauses
    assert {"free_to_watch": {"$eq": True}} in clauses
    assert {"runtime_min": {"$lte": 90.0}} in clauses


def test_zero_match_returns_relaxation_message():
    """Verify zero-match response never pads and suggests filters to relax."""
    with patch("src.retriever.search_titles", return_value=[]):
        out = retrieve_titles(
            "Kannada movie under 10 minutes free to watch on Netflix",
            top_k=5,
        )
    assert out["results"] == []
    assert "No matching titles" in out["message"]
    assert len(out["relaxed_suggestions"]) > 0
