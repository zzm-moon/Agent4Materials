import argparse
import hashlib
import inspect
import json
import os
import pathlib
import platform
import sys
import time
import traceback
from datetime import datetime, timezone


def digest(path):
    return hashlib.sha256(pathlib.Path(path).read_bytes()).hexdigest()


def save(path, value):
    temporary = path.with_suffix('.tmp')
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False), encoding='utf-8')
    temporary.replace(path)


def run(args, report):
    import deepmd
    import numpy as np
    import tensorflow as tensorflow
    from deepmd.infer import DeepPot
    from deepmd.infer.deep_eval import DeepEval
    from legacy_adapter_v2_candidate import CuLegacyBoxShapeDeepPot as CuLegacyDeepPot

    gates = json.loads(args.gates.read_text())
    watched = {'original': args.original, 'converted': args.model,
               'deep_pot_source': inspect.getfile(DeepPot), 'deep_eval_source': inspect.getfile(DeepEval)}
    before = {name: digest(path) for name, path in watched.items()}
    report['hashes_before'] = before
    report['environment'] = {'python': sys.version, 'executable': sys.executable,
                             'numpy': np.__version__, 'tensorflow': tensorflow.__version__,
                             'deepmd': deepmd.__version__, 'hostname': platform.node(),
                             'job_id': os.environ.get('SLURM_JOB_ID'),
                             'cpu_affinity': sorted(os.sched_getaffinity(0))}
    for name, value in before.items():
        if value != gates[name + '_sha256']:
            raise RuntimeError('Pinned identity mismatch: ' + name)
    save(args.output / 'result.json', report)
    potential = CuLegacyDeepPot(str(args.model))
    try:
        report['model'] = {'ntypes': int(potential.get_ntypes()), 'type_map': potential.get_type_map(),
                           'rcut_angstrom': float(potential.get_rcut()),
                           'descriptor_export_available': potential.t_descriptor is not None,
                           'type_assignment_basis': 'one type plus official Cu model card; no inferred element map'}
        if report['model']['ntypes'] != 1 or report['model']['type_map'] not in ([], ['Cu']):
            raise ValueError('Not the expected one-type Cu model')
        if potential.get_dim_fparam() != 0 or potential.get_dim_aparam() != 0 or potential.has_efield:
            raise ValueError('Unexpected additional model inputs')
        if potential.modifier_type is not None:
            raise ValueError('Unexpected model modifier')
        outputs = {name: {'tensor': getattr(potential, name).name,
                          'dtype': getattr(potential, name).dtype.name}
                   for name in ('t_energy', 't_force', 't_virial', 't_ae', 't_av')}
        report['output_tensors'] = outputs
        checks = report['checks'] = {}
        probe = object.__new__(CuLegacyDeepPot)
        probe.load_prefix = 'load'

        class MissingGraph:
            def get_tensor_by_name(self, name):
                raise KeyError(name)

        probe.graph = MissingGraph()
        probe._get_tensor('o_descriptor:0', 't_descriptor')
        rejected = []
        for attribute, tensor in potential.tensors.items():
            if attribute == 't_descriptor':
                continue
            try:
                probe._get_tensor(tensor, attribute)
            except KeyError:
                rejected.append(attribute)
            else:
                raise AssertionError('Required tensor was accepted when missing: ' + tensor)
        for tensor, attribute in [('o_descriptor:0', None), ('o_descriptor:0', 'wrong_attr'),
                                  ('o_force:0', 't_descriptor')]:
            try:
                probe._get_tensor(tensor, attribute)
            except KeyError:
                rejected.append(str((tensor, attribute)))
            else:
                raise AssertionError('Optional allowance was broader than the exact descriptor pair')
        try:
            probe.eval_descriptor(None, None, None)
        except NotImplementedError:
            checks['descriptor_request_explicitly_rejected'] = True
        else:
            raise AssertionError('Missing descriptor did not fail explicitly')
        report['negative_contract_cases'] = rejected
        checks['required_tensors_strict'] = True
        checks['descriptor_export_missing_as_expected'] = potential.t_descriptor is None
        basis = np.array([[0, 0, 0], [0, .5, .5], [.5, 0, .5], [.5, .5, 0]], dtype=float)
        lattice = gates['initial_lattice_angstrom']
        coordinates = np.concatenate([(basis + [axis_x, axis_y, axis_z]) * lattice
                                      for axis_x in range(2) for axis_y in range(2) for axis_z in range(2)])
        cell = np.eye(3) * lattice * 2
        types = [0] * len(coordinates)
        if len(coordinates) != gates['atom_count']:
            raise AssertionError('Unexpected atom count')
        perturbed = coordinates.copy()
        perturbed[0] += [.031, -.023, .017]
        perturbed[17] += [-.011, .019, -.013]
        perturbed %= 2 * lattice
        save(args.output / 'structures.json', {'element': 'Cu', 'pbc': [True] * 3, 'relaxed': False,
             'initial_lattice_angstrom': lattice, 'cell_angstrom': cell.tolist(), 'types': types,
             'perfect_angstrom': coordinates.tolist(), 'perturbed_angstrom': perturbed.tolist()})
        evaluations = []
        report['evaluations'] = evaluations

        def evaluate(label, positions, box=cell):
            if len(evaluations) >= gates['max_model_evaluations']:
                raise RuntimeError('Evaluation budget exhausted')
            values = tuple(np.asarray(value) for value in potential.eval(
                positions.reshape(1, -1), box.reshape(1, 9), types, atomic=True))
            expected = [(1, 1), (1, 32, 3), (1, 9), (1, 32, 1), (1, 32, 9)]
            if [value.shape for value in values] != expected or not all(np.isfinite(value).all() for value in values):
                raise ValueError('Invalid shapes or nonfinite output for ' + label)
            evaluations.append({'label': label, 'energy_ev': float(values[0][0, 0]),
                                'max_force_ev_per_angstrom': float(np.linalg.norm(values[1][0], axis=1).max()),
                                'virial_ev': values[2][0].tolist()})
            save(args.output / 'evaluations.json', evaluations)
            return values

        def compare(label, first, second):
            differences = [float(np.max(np.abs(left - right))) for left, right in zip(first[:3], second[:3])]
            passed = (differences[0] / 32 <= gates['energy_tolerance_ev_per_atom']
                      and differences[1] <= gates['force_tolerance_ev_per_angstrom']
                      and differences[2] <= gates['virial_tolerance_ev'])
            report.setdefault('comparisons', {})[label] = {'max_abs_differences_E_F_V': differences, 'pass': passed}
            checks[label] = passed

        perfect = evaluate('perfect', coordinates)
        compare('perfect_repeat', perfect, evaluate('perfect_repeat', coordinates))
        disturbed = evaluate('perturbed', perturbed)
        compare('perturbed_repeat', disturbed, evaluate('perturbed_repeat', perturbed))
        np.savez(args.output / 'singlepoint_arrays.npz', energy=perfect[0], force=perfect[1], virial=perfect[2],
                 atom_energy=perfect[3], atom_virial=perfect[4], perturbed_energy=disturbed[0],
                 perturbed_force=disturbed[1], perturbed_virial=disturbed[2],
                 perturbed_atom_energy=disturbed[3], perturbed_atom_virial=disturbed[4])
        for label, values in [('perfect', perfect), ('perturbed', disturbed)]:
            checks[label + '_atomic_energy_sum'] = bool(abs(values[3].sum() - values[0][0, 0]) / 32 <= gates['energy_tolerance_ev_per_atom'])
            checks[label + '_atomic_virial_sum'] = bool(np.max(np.abs(values[4].sum(axis=1) - values[2])) <= gates['virial_tolerance_ev'])
            checks[label + '_net_force_zero'] = bool(np.max(np.abs(values[1].sum(axis=1))) <= gates['force_tolerance_ev_per_angstrom'])
        shifted = (perturbed + [.371, .239, .417]) % (2 * lattice)
        compare('translation', disturbed, evaluate('translated', shifted))
        order = np.random.RandomState(20261201).permutation(32)
        permuted = evaluate('permuted', perturbed[order])
        restored = (permuted[0], permuted[1][:, np.argsort(order), :], permuted[2])
        compare('permutation', disturbed, restored)
        rotation = np.array([[0, -1, 0], [1, 0, 0], [0, 0, 1]], dtype=float)
        rotated = evaluate('rotated_cubic_90deg', (perturbed @ rotation.T) % (2 * lattice))
        expected_rotation = (disturbed[0], disturbed[1] @ rotation.T,
                             (rotation @ disturbed[2].reshape(3, 3) @ rotation.T).reshape(1, 9))
        compare('cubic_rotation', expected_rotation, rotated)
        finite_differences = []
        for step in gates['force_fd_steps_angstrom']:
            for axis in range(3):
                plus, minus = perturbed.copy(), perturbed.copy()
                plus[0, axis] += step
                minus[0, axis] -= step
                high = evaluate('force_plus_%s_%s' % (axis, step), plus)[0][0, 0]
                low = evaluate('force_minus_%s_%s' % (axis, step), minus)[0][0, 0]
                numerical = float(-(high - low) / (2 * step))
                predicted = float(disturbed[1][0, 0, axis])
                error = abs(numerical - predicted)
                tolerance = gates['force_fd_atol_ev_per_angstrom'] + gates['force_fd_rtol'] * abs(predicted)
                finite_differences.append({'axis': axis, 'step_angstrom': step, 'numerical_force': numerical,
                                          'predicted_force': predicted, 'abs_error': error, 'tolerance': tolerance})
                checks['force_derivative_%s_%s' % (axis, step)] = error <= tolerance
        report['force_finite_differences'] = finite_differences
        strain_differences = []
        trace = float(np.trace(disturbed[2].reshape(3, 3)))
        for step in gates['strain_fd_steps']:
            high = evaluate('strain_plus_%s' % step, perturbed * (1 + step), cell * (1 + step))[0][0, 0]
            low = evaluate('strain_minus_%s' % step, perturbed * (1 - step), cell * (1 - step))[0][0, 0]
            numerical = float(-(high - low) / (2 * step))
            error = abs(numerical - trace)
            tolerance = gates['trace_virial_fd_atol_ev'] + gates['trace_virial_fd_rtol'] * abs(trace)
            strain_differences.append({'step': step, 'negative_energy_strain_derivative_ev': numerical,
                                      'trace_virial_ev': trace, 'abs_error_ev': error, 'tolerance_ev': tolerance})
            checks['virial_trace_derivative_%s' % step] = error <= tolerance
        report['strain_finite_differences'] = strain_differences
        report['hashes_after'] = {name: digest(path) for name, path in watched.items()}
        checks['model_and_library_files_unchanged'] = report['hashes_after'] == before
        checks['all_evaluations_finite_and_shapes_valid'] = True
        report['model_evaluation_count'] = len(evaluations)
        report['status'] = 'ENGINEERING_AND_SELF_CONSISTENCY_PASS' if all(checks.values()) else 'VALIDATION_FAIL'
        report['limitations'] = ['No comparison against an original-version runtime or DFT reference',
                                 'No equation of state, relaxation, vacancy, training or Agent run',
                                 '3.63 angstrom is an initial input, not an equilibrium result',
                                 'Finite differences cover atom 0 xyz and hydrostatic strain only',
                                 'A small periodic cell checks the interface, not size convergence']
    finally:
        potential.sess.close()


def main():
    parser = argparse.ArgumentParser()
    for name in ('model', 'original', 'gates', 'output'):
        parser.add_argument('--' + name, type=pathlib.Path, required=True)
    args = parser.parse_args()
    args.output.mkdir(exist_ok=False)
    started = time.monotonic()
    report = {'status': 'STARTED', 'scientific_validation': False,
              'started_at_utc': datetime.now(timezone.utc).isoformat()}
    save(args.output / 'result.json', report)
    try:
        run(args, report)
    except Exception as error:
        report.update(status='FAILED', error_type=type(error).__name__, error=str(error), traceback=traceback.format_exc())
        traceback.print_exc()
    report['elapsed_seconds'] = time.monotonic() - started
    report['ended_at_utc'] = datetime.now(timezone.utc).isoformat()
    save(args.output / 'result.json', report)
    print(json.dumps({'status': report['status'], 'elapsed_seconds': report['elapsed_seconds'],
                      'checks': report.get('checks', {}), 'error': report.get('error')}, indent=2), flush=True)
    return 0 if report['status'] == 'ENGINEERING_AND_SELF_CONSISTENCY_PASS' else 1


if __name__ == '__main__':
    raise SystemExit(main())
