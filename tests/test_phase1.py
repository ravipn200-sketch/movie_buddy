"""Phase 1 tests: verify all 4 sheets load, clean, and save to data/processed."""

import json
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
PROCESSED = ROOT / "data" / "processed"


def test_processed_files_exist():
    """Verify all Phase 1 output artifacts exist in data/processed."""
    expected = (
        "titles.csv",
        "where_to_watch.csv",
        "data_dictionary.csv",
        "sources_and_credits.csv",
        "where_to_watch_lookup.json",
    )
    for name in expected:
        assert (PROCESSED / name).is_file(), f"Missing processed file: {name}"


def test_titles_cleaning_rules():
    """Verify 3,000 unique titles and empty certification_in mapped to Unknown."""
    df = pd.read_csv(PROCESSED / "titles.csv", keep_default_na=False)
    assert len(df) == 3000
    assert df["title_id"].is_unique
    assert (df["certification_in"] == "").sum() == 0
    assert (df["certification_in"] == "Unknown").any()
    assert df["free_to_watch"].isin([True, False]).all()
    assert df["has_plot"].isin([True, False]).all()


def test_where_to_watch_cleaning_rules():
    """Verify region=IN filter, platform_group, and lookup integrity."""
    df = pd.read_csv(PROCESSED / "where_to_watch.csv", keep_default_na=False)
    assert len(df) == 8886
    assert (df["region"] == "IN").all()
    assert (df["platform_group"] == "").sum() == 0

    lookup = json.loads((PROCESSED / "where_to_watch_lookup.json").read_text(encoding="utf-8"))
    assert len(lookup) > 0
    sample_id = df.iloc[0]["title_id"]
    assert sample_id in lookup
    assert all("platform_group" in item and "access_type" in item and "as_of" in item for item in lookup[sample_id])


def test_reference_sheets_cleaned():
    """Verify Data dictionary and Sources and credits have no empty trailing rows."""
    dict_df = pd.read_csv(PROCESSED / "data_dictionary.csv", keep_default_na=False)
    credits_df = pd.read_csv(PROCESSED / "sources_and_credits.csv", keep_default_na=False)
    assert len(dict_df) == 46
    assert len(credits_df) == 5
