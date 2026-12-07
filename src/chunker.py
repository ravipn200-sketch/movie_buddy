"""Phase 2: One-Title-One-Chunk builder for Movie Buddy."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pandas as pd

DEFAULT_PROCESSED_DIR = Path("data/processed")


def _safe_int(value: Any, default: int = -1) -> int:
    """Convert value to int for flat ChromaDB metadata, returning default if missing."""
    if value == "" or value is None or pd.isna(value):
        return default
    return int(float(value))


def _safe_float(value: Any, default: float = -1.0) -> float:
    """Convert value to float for flat ChromaDB metadata, returning default if missing."""
    if value == "" or value is None or pd.isna(value):
        return default
    return float(value)


def _safe_bool(value: Any) -> bool:
    """Normalize boolean values."""
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in {"1", "1.0", "true", "yes"}


def _build_fallback_text(row: dict[str, Any]) -> str:
    """Deterministic fallback text if search_text is ever empty."""
    parts = [
        f"{row.get('title', '')} ({row.get('release_year', '')}).",
        f"{row.get('language', '')} {row.get('type', '')}.",
    ]
    if row.get("genres"):
        parts.append(f"Genres: {row['genres']}.")
    if row.get("keywords"):
        parts.append(f"Keywords: {row['keywords']}.")
    if row.get("mood"):
        parts.append(f"Mood: {row['mood']}.")
    if row.get("themes"):
        parts.append(f"Themes: {row['themes']}.")
    if row.get("hook"):
        parts.append(str(row["hook"]))
    return " ".join(p for p in parts if p).strip()


def build_chunks(processed_dir: Path = DEFAULT_PROCESSED_DIR) -> list[dict[str, Any]]:
    """Build 3,000 entity-level chunks from cleaned titles and availability lookup."""
    titles_path = processed_dir / "titles.csv"
    lookup_path = processed_dir / "where_to_watch_lookup.json"

    titles_df = pd.read_csv(titles_path, keep_default_na=False)
    availability_lookup: dict[str, list[dict[str, str]]] = json.loads(
        lookup_path.read_text(encoding="utf-8")
    )

    chunks: list[dict[str, Any]] = []
    for row in titles_df.to_dict(orient="records"):
        title_id = str(row["title_id"]).strip()
        text = str(row.get("search_text", "")).strip() or _build_fallback_text(row)

        avail_entries = availability_lookup.get(title_id, [])
        platform_groups = sorted({e["platform_group"] for e in avail_entries if e.get("platform_group")})
        access_types = sorted({e["access_type"] for e in avail_entries if e.get("access_type")})
        as_of_dates = sorted({e["as_of"] for e in avail_entries if e.get("as_of")})

        # Flat scalar metadata strictly compatible with ChromaDB (str, int, float, bool)
        metadata: dict[str, str | int | float | bool] = {
            "title_id": title_id,
            "type": str(row.get("type", "")),
            "language": str(row.get("language", "")),
            "industry": str(row.get("industry", "")),
            "origin_country": str(row.get("origin_country", "")),
            "release_year": _safe_int(row.get("release_year")),
            "era": str(row.get("era", "")),
            "runtime_min": _safe_float(row.get("runtime_min")),
            "length_bucket": str(row.get("length_bucket", "")),
            "seasons": _safe_int(row.get("seasons")),
            "episodes": _safe_int(row.get("episodes")),
            "binge_hours": _safe_float(row.get("binge_hours")),
            "status": str(row.get("status", "")),
            "certification_in": str(row.get("certification_in", "Unknown")) or "Unknown",
            "genres": str(row.get("genres", "")),
            "mood": str(row.get("mood", "")),
            "themes": str(row.get("themes", "")),
            "intensity": str(row.get("intensity", "")),
            "watch_with": str(row.get("watch_with", "")),
            "content_notes": str(row.get("content_notes", "")),
            "free_to_watch": _safe_bool(row.get("free_to_watch")),
            "streaming_in": str(row.get("streaming_in", "")),
            "platform_groups": ", ".join(platform_groups),
            "access_types": ", ".join(access_types),
            "rating": _safe_float(row.get("rating")),
            "vote_count": _safe_int(row.get("vote_count")),
            "popularity": _safe_float(row.get("popularity")),
            "has_plot": _safe_bool(row.get("has_plot")),
            "data_as_of": str(row.get("data_as_of", "")),
        }

        display = {
            "title": str(row.get("title", "")),
            "original_title": str(row.get("original_title", "")),
            "hook": str(row.get("hook", "")),
            "overview": str(row.get("overview", "")),
            "director_or_creator": str(row.get("director_or_creator", "")),
            "top_cast": str(row.get("top_cast", "")),
            "tmdb_url": str(row.get("tmdb_url", "")),
            "watch_page_url": str(row.get("watch_page_url", "")),
            "poster_url": str(row.get("poster_url", "")),
            "imdb_url": str(row.get("imdb_url", "")),
            "availability": avail_entries,
            "availability_as_of": as_of_dates[-1] if as_of_dates else str(row.get("data_as_of", "")),
        }

        chunks.append(
            {
                "id": title_id,
                "text": text,
                "metadata": metadata,
                "display": display,
            }
        )

    out_path = processed_dir / "chunks.jsonl"
    with out_path.open("w", encoding="utf-8") as f:
        for chunk in chunks:
            f.write(json.dumps(chunk, ensure_ascii=False) + "\n")

    return chunks
