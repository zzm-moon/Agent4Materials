"""Fixed-cell dilute solute-vacancy binding predictions, never DFT labels."""

import argparse
import json
import signal
import time
import traceback
from pathlib import Path

import numpy as np
from scipy.optimize import minimize

from binary_core import Calculator, ELEMENTS, binding_energy, digest, fcc, save, solute_sites


def write_poscar(path, positions, cell, types):
    lines = ['Ag-Au MLIP prediction; fixed cell', '1.0']
    lines.extend(' '.join('%.16g' % item for item in row) for row in cell)
    present = [index for index in range(2) if np.any(types == index)]
    lines += [' '.join(ELEMENTS[index] for index in present),
              ' '.join(str(np.sum(types == index)) for index in present), 'Cartesian']
    for index in present:
        lines.extend(' '.join('%.16g' % item for item in row) for row in positions[types == index])
    path.write_text('\n'.join(lines) + '\n', encoding='utf-8')


def relax_state(calculator, positions, cell, types, name, tolerance, output, perturbation, seed):
    original = positions.copy()
    initial = calculator.evaluate(positions, cell, types, name + '_ideal')
    if perturbation:
        positions = positions + np.random.default_rng(seed).normal(0, perturbation, positions.shape)
    def objective(flat):
        value = calculator.evaluate(flat.reshape(-1, 3), cell, types, name + '_relax')
        return value['energy_ev'], -value['forces'].ravel()
    optimization = minimize(objective, positions.ravel(), jac=True, method='L-BFGS-B',
                            options={'gtol': tolerance / 5, 'ftol': 1e-15, 'maxiter': 200, 'maxls': 30, 'maxcor': 12})
    final = optimization.x.reshape(-1, 3)
    value = calculator.evaluate(final, cell, types, name + '_final')
    displacement = (final - original) @ np.linalg.inv(cell)
    displacement -= np.rint(displacement)
    max_displacement = float(np.linalg.norm(displacement @ cell, axis=1).max())
    pair_fractional = (final[:, None, :] - final[None, :, :]) @ np.linalg.inv(cell)
    pair_fractional -= np.rint(pair_fractional)
    pair_distance = np.linalg.norm(pair_fractional @ cell, axis=2)
    np.fill_diagonal(pair_distance, np.inf)
    minimum_distance = float(pair_distance.min())
    record = {'name': name, 'atoms': len(types), 'Ag_count': int(np.sum(types == 0)), 'Au_count': int(np.sum(types == 1)),
              'initial_energy_ev': initial['energy_ev'], 'energy_ev': value['energy_ev'],
              'fmax_ev_per_angstrom': value['fmax_ev_per_angstrom'], 'pressure_gpa': value['pressure_gpa'],
              'iterations': int(optimization.nit), 'optimizer_success': bool(optimization.success),
              'optimizer_message': str(optimization.message), 'max_displacement_angstrom': max_displacement,
              'minimum_distance_angstrom': minimum_distance,
              'converged': bool(optimization.success and value['fmax_ev_per_angstrom'] <= tolerance
                                and value['energy_ev'] <= initial['energy_ev'] + 1e-8
                                and max_displacement <= 1.0 and minimum_distance >= 1.6)}
    save(output / (name + '.json'), record)
    np.savez(output / (name + '.npz'), initial_positions=original, final_positions=final, cell=cell,
             types=types, final_forces=value['forces'], final_virial=value['virial_ev'])
    write_poscar(output / (name + '.vasp'), final, cell, types)
    print(name, 'fmax', record['fmax_ev_per_angstrom'], 'converged', record['converged'], flush=True)
    if not record['converged']:
        raise ValueError('Unconverged state or changed defect basin: ' + name)
    return record


def run(args, report):
    if digest(args.endpoints) != args.endpoints_sha256:
        raise ValueError('Endpoint input hash mismatch')
    endpoints = json.loads(args.endpoints.read_text(encoding='utf-8'))
    calculator = Calculator(args.model, args.model_sha256, args.output, 1800)
    results = []
    try:
        for host in args.hosts:
            host_index = ELEMENTS.index(host)
            solute_index = 1 - host_index
            lattice = endpoints[host]['lattice_angstrom'] * (1 + args.strain)
            positions, cell = fcc(lattice, args.repeats)
            count = len(positions)
            types = np.full(count, host_index, dtype=int)
            prefix = host + '_host'
            perfect = calculator.evaluate(positions, cell, types, prefix + '_perfect')
            if perfect['fmax_ev_per_angstrom'] > args.force_tolerance:
                raise ValueError('Perfect lattice has nonzero forces')
            substitution_types = types.copy()
            substitution_types[1] = solute_index
            substitution = relax_state(calculator, positions, cell, substitution_types, prefix + '_substitution',
                                       args.force_tolerance, args.output, args.perturbation, 101)
            vacancy = relax_state(calculator, positions[1:], cell, types[1:], prefix + '_vacancy',
                                  args.force_tolerance, args.output, args.perturbation, 102)
            item = {'host': host, 'solute': ELEMENTS[solute_index], 'perfect_atoms': count,
                    'lattice_angstrom': lattice, 'cell_angstrom': cell, 'isotropic_linear_strain': args.strain,
                    'perfect_energy_ev': perfect['energy_ev'], 'perfect_pressure_gpa': perfect['pressure_gpa'],
                    'substitution': substitution, 'vacancy': vacancy,
                    'vacancy_formation_ev': vacancy['energy_ev'] - (count - 1) / count * perfect['energy_ev'], 'pairs': []}
            for site in solute_sites(positions, cell):
                pair_types = types.copy()
                pair_types[site['site_index']] = solute_index
                pair = relax_state(calculator, positions[1:], cell, pair_types[1:], prefix + '_' + site['label'],
                                   args.force_tolerance, args.output, args.perturbation, 200 + site['shell'])
                pair.update(site)
                pair['binding_ev'] = binding_energy(perfect['energy_ev'], substitution['energy_ev'], vacancy['energy_ev'], pair['energy_ev'])
                pair['unrelaxed_binding_ev'] = binding_energy(perfect['energy_ev'], substitution['initial_energy_ev'],
                                                             vacancy['initial_energy_ev'], pair['initial_energy_ev'])
                item['pairs'].append(pair)
            far = item['pairs'][-1]['energy_ev']
            for pair in item['pairs']:
                pair['preference_over_far_ev'] = far - pair['energy_ev']
            results.append(item)
            save(args.output / 'binding_results.json', results)
        report.update(status='completed', results=results)
    finally:
        report['evaluations'] = calculator.count
        calculator.close()


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    for option in ['model', 'output', 'endpoints']:
        parser.add_argument('--' + option, type=Path, required=True)
    parser.add_argument('--model-sha256', required=True)
    parser.add_argument('--endpoints-sha256', required=True)
    parser.add_argument('--repeats', type=int, choices=[3, 4, 5], required=True)
    parser.add_argument('--hosts', nargs='+', choices=ELEMENTS, default=ELEMENTS)
    parser.add_argument('--strain', type=float, choices=[-.01, 0, .01], default=0)
    parser.add_argument('--force-tolerance', type=float, choices=[1e-4, 1e-5], default=1e-4)
    parser.add_argument('--perturbation', type=float, choices=[0, .01], default=0)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    report = {'status': 'started', 'model_sha256': args.model_sha256, 'repeats': args.repeats,
              'force_tolerance_ev_per_angstrom': args.force_tolerance, 'perturbation_angstrom': args.perturbation,
              'scope': 'Static 0 K single-potential prediction; fixed periodic host-equilibrium cell',
              'binding_definition': 'E(S) + E(V) - E(SV) - E(P); positive means attraction at this fixed cell',
              'far_reference': 'Largest minimum-image separation in this cell, not infinite separation',
              'independent_accuracy': 'not_validated', 'max_evaluations': 1800}
    started = time.monotonic()
    try:
        def alarm_handler(signum, frame):
            raise TimeoutError('570 second internal walltime limit')
        signal.signal(signal.SIGALRM, alarm_handler)
        signal.alarm(570)
        run(args, report)
    except Exception as error:
        report.update(status='failed', error=str(error), traceback=traceback.format_exc())
    finally:
        signal.alarm(0)
        report['elapsed_seconds'] = time.monotonic() - started
        save(args.output / 'result.json', report)
    print(report['status'], flush=True)
    raise SystemExit(0 if report['status'] == 'completed' else 1)
