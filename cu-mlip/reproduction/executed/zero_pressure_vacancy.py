import argparse
import json
import pathlib
import time
import traceback

import numpy as np
from scipy.optimize import minimize

from materials_core import Calculator, EV_A3_TO_GPA, fcc, json_native, save, write_structure


def execute(args, report):
    baseline = json.loads(pathlib.Path(args.baseline).read_text())
    validation = json.loads(pathlib.Path(args.validation).read_text())
    if baseline['status'] != 'BASELINE_PASS' or validation['status'] != 'EXTENDED_VALIDATION_PASS':
        raise RuntimeError('Baseline and extended tensor validation are prerequisites')
    lattice = baseline['equilibrium']['lattice_angstrom']
    calculator = Calculator(args.model, args.output, 1800)
    try:
        report['cases'] = []
        checks = report['checks'] = {}
        for primitive, repeats in ((True, 3), (False, 3), (False, 5)):
            bulk, original_cell = fcc(lattice, repeats, primitive)
            count = len(bulk)
            reference = calculator.evaluate(bulk, original_cell, 'reference_%d' % count)
            initial = bulk[1:]
            label = 'zero_pressure_%s_n%d' % ('primitive' if primitive else 'conventional', count)
            scale_factor = lattice * np.sqrt(count)
            history = []

            def unpack(variables):
                scale = np.exp(variables[-1] / scale_factor)
                return variables[:-1].reshape(-1, 3) * scale, original_cell * scale, scale

            def objective(variables):
                positions, cell, scale = unpack(variables)
                result = calculator.evaluate(positions, cell, label)
                gradient = np.concatenate([-result['forces'].reshape(-1) * scale,
                                           [-np.trace(result['virial']) / scale_factor]])
                history.append({'energy_ev': result['energy_ev'], 'fmax': result['fmax'],
                                'pressure_gpa': result['pressure_gpa'], 'scale': float(scale)})
                return result['energy_ev'], gradient

            variables = np.concatenate([initial.reshape(-1), [0.]])
            initial_energy, gradient = objective(variables)
            step = 1e-4
            high, low = variables.copy(), variables.copy()
            high[-1] += step
            low[-1] -= step
            numerical = (objective(high)[0] - objective(low)[0]) / (2 * step)
            gradient_error = float(abs(numerical - gradient[-1]))
            checks[label + '_cell_gradient_fd'] = gradient_error < 1e-4
            if not checks[label + '_cell_gradient_fd']:
                raise RuntimeError('Variable-cell gradient verification failed')
            bounds = [(None, None)] * (len(variables) - 1) + [(-.03 * scale_factor, .03 * scale_factor)]
            result = minimize(objective, variables, jac=True, method='L-BFGS-B', bounds=bounds,
                              options={'gtol': 1e-7, 'ftol': 1e-15, 'maxiter': 500, 'maxfun': 900, 'maxls': 30})
            final, final_cell, scale = unpack(result.x)
            prediction = calculator.evaluate(final, final_cell, label + '_final')
            stress_gpa = -prediction['virial'] / np.linalg.det(final_cell) * EV_A3_TO_GPA
            stress_max = float(np.max(np.abs(stress_gpa)))
            formation = prediction['energy_ev'] - len(final) * reference['energy_ev'] / len(bulk)
            case = {'label': label, 'perfect_atoms': count, 'defective_atoms': len(final),
                    'formation_energy_ev': formation, 'initial_formation_energy_ev': initial_energy - len(final) * reference['energy_ev'] / len(bulk),
                    'energy_ev': prediction['energy_ev'], 'reference_ev_per_atom': reference['energy_ev'] / len(bulk),
                    'scale': float(scale), 'initial_volume_a3': float(np.linalg.det(original_cell)),
                    'final_volume_a3': float(np.linalg.det(final_cell)),
                    'relaxation_volume_a3': float(np.linalg.det(final_cell) - np.linalg.det(original_cell)),
                    'fmax_ev_per_angstrom': prediction['fmax'], 'pressure_gpa': prediction['pressure_gpa'],
                    'max_absolute_stress_gpa': stress_max, 'stress_tensor_gpa': stress_gpa.tolist(),
                    'optimizer_success': bool(result.success), 'optimizer_message': str(result.message),
                    'iterations': int(result.nit), 'evaluations': len(history), 'cell_gradient_fd_error': gradient_error,
                    'history': history}
            checks[label + '_force_converged'] = prediction['fmax'] < 1e-5
            checks[label + '_stress_converged'] = stress_max < .001
            checks[label + '_not_at_scale_bound'] = abs(np.log(scale)) < .029
            checks[label + '_energy_lowered'] = prediction['energy_ev'] <= initial_energy + 1e-8
            write_structure(args.output / (label + '_final'), final, final_cell)
            np.savez(args.output / (label + '_arrays.npz'), initial=initial, initial_cell=original_cell,
                     final=final, cell=final_cell, forces=prediction['forces'], virial=prediction['virial'])
            report['cases'].append(case)
            save(args.output / 'result.json', report)
        report['evaluations'] = calculator.count
        report['status'] = 'ZERO_PRESSURE_PASS' if all(checks.values()) else 'ZERO_PRESSURE_CHECK_FAILED'
        report['scope'] = 'Joint atomic and isotropic cell relaxation at zero pressure; all 9 final stress components checked. Not a rerun of the original LAMMPS minimizer.'
    finally:
        calculator.close()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--model', required=True)
    parser.add_argument('--baseline', required=True)
    parser.add_argument('--validation', required=True)
    parser.add_argument('--output', required=True, type=pathlib.Path)
    args = parser.parse_args()
    args.output.mkdir(exist_ok=False)
    started = time.monotonic()
    report = {'status': 'STARTED', 'motivation': 'Historical official vacancy generator relaxes at zero pressure, unlike the fixed-cell baseline.'}
    save(args.output / 'result.json', report)
    try:
        execute(args, report)
    except Exception as error:
        report.update(status='FAILED', error=str(error), traceback=traceback.format_exc())
        traceback.print_exc()
    report['elapsed_seconds'] = time.monotonic() - started
    save(args.output / 'result.json', report)
    print(json.dumps(report, indent=2, default=json_native), flush=True)
    return 0 if report['status'] == 'ZERO_PRESSURE_PASS' else 1


if __name__ == '__main__':
    raise SystemExit(main())
