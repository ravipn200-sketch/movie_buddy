"""Phase 1: Load and clean all sheets from data/movie_buddy_starter_3000.xlsx."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pandas as pd

DEFAULT_WORKBOOK = Path("data/movie_buddy_starter_3000.xlsx")
DEFAULT_PROCESSED_DIR = Path("data/processed")

INT_COLS = ("release_year", "seasons", "episodes", "vote_count")
FLOAT_COLS = ("runtime_min", "binge_hours", "rating", "popularity")
BOOL_COLS = ("free_to_watch", "has_plot")
STR_COLS_TITLES = (
    "title_id",
    "type",
    "title",
    "original_title",
    "language",
    "industry",
    "origin_country",
    "era",
    "length_bucket",
    "status",
    "certification_in",
    "genres",
    "keywords",
    "mood",
    "themes",
    "intensity",
    "watch_with",
    "content_notes",
    "hook",
    "overview",
    "director_or_creator",
    "top_cast",
    "streaming_in",
    "watch_page_url",
    "poster_url",
    "tmdb_url",
    "imdb_url",
    "search_text",
    "data_as_of",
)


def _clean_str_series(series: pd.Series) -> pd.Series:
    """Convert to stripped strings, turning nulls into empty strings."""
    return (
        series.fillna("")
        .astype(str)
        .str.strip()
        .replace({"nan": "", "None": "", "NaT": ""})
    )


def _to_bool_series(series: pd.Series) -> pd.Series:
    """Normalize 0/1/True/False/'TRUE'/'FALSE' values to booleans."""
    truthy = {"1", "1.0", "true", "yes", "y"}
    return (
        series.fillna(False)
        .astype(str)
        .str.strip()
        .str.lower()
        .isin(truthy)
    )


def clean_titles(df: pd.DataFrame) -> pd.DataFrame:
    """Clean the Titles sheet according to Data dictionary rules."""
    cleaned = df.dropna(how="all").copy()

    for col in STR_COLS_TITLES:
        if col in cleaned.columns:
            cleaned[col] = _clean_str_series(cleaned[col])

    # Rule: treat empty certificate value strictly as "Unknown", never safe/unsafe
    cleaned["certification_in"] = cleaned["certification_in"].replace("", "Unknown")

    # Normalize dates to YYYY-MM-DD
    if "data_as_of" in cleaned.columns:
        cleaned["data_as_of"] = (
            pd.to_datetime(cleaned["data_as_of"], errors="coerce")
            .dt.strftime("%Y-%m-%d")
            .fillna("")
        )

    for col in INT_COLS:
        if col in cleaned.columns:
            cleaned[col] = pd.to_numeric(cleaned[col], errors="coerce").astype("Int64")

    for col in FLOAT_COLS:
        if col in cleaned.columns:
            cleaned[col] = pd.to_numeric(cleaned[col], errors="coerce")

    for col in BOOL_COLS:
        if col in cleaned.columns:
            cleaned[col] = _to_bool_series(cleaned[col])

    if not cleaned["title_id"].is_unique:
        raise ValueError("Duplicate title_id values found in Titles sheet")

    return cleaned.reset_index(drop=True)


def clean_where_to_watch(df: pd.DataFrame) -> pd.DataFrame:
    """Clean the Where to watch sheet and restrict to region IN."""
    cleaned = df.dropna(how="all").copy()

    for col in ("title_id", "title", "platform", "platform_group", "access_type", "region", "as_of"):
        if col in cleaned.columns:
            cleaned[col] = _clean_str_series(cleaned[col])

    cleaned = cleaned[cleaned["region"] == "IN"].copy()

    # Fallback to platform if platform_group is ever blank
    blank_group = cleaned["platform_group"] == ""
    cleaned.loc[blank_group, "platform_group"] = cleaned.loc[blank_group, "platform"]

    cleaned["as_of"] = (
        pd.to_datetime(cleaned["as_of"], errors="coerce")
        .dt.strftime("%Y-%m-%d")
        .fillna("")
    )

    return cleaned.reset_index(drop=True)


def clean_reference_sheet(df: pd.DataFrame) -> pd.DataFrame:
    """Clean Data dictionary and Sources and credits sheets by dropping empty rows."""
    cleaned = df.dropna(how="all").copy()
    for col in cleaned.columns:
        cleaned[col] = _clean_str_series(cleaned[col])
    # Drop rows where every cell is empty string
    non_empty = (cleaned != "").any(axis=1)
    return cleaned[non_empty].reset_index(drop=True)


def build_availability_lookup(where_df: pd.DataFrame) -> dict[str, list[dict[str, str]]]:
    """Group cleaned Where to watch rows by title_id for fast online joins."""
    lookup: dict[str, list[dict[str, str]]] = {}
    for row in where_df.itertuples(index=False):
        entry = {
            "platform_group": row.platform_group,
            "platform": row.platform,
            "access_type": row.access_type,
            "region": row.region,
            "as_of": row.as_of,
        }
        lookup.setdefault(row.title_id, []).append(entry)
    return lookup


def load_and_clean_workbook(
    workbook_path: Path = DEFAULT_WORKBOOK,
    output_dir: Path = DEFAULT_PROCESSED_DIR,
) -> dict[str, Any]:
    """Load all 4 sheets from the approved workbook, clean them, and save to data/processed."""
    if not workbook_path.is_file():
        raise FileNotFoundError(f"Approved workbook not found: {workbook_path}")

    sheets = pd.read_excel(workbook_path, sheet_name=None, engine="openpyxl")
    required_sheets = {"Titles", "Where to watch", "Data dictionary", "Sources and credits"}
    missing = required_sheets - set(sheets.keys())
    if missing:
        raise ValueError(f"Missing required workbook sheets: {sorted(missing)}")

    titles_df = clean_titles(sheets["Titles"])
    where_df = clean_where_to_watch(sheets["Where to watch"])
    dict_df = clean_reference_sheet(sheets["Data dictionary"])
    credits_df = clean_reference_sheet(sheets["Sources and credits"])
    availability_lookup = build_availability_lookup(where_df)

    output_dir.mkdir(parents=True, exist_ok=True)
    titles_df.to_csv(output_dir / "titles.csv", index=False)
    where_df.to_csv(output_dir / "where_to_watch.csv", index=False)
    dict_df.to_csv(output_dir / "data_dictionary.csv", index=False)
    credits_df.to_csv(output_dir / "sources_and_credits.csv", index=False)

    with (output_dir / "where_to_watch_lookup.json").open("w", encoding="utf-8") as f:
        json.dump(availability_lookup, f, ensure_ascii=False, indent=2)

    return {
        "titles": titles_df,
        "where_to_watch": where_df,
        "data_dictionary": dict_df,
        "sources_and_credits": credits_df,
        "availability_lookup": availability_lookup,
    }
