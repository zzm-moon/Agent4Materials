"""Bounded, explicit-type evaluation for the audited Ag-Au graph."""

import hashlib
import json
import time
from pathlib import Path

import numpy as np


ORIGINAL_SHA256 = 'c836cb3ddaffe5c3500f716d189c1c287b219b6d94fe00c1c7ec8dc6a69ded8a'
ELEMENTS = ['Ag', 'Au']
EV_A3_TO_GPA = 160.2176634


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def save(path, value):
    def native(item):
        if isinstance(item, np.ndarray):
            return item.tolist()
        if isinstance(item, np.generic):
            return item.item()
        raise TypeError(type(item).__name__)
    Path(path).write_text(json.dumps(value, indent=2, allow_nan=False, default=native), encoding='utf-8')


def fcc(lattice, repeats):
    basis = np.array([[0, 0, 0], [0, .5, .5], [.5, 0, .5], [.5, .5, 0]])
    positions = np.concatenate([(basis + [axis_x, axis_y, axis_z]) * lattice
                                for axis_x in range(repeats) for axis_y in range(repeats)
                                for axis_z in range(repeats)])
    return positions, np.eye(3) * lattice * repeats


def distances(positions, center, cell):
    fractional = (positions - center) @ np.linalg.inv(cell)
    fractional -= np.rint(fractional)
    if not np.allclose(cell, np.diag(np.diag(cell)), atol=1e-12):
        raise ValueError('Distance helper requires an orthogonal cell')
    return np.linalg.norm(fractional @ cell, axis=1)


def validate_structure(positions, cell, types):
    positions, cell, types = np.asarray(positions), np.asarray(cell), np.asarray(types)
    if positions.ndim != 2 or positions.shape[1] != 3 or not 1 <= len(positions) <= 500:
        raise ValueError('Invalid coordinate shape or atom budget')
    if cell.shape != (3, 3) or not np.isfinite(cell).all() or np.linalg.det(cell) <= 0:
        raise ValueError('Invalid right-handed cell')
    if not np.isfinite(positions).all() or types.shape != (len(positions),):
        raise ValueError('Invalid positions or type array length')
    if types.dtype.kind not in 'iu' or not np.isin(types, [0, 1]).all():
        raise ValueError('Types must be explicit integer indices in [Ag, Au]')


def binding_energy(perfect, substitution, vacancy, pair):
    return substitution + vacancy - pair - perfect


def solute_sites(positions, cell):
    radii = distances(positions, positions[0], cell)
    shells = np.unique(np.round(radii[radii > 1e-8], 8))
    if len(shells) < 4:
        raise ValueError('Insufficient shells for near/far comparison')
    indices = [0, 1, 2, len(shells) - 1]
    return [{'label': 'shell_%d' % (index + 1) if index != len(shells) - 1 else 'far',
             'shell': index + 1, 'site_index': int(np.flatnonzero(np.isclose(radii, shells[index], atol=1e-7, rtol=0))[0]),
             'distance_angstrom': float(shells[index])} for index in indices]


class Calculator:
    def __init__(self, model, expected_sha256, output, max_evaluations=1000):
        if digest(model) != expected_sha256:
            raise ValueError('Model hash mismatch')
        import deepmd
        from deepmd.infer import DeepPot
        if deepmd.__version__ != '2.1.0':
            raise RuntimeError('Only audited DeePMD-kit 2.1.0 is supported')

        class AuditedLegacyDeepPot(DeepPot):
            def _get_tensor(self, tensor_name, attr_name=None):
                try:
                    return super()._get_tensor(tensor_name, attr_name)
                except KeyError:
                    if (tensor_name, attr_name) != ('o_descriptor:0', 't_descriptor'):
                        raise
                    self.t_descriptor = None
                    return None

            def eval_descriptor(self, *args, **kwargs):
                if self.t_descriptor is None:
                    raise NotImplementedError('No descriptor export; no placeholder is fabricated')
                return super().eval_descriptor(*args, **kwargs)

        self.potential = AuditedLegacyDeepPot(str(model), auto_batch_size=False)
        if self.potential.get_ntypes() != 2 or self.potential.get_type_map() != ELEMENTS:
            self.potential.sess.close()
            raise ValueError('Explicit model type map must be [Ag, Au]')
        self.output = Path(output)
        self.count, self.maximum = 0, max_evaluations
        self.log = (self.output / 'evaluations.jsonl').open('x', encoding='utf-8')

    def evaluate(self, positions, cell, types, label='evaluation'):
        validate_structure(positions, cell, types)
        if self.count >= self.maximum:
            raise RuntimeError('Evaluation budget exhausted')
        started = time.monotonic()
        positions = np.asarray(positions, dtype=float)
        cell = np.asarray(cell, dtype=float)
        types = np.asarray(types, dtype=int)
        wrapped = ((positions @ np.linalg.inv(cell)) % 1) @ cell
        values = tuple(np.asarray(value) for value in self.potential.eval(
            wrapped.reshape(1, -1), cell.reshape(1, 9), types.tolist(), atomic=True))
        count = len(types)
        if [value.shape for value in values] != [(1, 1), (1, count, 3), (1, 9), (1, count, 1), (1, count, 9)]:
            raise ValueError('Unexpected output shapes')
        if not all(np.isfinite(value).all() for value in values):
            raise ValueError('Nonfinite prediction')
        energy, forces, virial = float(values[0][0, 0]), values[1][0], values[2][0].reshape(3, 3)
        energy_sum_error = float(abs(values[3].sum() - energy))
        virial_sum_error = float(np.max(abs(values[4].sum(axis=1)[0] - values[2][0])))
        if energy_sum_error > 1e-6 or virial_sum_error > 1e-5:
            raise ValueError('Atomic output sum mismatch')
        self.count += 1
        result = {'energy_ev': energy, 'forces': forces, 'virial_ev': virial,
                  'fmax_ev_per_angstrom': float(np.linalg.norm(forces, axis=1).max()),
                  'pressure_gpa': float(np.trace(virial) / np.linalg.det(cell) / 3 * EV_A3_TO_GPA),
                  'atomic_energy_sum_error_ev': energy_sum_error, 'atomic_virial_sum_error_ev': virial_sum_error}
        self.log.write(json.dumps({'evaluation': self.count, 'label': label, 'atoms': count,
                                   'energy_ev': energy, 'fmax_ev_per_angstrom': result['fmax_ev_per_angstrom'],
                                   'seconds': time.monotonic() - started}) + '\n')
        self.log.flush()
        return result

    def close(self):
        self.log.close()
        self.potential.sess.close()
