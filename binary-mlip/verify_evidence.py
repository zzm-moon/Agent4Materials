"""Offline integrity and arithmetic verification; does not assess model accuracy."""

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np


def contained_path(root, relative):
    root = root.resolve()
    target = (root / relative).resolve()
    if not target.is_relative_to(root):
        raise ValueError('Evidence path escapes its root')
    return target


def read_poscar(path):
    lines = path.read_text(encoding='utf-8').splitlines()
    scale = float(lines[1])
    if not np.isfinite(scale) or scale <= 0 or lines[7].strip().lower() != 'cartesian':
        raise ValueError('Expected positive-scale Cartesian POSCAR')
    cell = np.array([[float(value) for value in line.split()] for line in lines[2:5]]) * scale
    symbols = lines[5].split()
    counts = [int(value) for value in lines[6].split()]
    if len(symbols) != len(counts) or len(set(symbols)) != len(symbols) or any(value <= 0 for value in counts):
        raise ValueError('Invalid element counts')
    if any(symbol not in ['Ag', 'Au'] for symbol in symbols):
        raise ValueError('Unexpected element')
    positions = np.array([[float(value) for value in line.split()] for line in lines[8:]]) * scale
    if cell.shape != (3, 3) or positions.shape != (sum(counts), 3):
        raise ValueError('POSCAR shape/count mismatch')
    if not np.isfinite(cell).all() or not np.isfinite(positions).all():
        raise ValueError('Nonfinite POSCAR')
    types = np.concatenate([np.full(count, ['Ag', 'Au'].index(symbol)) for symbol, count in zip(symbols, counts)])
    return cell, positions, types


def verify(root):
    manifest = json.loads((root / 'manifest.json').read_text(encoding='utf-8'))
    checks = []
    def check(name, passed):
        checks.append({'name': name, 'passed': bool(passed)})
    actual_files = {path.relative_to(root).as_posix() for path in root.rglob('*') if path.is_file()
                    and path.name != 'manifest.json' and 'figures' not in path.parts and path.suffix not in ['.html', '.md']}
    check('manifest:exact_inventory', actual_files == set(manifest['files_sha256']))
    for relative, expected in manifest['files_sha256'].items():
        path = contained_path(root, relative)
        check('sha256:' + relative, path.is_file() and hashlib.sha256(path.read_bytes()).hexdigest() == expected)
    run_summaries = json.loads((root / 'run_summary.json').read_text(encoding='utf-8'))
    check('runs:bounded_eight_submissions', len(run_summaries) == 8 == len(list(root.glob('runs/*'))))
    for run in root.glob('runs/*'):
        report = json.loads((run / 'output/result.json').read_text(encoding='utf-8'))
        provenance = json.loads((run / 'provenance.json').read_text(encoding='utf-8'))
        check(run.name + ':unchanged_source_weight', provenance['model_before_sha256'] == provenance['model_after_sha256'])
        check(run.name + ':request_hash', hashlib.sha256((run / 'request.json').read_bytes()).hexdigest() == provenance['request_sha256'])
        check(run.name + ':resource_limits', provenance['cpus'] == 2 and provenance['gpus'] == 0
              and provenance['walltime_limit_seconds'] == 600 and provenance['automatic_retries'] == 0)
        check(run.name + ':summary_matches', provenance in run_summaries)
        check(run.name + ':status_matches', provenance['status'] == report['status'])
        for relative, expected in provenance['source_sha256'].items():
            path = contained_path(run / 'source', relative)
            check(run.name + ':source:' + relative, path.is_file() and hashlib.sha256(path.read_bytes()).hexdigest() == expected)
        if 'binding_definition' not in report or report['status'] != 'completed':
            continue
        threshold = report['force_tolerance_ev_per_angstrom']
        for host in report['results']:
            count = host['perfect_atoms']
            perfect = host['perfect_energy_ev']
            substitution = host['substitution']
            vacancy = host['vacancy']
            prefix = run.name + ':' + host['host']
            check(prefix + ':vacancy_formula', abs(host['vacancy_formation_ev'] - (vacancy['energy_ev'] - (count - 1) * perfect / count)) < 1e-9)
            for state in [substitution, vacancy] + host['pairs']:
                with np.load(run / 'output' / (state['name'] + '.npz'), allow_pickle=False) as structure:
                    types, positions, forces = structure['types'], structure['final_positions'], structure['final_forces']
                    check(prefix + ':' + state['name'] + ':atom_count', len(types) == state['atoms'] == len(positions))
                    check(prefix + ':' + state['name'] + ':element_counts', int(np.sum(types == 0)) == state['Ag_count'] and int(np.sum(types == 1)) == state['Au_count'])
                    maximum_force = float(np.linalg.norm(forces, axis=1).max())
                    check(prefix + ':' + state['name'] + ':residual_force', maximum_force <= threshold and abs(maximum_force - state['fmax_ev_per_angstrom']) < 1e-12)
                    check(prefix + ':' + state['name'] + ':fixed_cell', np.max(abs(structure['cell'] - np.array(host['cell_angstrom']))) < 1e-12)
                    check(prefix + ':' + state['name'] + ':finite', np.isfinite(positions).all() and np.isfinite(forces).all())
                    check(prefix + ':' + state['name'] + ':optimizer', state['optimizer_success'] and state['converged'])
            for pair in host['pairs']:
                expected_binding = (substitution['energy_ev'] - perfect) - (pair['energy_ev'] - vacancy['energy_ev'])
                check(prefix + ':' + pair['label'] + ':binding_formula', abs(expected_binding - pair['binding_ev']) < 1e-9)
                for symbol in ['Ag', 'Au']:
                    perfect_count = count if symbol == host['host'] else 0
                    balance = substitution[symbol + '_count'] + vacancy[symbol + '_count'] - pair[symbol + '_count'] - perfect_count
                    check(prefix + ':' + pair['label'] + ':' + symbol + '_balance', balance == 0)
                check(prefix + ':' + pair['label'] + ':far_reference', abs(pair['preference_over_far_ev'] - (host['pairs'][-1]['energy_ev'] - pair['energy_ev'])) < 1e-9)
        evaluation_count = len((run / 'output/evaluations.jsonl').read_text().splitlines())
        check(run.name + ':evaluation_budget', evaluation_count == report['evaluations'] <= report['max_evaluations'])
    training = [path for path in root.glob('runs/*/output/result.json') if 'E04' in str(path)]
    if training:
        report = json.loads(training[0].read_text())
        records = json.loads((training[0].parent / 'per_sample.json').read_text())
        forces = np.concatenate([np.array(record['force_errors_ev_per_angstrom']).ravel() for record in records])
        energies = np.array([record['energy_error_ev_per_atom'] for record in records])
        stresses = np.concatenate([np.array(record['stress_errors_gpa']).ravel() for record in records])
        check('training:sample_count', len(records) == report['samples'])
        check('training:force_rmse', abs(float(np.sqrt(np.mean(forces ** 2))) - report['force_rmse_ev_per_angstrom']) < 1e-12)
        check('training:energy_rmse', abs(float(np.sqrt(np.mean(energies ** 2))) - report['energy_rmse_ev_per_atom']) < 1e-12)
        check('training:stress_rmse', abs(float(np.sqrt(np.mean(stresses ** 2))) - report['stress_rmse_gpa']) < 1e-12)
    candidate_file = root / 'reference_candidates/candidate_manifest.json'
    check('reference:manifest_exists', candidate_file.is_file())
    if candidate_file.is_file():
        candidates = json.loads(candidate_file.read_text(encoding='utf-8'))
        check('reference:not_executed', candidates['status'] == 'PREPARED_NOT_EXECUTED'
              and not candidates['DFT_submitted'] and not candidates['DFT_completed'])
        check('reference:ten_states', len(candidates['candidates']) == 10)
        check('reference:four_priority_states', sum(item['priority'].startswith('first:') for item in candidates['candidates']) == 4)
        for candidate in candidates['candidates']:
            path = contained_path(root / 'reference_candidates', candidate['file'])
            prefix = 'reference:' + candidate['file']
            check(prefix + ':hash', hashlib.sha256(path.read_bytes()).hexdigest() == candidate['sha256'])
            cell, positions, types = read_poscar(path)
            check(prefix + ':atom_count', len(types) == candidate['atoms'])
            check(prefix + ':no_fabricated_label', candidate['independent_DFT_energy_ev'] is None)
            if 'source_npz' in candidate:
                with np.load(contained_path(root, candidate['source_npz']), allow_pickle=False) as arrays:
                    permutation = np.argsort(arrays['types'], kind='stable')
                    check(prefix + ':species', np.array_equal(types, arrays['types'][permutation]))
                    check(prefix + ':geometry', np.allclose(positions, arrays['final_positions'][permutation], rtol=0, atol=1e-12)
                          and np.allclose(cell, arrays['cell'], rtol=0, atol=1e-12))
            else:
                run = contained_path(root / 'runs', candidate['source_run'])
                host = next(item for item in json.loads((run / 'output/result.json').read_text())['results'] if item['host'] == candidate['host'])
                check(prefix + ':perfect_species', np.all(types == ['Ag', 'Au'].index(candidate['host'])))
                check(prefix + ':perfect_cell', np.allclose(cell, host['cell_angstrom'], rtol=0, atol=1e-12))
                check(prefix + ':perfect_energy_reference', candidate['mlip_predicted_energy_ev'] == host['perfect_energy_ev'])
    failures = [item for item in checks if not item['passed']]
    return {'status': 'PASS' if not failures else 'FAIL', 'passed': len(checks) - len(failures),
            'total': len(checks), 'failed_checks': failures, 'scope': 'File integrity and arithmetic only; not independent accuracy'}


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--root', type=Path, default=Path(__file__).resolve().parents[1] / 'experiments/20261203')
    args = parser.parse_args()
    result = verify(args.root)
    print(json.dumps(result, indent=2))
    raise SystemExit(0 if result['status'] == 'PASS' else 1)
