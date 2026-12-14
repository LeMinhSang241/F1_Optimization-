"""Unit tests for FastF1DataLoader.calculate_pit_loss.

These tests use synthetic lap tables and never contact FastF1 or the network.
Run from the project root:
    pytest -v src/tests/test_pit_loss.py
"""

import sys
from pathlib import Path

import pandas as pd
import pytest

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = PROJECT_ROOT / "src"
sys.path.insert(0, str(SRC_DIR if SRC_DIR.exists() else PROJECT_ROOT))

from fastf1_loader import FastF1DataLoader  # noqa: E402


@pytest.fixture
def loader(tmp_path):
    """A loader with an isolated cache directory."""
    return FastF1DataLoader(cache_dir=str(tmp_path / "fastf1-cache"))


def make_laps(rows=None):
    """Create a FastF1-like lap table.

    Row format:
      driver, lap, lap_time_seconds, compound, tyre_life,
      pit_in_time, pit_out_time, track_status, deleted
    """
    if rows is None:
        rows = [
            ("VER", 1, 90.0, "MEDIUM", 1, None, None, "1", False),
            ("VER", 2, 91.0, "MEDIUM", 2, None, None, "1", False),
            ("VER", 3, 89.0, "MEDIUM", 3, None, None, "1", False),
            ("VER", 4, 100.0, "MEDIUM", 4, "00:10:00", None, "1", False),
            ("VER", 5, 110.0, "HARD", 1, None, "00:12:00", "1", False),
            ("VER", 6, 92.0, "HARD", 2, None, None, "1", False),
        ]
    return pd.DataFrame(
        rows,
        columns=[
            "Driver", "LapNumber", "LapTime", "Compound", "TyreLife",
            "PitInTime", "PitOutTime", "TrackStatus", "Deleted",
        ],
    )


def test_calculates_expected_single_stop_estimate(loader):
    report = loader.calculate_pit_loss(make_laps(), return_report=True)

    # VER clean baseline is median(90, 91, 89, 92) = 90.5.
    # Pit loss = 100 + 110 - 2 * 90.5 = 29 seconds.
    assert report["status"] == "estimated"
    assert report["pit_loss_s"] == pytest.approx(29.0)
    assert report["estimated_pit_loss_s"] == pytest.approx(29.0)
    assert report["sample_count"] == 1
    assert report["samples"][0]["driver"] == "VER"
    assert report["samples"][0]["in_lap"] == 4
    assert report["samples"][0]["out_lap"] == 5


def test_uses_median_across_accepted_stops(loader):
    rows = [
        ("VER", 1, 90.0, "MEDIUM", 1, None, None, "1", False),
        ("VER", 2, 91.0, "MEDIUM", 2, None, None, "1", False),
        ("VER", 3, 89.0, "MEDIUM", 3, None, None, "1", False),
        ("VER", 4, 100.0, "MEDIUM", 4, "00:10:00", None, "1", False),
        ("VER", 5, 110.0, "HARD", 1, None, "00:12:00", "1", False),
        ("VER", 6, 101.0, "HARD", 2, "00:20:00", None, "1", False),
        ("VER", 7, 111.0, "MEDIUM", 1, None, "00:22:00", "1", False),
    ]
    report = loader.calculate_pit_loss(make_laps(rows), return_report=True)

    assert report["sample_count"] == 2
    assert [s["estimated_loss_s"] for s in report["samples"]] == pytest.approx([30.0, 32.0])
    assert report["pit_loss_s"] == pytest.approx(31.0)


def test_pairs_only_adjacent_laps_of_the_same_driver(loader):
    rows = [
        ("VER", 1, 90.0, "MEDIUM", 1, None, None, "1", False),
        ("VER", 2, 91.0, "MEDIUM", 2, None, None, "1", False),
        ("VER", 3, 89.0, "MEDIUM", 3, None, None, "1", False),
        ("VER", 4, 100.0, "MEDIUM", 4, "00:10:00", None, "1", False),
        # Lap 5 is absent: lap 4 must not pair with lap 6.
        ("VER", 6, 110.0, "HARD", 1, None, "00:12:00", "1", False),
        ("HAM", 5, 110.0, "HARD", 1, None, "00:12:00", "1", False),
    ]
    report = loader.calculate_pit_loss(make_laps(rows), return_report=True)

    assert report["sample_count"] == 0
    assert report["pit_loss_s"] is None


def test_rejects_nonpositive_estimates(loader):
    rows = [
        ("VER", 1, 90.0, "MEDIUM", 1, None, None, "1", False),
        ("VER", 2, 91.0, "MEDIUM", 2, None, None, "1", False),
        ("VER", 3, 89.0, "MEDIUM", 3, None, None, "1", False),
        ("VER", 4, 80.0, "MEDIUM", 4, "00:10:00", None, "1", False),
        ("VER", 5, 90.0, "HARD", 1, None, "00:12:00", "1", False),
    ]
    report = loader.calculate_pit_loss(make_laps(rows), return_report=True)

    assert report["candidate_pair_count"] == 1
    assert report["rejected_nonpositive_count"] == 1
    assert report["sample_count"] == 0
    assert report["pit_loss_s"] is None


def test_excludes_ambiguous_duplicate_driver_lap_rows(loader):
    rows = [
        ("VER", 1, 90.0, "MEDIUM", 1, None, None, "1", False),
        ("VER", 2, 91.0, "MEDIUM", 2, None, None, "1", False),
        ("VER", 3, 89.0, "MEDIUM", 3, None, None, "1", False),
        ("VER", 4, 100.0, "MEDIUM", 4, "00:10:00", None, "1", False),
        ("VER", 4, 101.0, "MEDIUM", 4, "00:10:01", None, "1", False),
        ("VER", 5, 110.0, "HARD", 1, None, "00:12:00", "1", False),
    ]
    report = loader.calculate_pit_loss(make_laps(rows), return_report=True)

    assert report["sample_count"] == 0
    assert any("ambiguous duplicate" in warning for warning in report["warnings"])


def test_non_green_pit_pair_is_not_used(loader):
    rows = [
        ("VER", 1, 90.0, "MEDIUM", 1, None, None, "1", False),
        ("VER", 2, 91.0, "MEDIUM", 2, None, None, "1", False),
        ("VER", 3, 89.0, "MEDIUM", 3, None, None, "1", False),
        ("VER", 4, 100.0, "MEDIUM", 4, "00:10:00", None, "4", False),
        ("VER", 5, 110.0, "HARD", 1, None, "00:12:00", "4", False),
    ]
    report = loader.calculate_pit_loss(make_laps(rows), return_report=True)

    assert report["sample_count"] == 0
    assert report["pit_loss_s"] is None


def test_deleted_pit_pair_is_not_used(loader):
    rows = [
        ("VER", 1, 90.0, "MEDIUM", 1, None, None, "1", False),
        ("VER", 2, 91.0, "MEDIUM", 2, None, None, "1", False),
        ("VER", 3, 89.0, "MEDIUM", 3, None, None, "1", False),
        ("VER", 4, 100.0, "MEDIUM", 4, "00:10:00", None, "1", True),
        ("VER", 5, 110.0, "HARD", 1, None, "00:12:00", "1", False),
    ]
    report = loader.calculate_pit_loss(make_laps(rows), return_report=True)

    assert report["sample_count"] == 0


def test_returns_nan_legacy_value_when_data_is_insufficient(loader):
    report_value = loader.calculate_pit_loss(make_laps([
        ("VER", 1, 90.0, "MEDIUM", 1, None, None, "1", False),
        ("VER", 2, 91.0, "MEDIUM", 2, None, None, "1", False),
    ]))

    assert pd.isna(report_value)


def test_explicit_fallback_is_used_and_labelled(loader):
    report = loader.calculate_pit_loss(
        make_laps([
            ("VER", 1, 90.0, "MEDIUM", 1, None, None, "1", False),
            ("VER", 2, 91.0, "MEDIUM", 2, None, None, "1", False),
        ]),
        return_report=True,
        fallback=22.0,
    )

    assert report["status"] == "fallback"
    assert report["pit_loss_s"] == pytest.approx(22.0)
    assert report["fallback_used"] is True
    assert any("Explicit caller fallback" in warning for warning in report["warnings"])


@pytest.mark.parametrize("fallback", [-1, float("inf"), float("nan"), True, "22"])
def test_rejects_invalid_fallback_values(loader, fallback):
    with pytest.raises(ValueError, match="fallback"):
        loader.calculate_pit_loss(make_laps(), fallback=fallback)


def test_accepts_drivernumber_when_driver_column_is_absent(loader):
    frame = make_laps().drop(columns=["Driver"]).rename(columns={"DriverNumber": "Driver"})
    frame["DriverNumber"] = "VER"

    report = loader.calculate_pit_loss(frame, return_report=True)

    assert report["sample_count"] == 1
    assert report["samples"][0]["driver"] == "VER"


def test_missing_required_pit_columns_returns_insufficient_data(loader):
    frame = make_laps().drop(columns=["PitInTime", "PitOutTime"])

    report = loader.calculate_pit_loss(frame, return_report=True)

    assert report["status"] == "insufficient_data"
    assert report["pit_loss_s"] is None
    assert any("Cannot pair pits" in warning for warning in report["warnings"])


def test_does_not_modify_input_dataframe(loader):
    frame = make_laps()
    original = frame.copy(deep=True)

    loader.calculate_pit_loss(frame, return_report=True)

    pd.testing.assert_frame_equal(frame, original)


def test_reports_weak_sampling_support_for_fewer_than_three_stops(loader):
    report = loader.calculate_pit_loss(make_laps(), return_report=True)

    assert report["sample_count"] == 1
    assert any("Fewer than three" in warning for warning in report["warnings"])


def test_uses_clean_lap_baseline_and_does_not_add_pitduration(loader):
    frame = make_laps()
    frame["PitDuration"] = [None, None, None, 22.0, None, None]

    report = loader.calculate_pit_loss(frame, return_report=True)

    # The method's estimate is based on in/out lap times and clean median.
    # PitDuration is deliberately not added to or substituted into the formula.
    assert report["pit_loss_s"] == pytest.approx(29.0)
    assert report["method"] == "adjacent_driver_in_out_excess_over_clean_median"


def test_propagates_input_provenance(loader):
    frame = make_laps()
    frame.attrs["provenance"] = {"source": "synthetic-test", "quality": "test"}

    report = loader.calculate_pit_loss(frame, return_report=True)

    assert report["provenance"] == {"source": "synthetic-test", "quality": "test"}
