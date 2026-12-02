import hashlib
import json
import pathlib
import time

import numpy as np
from scipy.optimize import minimize


MODEL_HASH = 'ca4f6bf253998012e41d3a2d33c5d0d27ee9ba1a374ec520027bb6d899d3d0b5'
EV_A3_TO_GPA = 160.2176634


def json_native(value):
    if isinstance(value, np.generic):
        return value.item()
    if isinstance(value, np.ndarray):
        return value.tolist()
    raise TypeError('Unsupported JSON value: ' + type(value).__name__)


def save(path, value):
    path = pathlib.Path(path)
    temporary = path.with_suffix('.tmp')
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False, default=json_native))
    temporary.replace(path)


def fcc(lattice, repeats, primitive=False):
    if primitive:
        unit_cell = lattice * np.array([[0, .5, .5], [.5, 0, .5], [.5, .5, 0]])
        basis = np.zeros((1, 3))
    else:
        unit_cell = np.eye(3) * lattice
        basis = np.array([[0, 0, 0], [0, .5, .5], [.5, 0, .5], [.5, .5, 0]])
    positions = np.concatenate([(basis + [axis_x, axis_y, axis_z]) @ unit_cell
                                for axis_x in range(repeats)
                                for axis_y in range(repeats)
                                for axis_z in range(repeats)])
    return positions, unit_cell * repeats


def mic(vectors, cell):
    fractional = np.asarray(vectors) @ np.linalg.inv(cell)
    fractional -= np.rint(fractional)
    offsets = np.array([[axis_x, axis_y, axis_z] for axis_x in (-1, 0, 1)
                        for axis_y in (-1, 0, 1) for axis_z in (-1, 0, 1)])
    candidates = (fractional[:, None, :] + offsets[None, :, :]) @ cell
    best = np.argmin(np.sum(candidates ** 2, axis=2), axis=1)
    return candidates[np.arange(len(vectors)), best]


def write_structure(path, positions, cell):
    positions = ((positions @ np.linalg.inv(cell)) % 1) @ cell
    text = 'Cu isolated MLIP side project\n1.0\n'
    text += '\n'.join(' '.join('%.16g' % value for value in row) for row in cell)
    text += '\nCu\n%d\nCartesian\n' % len(positions)
    text += '\n'.join(' '.join('%.16g' % value for value in row) for row in positions) + '\n'
    pathlib.Path(str(path) + '.vasp').write_text(text)
    save(pathlib.Path(str(path) + '.json'), {'element': 'Cu', 'positions_angstrom': positions.tolist(),
                                          'cell_angstrom': cell.tolist(), 'pbc': [True] * 3})


class Calculator:
    def __init__(self, model, output, max_evaluations=2400):
        from legacy_adapter_v2_candidate import CuLegacyBoxShapeDeepPot
        if hashlib.sha256(pathlib.Path(model).read_bytes()).hexdigest() != MODEL_HASH:
            raise ValueError('Model identity mismatch')
        self.potential = CuLegacyBoxShapeDeepPot(model)
        self.output = pathlib.Path(output)
        self.max_evaluations = max_evaluations
        self.count = 0
        self.started = time.monotonic()
        self.log = (self.output / 'evaluation_log.jsonl').open('x')

    def evaluate(self, positions, cell, label='evaluation'):
        if self.count >= self.max_evaluations:
            raise RuntimeError('Model evaluation budget exhausted')
        atom_count = len(positions)
        positions = ((positions @ np.linalg.inv(cell)) % 1) @ cell
        started = time.monotonic()
        outputs = tuple(np.asarray(value) for value in self.potential.eval(
            positions.reshape(1, -1), cell.reshape(1, 9), [0] * atom_count, atomic=True))
        expected = [(1, 1), (1, atom_count, 3), (1, 9), (1, atom_count, 1), (1, atom_count, 9)]
        if [value.shape for value in outputs] != expected or not all(np.isfinite(value).all() for value in outputs):
            raise ValueError('Nonfinite or invalid model output')
        energy = float(outputs[0][0, 0])
        forces = outputs[1][0]
        virial = outputs[2][0].reshape(3, 3)
        if abs(outputs[3].sum() - energy) > atom_count * 1e-6:
            raise ValueError('Atomic energy sum mismatch')
        if np.max(np.abs(outputs[4].sum(axis=1)[0] - virial.reshape(9))) > 1e-4:
            raise ValueError('Atomic virial sum mismatch')
        self.count += 1
        result = {'energy_ev': energy, 'forces': forces, 'virial': virial,
                  'atom_energy': outputs[3][0, :, 0], 'atom_virial': outputs[4][0],
                  'fmax': float(np.linalg.norm(forces, axis=1).max()),
                  'pressure_gpa': float(np.trace(virial) / (3 * np.linalg.det(cell)) * EV_A3_TO_GPA)}
        self.log.write(json.dumps({'count': self.count, 'label': label, 'atoms': atom_count,
                                  'energy_ev': energy, 'fmax': result['fmax'],
                                  'pressure_gpa': result['pressure_gpa'],
                                  'seconds': time.monotonic() - started}) + '\n')
        self.log.flush()
        if self.count % 20 == 0:
            print(json.dumps({'evaluation_count': self.count, 'label': label,
                              'elapsed': time.monotonic() - self.started}), flush=True)
        return result

    def close(self):
        self.log.close()
        self.potential.sess.close()


def relax(calculator, positions, cell, label, force_tolerance=1e-4, max_iterations=400):
    initial = positions.copy()
    history = []
    write_structure(calculator.output / (label + '_initial'), initial, cell)

    def objective(flat):
        current = flat.reshape(-1, 3)
        result = calculator.evaluate(current, cell, label)
        history.append({'evaluation': len(history), 'energy_ev': result['energy_ev'], 'fmax': result['fmax']})
        return result['energy_ev'], -result['forces'].reshape(-1)

    optimized = minimize(objective, initial.reshape(-1), jac=True, method='L-BFGS-B',
                         options={'gtol': force_tolerance / 10, 'ftol': 1e-15,
                                  'maxiter': max_iterations, 'maxfun': 900, 'maxls': 30})
    final = optimized.x.reshape(-1, 3)
    result = calculator.evaluate(final, cell, label + '_final')
    write_structure(calculator.output / (label + '_final'), final, cell)
    np.savez(calculator.output / (label + '_arrays.npz'), initial=initial, final=final, cell=cell,
             forces=result['forces'], atom_energy=result['atom_energy'], atom_virial=result['atom_virial'])
    summary = {'label': label, 'atoms': len(final), 'energy_ev': result['energy_ev'],
               'initial_energy_ev': history[0]['energy_ev'], 'fmax_ev_per_angstrom': result['fmax'],
               'force_tolerance_ev_per_angstrom': force_tolerance, 'converged': result['fmax'] <= force_tolerance,
               'optimizer_success': bool(optimized.success), 'optimizer_message': str(optimized.message),
               'iterations': int(optimized.nit), 'evaluations': len(history),
               'pressure_gpa': result['pressure_gpa'], 'history': history}
    save(calculator.output / (label + '_relaxation.json'), summary)
    return final, summary
