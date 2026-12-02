import argparse
import hashlib
import importlib.util
import json
import pathlib


def save_json(path, value):
    path.write_text(json.dumps(value, indent=2, allow_nan=False), encoding='utf-8')


def convert(original, upstream, output):
    import numpy as np
    from deepmd.env import tf
    from google.protobuf import text_format

    expected_model = 'af467cda5c477a7b8eb6d4b2398e7588ec73b8656d1bd34d7042b22691bacb44'
    expected_source = 'aa21690a8de398d665c154dfdd4bb911aaa835536c8532925a4f3abb721c4999'
    if hashlib.sha256(original.read_bytes()).hexdigest() != expected_model:
        raise ValueError('Unexpected original model hash')
    if hashlib.sha256(upstream.read_bytes()).hexdigest() != expected_source:
        raise ValueError('Unexpected converter source hash')
    original_graph = tf.GraphDef()
    original_graph.ParseFromString(original.read_bytes())
    if not any(node.op == 'DescrptNorot' for node in original_graph.node):
        raise ValueError('This adapter only supports the audited legacy graph')
    if any(node.name == 'model_attr/model_version' for node in original_graph.node):
        raise ValueError('Unexpected pre-existing model version node')
    specification = importlib.util.spec_from_file_location('audited_upstream_converter', str(upstream))
    converter = importlib.util.module_from_spec(specification)
    specification.loader.exec_module(converter)
    intermediate = output.parent / 'tmp' / 'conversion.pbtxt'
    intermediate.write_text(text_format.MessageToString(original_graph), encoding='utf-8')
    transformations = ['convert_dp012_to_dp10', 'convert_dp10_to_dp11',
                       'convert_dp12_to_dp13', 'convert_dp13_to_dp20', 'convert_dp20_to_dp21']
    for transformation in transformations:
        getattr(converter, transformation)(str(intermediate))
    converted_graph = tf.GraphDef()
    text_format.Merge(intermediate.read_text(encoding='utf-8'), converted_graph)
    converted_nodes = {node.name: node for node in converted_graph.node}
    if len(converted_nodes) != len(converted_graph.node):
        raise ValueError('Duplicate node names after conversion')
    renames = [('DescrptNorot', 'DescrptSeA'), ('ProdForceNorot', 'ProdForceSeA'),
               ('ProdVirialNorot', 'ProdVirialSeA'), ('t_rcut', 'descrpt_attr/rcut'),
               ('t_ntypes', 'descrpt_attr/ntypes'), ('atom_energy_test', 'o_atom_energy'),
               ('atom_virial_test', 'o_atom_virial'), ('energy_test', 'o_energy'),
               ('force_test', 'o_force'), ('virial_test', 'o_virial'),
               ('DescrptSeA', 'ProdEnvMatA'), ('DescrptSeR', 'ProdEnvMatR'),
               ('TabulateFusion', 'TabulateFusionSeA'),
               ('TabulateFusionGrad', 'TabulateFusionSeAGrad'),
               ('TabulateFusionGradGrad', 'TabulateFusionSeAGradGrad')]
    constant_checks = []
    for node in original_graph.node:
        if node.op != 'Const':
            continue
        mapped = node.name
        for previous_name, current_name in renames:
            mapped = mapped.replace(previous_name, current_name)
        converted_node = converted_nodes[mapped]
        before = tf.make_ndarray(node.attr['value'].tensor)
        after = tf.make_ndarray(converted_node.attr['value'].tensor)
        same = before.dtype == after.dtype and before.shape == after.shape and np.array_equal(before, after)
        constant_checks.append({'original_node': node.name, 'converted_node': mapped, 'unchanged': bool(same)})
        if not same:
            raise ValueError('Original constant changed: ' + node.name)
    version = converted_nodes['model_attr/model_version'].attr['value'].tensor.string_val[0].decode()
    if version != '1.1':
        raise ValueError('Unexpected converted graph version: ' + version)
    converted_path = output / 'Cu-dpgen-model.converted-dp21.pb'
    with converted_path.open('xb') as stream:
        stream.write(converted_graph.SerializeToString())
    converted_path.chmod(0o400)
    conversion = {'status': 'CONVERTED_CONSTANTS_UNCHANGED', 'original_sha256': expected_model,
                  'converted_sha256': hashlib.sha256(converted_path.read_bytes()).hexdigest(),
                  'converter_source_sha256': expected_source,
                  'source_graph_family_inferred': '0.12; official detector uses DescrptNorot',
                  'target_graph_model_version': version, 'transformations': transformations,
                  'original_constant_count': len(constant_checks), 'constant_checks': constant_checks,
                  'original_graph_node_count': len(original_graph.node),
                  'converted_graph_node_count': len(converted_graph.node),
                  'adapter_difference': 'Parse/serialize GraphDef without importing obsolete ops; call unmodified upstream text transformations.',
                  'old_runtime_numerical_equivalence_tested': False,
                  'limitations': 'Unchanged constants do not prove cross-runtime numerical equivalence. Original graph cannot execute in this environment.'}
    save_json(output / 'conversion_manifest.json', conversion)
    return converted_path


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='Prepare the audited legacy model from separately obtained upstream files')
    parser.add_argument('--original', type=pathlib.Path, required=True)
    parser.add_argument('--upstream', type=pathlib.Path, required=True)
    parser.add_argument('--output', type=pathlib.Path, required=True)
    arguments = parser.parse_args()
    arguments.output.mkdir(parents=True, exist_ok=False)
    (arguments.output.parent / 'tmp').mkdir(exist_ok=False)
    model = convert(arguments.original, arguments.upstream, arguments.output)
    expected = 'ca4f6bf253998012e41d3a2d33c5d0d27ee9ba1a374ec520027bb6d899d3d0b5'
    if hashlib.sha256(model.read_bytes()).hexdigest() != expected:
        raise RuntimeError('Converted bytes differ from the archived model; stop before inference')
    print(model.name + ': verified converted model SHA256')
