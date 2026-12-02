import argparse
import json
import pathlib
import sys
import time
import traceback

import numpy as np

from materials_core import Calculator, fcc, json_native, save


def execute(args, report):
    baseline = json.loads(pathlib.Path(args.baseline).read_text())
    lattice = baseline['equilibrium']['lattice_angstrom']
    calculator = Calculator(args.model, args.output, 160)
    potential = calculator.potential
    checks = report['checks'] = {}
    differences = report['differences'] = {}

    def compare(label, left, right):
        energy_difference = abs(left['energy_ev'] - right['energy_ev']) / len(left['forces'])
        force_difference = float(np.max(np.abs(left['forces'] - right['forces'])))
        virial_difference = float(np.max(np.abs(left['virial'] - right['virial'])))
        checks[label] = energy_difference < 1e-6 and force_difference < 1e-5 and virial_difference < 1e-4
        differences[label] = {'energy_ev_per_atom': energy_difference, 'force_ev_per_angstrom': force_difference,
                              'virial_ev': virial_difference}

    try:
        for primitive in (False, True):
            label = 'primitive27' if primitive else 'conventional32'
            print('BEGIN ' + label, file=sys.stderr, flush=True)
            positions, cell = fcc(lattice, 3 if primitive else 2, primitive)
            positions[0] += [.031, -.023, .017]
            positions[10] += [-.011, .019, -.013]
            deformation = np.array([[1.013, .017, -.009], [.017, .991, .011], [-.009, .011, 1.005]])
            positions = positions @ deformation.T
            cell = cell @ deformation.T
            reference = calculator.evaluate(positions, cell, label + '_reference')
            for shift_index, shift in enumerate(([.173, .271, .319], [1.0, -2.0, 3.0], [1e-9, -1e-9, 1e-9])):
                translated = positions + np.array(shift) @ cell
                compare(label + '_translation_' + str(shift_index), reference,
                        calculator.evaluate(translated, cell, label + '_translated'))
            angle = .371
            axis = np.array([1., 2., 3.]) / np.sqrt(14.)
            cross = np.array([[0, -axis[2], axis[1]], [axis[2], 0, -axis[0]], [-axis[1], axis[0], 0]])
            rotation = np.eye(3) * np.cos(angle) + (1 - np.cos(angle)) * np.outer(axis, axis) + np.sin(angle) * cross
            expected = dict(reference)
            expected['forces'] = reference['forces'] @ rotation.T
            expected['virial'] = rotation @ reference['virial'] @ rotation.T
            compare(label + '_arbitrary_rotation', expected,
                    calculator.evaluate(positions @ rotation.T, cell @ rotation.T, label + '_rotated'))
            for axis_index in range(3):
                plus, minus = positions.copy(), positions.copy()
                plus[5, axis_index] += .0005
                minus[5, axis_index] -= .0005
                numerical = -(calculator.evaluate(plus, cell)['energy_ev'] - calculator.evaluate(minus, cell)['energy_ev']) / .001
                error = abs(numerical - reference['forces'][5, axis_index])
                checks[label + '_force_fd_' + str(axis_index)] = error < .001 + .001 * abs(reference['forces'][5, axis_index])
                differences[label + '_force_fd_' + str(axis_index)] = float(error)
            for row in range(3):
                for column in range(3):
                    step = 1e-5
                    plus = np.eye(3)
                    minus = np.eye(3)
                    plus[row, column] += step
                    minus[row, column] -= step
                    high = calculator.evaluate(positions @ plus.T, cell @ plus.T)['energy_ev']
                    low = calculator.evaluate(positions @ minus.T, cell @ minus.T)['energy_ev']
                    numerical = -(high - low) / (2 * step)
                    error = abs(numerical - reference['virial'][column, row])
                    key = label + '_virial_fd_%d%d' % (row, column)
                    checks[key] = error < .02 + .001 * abs(reference['virial'][column, row])
                    differences[key] = float(error)
            frame_coordinates = np.stack([positions, positions + [.119, .271, .023]])
            frame_cells = np.stack([cell, cell])
            arrays = potential.eval(frame_coordinates.reshape(2, -1), frame_cells.reshape(2, 9), [0] * len(positions), atomic=True)
            for frame in range(2):
                reconstructed = {'energy_ev': float(arrays[0][frame, 0]), 'forces': arrays[1][frame],
                                 'virial': arrays[2][frame].reshape(3, 3)}
                compare(label + '_batch_frame_' + str(frame), reference, reconstructed)
            wrapped = ((positions @ np.linalg.inv(cell)) % 1) @ cell
            for grid in (2, 3, 4):
                feed = {potential.t_coord: wrapped.reshape(-1), potential.t_box: cell.reshape(1, 9),
                        potential.t_type: np.zeros(len(positions), dtype=np.int32),
                        potential.t_natoms: np.array([len(positions)] * 3, dtype=np.int32),
                        potential.t_mesh: np.array([0, 0, 0, grid, grid, grid], dtype=np.int32)}
                direct = potential.sess.run([potential.t_energy, potential.t_force, potential.t_virial], feed_dict=feed)
                reconstructed = {'energy_ev': float(np.asarray(direct[0]).reshape(-1)[0]),
                                 'forces': np.asarray(direct[1]).reshape(-1, 3),
                                 'virial': np.asarray(direct[2]).reshape(3, 3)}
                compare(label + '_direct_session_mesh_' + str(grid), reference, reconstructed)
            save(args.output / 'result.json', report)
        report['calculator_calls'] = calculator.count
        report['extra_api_calls'] = 2
        report['extra_direct_session_calls'] = 6
        report['status'] = 'EXTENDED_VALIDATION_PASS' if all(checks.values()) else 'EXTENDED_VALIDATION_FAIL'
        report['scope'] = 'Same model and kernel; validates feed/output mapping, batches, boundary translations, mesh choices, rotations and derivatives. Not an independent DFT or original-runtime comparison.'
    finally:
        calculator.close()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--model', required=True)
    parser.add_argument('--baseline', required=True)
    parser.add_argument('--output', required=True, type=pathlib.Path)
    args = parser.parse_args()
    args.output.mkdir(exist_ok=False)
    report = {'status': 'STARTED'}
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
    return 0 if report['status'] == 'EXTENDED_VALIDATION_PASS' else 1


if __name__ == '__main__':
    raise SystemExit(main())
