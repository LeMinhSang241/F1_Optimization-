import io
import xml.etree.ElementTree as ET
from copy import deepcopy
from unittest.mock import patch

import numpy as np
import pytest

pytest.importorskip('matplotlib')

from matplotlib.figure import Figure
Image = pytest.importorskip('PIL.Image')

from f1lab.experiments.plots import (
    KINDS,
    _compact_labels,
    _fan_summary,
    _monte_carlo_points,
    render_plot,
)


def run(run_id, values=None, **changes):
    return {
        'id': run_id,
        'status': 'completed',
        'cohort_id': 'cohort-a',
        'treatment_id': 'daga-baseline',
        'solver': 'daga',
        'pace': 'balanced',
        'racing_line': 'center',
        'race_time_s': 190,
        'violations': [],
        'history': {'best_so_far': values if values is not None else [120, 110, 100]},
        'lap_records': [{'lap': 1, 'lap_time_s': 90}, {'lap': 2, 'lap_time_s': 100}],
        **changes,
    }


def capture_plot(rows, kind, cases=None):
    figures = []

    def capture(figure, *args, **kwargs):
        figures.append(figure)

    with patch.object(Figure, 'savefig', capture):
        render_plot(rows, kind, cases=cases)
    return figures[0]


def test_fan_percentiles_use_available_samples_without_extending_short_histories():
    summary = _fan_summary([[(0, 100), (1, 90), (2, 80)], [(0, 120)], [(0, 110), (1, 100)]])
    assert [point[:2] for point in summary] == [(0, 3), (1, 2), (2, 1)]
    np.testing.assert_allclose(summary[0][2], [101, 105, 110, 115, 119])
    np.testing.assert_allclose(summary[1][2], [90.5, 92.5, 95, 97.5, 99.5])
    assert _fan_summary([]) == []


def test_series_extraction_matches_frontend_and_rejects_nonfinite_or_boolean_values():
    row = run('one', [100, None, float('nan'), True, 80])
    assert _monte_carlo_points(row, 'convergence') == [(0, 100), (4, 80)]
    row['history'] = {'best_so_far': None, 'best_time': [100, 90]}
    assert _monte_carlo_points(row, 'convergence') == [(0, 100), (1, 90)]
    row['history'] = {'best_so_far': [], 'best_time': [100]}
    assert _monte_carlo_points(row, 'convergence') == []
    row['history'] = None
    assert _monte_carlo_points(row, 'convergence') == []
    row['lap_records'] = [
        {'lap': 3, 'running_time': 80, 'pit_loss': 20, 'traffic_loss': 2},
        {'lap': 1, 'lap_time_s': 90, 'time_s': 90},
        {'lap': 2, 'time_s': 180},
        None,
    ]
    assert _monte_carlo_points(row, 'lap') == [(1, 90), (3, 102)]


def test_fan_retains_all_runs_and_separates_cohorts_and_treatments():
    rows = [run(str(index), [100 + index, 90 + index]) for index in range(60)]
    rows += [run('other-config', treatment_id='other-config'), run('other-cohort', cohort_id='cohort-b')]
    figure = capture_plot(rows, 'monte_carlo_fan')
    assert len(figure.axes) == 4
    first = figure.axes[0]
    assert len(first.lines) == 63
    assert len(first.collections) == 4
    medians = [line for line in first.lines if not line.get_label().startswith('_')]
    assert len(medians) == 2
    np.testing.assert_allclose(medians[0].get_ydata(), [129.5, 119.5])
    assert 'n=60/60' in medians[0].get_label()


def test_failures_and_missing_measurements_do_not_enter_bands_or_ecdf():
    good = run('good', [100, 90])
    rows = [good, run('failed', [500], status='failed'), run('invalid', [500], violations=['bad'])]
    rows += [run('missing', [], lap_records=[])]
    cases = [*deepcopy(rows), run('not-executed')]
    figure = capture_plot(rows, 'monte_carlo_fan', cases)
    assert len(figure.axes[0].lines) == 2
    assert 'n=1/5' in figure.axes[0].lines[-1].get_label()
    np.testing.assert_allclose(figure.axes[0].lines[-1].get_ydata(), [100, 90])
    assert len(figure.axes[1].lines) == 2


def test_ecdf_ties_have_correct_jumps_and_one_outcome_per_run():
    rows = [run('one', [100, 90]), run('two', [110, 90]), run('three', [120, 100])]
    figure = capture_plot(rows, 'ecdf')
    objective = figure.axes[0].lines[0]
    np.testing.assert_allclose(objective.get_ydata(), [0, 2 / 3, 1, 1])
    assert objective.get_drawstyle() == 'steps-post'
    np.testing.assert_allclose([line.get_xdata()[0] for line in figure.axes[0].lines[1:]], [90, 90, 99])
    laps = figure.axes[1].lines[0]
    np.testing.assert_allclose(laps.get_ydata(), [0, 1, 1])
    np.testing.assert_allclose([line.get_xdata()[0] for line in figure.axes[1].lines[1:]], [95, 95, 95])


@pytest.mark.parametrize('kind', ['monte_carlo_fan', 'ecdf'])
def test_exports_are_valid_vector_svg_and_300_dpi_png(kind):
    assert kind in KINDS
    rows = [run('one'), run('two', [130, 115, 105])]
    original = deepcopy(rows)
    svg = render_plot(rows, kind, 'svg')
    root = ET.fromstring(svg)
    assert root.tag == '{http://www.w3.org/2000/svg}svg'
    assert not root.findall('.//{http://www.w3.org/2000/svg}image')
    png = render_plot(rows, kind, 'png')
    with Image.open(io.BytesIO(png)) as image:
        assert image.size == (3300, 2220)
        assert image.info['dpi'][0] == pytest.approx(300, abs=.1)
    assert rows == original


@pytest.mark.parametrize('kind', ['monte_carlo_fan', 'ecdf'])
def test_empty_missing_and_singleton_series_render_without_nan_coordinates(kind):
    for rows in ([], [run('missing', [], lap_records=[])], [run('single', [100], lap_records=[{'lap_time': 90}])]):
        svg = render_plot(rows, kind, 'svg')
        ET.fromstring(svg)
        assert b'NaN' not in svg
        assert b'Infinity' not in svg


def test_compact_labels_ecdf_linestyles_and_non_overlapping_footnote():
    labels = _compact_labels([
        {'solver': 'daga_v2', 'treatment_id': 't1', 'treatment': {'optimizer': {'init_prior': 'uniform'}}},
        {'solver': 'daga_v2', 'treatment_id': 't2', 'treatment': {'optimizer': {'init_prior': 'capacity_aware'}}},
    ])
    assert labels == ['DAGA_V2 (uniform)', 'DAGA_V2 (capacity_aware)']

    rows = [
        run('u1', [100, 90], solver='daga_v2', treatment_id='t-u', optimizer={'variant': 'v2', 'init_prior': 'uniform'}),
        run('c1', [100, 90], solver='daga_v2', treatment_id='t-c', optimizer={'variant': 'v2', 'init_prior': 'capacity_aware'}),
    ]
    fan_fig = capture_plot(rows, 'monte_carlo_fan')
    assert fan_fig.axes[0].texts[-1].get_va() == 'top'
    ecdf_fig = capture_plot(rows, 'ecdf')
    step_styles = [
        line.get_linestyle()
        for line in ecdf_fig.axes[0].lines
        if not line.get_label().startswith('_')
    ]
    assert len(step_styles) == 2
    assert step_styles[0] != step_styles[1]
