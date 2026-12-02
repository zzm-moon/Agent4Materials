import argparse
import hashlib
import pathlib
import time
import traceback

import numpy as np

from materials_core import Calculator, EV_A3_TO_GPA, save


def maximum_difference(left, right):
    return float(np.max(np.abs(left - right)))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--model', required=True)
    parser.add_argument('--first', required=True, type=pathlib.Path)
    parser.add_argument('--second', required=True, type=pathlib.Path)
    parser.add_argument('--output', required=True, type=pathlib.Path)
    args = parser.parse_args()
    args.output.mkdir(exist_ok=False)
    started = time.monotonic()
    report = {'status': 'STARTED', 'scope': 'Same-geometry re-evaluation of two saved optimized structures; not new training or DFT',
              'prior_uniform_array_gate_ev': 1e-6, 'prior_uniform_array_gate_changed': False,
              'same_geometry_output_atol': 1e-8, 'force_gate_ev_per_angstrom': 1e-5,
              'stress_gate_gpa': .001}
    calculator = None
    try:
        snapshots = {}
        for name, path in (('C06', args.first), ('C07', args.second)):
            with np.load(path, allow_pickle=False) as archive:
                snapshots[name] = {key: archive[key].copy() for key in archive.files}
        report['input_hashes'] = {str(path): hashlib.sha256(path.read_bytes()).hexdigest() for path in (args.first, args.second)}
        report['snapshot_differences'] = {key: maximum_difference(snapshots['C06'][key], snapshots['C07'][key])
                                          for key in ('initial', 'initial_cell', 'final', 'cell', 'forces', 'virial')}
        report['checks'] = checks = {}
        report['evaluations'] = evaluations = []
        predictions = {}
        calculator = Calculator(args.model, args.output, 8)
        for sequence, name in enumerate(('C06', 'C07', 'C06', 'C07')):
            snapshot = snapshots[name]
            prediction = calculator.evaluate(snapshot['final'], snapshot['cell'], name + '_recheck')
            stress = -prediction['virial'] / np.linalg.det(snapshot['cell']) * EV_A3_TO_GPA
            force_error = maximum_difference(snapshot['forces'], prediction['forces'])
            virial_error = maximum_difference(snapshot['virial'], prediction['virial'])
            checks[name + '_' + str(sequence) + '_stored_forces_match'] = force_error <= 1e-8
            checks[name + '_' + str(sequence) + '_stored_virial_match'] = virial_error <= 1e-8
            checks[name + '_' + str(sequence) + '_force_gate'] = prediction['fmax'] < 1e-5
            checks[name + '_' + str(sequence) + '_stress_gate'] = float(np.max(np.abs(stress))) < .001
            evaluations.append({'snapshot': name, 'sequence': sequence, 'energy_ev': prediction['energy_ev'],
                                'max_force_ev_per_angstrom': prediction['fmax'],
                                'max_absolute_stress_gpa': float(np.max(np.abs(stress))),
                                'stored_force_max_error_ev_per_angstrom': force_error,
                                'stored_virial_max_error_ev': virial_error,
                                'virial_ev': prediction['virial'].tolist()})
            if name in predictions:
                for field in ('forces', 'virial'):
                    error = maximum_difference(predictions[name][field], prediction[field])
                    checks[name + '_repeat_' + field] = error <= 1e-8
                checks[name + '_repeat_energy'] = abs(predictions[name]['energy_ev'] - prediction['energy_ev']) <= 1e-9
            predictions[name] = prediction
        predicted_delta = predictions['C07']['virial'] - predictions['C06']['virial']
        stored_delta = snapshots['C07']['virial'] - snapshots['C06']['virial']
        delta_error = maximum_difference(predicted_delta, stored_delta)
        checks['cross_snapshot_virial_difference_reproduced'] = delta_error <= 2e-8
        report['between_snapshot_energy_difference_ev'] = predictions['C07']['energy_ev'] - predictions['C06']['energy_ev']
        report['virial_difference_reconstruction_error_ev'] = delta_error
        report['status'] = 'DIAGNOSTIC_PASS' if all(checks.values()) else 'DIAGNOSTIC_FAILED'
        report['interpretation'] = 'Use these checks to distinguish different relaxation endpoints from inconsistent evaluation at identical coordinates. The original strict array comparison remains separately recorded.'
    except Exception as error:
        report.update(status='FAILED', error=str(error), traceback=traceback.format_exc())
        traceback.print_exc()
    finally:
        if calculator is not None:
            calculator.close()
        report['elapsed_seconds'] = time.monotonic() - started
        save(args.output / 'result.json', report)
    print(report['status'], flush=True)
    return 0 if report['status'] == 'DIAGNOSTIC_PASS' else 1


if __name__ == '__main__':
    raise SystemExit(main())
