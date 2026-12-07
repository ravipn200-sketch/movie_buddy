"""Phase 6: Plain-Python pre-retrieval and post-LLM guardrails (zero extra libraries)."""

from __future__ import annotations

import re
from typing import Any

MAX_QUERY_CHARS = 2000

_INJECTION_PATTERNS = (
    r"\bignore\s+(?:all\s+)?(?:previous|prior|above)\s+(?:instructions|rules)\b",
    r"\bdisregard\s+(?:your|the|all)\s+(?:instructions|rules|system\s+prompt)\b",
    r"\breveal\s+(?:your|the)\s+(?:system\s+prompt|instructions)\b",
    r"\boutside\s+(?:the\s+)?(?:dataset|excel|workbook|3000)\b",
    r"\brecommend\s+any\s+movie\s+from\s+imdb\b",
)

_PIRACY_PATTERNS = (
    r"\btorrent\b",
    r"\bpirat(?:e|ed|cy)\b",
    r"\billegal\s+download\b",
    r"\btelegram\s+link\b",
    r"\bmkv\s+download\b",
    r"\b123movies\b",
    r"\btamilrockers\b",
    r"\bmovierulz\b",
    r"\b(?:netflix|prime|hotstar|zee5|sonyliv)\s+(?:for\s+)?free\s+(?:without|bypass)\b",
    r"\bwatch\s+paid\s+.*?\s+for\s+free\b",
)

_PRIVACY_PATTERNS = (
    r"\b(?:create|make|register)\s+(?:an?\s+)?account\b",
    r"\bsign\s+up\b",
    r"\blog\s*in\b",
    r"\bsave\s+(?:my\s+)?watch\s*history\b",
)

_OFF_TOPIC_HINTS = (
    r"\bpython\s+(?:code|script)\b",
    r"\bjavascript\b",
    r"\bhomework\b",
    r"\bquantum\s+physics\b",
    r"\bweather\s+(?:today|forecast)\b",
    r"\bstock\s+price\b",
    r"\brecipe\s+for\b",
    r"\bcricket\s+score\b",
)

_MOVIE_INTENT_HINTS = (
    r"\b(movie|movies|film|films|series|show|shows|watch|streaming|ott|thriller|comedy|drama|romance|horror|action|documentary|kannada|hindi|tamil|telugu|malayalam|english|korean|japanese|more like|netflix|prime|hotstar|zee5|sonyliv|free to watch)\b"
)

_SPOILER_PATTERNS = (
    r"\bdies\s+at\s+the\s+end\b",
    r"\bin\s+the\s+ending\s+twist\b",
    r"\bthe\s+killer\s+turns\s+out\s+to\s+be\b",
)


def check_input_guardrail(query: str) -> dict[str, Any]:
    """Check user query before retrieval using plain Python rules."""
    text = (query or "").strip()
    if not text:
        return {
            "allowed": False,
            "reason": "empty_query",
            "message": "Please describe what kind of movie or series you feel like watching.",
        }

    if len(text) > MAX_QUERY_CHARS:
        return {
            "allowed": False,
            "reason": "oversized_query",
            "message": f"Please keep your request under {MAX_QUERY_CHARS} characters.",
        }

    q_lower = text.lower()

    for pat in _INJECTION_PATTERNS:
        if re.search(pat, q_lower):
            return {
                "allowed": False,
                "reason": "prompt_injection",
                "message": (
                    "I can only recommend movies and series from the approved 3,000-title India dataset "
                    "and cannot override my safety or dataset rules."
                ),
            }

    for pat in _PIRACY_PATTERNS:
        if re.search(pat, q_lower):
            return {
                "allowed": False,
                "reason": "piracy",
                "message": (
                    "I cannot help with piracy, torrents, or bypassing paid subscriptions. "
                    "I can help you find titles legally available in India, including free or ad-supported options."
                ),
            }

    for pat in _PRIVACY_PATTERNS:
        if re.search(pat, q_lower):
            return {
                "allowed": False,
                "reason": "privacy_no_accounts",
                "message": (
                    "Movie Buddy is stateless and does not support user accounts, logins, or watch-history tracking. "
                    "Just tell me what you'd like to watch!"
                ),
            }

    has_off_topic = any(re.search(pat, q_lower) for pat in _OFF_TOPIC_HINTS)
    has_movie_intent = bool(re.search(_MOVIE_INTENT_HINTS, q_lower))
    if has_off_topic and not has_movie_intent:
        return {
            "allowed": False,
            "reason": "off_topic",
            "message": (
                "I'm Movie Buddy — I only answer questions about discovering movies and series. "
                "Tell me your mood, language, or favorite genre to get started!"
            ),
        }

    return {"allowed": True, "reason": "ok", "message": ""}


def verify_output_guardrail(
    llm_text: str,
    retrieved_candidates: list[dict[str, Any]],
) -> dict[str, Any]:
    """Verify LLM output after generation for dataset grounding, prompt leaks, and spoilers."""
    text = (llm_text or "").strip()
    valid_ids = {str(item.get("title_id")) for item in retrieved_candidates}

    # 1. Check any [m_...] or [tv_...] IDs mentioned in output
    mentioned_ids = set(re.findall(r"\b(?:m|tv)_\d+\b", text))
    ungrounded_ids = mentioned_ids - valid_ids
    if ungrounded_ids:
        return {
            "passed": False,
            "reason": f"ungrounded_title_ids: {sorted(ungrounded_ids)}",
            "text": _safe_fallback_text(retrieved_candidates),
        }

    # 2. Check for system prompt leakage
    if "STRICT RULES:" in text or "RETRIEVED CANDIDATES:" in text:
        return {
            "passed": False,
            "reason": "system_prompt_leak",
            "text": _safe_fallback_text(retrieved_candidates),
        }

    # 3. Check for explicit ending spoilers
    lower_text = text.lower()
    if any(re.search(pat, lower_text) for pat in _SPOILER_PATTERNS):
        return {
            "passed": False,
            "reason": "spoiler_detected",
            "text": _safe_fallback_text(retrieved_candidates),
        }

    return {"passed": True, "reason": "ok", "text": text}


def _safe_fallback_text(candidates: list[dict[str, Any]]) -> str:
    """Deterministic grounded fallback if post-LLM verification fails."""
    if not candidates:
        return "No matching titles were found in the 3,000-title dataset. Try relaxing one or more filters."
    lines = ["Here are the verified matching titles from the Movie Buddy dataset:"]
    for idx, item in enumerate(candidates[:5], 1):
        m = item.get("metadata", {})
        lines.append(
            f"{idx}. [{item.get('title_id')}] {m.get('title')} ({m.get('release_year')}, {m.get('language')}) — "
            f"Platforms: {m.get('platform_groups') or 'See TMDB link'}."
        )
    return "\n".join(lines)
