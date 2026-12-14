"""Unit tests for clean_data.py.

Run from the project root with:
    pytest -v

These tests use small synthetic lap tables; they do not download FastF1 data.
"""

import sys
from pathlib import Path

import pandas as pd
import pytest

# Make the project src directory importable when tests are run from the repo root.
PROJECT_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = PROJECT_ROOT / "src"
if SRC_DIR.exists():
    sys.path.insert(0, str(SRC_DIR))
else:
    # Also supports placing this tests/ folder beside clean_data.py.
    sys.path.insert(0, str(PROJECT_ROOT))

from clean_data import clean_race_laps  # noqa: E402


def make_laps(rows=None):
    """Build a minimal DataFrame matching collector.py's reduced schema."""
    if rows is None:
        rows = [
            # Two normal laps for VER and HAM.
            ("VER", 1, 90.0, 1, "MEDIUM", "1", None),
            ("VER", 2, 91.0, 2, "MEDIUM", "1", None),
            ("HAM", 1, 92.0, 1, "SOFT", "1", None),
            ("HAM", 2, 93.0, 2, "SOFT", "1", None),
        ]
    return pd.DataFrame(
        rows,
        columns=[
            "Driver",
            "LapNumber",
            "LapTime",
            "TyreLife",
            "Compound",
            "TrackStatus",
            "PitDuration",
        ],
    )


def test_keeps_valid_green_flag_dry_laps():
    cleaned = clean_race_laps(make_laps())

    assert set(cleaned["Driver"]) == {"VER", "HAM"}
    assert len(cleaned) == 4
    assert set(cleaned["Compound"]) == {"Medium", "Soft"}
    assert cleaned["LapTimeSeconds"].tolist() == [90.0, 91.0, 92.0, 93.0]


def test_rejects_missing_required_columns():
    frame = make_laps().drop(columns=["PitDuration"])

    with pytest.raises(ValueError, match="missing columns"):
        clean_race_laps(frame)


def test_rejects_non_dataframe_input():
    with pytest.raises(ValueError, match="pandas DataFrame"):
        clean_race_laps([{"Driver": "VER"}])


def test_only_exact_green_track_status_is_kept():
    frame = make_laps([
        ("VER", 1, 90.0, 1, "MEDIUM", "1", None),
        ("VER", 2, 91.0, 2, "MEDIUM", "2", None),
        ("VER", 3, 92.0, 3, "MEDIUM", None, None),
        ("VER", 4, 93.0, 4, "MEDIUM", "1.0", None),
    ])

    cleaned = clean_race_laps(frame)

    assert cleaned["LapNumber"].tolist() == [1, 4]


def test_excludes_pit_entry_and_next_same_driver_lap_only():
    frame = make_laps([
        ("VER", 1, 90.0, 1, "MEDIUM", "1", None),
        ("VER", 2, 100.0, 2, "MEDIUM", "1", 22.5),  # pit-entry lap
        ("VER", 3, 110.0, 1, "HARD", "1", None),    # inferred pit-out lap
        ("VER", 4, 92.0, 2, "HARD", "1", None),
        ("HAM", 3, 93.0, 3, "SOFT", "1", None),     # same lap number, other driver
    ])

    cleaned = clean_race_laps(frame)

    assert set(zip(cleaned["Driver"], cleaned["LapNumber"])) == {
        ("VER", 1),
        ("VER", 4),
        ("HAM", 3),
    }


def test_converts_timedelta_and_numeric_lap_times_to_seconds():
    frame = make_laps([
        ("VER", 1, pd.Timedelta(seconds=90), 1, "MEDIUM", "1", None),
        ("VER", 2, 91, 2, "MEDIUM", "1", None),
    ])

    cleaned = clean_race_laps(frame)

    assert cleaned["LapTimeSeconds"].tolist() == [90.0, 91.0]


@pytest.mark.parametrize("bad_time", [None, 0, -1, float("inf"), float("nan"), "not-a-time"])
def test_removes_invalid_lap_times(bad_time):
    frame = make_laps([
        ("VER", 1, 90.0, 1, "MEDIUM", "1", None),
        ("VER", 2, bad_time, 2, "MEDIUM", "1", None),
    ])

    cleaned = clean_race_laps(frame)

    assert cleaned["LapNumber"].tolist() == [1]


def test_keeps_only_dry_compounds_and_normalizes_case():
    frame = make_laps([
        ("VER", 1, 90.0, 1, "soft", "1", None),
        ("VER", 2, 91.0, 2, "Intermediate", "1", None),
        ("VER", 3, 92.0, 3, "WET", "1", None),
    ])

    cleaned = clean_race_laps(frame)

    assert cleaned["Compound"].tolist() == ["Soft"]


@pytest.mark.parametrize("bad_life", [None, 0, -1, float("inf"), "unknown"])
def test_removes_invalid_tyre_life(bad_life):
    frame = make_laps([
        ("VER", 1, 90.0, 1, "MEDIUM", "1", None),
        ("VER", 2, 91.0, bad_life, "MEDIUM", "1", None),
    ])

    cleaned = clean_race_laps(frame)

    assert cleaned["LapNumber"].tolist() == [1]


@pytest.mark.parametrize("bad_lap", [None, 0, -1, 1.5, "invalid"])
def test_removes_non_positive_or_non_integer_lap_numbers(bad_lap):
    frame = make_laps([
        ("VER", 1, 90.0, 1, "MEDIUM", "1", None),
        ("VER", bad_lap, 91.0, 2, "MEDIUM", "1", None),
    ])

    cleaned = clean_race_laps(frame)

    assert cleaned["LapNumber"].tolist() == [1]


def test_duplicate_driver_lap_keeps_first_row():
    frame = make_laps([
        ("VER", 1, 90.0, 1, "MEDIUM", "1", None),
        ("VER", 1, 91.0, 2, "MEDIUM", "1", None),
    ])

    cleaned = clean_race_laps(frame)

    assert len(cleaned) == 1
    assert cleaned.iloc[0]["LapTimeSeconds"] == 90.0


def test_outlier_filter_uses_driver_and_compound_median():
    frame = make_laps([
        ("VER", 1, 90.0, 1, "MEDIUM", "1", None),
        ("VER", 2, 91.0, 2, "MEDIUM", "1", None),
        ("VER", 3, 110.0, 3, "MEDIUM", "1", None),
        # A different compound has its own baseline.
        ("VER", 4, 110.0, 1, "SOFT", "1", None),
    ])

    cleaned = clean_race_laps(frame, outlier_ratio=1.07)

    assert set(cleaned["LapNumber"]) == {1, 2, 4}


@pytest.mark.parametrize("ratio", [1, 0.9, 0, -1, float("inf"), float("nan"), True])
def test_rejects_invalid_outlier_ratio(ratio):
    with pytest.raises(ValueError, match="outlier_ratio"):
        clean_race_laps(make_laps(), outlier_ratio=ratio)


def test_optional_accuracy_and_deleted_columns_are_applied_when_present():
    frame = make_laps([
        ("VER", 1, 90.0, 1, "MEDIUM", "1", None),
        ("VER", 2, 91.0, 2, "MEDIUM", "1", None),
        ("VER", 3, 92.0, 3, "MEDIUM", "1", None),
    ])
    frame["IsAccurate"] = [True, False, True]
    frame["Deleted"] = [False, False, True]

    cleaned = clean_race_laps(frame)

    assert cleaned["LapNumber"].tolist() == [1]


def test_does_not_modify_input_dataframe():
    frame = make_laps()
    original = frame.copy(deep=True)

    clean_race_laps(frame)

    pd.testing.assert_frame_equal(frame, original)


def test_return_report_contains_counts_checks_and_warning_for_optional_columns():
    cleaned, report = clean_race_laps(make_laps(), return_report=True)

    assert report["input_count"] == 4
    assert report["output_count"] == len(cleaned) == 4
    assert report["checks"]["green_track"] == "applied_exact_green_only"
    assert report["checks"]["non_pit"].startswith("applied_using_PitDuration")
    assert report["status"] == "partial"
    assert any("IsAccurate" in warning for warning in report["warnings"])


def test_empty_output_is_reported():
    frame = make_laps([
        ("VER", 1, 90.0, 1, "MEDIUM", "2", None),
    ])

    cleaned, report = clean_race_laps(frame, return_report=True)

    assert cleaned.empty
    assert report["output_count"] == 0
    assert report["status"] == "empty"
