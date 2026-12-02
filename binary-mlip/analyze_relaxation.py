"""Attribute binding-energy changes to relaxation within the same potential."""

import argparse
import json
from pathlib import Path


def analyze(root):
    rows = []
    for run in sorted((root / 'runs').iterdir()):
        report = json.loads((run / 'output/result.json').read_text(encoding='utf-8'))
        if 'binding_definition' not in report or report['status'] != 'completed' or report['perturbation_angstrom']:
            continue
        for host in report['results']:
            substitution = host['substitution']
            vacancy = host['vacancy']
            substitution_gain = substitution['initial_energy_ev'] - substitution['energy_ev']
            vacancy_gain = vacancy['initial_energy_ev'] - vacancy['energy_ev']
            for pair in host['pairs']:
                pair_gain = pair['initial_energy_ev'] - pair['energy_ev']
                correction = pair_gain - substitution_gain - vacancy_gain
                observed = pair['binding_ev'] - pair['unrelaxed_binding_ev']
                if abs(correction - observed) > 1e-9:
                    raise ValueError('Relaxation-energy accounting mismatch')
                rows.append({'run': run.name, 'host': host['host'], 'solute': host['solute'],
                             'perfect_atoms': host['perfect_atoms'], 'shell': pair['label'],
                             'unrelaxed_binding_ev': pair['unrelaxed_binding_ev'], 'relaxed_binding_ev': pair['binding_ev'],
                             'substitution_relaxation_gain_ev': substitution_gain,
                             'vacancy_relaxation_gain_ev': vacancy_gain, 'pair_relaxation_gain_ev': pair_gain,
                             'binding_relaxation_correction_ev': correction,
                             'pair_max_displacement_angstrom': pair['max_displacement_angstrom']})
    result = {'scope': 'Offline algebra using completed single-potential runs; no new model or DFT evaluations',
              'definition': 'R(X)=E_ideal(X)-E_relaxed(X); binding correction=R(SV)-R(S)-R(V)',
              'boundary': 'Not a unique chemical/elastic decomposition, not an experimentally verified mechanism',
              'rows': rows}
    (root / 'relaxation_analysis.json').write_text(json.dumps(result, indent=2, allow_nan=False), encoding='utf-8')
    print('Verified relaxation accounting for', len(rows), 'solute-vacancy pairs')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--root', type=Path, default=Path(__file__).resolve().parents[1] / 'experiments/20261203')
    analyze(parser.parse_args().root)
