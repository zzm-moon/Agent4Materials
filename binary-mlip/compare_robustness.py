"""Compare already-executed E06/E08 outputs without running a potential."""

import argparse
import json
from pathlib import Path

import numpy as np


def compare(root):
    paths = {label: next((root / 'runs').glob('*_' + label + '_*')) for label in ['E06', 'E08']}
    reports = {label: json.loads((path / 'output/result.json').read_text(encoding='utf-8'))
               for label, path in paths.items()}
    if any(report['status'] != 'completed' for report in reports.values()):
        raise ValueError('Both runs must have completed')
    if reports['E06']['model_sha256'] != reports['E08']['model_sha256']:
        raise ValueError('Model changed between runs')
    baseline = {host['host']: host for host in reports['E06']['results']}
    checks = []
    pair_changes = []
    for perturbed in reports['E08']['results']:
        original = baseline[perturbed['host']]
        if original['cell_angstrom'] != perturbed['cell_angstrom']:
            raise ValueError('Comparison requires the same fixed cell')
        original_states = {state['name']: state for state in
                           [original['substitution'], original['vacancy']] + original['pairs']}
        for state in [perturbed['substitution'], perturbed['vacancy']] + perturbed['pairs']:
            previous = original_states[state['name']]
            with np.load(paths['E06'] / 'output' / (state['name'] + '.npz'), allow_pickle=False) as old_arrays:
                with np.load(paths['E08'] / 'output' / (state['name'] + '.npz'), allow_pickle=False) as new_arrays:
                    if not np.array_equal(old_arrays['types'], new_arrays['types']):
                        raise ValueError('Atom identity or ordering changed')
                    cell = new_arrays['cell']
                    displacement = (new_arrays['final_positions'] - old_arrays['final_positions']) @ np.linalg.inv(cell)
                    displacement -= np.rint(displacement)
                    displacement = displacement @ cell
                    translation = np.mean(displacement, axis=0)
                    aligned = displacement - translation
                    rms_displacement = float(np.sqrt(np.mean(np.sum(aligned ** 2, axis=1))))
            row = {'host': perturbed['host'], 'state': state['name'],
                   'energy_change_ev': state['energy_ev'] - previous['energy_ev'],
                   'perturbed_max_force_ev_per_angstrom': state['fmax_ev_per_angstrom'],
                   'mean_translation_angstrom': translation.tolist(),
                   'translation_aligned_rms_displacement_angstrom': rms_displacement}
            if 'binding_ev' in state:
                row['binding_change_ev'] = state['binding_ev'] - previous['binding_ev']
                row['preference_over_far_change_ev'] = state['preference_over_far_ev'] - previous['preference_over_far_ev']
                row['sign_preserved'] = bool(np.sign(state['binding_ev']) == np.sign(previous['binding_ev']))
                pair_changes.append(row['binding_change_ev'])
            checks.append(row)
    result = {'scope': 'One joint initial-perturbation and tighter-force check; not independent accuracy or global-minimum proof',
              'baseline_run': paths['E06'].name, 'perturbed_run': paths['E08'].name,
              'changed_controls': {'force_tolerance_ev_per_angstrom': [reports[label]['force_tolerance_ev_per_angstrom'] for label in ['E06', 'E08']],
                                   'perturbation_angstrom': [reports[label]['perturbation_angstrom'] for label in ['E06', 'E08']]},
              'max_abs_binding_change_ev': max(abs(value) for value in pair_changes),
              'max_abs_energy_change_ev': max(abs(row['energy_change_ev']) for row in checks),
              'max_residual_force_ev_per_angstrom': max(row['perturbed_max_force_ev_per_angstrom'] for row in checks),
              'max_translation_aligned_rms_displacement_angstrom': max(row['translation_aligned_rms_displacement_angstrom'] for row in checks),
              'states': checks}
    (root / 'robustness_comparison.json').write_text(json.dumps(result, indent=2, allow_nan=False), encoding='utf-8')
    print(json.dumps({key: value for key, value in result.items() if key != 'states'}, indent=2))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--root', type=Path, default=Path(__file__).resolve().parents[1] / 'experiments/20261203')
    compare(parser.parse_args().root)
