"""Unit tests for weather_telemetry.py.

Uses synthetic timestamps and weather observations; no FastF1 downloads.
Run from the project root:
    pytest -v src/tests/test_weather_telemetry.py
"""

import sys
from pathlib import Path

import pandas as pd
import pytest

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = PROJECT_ROOT / "src"
sys.path.insert(0, str(SRC_DIR if SRC_DIR.exists() else PROJECT_ROOT))

import weather_telemetry as wt  # noqa: E402


def td(minutes=0, seconds=0):
    return pd.Timedelta(minutes=minutes, seconds=seconds)


def make_laps(rows=None):
    """Rows: driver, lap, start, end, duration."""
    if rows is None:
        rows = [
            ("VER", 1, td(0), td(1, 30), td(1, 30)),
            ("HAM", 1, td(0), td(1, 32), td(1, 32)),
            ("VER", 2, td(1, 30), td(3), td(1, 30)),
        ]
    return pd.DataFrame(
        rows,
        columns=["Driver", "LapNumber", "LapStartTime", "Time", "LapTime"],
    )


def make_weather(rows=None):
    """Rows: time, air temp, humidity, rainfall, track temp, wind dir, wind speed."""
    if rows is None:
        rows = [
            (td(0, 45), 20.0, 50.0, 0.0, 30.0, 90, 2.0),
            (td(2, 15), 22.0, 60.0, 1.0, 32.0, 100, 3.0),
        ]
    return pd.DataFrame(
        rows,
        columns=[
            "Time", "AirTemp", "Humidity", "Rainfall",
            "TrackTemp", "WindDirection", "WindSpeed",
        ],
    )


def test_maps_nearest_weather_sample_to_lap_midpoint():
    laps = make_laps([
        ("VER", 1, td(0), td(1, 30), td(1, 30)),  # midpoint 0:45
    ])
    weather = make_weather([
        (td(0, 40), 20.0, 50.0, 0.0, 30.0, 90, 2.0),
        (td(0, 55), 22.0, 60.0, 0.0, 32.0, 100, 3.0),
    ])

    result = wt.build_driver_lap_weather(laps, weather)

    assert len(result) == 1
    assert result.iloc[0]["LapMid"] == td(0, 45)
    assert result.iloc[0]["WeatherTime"] == td(0, 40)
    assert result.iloc[0]["TrackTemp"] == pytest.approx(30.0)


def test_falls_back_to_end_time_minus_lap_time_when_start_missing():
    laps = make_laps([
        ("VER", 1, pd.NaT, td(1, 30), td(1, 30)),
    ])
    weather = make_weather([
        (td(0, 45), 20.0, 50.0, 0.0, 30.0, 90, 2.0),
    ])

    result = wt.build_driver_lap_weather(laps, weather)

    assert len(result) == 1
    assert result.iloc[0]["LapMid"] == td(0, 45)
    assert result.iloc[0]["TrackTemp"] == pytest.approx(30.0)


def test_falls_back_to_end_minus_start_when_lap_time_missing():
    laps = make_laps([
        ("VER", 1, td(0), td(1, 30), pd.NaT),
    ])
    weather = make_weather([
        (td(0, 45), 20.0, 50.0, 0.0, 30.0, 90, 2.0),
    ])

    result = wt.build_driver_lap_weather(laps, weather)

    assert result.iloc[0]["LapMid"] == td(0, 45)
    assert result.iloc[0]["TrackTemp"] == pytest.approx(30.0)


def test_drops_laps_without_usable_midpoint_or_lap_number():
    laps = make_laps([
        ("VER", 1, pd.NaT, pd.NaT, pd.NaT),
        ("HAM", None, td(0), td(1, 30), td(1, 30)),
        ("LEC", 2, td(1, 30), td(3), td(1, 30)),
    ])
    weather = make_weather([
        (td(2, 15), 22.0, 60.0, 0.0, 32.0, 100, 3.0),
    ])

    result = wt.build_driver_lap_weather(laps, weather)

    assert result[["Driver", "LapNumber"]].to_dict("records") == [
        {"Driver": "LEC", "LapNumber": 2}
    ]


def test_unmatched_weather_within_tolerance_remains_nan():
    laps = make_laps([
        ("VER", 1, td(0), td(1, 30), td(1, 30)),
    ])
    weather = make_weather([
        (td(10), 20.0, 50.0, 0.0, 30.0, 90, 2.0),
    ])

    result = wt.build_driver_lap_weather(laps, weather)

    assert len(result) == 1
    assert pd.isna(result.iloc[0]["TrackTemp"])
    assert pd.isna(result.iloc[0]["WeatherTime"])


def test_sorts_result_by_driver_and_lap_number():
    laps = make_laps([
        ("VER", 2, td(1, 30), td(3), td(1, 30)),
        ("HAM", 1, td(0), td(1, 30), td(1, 30)),
        ("VER", 1, td(0), td(1, 30), td(1, 30)),
    ])
    weather = make_weather()

    result = wt.build_driver_lap_weather(laps, weather)

    assert list(zip(result["Driver"], result["LapNumber"])) == [
        ("HAM", 1), ("VER", 1), ("VER", 2)
    ]


def test_does_not_modify_input_frames():
    laps = make_laps()
    weather = make_weather()
    laps_before = laps.copy(deep=True)
    weather_before = weather.copy(deep=True)

    wt.build_driver_lap_weather(laps, weather)

    pd.testing.assert_frame_equal(laps, laps_before)
    pd.testing.assert_frame_equal(weather, weather_before)


def test_aggregate_returns_one_row_for_every_requested_lap():
    merged = pd.DataFrame({
        "LapNumber": [1, 1, 2],
        "Driver": ["VER", "HAM", "VER"],
        "TrackTemp": [30.0, 32.0, 34.0],
        "AirTemp": [20.0, 22.0, 21.0],
        "Humidity": [50.0, 60.0, 55.0],
        "WindSpeed": [2.0, 4.0, 3.0],
        "Rainfall": [0.0, 1.0, 0.0],
    })

    result = wt.aggregate_per_lap(merged, n_laps=3)

    assert result["LapNumber"].tolist() == [1, 2, 3]
    assert len(result) == 3
    assert result.loc[2, "n_drivers"] == 0
    assert pd.isna(result.loc[2, "TrackTemp"])


def test_aggregate_uses_medians_and_any_rain_rule():
    merged = pd.DataFrame({
        "LapNumber": [1, 1, 1, 2],
        "Driver": ["VER", "HAM", "LEC", "VER"],
        "TrackTemp": [30.0, 32.0, 34.0, 36.0],
        "AirTemp": [20.0, 22.0, 24.0, 26.0],
        "Humidity": [50.0, 60.0, 70.0, 80.0],
        "WindSpeed": [2.0, 4.0, 6.0, 8.0],
        "Rainfall": [0.0, 1.0, 0.0, 0.0],
    })

    result = wt.aggregate_per_lap(merged, n_laps=2)

    lap1 = result.loc[result["LapNumber"] == 1].iloc[0]
    assert lap1["TrackTemp"] == pytest.approx(32.0)
    assert lap1["AirTemp"] == pytest.approx(22.0)
    assert lap1["Humidity"] == pytest.approx(60.0)
    assert lap1["WindSpeed"] == pytest.approx(4.0)
    assert bool(lap1["Rainfall"]) is True
    assert lap1["n_drivers"] == 3


def test_aggregate_converts_rainfall_to_boolean():
    merged = pd.DataFrame({
        "LapNumber": [1, 2],
        "Driver": ["VER", "VER"],
        "TrackTemp": [30.0, 31.0],
        "AirTemp": [20.0, 21.0],
        "Humidity": [50.0, 51.0],
        "WindSpeed": [2.0, 2.1],
        "Rainfall": [0.0, 0.2],
    })

    result = wt.aggregate_per_lap(merged, n_laps=2)

    assert result["Rainfall"].tolist() == [False, True]


def test_track_temperature_deviation_is_relative_to_median():
    merged = pd.DataFrame({
        "LapNumber": [1, 2, 3],
        "Driver": ["VER", "VER", "VER"],
        "TrackTemp": [30.0, 32.0, 34.0],
        "AirTemp": [20.0, 20.0, 20.0],
        "Humidity": [50.0, 50.0, 50.0],
        "WindSpeed": [2.0, 2.0, 2.0],
        "Rainfall": [0.0, 0.0, 0.0],
    })

    result = wt.aggregate_per_lap(merged, n_laps=3)

    assert result["dTrackTemp"].tolist() == pytest.approx([-2.0, 0.0, 2.0])


def test_smoothing_adds_centered_rolling_median_column():
    merged = pd.DataFrame({
        "LapNumber": [1, 2, 3, 4, 5],
        "Driver": ["VER"] * 5,
        "TrackTemp": [30.0, 32.0, 100.0, 34.0, 36.0],
        "AirTemp": [20.0] * 5,
        "Humidity": [50.0] * 5,
        "WindSpeed": [2.0] * 5,
        "Rainfall": [0.0] * 5,
    })

    result = wt.aggregate_per_lap(merged, n_laps=5, smooth=3)

    assert "TrackTempSmooth" in result.columns
    assert result.loc[2, "TrackTempSmooth"] == pytest.approx(34.0)


def test_smoothing_disabled_does_not_add_column():
    merged = pd.DataFrame({
        "LapNumber": [1, 2],
        "Driver": ["VER", "VER"],
        "TrackTemp": [30.0, 32.0],
        "AirTemp": [20.0, 20.0],
        "Humidity": [50.0, 50.0],
        "WindSpeed": [2.0, 2.0],
        "Rainfall": [0.0, 0.0],
    })

    result = wt.aggregate_per_lap(merged, n_laps=2, smooth=0)

    assert "TrackTempSmooth" not in result.columns


def test_join_clean_laps_joins_weather_by_driver_and_lap(tmp_path):
    clean = pd.DataFrame({
        "Driver": ["VER", "HAM"],
        "LapNumber": [1, 1],
        "LapTimeSeconds": [90.0, 91.0],
    })
    clean.to_parquet(tmp_path / "clean_laps.parquet", index=False)

    merged = pd.DataFrame({
        "Driver": ["VER", "HAM"],
        "LapNumber": [1, 1],
        "TrackTemp": [30.0, 31.0],
        "AirTemp": [20.0, 21.0],
        "Humidity": [50.0, 55.0],
        "WindSpeed": [2.0, 3.0],
        "Rainfall": [0.0, 1.0],
    })

    output_path = wt.join_clean_laps(tmp_path, merged)

    assert output_path == tmp_path / "clean_laps_weather.parquet"
    joined = pd.read_parquet(output_path)
    assert len(joined) == 2
    assert joined.set_index("Driver")["TrackTemp"].to_dict() == {
        "VER": 30.0, "HAM": 31.0
    }


def test_join_clean_laps_skips_when_clean_file_is_absent(tmp_path):
    merged = pd.DataFrame(columns=[
        "Driver", "LapNumber", "TrackTemp", "AirTemp",
        "Humidity", "WindSpeed", "Rainfall",
    ])

    assert wt.join_clean_laps(tmp_path, merged) is None
    assert not (tmp_path / "clean_laps_weather.parquet").exists()


def test_collect_weather_rejects_unsupported_year_before_loading(tmp_path, monkeypatch):
    def should_not_load(*args, **kwargs):
        raise AssertionError("load_session should not be called for unsupported year")

    monkeypatch.setattr(wt, "load_session", should_not_load)

    with pytest.raises(ValueError, match="Unsupported year"):
        wt.collect_weather(
            circuit="suzuka",
            data_dir=tmp_path,
            cache_path=tmp_path / "cache",
            year=2025,
        )


def test_collect_weather_writes_expected_outputs(tmp_path, monkeypatch):
    class FakeSession:
        weather_data = make_weather()
        laps = make_laps()

    monkeypatch.setattr(wt, "load_session", lambda *args, **kwargs: FakeSession())

    result = wt.collect_weather(
        circuit="suzuka",
        data_dir=tmp_path,
        cache_path=tmp_path / "cache",
        year=2024,
    )

    folder = tmp_path / "suzuka_2024"
    assert (folder / "weather_telemetry.parquet").exists()
    assert (folder / "lap_weather_by_driver.parquet").exists()
    assert (folder / "lap_weather.parquet").exists()
    assert len(result) == wt.CIRCUITS["suzuka"]["n_laps"]
