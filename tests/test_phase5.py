"""Phase 5 tests: verify Groq model config, grounded prompt, zero-match, and fallback."""

from unittest.mock import MagicMock

from src.generator import (
    GROQ_MODEL,
    MAX_TOKENS,
    SYSTEM_PROMPT,
    TEMPERATURE,
    generate_recommendation_text,
)


def test_model_and_hyperparameters():
    """Verify exact free-tier Groq model and parameters."""
    assert GROQ_MODEL == "openai/gpt-oss-20b"
    assert TEMPERATURE == 0.2
    assert MAX_TOKENS == 500
    assert "RETRIEVED CANDIDATES" in SYSTEM_PROMPT
    assert "SPOILER-FREE" in SYSTEM_PROMPT


def test_grounded_generation_with_mocked_groq():
    """Verify Groq is called with openai/gpt-oss-20b, temp 0.2, max_tokens 500."""
    mock_client = MagicMock()
    mock_client.chat.completions.create.return_value.choices = [
        MagicMock(message=MagicMock(content="[m_1726] Iron Man fits your request for an epic superhero film on JioHotstar."))
    ]

    retrieval = {
        "results": [
            {
                "title_id": "m_1726",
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
                    "platform_groups": "JioHotstar",
                },
                "availability": [
                    {"platform_group": "JioHotstar", "access_type": "Subscription", "as_of": "2026-11-21"}
                ],
            }
        ]
    }

    out = generate_recommendation_text("Action superhero movie", retrieval, client=mock_client)
    assert out["used_fallback"] is False
    assert "Iron Man" in out["text"]

    call_kwargs = mock_client.chat.completions.create.call_args.kwargs
    assert call_kwargs["model"] == "openai/gpt-oss-20b"
    assert call_kwargs["temperature"] == 0.2
    assert call_kwargs["max_tokens"] == 500


def test_zero_match_skips_groq_and_reports_no_match():
    """Verify 0-match retrieval never calls Groq and states no match clearly."""
    mock_client = MagicMock()
    out = generate_recommendation_text(
        "Impossible query",
        {"results": [], "message": "No matching titles were found in the 3,000-title dataset."},
        client=mock_client,
    )
    mock_client.chat.completions.create.assert_not_called()
    assert "No matching titles" in out["text"]
