import argparse
import csv
import json
import pathlib
import platform
import sys
import time
import traceback

import numpy as np
import scipy
from scipy.optimize import curve_fit, minimize_scalar

from materials_core import Calculator, EV_A3_TO_GPA, fcc, json_native, mic, relax, save


def birch_murnaghan(volume, energy_zero, volume_zero, bulk_modulus, derivative):
    strain = (volume_zero / volume) ** (2 / 3) - 1
    return energy_zero + 9 * volume_zero * bulk_modulus / 16 * (
        derivative * strain ** 3 + (6 - 4 * (strain + 1)) * strain ** 2)


def execute(args, report):
    gate = json.loads(pathlib.Path(args.compatibility).read_text())
    if gate['status'] != 'ENGINEERING_AND_SELF_CONSISTENCY_PASS' or not all(gate['checks'].values()):
        raise RuntimeError('Compatibility validation prerequisite not passed')
    calculator = Calculator(args.model, args.output, 2400)
    try:
        report['environment'] = {'python': sys.version, 'scipy': scipy.__version__,
                                  'numpy': np.__version__, 'hostname': platform.node()}
        rows = []
        for lattice in np.linspace(3.45, 3.85, 17):
            positions, cell = fcc(lattice, 2)
            result = calculator.evaluate(positions, cell, 'eos_grid')
            rows.append({'lattice_angstrom': float(lattice), 'volume_a3_per_atom': float(np.linalg.det(cell) / len(positions)),
                         'energy_ev_per_atom': result['energy_ev'] / len(positions),
                         'pressure_gpa': result['pressure_gpa'], 'fmax': result['fmax']})
        with (args.output / 'eos.csv').open('w', newline='') as handle:
            writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
        minimum_index = int(np.argmin([row['energy_ev_per_atom'] for row in rows]))
        if minimum_index in (0, len(rows) - 1):
            raise RuntimeError('EOS minimum is not bracketed')

        def objective(lattice):
            positions, cell = fcc(lattice, 2)
            return calculator.evaluate(positions, cell, 'lattice_minimization')['energy_ev'] / len(positions)

        optimization = minimize_scalar(objective, bounds=(rows[minimum_index - 1]['lattice_angstrom'],
                                                           rows[minimum_index + 1]['lattice_angstrom']),
                                       method='bounded', options={'xatol': 1e-8, 'maxiter': 80})
        if not optimization.success:
            raise RuntimeError('Lattice optimization failed')
        lattice = float(optimization.x)
        bulk, cell = fcc(lattice, 2)
        equilibrium = calculator.evaluate(bulk, cell, 'equilibrium')
        volume = np.linalg.det(cell) / len(bulk)
        step = 1e-3 * volume
        curve_energy = [objective((4 * (volume + offset)) ** (1 / 3)) for offset in (-step, 0, step)]
        curvature_bulk = volume * (curve_energy[0] - 2 * curve_energy[1] + curve_energy[2]) / step ** 2 * EV_A3_TO_GPA
        fit_rows = [row for row in rows if abs(row['volume_a3_per_atom'] / volume - 1) < .08]
        fitted, covariance = curve_fit(birch_murnaghan,
            np.array([row['volume_a3_per_atom'] for row in fit_rows]),
            np.array([row['energy_ev_per_atom'] for row in fit_rows]),
            p0=[equilibrium['energy_ev'] / 32, volume, .85, 4.0], maxfev=10000)
        fitted_values = birch_murnaghan(np.array([row['volume_a3_per_atom'] for row in fit_rows]), *fitted)
        report['equilibrium'] = {'lattice_angstrom': lattice, 'volume_a3_per_atom': float(volume),
                                 'energy_ev_per_atom': equilibrium['energy_ev'] / 32,
                                 'pressure_gpa': equilibrium['pressure_gpa'],
                                 'fmax_ev_per_angstrom': equilibrium['fmax'],
                                 'bulk_modulus_fd_gpa': float(curvature_bulk),
                                 'birch_murnaghan_parameters_E0_V0_B0_Bprime': fitted.tolist(),
                                 'birch_murnaghan_bulk_gpa': float(fitted[2] * EV_A3_TO_GPA),
                                 'birch_murnaghan_rmse_ev_per_atom': float(np.sqrt(np.mean((fitted_values - [row['energy_ev_per_atom'] for row in fit_rows]) ** 2))),
                                 'fit_point_count': len(fit_rows)}
        checks = report['checks'] = {'equilibrium_pressure': abs(equilibrium['pressure_gpa']) < .01,
                                    'positive_bulk_modulus': curvature_bulk > 0 and fitted[2] > 0,
                                    'eos_minimum_bracketed': True}
        save(args.output / 'result.json', report)
        random = np.random.RandomState(20261201)
        perturbation = random.normal(0, .01, bulk.shape)
        perturbation -= perturbation.mean(axis=0)
        final, relaxed_bulk = relax(calculator, bulk + perturbation, cell, 'bulk32', 1e-4)
        relaxed_bulk['energy_difference_ev_per_atom'] = (relaxed_bulk['energy_ev'] - equilibrium['energy_ev']) / 32
        relaxed_bulk['rms_displacement_from_perfect_angstrom'] = float(np.sqrt(np.mean(mic(final - bulk, cell) ** 2)))
        report['bulk_relaxation'] = relaxed_bulk
        checks['perturbed_bulk_converged'] = relaxed_bulk['converged']
        checks['perturbed_bulk_same_energy'] = abs(relaxed_bulk['energy_difference_ev_per_atom']) < 1e-6
        report['vacancies'] = []
        for primitive, repeats in ((True, 3), (False, 2), (False, 3)):
            bulk, cell = fcc(lattice, repeats, primitive)
            reference = calculator.evaluate(bulk, cell, 'bulk_reference_%d' % len(bulk))
            vacancy = bulk[1:].copy()
            initial_result = calculator.evaluate(vacancy, cell, 'vacancy_unrelaxed')
            label = 'vacancy_%s%d' % ('primitive' if primitive else 'conventional', repeats)
            final, relaxation = relax(calculator, vacancy, cell, label, 1e-4)
            reference_per_atom = reference['energy_ev'] / len(bulk)
            displacements = mic(final - vacancy, cell)
            initial_relative = mic(vacancy - bulk[0], cell)
            distances = np.linalg.norm(initial_relative, axis=1)
            shell = np.isclose(distances, lattice / np.sqrt(2), atol=1e-6)
            radial = np.sum(displacements * initial_relative, axis=1) / distances
            result = {'label': label, 'perfect_atoms': len(bulk), 'defective_atoms': len(vacancy),
                      'primitive_cell': primitive, 'repeats': repeats, 'fixed_cell': True,
                      'formation_energy_ev': relaxation['energy_ev'] - len(vacancy) * reference_per_atom,
                      'unrelaxed_formation_energy_ev': initial_result['energy_ev'] - len(vacancy) * reference_per_atom,
                      'bulk_reference_ev_per_atom': reference_per_atom,
                      'bulk_reference_difference_ev_per_atom': reference_per_atom - equilibrium['energy_ev'] / 32,
                      'relaxation': relaxation, 'nearest_shell_count': int(shell.sum()),
                      'nearest_shell_mean_radial_displacement_angstrom': float(radial[shell].mean()),
                      'nearest_shell_std_radial_displacement_angstrom': float(radial[shell].std()),
                      'max_displacement_angstrom': float(np.linalg.norm(displacements, axis=1).max())}
            np.savez(args.output / (label + '_displacements.npz'), initial_distances=distances,
                     displacement=displacements, radial_displacement=radial, first_shell=shell)
            report['vacancies'].append(result)
            checks[label + '_force_converged'] = relaxation['converged']
            checks[label + '_bulk_reference'] = abs(result['bulk_reference_difference_ev_per_atom']) < 1e-6
            checks[label + '_energy_decreased'] = result['formation_energy_ev'] <= result['unrelaxed_formation_energy_ev'] + 1e-8
            save(args.output / 'result.json', report)
        report['evaluations'] = calculator.count
        report['status'] = 'BASELINE_PASS' if all(checks.values()) else 'BASELINE_CHECK_FAILED'
        report['scientific_scope'] = 'One public pretrained Cu model; no retraining or independent DFT; not a full paper replication'
    finally:
        calculator.close()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--model', required=True)
    parser.add_argument('--compatibility', required=True)
    parser.add_argument('--output', required=True, type=pathlib.Path)
    args = parser.parse_args()
    args.output.mkdir(exist_ok=False)
    report = {'status': 'STARTED', 'experiment': 'FCC equation of state, perturbed bulk relaxation and fixed-cell vacancies'}
    started = time.monotonic()
    save(args.output / 'result.json', report)
    try:
        execute(args, report)
    except Exception as error:
        report.update(status='FAILED', error=str(error), traceback=traceback.format_exc())
        traceback.print_exc()
    report['elapsed_seconds'] = time.monotonic() - started
    save(args.output / 'result.json', report)
    print(json.dumps(report, indent=2, default=json_native), flush=True)
    return 0 if report['status'] == 'BASELINE_PASS' else 1


if __name__ == '__main__':
    raise SystemExit(main())
