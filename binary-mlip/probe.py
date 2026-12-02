"""Audit and convert a specific graph, then test binary inference numerics."""

import argparse
import os
import signal
import time
import traceback
from collections import Counter
from pathlib import Path

import numpy as np

from binary_core import Calculator, ELEMENTS, ORIGINAL_SHA256, digest, fcc, save


def audit_and_convert(model, output):
    if digest(model) != ORIGINAL_SHA256:
        raise ValueError('Original graph hash mismatch')
    import deepmd
    from deepmd.env import tf
    from deepmd.utils.convert import convert_12_to_21
    if deepmd.__version__ != '2.1.0':
        raise RuntimeError('Unexpected runtime')
    graph = tf.GraphDef()
    graph.ParseFromString(model.read_bytes())
    nodes = {node.name: node for node in graph.node}
    type_map = tf.make_ndarray(nodes['model_attr/tmap'].attr['value'].tensor).item().decode().split()
    number_types = int(tf.make_ndarray(nodes['descrpt_attr/ntypes'].attr['value'].tensor))
    ops = Counter(node.op for node in graph.node)
    save(output / 'original_graph_metadata.json', {'type_map': type_map, 'ntypes': number_types,
         'node_count': len(nodes), 'operations': dict(ops),
         'descriptor_attributes': sorted(nodes['DescrptSeA'].attr) if 'DescrptSeA' in nodes else []})
    if type_map != ELEMENTS or number_types != 2 or 'model_attr/model_version' in nodes:
        raise ValueError('Graph does not match the inspected legacy identity')
    descriptor_nodes = [node for node in graph.node if node.op == 'DescrptSeA']
    legacy_ops = ['DescrptSeA', 'ProdForceSeA', 'ProdVirialSeA']
    if len(descriptor_nodes) != 1 or any(ops[name] != 1 for name in legacy_ops):
        raise ValueError('Not the audited 1.2-compatible descriptor/force/virial graph')
    if any('T' in node.attr for node in graph.node if node.op in legacy_ops):
        raise ValueError('Unexpected explicit precision attribute in the audited 1.2 graph')
    if nodes['t_coord'].attr['dtype'].type != tf.float64.as_datatype_enum:
        raise ValueError('Expected double precision coordinate input')
    original_directory = Path.cwd()
    os.chdir(output)
    converted = output / 'AgAu-converted-dp21.pb'
    try:
        convert_12_to_21(str(model), str(converted))
    finally:
        os.chdir(original_directory)
    changed = tf.GraphDef()
    changed.ParseFromString(converted.read_bytes())
    converted_nodes = {node.name: node for node in changed.node}
    allowed_renames = [('DescrptSeA', 'ProdEnvMatA'), ('DescrptSeR', 'ProdEnvMatR')]
    matched = []
    for original in graph.node:
        expected = type(original)()
        expected.CopyFrom(original)
        if expected.op in legacy_ops:
            expected.attr['T'].type = tf.float64.as_datatype_enum
        for before, after in allowed_renames:
            expected.name = expected.name.replace(before, after)
            expected.op = expected.op.replace(before, after)
            for index, value in enumerate(expected.input):
                expected.input[index] = value.replace(before, after)
        if expected != converted_nodes.get(expected.name):
            raise ValueError('Conversion changed an unapproved node: ' + original.name)
        matched.append(expected.name)
    if set(converted_nodes) - set(matched) != {'model_attr/model_version'}:
        raise ValueError('Unexpected extra nodes after conversion')
    version = tf.make_ndarray(converted_nodes['model_attr/model_version'].attr['value'].tensor).item().decode()
    if version != '1.1':
        raise ValueError('Incorrect converted graph version')
    audit = {'original_sha256': digest(model), 'converted_sha256': digest(converted),
             'ntypes': number_types, 'type_map': type_map, 'original_node_count': len(nodes),
             'converted_node_count': len(converted_nodes), 'original_operations': dict(ops),
             'converted_model_version': version, 'unchanged_nodes_modulo_official_renames': len(matched),
             'conversion': 'deepmd.utils.convert.convert_12_to_21', 'deepmd_version': deepmd.__version__,
             'precision_attributes_added_by_official_converter': legacy_ops,
             'exported_descriptor_present': 'o_descriptor' in nodes,
             'rcut_angstrom': float(tf.make_ndarray(nodes['descrpt_attr/rcut'].attr['value'].tensor))}
    save(output / 'graph_audit.json', audit)
    return converted, audit


def run(model, output, report):
    from scipy.optimize import minimize_scalar
    converted, audit = audit_and_convert(model, output)
    report['graph_audit'] = audit
    calculator = Calculator(converted, audit['converted_sha256'], output, 160)
    try:
        positions, cell = fcc(4.15, 2)
        generator = np.random.default_rng(20261202)
        positions += generator.normal(0, 0.025, positions.shape)
        types = np.arange(len(positions)) % 2
        reference = calculator.evaluate(positions, cell, types, 'mixed_reference')
        translation = calculator.evaluate(positions + [1.32, -2.78, 0.57], cell, types, 'translation')
        permutation = generator.permutation(len(types))
        permuted = calculator.evaluate(positions[permutation], cell, types[permutation], 'permutation')
        angle = .371
        rotation = np.array([[np.cos(angle), -np.sin(angle), 0], [np.sin(angle), np.cos(angle), 0], [0, 0, 1]])
        rotated = calculator.evaluate(positions @ rotation.T, cell @ rotation.T, types, 'rotation')
        errors = {
            'translation_energy_ev': abs(reference['energy_ev'] - translation['energy_ev']),
            'translation_force_ev_per_angstrom': np.max(abs(reference['forces'] - translation['forces'])),
            'permutation_energy_ev': abs(reference['energy_ev'] - permuted['energy_ev']),
            'permutation_force_ev_per_angstrom': np.max(abs(reference['forces'][permutation] - permuted['forces'])),
            'rotation_energy_ev': abs(reference['energy_ev'] - rotated['energy_ev']),
            'rotation_force_ev_per_angstrom': np.max(abs(reference['forces'] @ rotation.T - rotated['forces'])),
            'rotation_virial_ev': np.max(abs(rotation @ reference['virial_ev'] @ rotation.T - rotated['virial_ev'])),
            'net_force_ev_per_angstrom': np.linalg.norm(reference['forces'].sum(axis=0)),
        }
        finite_difference = []
        for atom, component in [(0, 0), (1, 2), (7, 1)]:
            for delta in [1e-4, 1e-5]:
                energies = []
                for sign in [-1, 1]:
                    moved = positions.copy()
                    moved[atom, component] += sign * delta
                    energies.append(calculator.evaluate(moved, cell, types, 'force_fd')['energy_ev'])
                estimated = -(energies[1] - energies[0]) / (2 * delta)
                finite_difference.append({'atom': atom, 'component': component, 'step_angstrom': delta,
                                          'force_ev_per_angstrom': reference['forces'][atom, component],
                                          'finite_difference_ev_per_angstrom': estimated,
                                          'absolute_error': abs(estimated - reference['forces'][atom, component])})
        delta = 1e-5
        strain_energies = []
        for sign in [-1, 1]:
            deformation = np.eye(3)
            deformation[0, 0] += sign * delta
            strain_energies.append(calculator.evaluate(positions @ deformation.T, cell @ deformation.T, types, 'virial_fd')['energy_ev'])
        errors['virial_energy_derivative_ev'] = abs((strain_energies[1] - strain_energies[0]) / (2 * delta) + reference['virial_ev'][0, 0])
        errors['force_finite_difference_ev_per_angstrom'] = max(item['absolute_error'] for item in finite_difference)
        limits = {key: 1e-6 for key in errors}
        limits.update(rotation_virial_ev=1e-5, virial_energy_derivative_ev=1e-4, force_finite_difference_ev_per_angstrom=1e-4)
        checks = {key: bool(value <= limits[key]) for key, value in errors.items()}
        report.update(errors=errors, limits=limits, checks=checks)
        save(output / 'invariance_samples.json', {'positions_angstrom': positions, 'cell_angstrom': cell, 'types': types,
             'reference': reference, 'translation': translation, 'permutation': permutation, 'permuted': permuted,
             'rotation': rotation, 'rotated': rotated, 'force_finite_difference': finite_difference,
             'strain_energies_ev': strain_energies, 'strain_step': delta})
        if not all(checks.values()):
            raise ValueError('Binary inference numerical check failed')
        endpoints = {}
        for element_index, element in enumerate(ELEMENTS):
            samples = []
            def energy_at_lattice(lattice):
                current_positions, current_cell = fcc(float(lattice), 2)
                value = calculator.evaluate(current_positions, current_cell, np.full(32, element_index, dtype=int), element + '_eos')
                samples.append({'lattice_angstrom': float(lattice), 'energy_ev_per_atom': value['energy_ev'] / 32,
                                'pressure_gpa': value['pressure_gpa'], 'fmax_ev_per_angstrom': value['fmax_ev_per_angstrom']})
                return value['energy_ev'] / 32
            for lattice in np.linspace(3.95, 4.25, 13):
                energy_at_lattice(lattice)
            optimum = minimize_scalar(energy_at_lattice, bounds=(3.95, 4.25), method='bounded', options={'xatol': 1e-7, 'maxiter': 40})
            energy_at_lattice(optimum.x)
            endpoints[element] = {'lattice_angstrom': float(optimum.x), 'energy_ev_per_atom': float(optimum.fun),
                                  'optimizer_success': bool(optimum.success), 'samples': samples,
                                  'reference_pressure_gpa': samples[-1]['pressure_gpa']}
            if not optimum.success or abs(samples[-1]['pressure_gpa']) > 0.01 or not 3.96 < optimum.x < 4.24:
                raise ValueError('Endpoint equilibrium not bracketed or converged')
        save(output / 'endpoints.json', endpoints)
        report.update(endpoints=endpoints, status='numerical_checks_pass', independent_accuracy='not_validated')
    finally:
        report['evaluations'] = calculator.count
        calculator.close()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--model', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    args.output = args.output.resolve()
    args.output.mkdir(parents=True, exist_ok=False)
    started = time.monotonic()
    report = {'status': 'started', 'scope': 'inference audit and endpoint fingerprint, not independent DFT validation'}
    try:
        def alarm_handler(signum, frame):
            raise TimeoutError('570 second internal walltime limit')
        signal.signal(signal.SIGALRM, alarm_handler)
        signal.alarm(570)
        run(args.model.resolve(), args.output, report)
    except Exception as error:
        report.update(status='failed', error=str(error), traceback=traceback.format_exc())
    finally:
        signal.alarm(0)
        report['elapsed_seconds'] = time.monotonic() - started
        save(args.output / 'result.json', report)
    print(report['status'], flush=True)
    return 0 if report['status'] == 'numerical_checks_pass' else 1


if __name__ == '__main__':
    raise SystemExit(main())
