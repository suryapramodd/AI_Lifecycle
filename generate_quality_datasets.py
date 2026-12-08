"""Generate illustrative labeled WATER and SOIL CSV files for the quality module.

Run from project directory: python generate_quality_datasets.py
These are SYNTHETIC examples, not real measurements or regulatory classifications.
"""
from pathlib import Path
import argparse
import numpy as np
import pandas as pd

FEATURES = {
    'water': ['ph', 'turbidity', 'dissolved_oxygen', 'tds', 'temperature', 'conductivity'],
    'soil': ['ph', 'nitrogen', 'phosphorus', 'potassium', 'moisture', 'temperature'],
}
CENTERS = {
    'water': [(7.1, 1, 7.8, 180, 24, 320), (6.4, 5, 5.5, 500, 26, 850), (5.3, 15, 2.5, 1200, 29, 1800)],
    'soil': [(6.8, 65, 35, 170, 35, 25), (6.1, 35, 18, 95, 22, 28), (5.0, 12, 5, 35, 9, 33)],
}
SDS = {
    'water': [0.25, 1, 0.5, 35, 2, 65],
    'soil': [0.25, 6, 4, 16, 3, 2],
}
LABELS = ['GOOD', 'MODERATE', 'POOR']
# Classes overlap on purpose: spread is multiplied by SPREAD and LABEL_NOISE of the labels are
# borderline/mislabelled, like real field data. Without this every model scores exactly 1.00.
SPREAD = {'water': 3.4, 'soil': 2.6}
LABEL_NOISE = 0.04


def generate(kind, count, seed, drift):
    rng = np.random.default_rng(seed)
    classes = np.tile(np.arange(3), (count + 2) // 3)[:count]
    rng.shuffle(classes)
    means = np.array(CENTERS[kind], dtype=float)[classes]
    sds = np.array(SDS[kind], dtype=float)
    values = means + rng.normal(size=(count, 6)) * sds * SPREAD[kind]
    if drift in ('mild', 'strong'):                    # same definition as quality._drifted: shift 2 features by k * std
        k = 0.6 if drift == 'mild' else 1.4
        for j in (1, 4):
            values[:, j] = values[:, j] + k * values[:, j].std()
    values[:, 0] = np.clip(values[:, 0], 0, 14)
    values[:, 1:] = np.maximum(values[:, 1:], 0)
    if kind == 'soil':
        values[:, 4] = np.clip(values[:, 4], 0, 100)
    result = pd.DataFrame(values, columns=FEATURES[kind]).round(3)
    labels = classes.copy()
    flip = rng.random(count) < LABEL_NOISE            # neighbouring-class mislabels (GOOD<->MODERATE<->POOR)
    step = rng.choice([-1, 1], size=count)
    labels[flip] = np.clip(labels[flip] + step[flip], 0, 2)
    result['quality'] = [LABELS[i] for i in labels]
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--rows', type=int, default=600, help='Rows per dataset, default 600')
    parser.add_argument('--output', default='data/quality', help='Output directory')
    args = parser.parse_args()
    if args.rows < 30:
        parser.error('--rows must be at least 30')
    folder = Path(args.output)
    folder.mkdir(parents=True, exist_ok=True)
    for kind in FEATURES:
        for version, drift in [('baseline', 'none'), ('mild_drift', 'mild'), ('strong_drift', 'strong')]:
            seed = 2026 + (0 if kind == 'water' else 100) + ['baseline','mild_drift','strong_drift'].index(version)
            dest = folder / f'{kind}_{version}.csv'
            generate(kind, args.rows, seed, drift).to_csv(dest, index=False)
            print(f'Created {dest} ({args.rows} synthetic labeled rows)')
    print('Upload baseline files first; use drift files for monitoring experiments.')
    print('WARNING: Synthetic labels are illustrative, not validated environmental standards.')


if __name__ == '__main__':
    main()
