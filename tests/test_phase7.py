"""Phase 7 end-to-end tests for FastAPI server and UI connection."""

from unittest.mock import patch

from fastapi.testclient import TestClient

from src.app import app

client = TestClient(app)


def test_serve_ui_contains_required_elements():
    """Verify GET / serves UI/index.html with TMDB/JustWatch footer and chat API hook."""
    resp = client.get("/")
    assert resp.status_code == 200
    assert "Movie Buddy" in resp.text
    assert "/api/chat" in resp.text
    assert "This product uses the TMDB API but is not endorsed or certified by TMDB." in resp.text


def test_health_endpoint():
    """Verify GET /health returns status ok."""
    with patch("src.app.get_chroma_collection") as mock_col:
        mock_col.return_value.count.return_value = 3000
        resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok", "indexed_titles": 3000}


def test_chat_guardrail_blocks_piracy():
    """Verify Phase 6 input guardrail blocks piracy before retrieval."""
    resp = client.post("/api/chat", json={"query": "Where can I download Iron Man torrent?"})
    assert resp.status_code == 200
    data = resp.json()
    assert data["allowed"] is False
    assert data["reason"] == "piracy"
    assert data["cards"] == []


def test_chat_valid_query_returns_formatted_cards():
    """Verify Phase 6 -> Phase 4 -> Phase 5 -> Phase 6 returns formatted UI cards."""
    fake_retrieval = {
        "results": [
            {
                "title_id": "m_1726",
                "similarity": 0.88,
                "metadata": {
                    "title": "Iron Man",
                    "type": "Movie",
                    "language": "English",
                    "release_year": 2008,
                    "runtime_min": 126.0,
                    "certification_in": "UA",
                    "rating": 7.7,
                    "mood": "Epic",
                    "genres": "Action, Science Fiction",
                    "platform_groups": "JioHotstar",
                    "data_as_of": "2026-11-21",
                },
                "display": {
                    "hook": "Heroes aren't born. They're built.",
                    "tmdb_url": "https://www.themoviedb.org/movie/1726",
                    "poster_url": "https://image.tmdb.org/t/p/w342/78lPtwv72eTNqFW9COBYI0dWDJa.jpg",
                    "availability_as_of": "2026-11-21",
                },
                "availability": [
                    {"platform_group": "JioHotstar", "access_type": "Subscription", "as_of": "2026-11-21"}
                ],
            }
        ],
        "relaxed_suggestions": [],
    }
    fake_gen = {
        "text": "[m_1726] Iron Man fits your request for a witty superhero action movie on JioHotstar.",
    }

    with patch("src.app.retrieve_titles", return_value=fake_retrieval), patch(
        "src.app.generate_recommendation_text", return_value=fake_gen
    ):
        resp = client.post("/api/chat", json={"query": "More like Iron Man on JioHotstar"})

    assert resp.status_code == 200
    data = resp.json()
    assert data["allowed"] is True
    assert len(data["cards"]) == 1
    card = data["cards"][0]
    assert card["title"] == "Iron Man"
    assert card["length"] == "126 min"
    assert card["rating"] == "7.7/10"
    assert card["platforms"] == [{"name": "JioHotstar", "access": "Subscription"}]
    assert card["date"] == "2026-11-21"
    assert card["tmdb"] == "https://www.themoviedb.org/movie/1726"
