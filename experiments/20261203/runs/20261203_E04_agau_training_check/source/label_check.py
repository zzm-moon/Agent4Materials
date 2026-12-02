"""Evaluate a frozen training-data subset without claiming generalization."""

import argparse
import json
import signal
import time
import traceback
from pathlib import Path

import numpy as np

from binary_core import Calculator, EV_A3_TO_GPA, digest, save


def run(args, report):
    selection = json.loads(args.selection.read_text(encoding='utf-8'))
    if digest(args.data) != selection['npz_sha256']:
        raise ValueError('Selected labels hash mismatch')
    calculator = Calculator(args.model, args.model_sha256, args.output, 30)
    records = []
    try:
        with np.load(args.data, allow_pickle=False) as data:
            for sample in selection['samples']:
                identifier = sample['sample_id']
                position, cell, types = [data[identifier + '_' + key] for key in ['positions', 'cell', 'types']]
                result = calculator.evaluate(position, cell, types, identifier)
                force_error = result['forces'] - data[identifier + '_forces']
                stress_error = -(result['virial_ev'] - data[identifier + '_virial']) / np.linalg.det(cell) * EV_A3_TO_GPA
                records.append({'sample_id': identifier, 'stratum': sample['stratum'], 'atoms': len(types),
                    'Au_fraction': float(np.mean(types)),
                    'energy_error_ev_per_atom': (result['energy_ev'] - float(data[identifier + '_energy'])) / len(types),
                    'force_errors_ev_per_angstrom': force_error,
                    'stress_errors_gpa': stress_error,
                    'predicted_energy_ev': result['energy_ev'], 'label_energy_ev': float(data[identifier + '_energy']),
                    'force_rmse_ev_per_angstrom': float(np.sqrt(np.mean(force_error ** 2)))})
        force_errors = np.concatenate([item['force_errors_ev_per_angstrom'].ravel() for item in records])
        energy_errors = np.array([item['energy_error_ev_per_atom'] for item in records])
        stress_errors = np.concatenate([item['stress_errors_gpa'].ravel() for item in records])
        report.update(status='completed', samples=len(records), force_components=len(force_errors),
                      energy_rmse_ev_per_atom=float(np.sqrt(np.mean(energy_errors ** 2))),
                      energy_mae_ev_per_atom=float(np.mean(abs(energy_errors))),
                      force_rmse_ev_per_angstrom=float(np.sqrt(np.mean(force_errors ** 2))),
                      force_mae_ev_per_angstrom=float(np.mean(abs(force_errors))),
                      force_max_abs_ev_per_angstrom=float(np.max(abs(force_errors))),
                      stress_rmse_gpa=float(np.sqrt(np.mean(stress_errors ** 2))),
                      stress_max_abs_gpa=float(np.max(abs(stress_errors))))
        save(args.output / 'per_sample.json', records)
    finally:
        report['evaluations'] = calculator.count
        calculator.close()


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    for option in ['model', 'output', 'data', 'selection']:
        parser.add_argument('--' + option, type=Path, required=True)
    parser.add_argument('--model-sha256', required=True)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    report = {'status': 'started', 'scope': 'TRAINING-data diagnostic, not an independent holdout',
              'model_sha256': args.model_sha256, 'independent_accuracy': 'not_validated',
              'energy_reference': 'Raw matching labels; no fitted per-element offsets',
              'stress_convention': '-virial/volume; eV/angstrom^3 to GPa', 'model_accuracy_gate': 'not_defined'}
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
