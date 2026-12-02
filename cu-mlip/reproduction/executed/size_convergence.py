import argparse
import json
import pathlib
import time
import traceback

import numpy as np

from materials_core import Calculator, fcc, json_native, mic, relax, save


def execute(args, report):
    baseline = json.loads(pathlib.Path(args.baseline).read_text())
    if baseline['status'] != 'BASELINE_PASS':
        raise RuntimeError('Verified baseline prerequisite not met')
    lattice = baseline['equilibrium']['lattice_angstrom']
    calculator = Calculator(args.model, args.output, 1800)
    try:
        checks = report['checks'] = {}
        report['lattice_angstrom'] = lattice
        cases = report['cases'] = []
        for repeats, perturb, tolerance in ((4, False, 1e-4), (5, False, 1e-4),
                                             (3, False, 1e-5), (3, True, 1e-5)):
            bulk, cell = fcc(lattice, repeats)
            reference = calculator.evaluate(bulk, cell, 'bulk_reference_%d' % len(bulk))
            positions = bulk[1:].copy()
            if perturb:
                random = np.random.RandomState(20261202)
                offsets = random.normal(0, .005, positions.shape)
                offsets -= offsets.mean(axis=0)
                positions += offsets
            label = 'vacancy_n%d_%s' % (len(bulk), 'perturbed_tight' if perturb else ('tight' if tolerance < 1e-4 else 'standard'))
            final, summary = relax(calculator, positions, cell, label, tolerance)
            formation = summary['energy_ev'] - len(positions) * reference['energy_ev'] / len(bulk)
            displacement = mic(final - bulk[1:], cell)
            relative = mic(bulk[1:] - bulk[0], cell)
            distance = np.linalg.norm(relative, axis=1)
            radial = (displacement * relative).sum(axis=1) / distance
            shell = np.isclose(distance, lattice / np.sqrt(2), atol=1e-6)
            cases.append({'label': label, 'perfect_atoms': len(bulk), 'defective_atoms': len(positions),
                          'formation_energy_ev': formation, 'relaxation': summary,
                          'bulk_reference_ev_per_atom': reference['energy_ev'] / len(bulk),
                          'nearest_shell_mean_radial_displacement_angstrom': float(radial[shell].mean()),
                          'nearest_shell_std_radial_displacement_angstrom': float(radial[shell].std()),
                          'max_displacement_angstrom': float(np.linalg.norm(displacement, axis=1).max())})
            np.savez(args.output / (label + '_displacements.npz'), initial_distances=distance,
                     displacement=displacement, radial_displacement=radial, first_shell=shell)
            checks[label + '_force'] = summary['converged']
            checks[label + '_bulk_reference'] = abs(reference['energy_ev'] / len(bulk) - baseline['equilibrium']['energy_ev_per_atom']) < 1e-6
            save(args.output / 'result.json', report)
        baseline108 = next(value for value in baseline['vacancies'] if value['perfect_atoms'] == 108)
        report['size_256_to_500_difference_ev'] = abs(cases[1]['formation_energy_ev'] - cases[0]['formation_energy_ev'])
        report['force_tightening_difference_ev'] = abs(cases[2]['formation_energy_ev'] - baseline108['formation_energy_ev'])
        report['perturbed_start_difference_ev'] = abs(cases[3]['formation_energy_ev'] - cases[2]['formation_energy_ev'])
        checks['size_convergence_10mev'] = report['size_256_to_500_difference_ev'] < .01
        checks['tight_force_energy_stability'] = report['force_tightening_difference_ev'] < 1e-4
        checks['perturbed_start_energy_stability'] = report['perturbed_start_difference_ev'] < 1e-4
        isolated = []
        for length in (19.0, 25.0):
            single = calculator.evaluate(np.full((1, 3), length / 2), np.eye(3) * length, 'isolated_atom_%g' % length)
            isolated.append({'box_angstrom': length, 'energy_ev': single['energy_ev'], 'fmax': single['fmax']})
        report['isolated_atom'] = isolated
        report['cohesive_energy_bulk_minus_isolated_ev'] = baseline['equilibrium']['energy_ev_per_atom'] - isolated[0]['energy_ev']
        checks['isolated_box_invariance'] = abs(isolated[0]['energy_ev'] - isolated[1]['energy_ev']) < 1e-8
        report['evaluations'] = calculator.count
        report['status'] = 'CONVERGENCE_PASS' if all(checks.values()) else 'CONVERGENCE_CHECK_FAILED'
    finally:
        calculator.close()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--model', required=True)
    parser.add_argument('--baseline', required=True)
    parser.add_argument('--output', required=True, type=pathlib.Path)
    args = parser.parse_args()
    args.output.mkdir(exist_ok=False)
    started = time.monotonic()
    report = {'status': 'STARTED', 'scope': 'Finite-size, force tolerance and starting geometry sensitivity; isolated atom reference'}
    save(args.output / 'result.json', report)
    try:
        execute(args, report)
    except Exception as error:
        report.update(status='FAILED', error=str(error), traceback=traceback.format_exc())
        traceback.print_exc()
    report['elapsed_seconds'] = time.monotonic() - started
    save(args.output / 'result.json', report)
    print(json.dumps(report, indent=2, default=json_native), flush=True)
    return 0 if report['status'] == 'CONVERGENCE_PASS' else 1


if __name__ == '__main__':
    raise SystemExit(main())
