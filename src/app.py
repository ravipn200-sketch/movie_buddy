"""Phase 7: Lightweight FastAPI server connecting UI/index.html to Movie Buddy RAG."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.responses import FileResponse
from pydantic import BaseModel
import uvicorn

from src.generator import generate_recommendation_text
from src.guardrails import check_input_guardrail, verify_output_guardrail
from src.retriever import retrieve_titles
from src.vector_store import get_chroma_collection

load_dotenv()

ROOT = Path(__file__).resolve().parent.parent
UI_PATH = ROOT / "UI" / "index.html"

app = FastAPI(title="Movie Buddy", version="1.0.0")


class ChatRequest(BaseModel):
    query: str


def _format_card(item: dict[str, Any]) -> dict[str, Any]:
    """Convert a verified retrieval item into the exact UI card payload."""
    m = item.get("metadata", {})
    d = item.get("display", {})
    avail = item.get("availability", [])

    # Deduplicate platform_group + access_type pairs cleanly
    seen: set[tuple[str, str]] = set()
    platforms: list[dict[str, str]] = []
    as_of_dates: list[str] = []
    for entry in avail:
        name = str(entry.get("platform_group", "")).strip()
        access = str(entry.get("access_type", "")).strip()
        if name and access and (name, access) not in seen:
            seen.add((name, access))
            platforms.append({"name": name, "access": access})
        if entry.get("as_of"):
            as_of_dates.append(str(entry["as_of"]))

    if not platforms and m.get("platform_groups"):
        for p in str(m["platform_groups"]).split(","):
            if p.strip():
                platforms.append({"name": p.strip(), "access": "Check TMDB"})

    if m.get("type") == "Series":
        seasons = int(m.get("seasons", -1))
        length_str = f"{seasons} Season{'s' if seasons != 1 else ''}" if seasons > 0 else "Series"
    else:
        runtime = float(m.get("runtime_min", -1))
        length_str = f"{int(runtime)} min" if runtime > 0 else "Movie"

    rating_val = float(m.get("rating", 0))
    rating_str = f"{rating_val:.1f}/10" if rating_val > 0 else "N/A"
    hook = str(d.get("hook", "")).strip() or "Spoiler-free overview available on TMDB."
    why = (
        f"Matches your request ({m.get('mood') or m.get('genres') or m.get('language')})."
    )
    date_checked = (
        sorted(as_of_dates)[-1]
        if as_of_dates
        else str(d.get("availability_as_of") or m.get("data_as_of") or "")
    )

    return {
        "title_id": item.get("title_id"),
        "title": str(m.get("title") or d.get("title") or "Untitled"),
        "type": str(m.get("type", "Movie")),
        "cert": str(m.get("certification_in") or "Unknown"),
        "year": str(m.get("release_year", "")),
        "lang": str(m.get("language", "")),
        "length": length_str,
        "rating": rating_str,
        "hook": hook,
        "why": why,
        "platforms": platforms,
        "date": date_checked or "N/A",
        "tmdb": str(d.get("tmdb_url") or "https://www.themoviedb.org"),
        "poster": str(d.get("poster_url") or ""),
    }


@app.get("/")
def serve_ui() -> FileResponse:
    """Serve the single-page Movie Buddy UI."""
    return FileResponse(UI_PATH)


@app.get("/health")
def health_check() -> dict[str, Any]:
    """Health check endpoint for Render."""
    try:
        count = get_chroma_collection().count()
    except Exception:
        count = 0
    return {"status": "ok", "indexed_titles": count}


@app.post("/api/chat")
def chat(req: ChatRequest) -> dict[str, Any]:
    """End-to-end Phase 6 -> Phase 4 -> Phase 5 -> Phase 6 chat endpoint."""
    # 1. Pre-retrieval input guardrail (Phase 6)
    guard_in = check_input_guardrail(req.query)
    if not guard_in["allowed"]:
        return {
            "allowed": False,
            "reason": guard_in["reason"],
            "summary": guard_in["message"],
            "cards": [],
            "relaxed_suggestions": [],
        }

    # 2. Hybrid retrieval (Phase 4)
    retrieval = retrieve_titles(req.query, top_k=5)
    candidates = retrieval.get("results", [])

    # 3. Grounded generation with Groq (Phase 5)
    gen_out = generate_recommendation_text(req.query, retrieval)

    # 4. Post-LLM output guardrail (Phase 6)
    guard_out = verify_output_guardrail(gen_out["text"], candidates)

    cards = [_format_card(item) for item in candidates[:5]]
    return {
        "allowed": True,
        "reason": guard_out["reason"],
        "summary": guard_out["text"],
        "cards": cards,
        "relaxed_suggestions": retrieval.get("relaxed_suggestions", []),
    }


if __name__ == "__main__":
    host = os.getenv("APP_HOST", "0.0.0.0")
    port = int(os.getenv("PORT", os.getenv("APP_PORT", "8000")))
    uvicorn.run("src.app:app", host=host, port=port, reload=False)
