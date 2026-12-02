"""Export existing predicted structures for future independent labels; no DFT run."""

import argparse
import hashlib
import json
from pathlib import Path


def prepare(root):
    run = next(path for path in (root / 'runs').iterdir() if 'E05_' in path.name)
    result = json.loads((run / 'output/result.json').read_text(encoding='utf-8'))
    if result['status'] != 'completed':
        raise ValueError('Reference candidates require a completed calculation')
    destination = root / 'reference_candidates'
    destination.mkdir(exist_ok=True)
    candidates = []
    for host in result['results']:
        for state in [host['substitution'], host['vacancy']] + [host['pairs'][0], host['pairs'][-1]]:
            source = run / 'output' / (state['name'] + '.vasp')
            target = destination / source.name
            target.write_bytes(source.read_bytes())
            candidates.append({'file': target.name, 'sha256': hashlib.sha256(target.read_bytes()).hexdigest(),
                'host': host['host'], 'atoms': state['atoms'], 'source_run': run.name,
                'source_npz': 'runs/' + run.name + '/output/' + state['name'] + '.npz',
                'mlip_predicted_energy_ev': state['energy_ev'], 'independent_DFT_energy_ev': None,
                'priority': 'first: near/far contrast' if state in [host['pairs'][0], host['pairs'][-1]] else 'optional: absolute binding reference'})
        lattice = host['lattice_angstrom']
        repeats = 3
        basis = [(0, 0, 0), (0, .5, .5), (.5, 0, .5), (.5, .5, 0)]
        positions = [tuple((offset + component) * lattice for offset, component in zip((axis_x, axis_y, axis_z), point))
                     for axis_x in range(repeats) for axis_y in range(repeats) for axis_z in range(repeats) for point in basis]
        cell = host['cell_angstrom']
        lines = ['Ag-Au MLIP perfect reference; not DFT validated', '1.0']
        lines.extend(' '.join('%.16g' % component for component in row) for row in cell)
        lines += [host['host'], str(len(positions)), 'Cartesian']
        lines.extend(' '.join('%.16g' % component for component in row) for row in positions)
        target = destination / (host['host'] + '_host_perfect.vasp')
        target.write_text('\n'.join(lines) + '\n', encoding='utf-8')
        candidates.append({'file': target.name, 'sha256': hashlib.sha256(target.read_bytes()).hexdigest(),
            'host': host['host'], 'atoms': len(positions), 'source_run': run.name,
            'mlip_predicted_energy_ev': host['perfect_energy_ev'], 'independent_DFT_energy_ev': None,
            'priority': 'optional: absolute binding reference'})
    manifest = {'status': 'PREPARED_NOT_EXECUTED', 'DFT_submitted': False, 'DFT_completed': False,
        'primary_question': 'Does a separately computed near/far energy difference confirm or reverse the predicted sign?',
        'primary_single_points': 4, 'optional_full_reference_states_total': 10,
        'selection_bias': 'Targeted audit selected after MLIP prediction, not a random population-wide test',
        'geometry': 'MLIP-relaxed 107-atom defective cells and 108-atom references; fixed-cell single points first',
        'caution': 'DFT single points on these geometries are not DFT-relaxed formation or binding energies',
        'pending': ['reference code and pseudopotential license', 'PBE versus PBE-D3 and exact damping variant',
                    'consistent pseudopotential/version/relativistic settings', 'cutoff and k-mesh convergence',
                    'new runtime/resource authorization before any reference calculation'],
        'proposed_numerical_target_not_achieved': 'Near/far energy difference stable within 2 meV under reference cutoff and k-mesh refinement',
        'candidates': candidates}
    (destination / 'candidate_manifest.json').write_text(json.dumps(manifest, indent=2), encoding='utf-8')
    print('Prepared 4 priority structures plus 6 optional references; no DFT submitted')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--root', type=Path, default=Path(__file__).resolve().parents[1] / 'experiments/20261203')
    args = parser.parse_args()
    prepare(args.root)
