"""Unit tests for ground_truth.extract_ground_truth.

All session data is synthetic; these tests do not download data from FastF1.
Run from the project root with:
    pytest -v src/data/tests/test_ground_truth.py
"""

import sys
from pathlib import Path
from types import SimpleNamespace

import pandas as pd
import pytest

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = PROJECT_ROOT / "src"
DATA_DIR = SRC_DIR / "data"
IMPORT_DIR = DATA_DIR if DATA_DIR.exists() else PROJECT_ROOT
sys.path.insert(0, str(IMPORT_DIR))

# The production script only needs FastF1 when loading a real session. Provide
# a minimal import stub when FastF1 is not installed in the test environment.
try:
    import fastf1  # noqa: F401
except ModuleNotFoundError:
    sys.modules["fastf1"] = SimpleNamespace()

import ground_truth as gt  # noqa: E402


class FakeCache:
    enabled_path = None

    @classmethod
    def enable_cache(cls, path):
        cls.enabled_path = path


class FakeSession:
    def __init__(self, results, laps):
        self.results = results
        self.laps = laps
        self.load_args = None

    def load(self, **kwargs):
        self.load_args = kwargs


def make_results(rows=None):
    if rows is None:
        rows = [
            ("LEC", 3),
            ("VER", 1),
            ("HAM", 2),
            ("NOR", 4),
        ]
    return pd.DataFrame(rows, columns=["Abbreviation", "Position"])


def make_laps(rows=None):
    if rows is None:
        rows = [
            # VER: two stints; stint order should be ascending.
            ("VER", 1, 1, "MEDIUM"),
            ("VER", 2, 1, "MEDIUM"),
            ("VER", 3, 2, "HARD"),
            ("VER", 4, 2, "HARD"),
            # HAM: a single stint.
            ("HAM", 1, 1, "SOFT"),
            ("HAM", 2, 1, "SOFT"),
            # LEC: non-consecutive lap numbers in one stint.
            ("LEC", 1, 1, "MEDIUM"),
            ("LEC", 3, 1, "MEDIUM"),
            # NOR is P4 and should not appear.
            ("NOR", 1, 1, "SOFT"),
        ]
    return pd.DataFrame(
        rows,
        columns=["Driver", "LapNumber", "Stint", "Compound"],
    )


@pytest.fixture
def fake_fastf1(monkeypatch):
    FakeCache.enabled_path = None
    monkeypatch.setattr(gt, "fastf1", SimpleNamespace(Cache=FakeCache), raising=False)
    return FakeCache


def test_extracts_top_three_in_finishing_order_and_builds_stints(fake_fastf1, tmp_path, monkeypatch):
    session = FakeSession(make_results(), make_laps())
    calls = []

    def fake_get_session(year, event, session_name):
        calls.append((year, event, session_name))
        return session

    monkeypatch.setattr(gt.fastf1, "get_session", fake_get_session, raising=False)

    result = gt.extract_ground_truth(" Monza ", 2024, tmp_path / "cache")

    assert calls == [(2024, "Italian Grand Prix", "Race")]
    assert fake_fastf1.enabled_path == str(tmp_path / "cache")
    assert session.load_args == {
        "laps": True, "telemetry": False, "weather": False, "messages": False
    }
    assert result["year"] == 2024
    assert result["event"] == "Italian Grand Prix"
    assert result["session"] == "Race"
    assert result["source"] == "FastF1"
    assert list(result["drivers"]) == ["VER", "HAM", "LEC"]
    assert "NOR" not in result["drivers"]

    assert result["drivers"]["VER"] == {
        "position": 1,
        "abbreviation": "VER",
        "stints": [
            {"stint": 1, "compound": "MEDIUM", "lap_start": 1, "lap_end": 2, "lap_count": 2},
            {"stint": 2, "compound": "HARD", "lap_start": 3, "lap_end": 4, "lap_count": 2},
        ],
    }
    assert result["drivers"]["HAM"]["position"] == 2
    assert result["drivers"]["LEC"]["stints"][0]["lap_count"] == 2


def test_normalizes_circuit_name(fake_fastf1, tmp_path, monkeypatch):
    session = FakeSession(make_results(), make_laps())
    monkeypatch.setattr(gt.fastf1, "get_session", lambda *args: session, raising=False)

    result = gt.extract_ground_truth(" MONZA ", 2023, tmp_path)

    assert result["event"] == "Italian Grand Prix"


@pytest.mark.parametrize("circuit", ["", "spa", "Monaco", "red bull ring!"])
def test_rejects_unsupported_circuit(circuit, tmp_path):
    with pytest.raises(ValueError, match="Unsupported circuit"):
        gt.extract_ground_truth(circuit, 2024, tmp_path)


@pytest.mark.parametrize("year", [2022, 2025, 0])
def test_rejects_unsupported_year(year, tmp_path):
    with pytest.raises(ValueError, match="Unsupported year"):
        gt.extract_ground_truth("monza", year, tmp_path)


def test_ignores_unclassified_results_and_takes_only_three(fake_fastf1, tmp_path, monkeypatch):
    results = make_results([
        ("VER", 1), ("HAM", 2), ("LEC", 3), ("NOR", 4),
        ("PIA", None), ("ALO", None),
    ])
    session = FakeSession(results, make_laps())
    monkeypatch.setattr(gt.fastf1, "get_session", lambda *args: session, raising=False)

    result = gt.extract_ground_truth("monza", 2024, tmp_path)

    assert list(result["drivers"]) == ["VER", "HAM", "LEC"]


def test_drops_lap_rows_missing_required_stint_fields(fake_fastf1, tmp_path, monkeypatch):
    laps = make_laps([
        ("VER", 1, 1, "MEDIUM"),
        ("VER", None, 1, "MEDIUM"),
        ("VER", 2, None, "HARD"),
        ("VER", 3, 2, None),
        ("VER", 4, 2, "HARD"),
    ])
    session = FakeSession(make_results([("VER", 1), ("HAM", 2), ("LEC", 3)]), laps)
    monkeypatch.setattr(gt.fastf1, "get_session", lambda *args: session, raising=False)

    result = gt.extract_ground_truth("monza", 2024, tmp_path)

    assert result["drivers"]["VER"]["stints"] == [
        {"stint": 1, "compound": "MEDIUM", "lap_start": 1, "lap_end": 1, "lap_count": 1},
        {"stint": 2, "compound": "HARD", "lap_start": 4, "lap_end": 4, "lap_count": 1},
    ]


def test_omits_top_three_driver_with_no_valid_stint_rows(fake_fastf1, tmp_path, monkeypatch):
    results = make_results([("VER", 1), ("HAM", 2), ("LEC", 3)])
    laps = make_laps([("VER", 1, 1, "MEDIUM")])
    session = FakeSession(results, laps)
    monkeypatch.setattr(gt.fastf1, "get_session", lambda *args: session, raising=False)

    result = gt.extract_ground_truth("monza", 2024, tmp_path)

    assert list(result["drivers"]) == ["VER"]
    assert "HAM" not in result["drivers"]
    assert "LEC" not in result["drivers"]


def test_uses_most_common_compound_for_stint(fake_fastf1, tmp_path, monkeypatch):
    laps = make_laps([
        ("VER", 1, 1, "MEDIUM"),
        ("VER", 2, 1, "HARD"),
        ("VER", 3, 1, "MEDIUM"),
    ])
    session = FakeSession(make_results([("VER", 1)]), laps)
    monkeypatch.setattr(gt.fastf1, "get_session", lambda *args: session, raising=False)

    result = gt.extract_ground_truth("monza", 2024, tmp_path)

    assert result["drivers"]["VER"]["stints"][0]["compound"] == "MEDIUM"


def test_creates_cache_directory_before_enabling_cache(fake_fastf1, tmp_path, monkeypatch):
    cache_dir = tmp_path / "nested" / "cache"
    session = FakeSession(make_results(), make_laps())
    monkeypatch.setattr(gt.fastf1, "get_session", lambda *args: session, raising=False)

    gt.extract_ground_truth("monza", 2024, cache_dir)

    assert cache_dir.is_dir()
    assert fake_fastf1.enabled_path == str(cache_dir)
