import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))

from f1lab.experiments.plots import render_plot
from f1lab.experiments.runner import ExperimentRunner
from f1lab.storage import ExperimentStore


def main():
    destination = Path(__file__).resolve().parent
    spec = {
        'name': 'Khang charts - analytical visualization smoke check',
        'scenarios': [{
            'model_mode': 'analytical',
            'model_profile': 'legacy_monza',
            'track_id': 'monza',
            'total_laps': 30,
            'rules': {'min_stint_length': 1, 'max_stops': 2},
        }],
        'solvers': ['daga', 'sga'],
        'optimizer_seeds': list(range(1, 13)),
        'environment_seeds': [42],
        'optimizer': {'population': 20, 'generations': 25},
        'limits': {'max_runs': 30, 'max_evaluations': 100000},
    }
    store = ExperimentStore(destination / 'store')
    result = ExperimentRunner(store, workers=2).run(spec)
    if any(row['status'] != 'completed' for row in result['runs']):
        raise RuntimeError([(row['id'], row['status'], row.get('error')) for row in result['runs']])
    experiment = store.get_experiment(result['id'])
    (destination / 'experiment-id.txt').write_text(result['id'], encoding='utf-8')
    for kind in ('monte_carlo_fan', 'ecdf'):
        for format in ('svg', 'png'):
            payload = render_plot(result['runs'], kind, format, cases=experiment['plan']['cases'])
            (destination / f'{kind}.{format}').write_bytes(payload)
    export = store.export_experiment(result['id'], 'json')
    (destination / 'smoke-experiment.json').write_bytes(export.read_bytes())
    manifest = {
        'purpose': 'Visualization smoke check only; not the full v2 scientific campaign or SC/VSC validation.',
        'experiment_id': result['id'],
        'completed_runs': len(result['runs']),
        'spec': spec,
        'files': {
            path.name: hashlib.sha256(path.read_bytes()).hexdigest()
            for path in destination.iterdir()
            if path.suffix in ('.svg', '.png', '.json') and path.name != 'manifest.json'
        },
    }
    (destination / 'manifest.json').write_text(json.dumps(manifest, indent=2), encoding='utf-8')
    print(json.dumps({'experiment_id': result['id'], 'runs': len(result['runs']), 'files': list(manifest['files'])}))


if __name__ == '__main__':
    main()
