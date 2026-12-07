"""Phase 4: Hybrid metadata + semantic retriever (no LLM integration)."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from src.vector_store import DEFAULT_CHROMA_DIR, DEFAULT_CHUNKS_PATH, search_titles

DEFAULT_LOOKUP_PATH = Path("data/processed/where_to_watch_lookup.json")
_DISPLAY_CACHE: dict[str, dict[str, Any]] | None = None


def _get_display_lookup(chunks_path: Path = DEFAULT_CHUNKS_PATH) -> dict[str, dict[str, Any]]:
    """Load and cache display fields by title_id from chunks.jsonl."""
    global _DISPLAY_CACHE
    if _DISPLAY_CACHE is None:
        cache: dict[str, dict[str, Any]] = {}
        if chunks_path.is_file():
            with chunks_path.open("r", encoding="utf-8") as f:
                for line in f:
                    if line.strip():
                        obj = json.loads(line)
                        cache[obj["id"]] = obj.get("display", {})
        _DISPLAY_CACHE = cache
    return _DISPLAY_CACHE

LANGUAGES = (
    "Kannada",
    "Hindi",
    "Tamil",
    "Telugu",
    "Malayalam",
    "English",
    "Korean",
    "Japanese",
    "Spanish",
    "French",
)

PLATFORM_ALIASES = {
    "netflix": "Netflix",
    "amazon prime": "Amazon Prime Video",
    "prime video": "Amazon Prime Video",
    "prime": "Amazon Prime Video",
    "jiohotstar": "JioHotstar",
    "hotstar": "JioHotstar",
    "disney+ hotstar": "JioHotstar",
    "zee5": "ZEE5",
    "sonyliv": "SonyLIV",
    "sony liv": "SonyLIV",
    "aha": "aha",
    "sun nxt": "Sun NXT",
    "youtube": "YouTube",
}

AVOID_NOTE_MAP = {
    "gore": "Gore",
    "violence": "Violence",
    "violent": "Violence",
    "drugs": "Drugs",
    "drug": "Drugs",
    "sexual": "Sexual content",
    "nudity": "Sexual content",
    "profanity": "Strong language",
    "strong language": "Strong language",
    "self harm": "Suicide or self harm",
    "suicide": "Suicide or self harm",
}


def extract_preferences(query: str) -> dict[str, Any]:
    """Deterministically extract facts, free, runtime, and vibe preferences from query."""
    q_lower = query.lower().strip()
    prefs: dict[str, Any] = {
        "type": None,
        "languages": [],
        "free_to_watch": False,
        "max_runtime_min": None,
        "min_runtime_min": None,
        "max_seasons": None,
        "era": None,
        "min_year": None,
        "platforms": [],
        "intensity": None,
        "watch_with": None,
        "avoid_notes": [],
        "strict_family_cert": False,
        "more_like": None,
    }

    if re.search(r"\b(series|show|shows|tv|web series|mini series)\b", q_lower):
        prefs["type"] = "Series"
    elif re.search(r"\b(movie|movies|film|films)\b", q_lower):
        prefs["type"] = "Movie"

    for lang in LANGUAGES:
        if re.search(rf"\b{lang.lower()}\b", q_lower):
            prefs["languages"].append(lang)

    if re.search(r"\bfree(\s+to\s+watch)?\b", q_lower):
        prefs["free_to_watch"] = True

    # Runtime extraction (hours or minutes)
    hr_under = re.search(r"(?:under|below|less than|<=?)\s*(\d+(?:\.\d+)?)\s*(?:hr|hrs|hour|hours)\b", q_lower)
    min_under = re.search(r"(?:under|below|less than|<=?)\s*(\d+)\s*(?:min|mins|minute|minutes)\b", q_lower)
    if hr_under:
        prefs["max_runtime_min"] = float(hr_under.group(1)) * 60.0
    elif min_under:
        prefs["max_runtime_min"] = float(min_under.group(1))

    hr_over = re.search(r"(?:over|above|more than|>=?)\s*(\d+(?:\.\d+)?)\s*(?:hr|hrs|hour|hours)\b", q_lower)
    if hr_over:
        prefs["min_runtime_min"] = float(hr_over.group(1)) * 60.0

    # Era / decade
    era_match = re.search(r"\b(19\d0|20\d0)s\b", q_lower)
    short_era = re.search(r"\b([6-9]0)s\b", q_lower)
    if era_match:
        prefs["era"] = f"{era_match.group(1)}s"
    elif short_era:
        prefs["era"] = f"19{short_era.group(1)}s"

    after_yr = re.search(r"(?:after|since|from)\s*(19\d{2}|20\d{2})\b", q_lower)
    if after_yr:
        prefs["min_year"] = int(after_yr.group(1))

    # Platforms
    for alias, group_name in PLATFORM_ALIASES.items():
        if re.search(rf"\b{re.escape(alias)}\b", q_lower) and group_name not in prefs["platforms"]:
            prefs["platforms"].append(group_name)

    # Intensity & Watch With
    for level in ("Light", "Medium", "Heavy"):
        if re.search(rf"\b{level.lower()}\b", q_lower):
            prefs["intensity"] = level
            break

    for company in ("Family", "Friends", "Date", "Alone"):
        if re.search(rf"\b{company.lower()}\b", q_lower):
            prefs["watch_with"] = company
            break

    if re.search(r"\b(family safe|u-rated|kids safe)\b", q_lower):
        prefs["strict_family_cert"] = True

    for kw, note in AVOID_NOTE_MAP.items():
        if re.search(rf"\b(?:no|without|avoid)\s+{re.escape(kw)}\b", q_lower):
            if note not in prefs["avoid_notes"]:
                prefs["avoid_notes"].append(note)

    more_like_match = re.search(r"\bmore like\s+([a-z0-9\s:'\-]+)", q_lower)
    if more_like_match:
        prefs["more_like"] = more_like_match.group(1).strip()

    return prefs


def build_chroma_where(prefs: dict[str, Any]) -> dict[str, Any] | None:
    """Build a ChromaDB-compatible where filter from extracted preferences."""
    clauses: list[dict[str, Any]] = []

    if prefs.get("type"):
        clauses.append({"type": {"$eq": prefs["type"]}})

    if len(prefs.get("languages", [])) == 1:
        clauses.append({"language": {"$eq": prefs["languages"][0]}})
    elif len(prefs.get("languages", [])) > 1:
        clauses.append({"language": {"$in": prefs["languages"]}})

    if prefs.get("free_to_watch"):
        clauses.append({"free_to_watch": {"$eq": True}})

    if prefs.get("max_runtime_min") is not None:
        clauses.append({"runtime_min": {"$gt": 0.0}})
        clauses.append({"runtime_min": {"$lte": float(prefs["max_runtime_min"])}})

    if prefs.get("min_runtime_min") is not None:
        clauses.append({"runtime_min": {"$gte": float(prefs["min_runtime_min"])}})

    if prefs.get("era"):
        clauses.append({"era": {"$eq": prefs["era"]}})

    if prefs.get("min_year"):
        clauses.append({"release_year": {"$gte": int(prefs["min_year"])}})

    if prefs.get("intensity"):
        clauses.append({"intensity": {"$eq": prefs["intensity"]}})

    if not clauses:
        return None
    if len(clauses) == 1:
        return clauses[0]
    return {"$and": clauses}


def _suggest_relaxations(prefs: dict[str, Any]) -> list[str]:
    """Suggest active filters the user can relax when 0 titles match."""
    suggestions: list[str] = []
    if prefs.get("free_to_watch"):
        suggestions.append("Remove the 'free to watch' requirement to include subscription or rent options.")
    if prefs.get("max_runtime_min") is not None:
        suggestions.append(f"Increase the runtime limit above {int(prefs['max_runtime_min'])} minutes.")
    if prefs.get("platforms"):
        suggestions.append(f"Expand beyond {', '.join(prefs['platforms'])} to other Indian platforms.")
    if prefs.get("languages"):
        suggestions.append(f"Include additional languages besides {', '.join(prefs['languages'])}.")
    if prefs.get("era") or prefs.get("min_year"):
        suggestions.append("Broaden the release year or decade filter.")
    if not suggestions:
        suggestions.append("Try broadening your genre, mood, or theme description.")
    return suggestions[:3]


def _matches_post_filters(meta: dict[str, Any], prefs: dict[str, Any]) -> bool:
    """Apply multi-tag and safety post-filters not expressible in Chroma scalar where."""
    if prefs.get("platforms"):
        groups = {g.strip() for g in str(meta.get("platform_groups", "")).split(",") if g.strip()}
        if not any(p in groups for p in prefs["platforms"]):
            return False

    if prefs.get("watch_with"):
        if prefs["watch_with"] not in str(meta.get("watch_with", "")):
            return False

    if prefs.get("avoid_notes"):
        notes = str(meta.get("content_notes", ""))
        if any(note in notes for note in prefs["avoid_notes"]):
            return False

    if prefs.get("strict_family_cert"):
        cert = str(meta.get("certification_in", "Unknown"))
        if cert in {"A", "Unknown"}:
            return False

    return True


def retrieve_titles(
    query: str,
    top_k: int = 5,
    chroma_dir: Path = DEFAULT_CHROMA_DIR,
    lookup_path: Path = DEFAULT_LOOKUP_PATH,
) -> dict[str, Any]:
    """Retrieve up to top_k grounded titles with availability and zero-match handling."""
    prefs = extract_preferences(query)
    where = build_chroma_where(prefs)

    raw_hits = search_titles(
        query_text=query,
        n_results=40,
        where=where,
        chroma_dir=chroma_dir,
    )

    lookup: dict[str, list[dict[str, str]]] = {}
    if lookup_path.is_file():
        lookup = json.loads(lookup_path.read_text(encoding="utf-8"))

    display_lookup = _get_display_lookup()
    filtered: list[dict[str, Any]] = []
    for hit in raw_hits:
        meta = hit["metadata"]
        if not _matches_post_filters(meta, prefs):
            continue
        title_id = hit["title_id"]
        filtered.append(
            {
                "title_id": title_id,
                "similarity": hit["similarity"],
                "metadata": meta,
                "display": display_lookup.get(title_id, {}),
                "availability": lookup.get(title_id, []),
            }
        )

    # Sort by similarity descending, then rating descending
    filtered.sort(
        key=lambda item: (item["similarity"], float(item["metadata"].get("rating", 0.0))),
        reverse=True,
    )
    top_results = filtered[: min(top_k, 5)]

    if not top_results:
        relaxations = _suggest_relaxations(prefs)
        return {
            "query": query,
            "preferences": prefs,
            "results": [],
            "message": "No matching titles were found in the 3,000-title dataset. Try relaxing a filter: "
            + " ".join(relaxations),
            "relaxed_suggestions": relaxations,
        }

    return {
        "query": query,
        "preferences": prefs,
        "results": top_results,
        "message": f"Found {len(top_results)} matching title(s).",
        "relaxed_suggestions": [],
    }
