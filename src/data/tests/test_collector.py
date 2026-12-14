"""Unit tests for collector.collect_laps.

Uses synthetic FastF1-like lap data and mocks the network/session and parquet
writer. No live FastF1 downloads are performed.

Run from the project root:
    pytest -v src/data/tests/test_collector.py
"""

import sys
from pathlib import Path
from types import SimpleNamespace

import pandas as pd
import pytest

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = PROJECT_ROOT / "src" / "data"
IMPORT_DIR = DATA_DIR if DATA_DIR.exists() else PROJECT_ROOT
sys.path.insert(0, str(IMPORT_DIR))

# collector.py imports FastF1 at module import time. Stub it if it is not
# installed so tests can run without the external package.
try:
    import fastf1  # noqa: F401
except ModuleNotFoundError:
    sys.modules["fastf1"] = SimpleNamespace()

import collector  # noqa: E402


class FakeCache:
    enabled_path = None

    @classmethod
    def enable_cache(cls, path):
        cls.enabled_path = path


class FakeSession:
    def __init__(self, laps):
        self.laps = laps
        self.load_kwargs = None

    def load(self, **kwargs):
        self.load_kwargs = kwargs


def make_laps():
    # Pit entry on VER lap 2; corresponding pit-out timestamp is on lap 3.
    # HAM's pit stop is independent and must not be mixed with VER's.
    return pd.DataFrame(
        {
            "Driver": ["VER", "VER", "VER", "VER", "HAM", "HAM", "HAM"],
            "LapNumber": [1, 2, 3, 4, 1, 2, 3],
            "LapTime": pd.to_timedelta(
                ["0 days 00:01:30", "0 days 00:01:45", "0 days 00:02:00", "0 days 00:01:31", "0 days 00:01:32", "0 days 00:01:50", "0 days 00:01:33"]
            ),
            "TyreLife": [1, 2, 1, 2, 1, 2, 1],
            "Compound": ["MEDIUM", "MEDIUM", "HARD", "HARD", "SOFT", "SOFT", "HARD"],
            "TrackStatus": ["1", "1", "1", "1", "1", "1", "1"],
            "PitInTime": pd.to_timedelta(
                [None, "0 days 00:03:00", None, None, None, "0 days 00:04:00", None]
            ),
            "PitOutTime": pd.to_timedelta(
                [None, None, "0 days 00:03:25", None, None, None, "0 days 00:04:30"]
            ),
        }
    )


@pytest.fixture
def fake_fastf1(monkeypatch):
    FakeCache.enabled_path = None
    session = FakeSession(make_laps())
    fake = SimpleNamespace(
        Cache=FakeCache,
        get_session=lambda year, event, session_name: session,
    )
    monkeypatch.setattr(collector, "fastf1", fake)
    return fake, session


def test_collects_expected_schema_and_race_session(fake_fastf1, tmp_path, monkeypatch):
    fake, session = fake_fastf1
    saved = {}

    def fake_to_parquet(frame, destination, index=False):
        saved["frame"] = frame.copy()
        saved["destination"] = Path(destination)
        saved["index"] = index

    monkeypatch.setattr(pd.DataFrame, "to_parquet", fake_to_parquet)

    output = tmp_path / "nested" / "raw_laps.parquet"
    result = collector.collect_laps(
        output_path=output,
        cache_path=tmp_path / "cache",
        circuit="silverstone",
        year=2023,
    )

    assert FakeCache.enabled_path == str(tmp_path / "cache")
    assert session.load_kwargs == {
        "laps": True,
        "telemetry": False,
        "weather": False,
        "messages": False,
    }
    assert list(result.columns) == [
        "Driver", "LapNumber", "LapTime", "TyreLife",
        "Compound", "TrackStatus", "PitDuration",
    ]
    assert list(result.columns) == list(saved["frame"].columns)
    assert saved["destination"] == output
    assert saved["index"] is False
    assert output.parent.is_dir()


def test_uses_circuit_event_and_year(fake_fastf1, tmp_path, monkeypatch):
    fake, _ = fake_fastf1
    calls = []
    fake.get_session = lambda *args: calls.append(args) or fake_fastf1[1]
    monkeypatch.setattr(pd.DataFrame, "to_parquet", lambda *args, **kwargs: None)

    collector.collect_laps(
        output_path=tmp_path / "raw.parquet",
        circuit=" MONZA ",
        year=2024,
    )

    assert calls == [(2024, "Italian Grand Prix", "Race")]


def test_default_output_path_uses_circuit_and_year(fake_fastf1, monkeypatch):
    saved = {}
    monkeypatch.setattr(
        pd.DataFrame,
        "to_parquet",
        lambda frame, destination, index=False: saved.update(
            destination=Path(destination), index=index
        ),
    )

    collector.collect_laps(circuit="bahrain", year=2024)

    assert saved["destination"] == Path(
        "src/data/bahrain_2024/raw_laps.parquet"
    )
    assert saved["index"] is False


def test_calculates_pit_duration_on_pit_entry_lap(fake_fastf1, tmp_path, monkeypatch):
    monkeypatch.setattr(pd.DataFrame, "to_parquet", lambda *args, **kwargs: None)

    result = collector.collect_laps(output_path=tmp_path / "raw.parquet")

    # VER lap 2: pit-out on VER lap 3 at 3:25 minus pit-in at 3:00.
    assert result.loc[
        (result["Driver"] == "VER") & (result["LapNumber"] == 2),
        "PitDuration",
    ].iloc[0] == pd.Timedelta(seconds=25)


def test_does_not_assign_pit_duration_to_non_entry_laps(fake_fastf1, tmp_path, monkeypatch):
    monkeypatch.setattr(pd.DataFrame, "to_parquet", lambda *args, **kwargs: None)

    result = collector.collect_laps(output_path=tmp_path / "raw.parquet")

    non_entry = result[result["PitDuration"].isna()]
    assert len(non_entry) == 5
    assert result.loc[
        (result["Driver"] == "VER") & (result["LapNumber"] == 1),
        "PitDuration",
    ].isna().all()


def test_pit_duration_is_matched_within_driver(fake_fastf1, tmp_path, monkeypatch):
    monkeypatch.setattr(pd.DataFrame, "to_parquet", lambda *args, **kwargs: None)

    result = collector.collect_laps(output_path=tmp_path / "raw.parquet")

    ver_duration = result.loc[
        (result["Driver"] == "VER") & (result["LapNumber"] == 2),
        "PitDuration",
    ].iloc[0]
    ham_duration = result.loc[
        (result["Driver"] == "HAM") & (result["LapNumber"] == 2),
        "PitDuration",
    ].iloc[0]

    assert ver_duration == pd.Timedelta(seconds=25)
    assert ham_duration == pd.Timedelta(seconds=30)


@pytest.mark.parametrize("circuit", ["", "spa", "Monaco", "red bull ring!"])
def test_rejects_unsupported_circuit(circuit, tmp_path):
    with pytest.raises(ValueError, match="Unsupported circuit"):
        collector.collect_laps(output_path=tmp_path / "raw.parquet", circuit=circuit)


@pytest.mark.parametrize("year", [2022, 2025, 0, True])
def test_rejects_unsupported_year(year, tmp_path):
    with pytest.raises(ValueError, match="Unsupported year"):
        collector.collect_laps(output_path=tmp_path / "raw.parquet", year=year)


def test_normalizes_spaces_and_hyphens_in_circuit_name(fake_fastf1, tmp_path, monkeypatch):
    fake, _ = fake_fastf1
    calls = []
    fake.get_session = lambda *args: calls.append(args) or fake_fastf1[1]
    monkeypatch.setattr(pd.DataFrame, "to_parquet", lambda *args, **kwargs: None)

    collector.collect_laps(
        output_path=tmp_path / "raw.parquet",
        circuit="red-bull-ring",
        year=2023,
    )

    assert calls == [(2023, "Austrian Grand Prix", "Race")]


def test_does_not_mutate_original_session_laps(fake_fastf1, tmp_path, monkeypatch):
    _, session = fake_fastf1
    original = session.laps.copy(deep=True)
    monkeypatch.setattr(pd.DataFrame, "to_parquet", lambda *args, **kwargs: None)

    collector.collect_laps(output_path=tmp_path / "raw.parquet")

    pd.testing.assert_frame_equal(session.laps, original)


def test_output_contains_only_reduced_collector_columns(fake_fastf1, tmp_path, monkeypatch):
    monkeypatch.setattr(pd.DataFrame, "to_parquet", lambda *args, **kwargs: None)

    result = collector.collect_laps(output_path=tmp_path / "raw.parquet")

    assert set(result.columns) == {
        "Driver", "LapNumber", "LapTime", "TyreLife",
        "Compound", "TrackStatus", "PitDuration",
    }
    assert "PitInTime" not in result.columns
    assert "PitOutTime" not in result.columns
