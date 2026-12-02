import ast
import hashlib
import json
import pathlib

import numpy as np


ROOT = pathlib.Path(__file__).resolve().parents[1]
RUNS = {'compatibility': '20261201_C01_box_compat',
        'baseline': '20261201_C03_materials_fix',
        'size': '20261201_C04_size',
        'extended': '20261201_C05_validation',
        'zero_pressure': '20261201_C06_zero_pressure'}


def read_json(path):
    return json.loads(path.read_text(encoding='utf-8'))


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def hash_file(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def safe_path(relative):
    resolved = (ROOT / relative).resolve()
    require(resolved.is_relative_to(ROOT), 'Path escapes public bundle: ' + relative)
    return resolved


def main():
    verified = 0
    for line in (ROOT / 'reproduction/SHA256SUMS').read_text(encoding='utf-8').splitlines():
        expected, relative = line.split('  ', 1)
        require(hash_file(safe_path(relative)) == expected, 'Public checksum mismatch: ' + relative)
        verified += 1
    publication = read_json(ROOT / 'reproduction/publication_manifest.json')
    for entry in publication['copied_files']:
        require(hash_file(safe_path(entry['published_path'])) == entry['published_sha256'],
                'Copied artifact differs from publication record: ' + entry['published_path'])
        if entry['byte_identical']:
            require(entry['source_sha256'] == entry['published_sha256'], 'False byte-identical claim')
    sources = list((ROOT / 'reproduction').rglob('*.py'))
    for path in sources:
        ast.parse(path.read_text(encoding='utf-8'), filename=path.name)
    replay_root = ROOT / 'data/20261201_C07_replay/output'
    workflow = read_json(replay_root / 'workflow.json')
    require(workflow['status'] == 'WORKFLOW_PASS', 'Archived workflow did not pass')
    require(len(workflow['stages']) == 5, 'Unexpected stage count')
    require(len(workflow['replay_comparisons']) == 5, 'Unexpected property comparison count')
    for name, entry in workflow['replay_comparisons'].items():
        difference = abs(entry['actual'] - entry['reference'])
        require(entry['pass'] and difference <= entry['tolerance'], 'Archived property failed: ' + name)
    for name, expected in workflow['script_sha256'].items():
        require(hash_file(ROOT / 'reproduction/executed' / name) == expected,
                'Executed source bytes differ: ' + name)
    recorded = read_json(ROOT / 'reproduction/provenance/replay_array_verification.json')
    expected_rows = {(row['stage'], row['file'], row['array']): row for row in recorded['arrays']}
    require(len(expected_rows) == 104, 'Unexpected recorded array count')
    checked = []
    failed = []
    for stage, run in RUNS.items():
        for path in sorted((ROOT / 'data' / run / 'output').glob('*.npz')):
            with np.load(path, allow_pickle=False) as before, np.load(replay_root / stage / path.name, allow_pickle=False) as after:
                require(set(before.files) == set(after.files), 'NPZ key mismatch: ' + path.name)
                for key in before.files:
                    reference = before[key]
                    actual = after[key]
                    identity = (stage, path.name, key)
                    require(identity in expected_rows, 'Unrecorded array: ' + str(identity))
                    record = expected_rows[identity]
                    require(reference.shape == actual.shape == tuple(record['shape']), 'Array shape mismatch')
                    require(np.isfinite(reference).all() and np.isfinite(actual).all(), 'Non-finite array data')
                    discrete = reference.dtype.kind in 'biu' or actual.dtype.kind in 'biu'
                    difference = float(np.any(reference != actual)) if discrete else float(np.max(np.abs(reference - actual)))
                    tolerance = 0.0 if discrete else 1e-6
                    passed = difference <= tolerance
                    require(record['absolute_tolerance'] == tolerance, 'Recorded threshold was changed')
                    require(abs(difference - record['max_absolute_difference']) <= 1e-12, 'Recorded difference mismatch')
                    require(passed == record['pass'], 'Recorded pass/fail mismatch')
                    checked.append(identity)
                    if not passed:
                        failed.append({'stage': stage, 'file': path.name, 'array': key,
                                       'max_absolute_difference': difference, 'absolute_tolerance': tolerance})
    require(set(checked) == set(expected_rows) and len(checked) == 104, 'Incomplete array coverage')
    require(len(failed) == 1 and failed[0]['stage'] == 'zero_pressure'
            and failed[0]['file'] == 'zero_pressure_conventional_n500_arrays.npz'
            and failed[0]['array'] == 'virial' and recorded['pass'] is False,
            'The known strict-array failure was not faithfully preserved')
    original_eos = np.loadtxt(ROOT / 'data' / RUNS['baseline'] / 'output/eos.csv', delimiter=',', skiprows=1)
    replay_eos = np.loadtxt(replay_root / 'baseline/eos.csv', delimiter=',', skiprows=1)
    require(original_eos.shape == replay_eos.shape and original_eos.shape[0] == 17, 'EOS shape mismatch')
    require(np.isfinite(original_eos).all() and np.isfinite(replay_eos).all(), 'Non-finite EOS data')
    require(float(np.max(np.abs(original_eos - replay_eos))) <= recorded['eos_tolerance'], 'EOS replay mismatch')
    diagnostic = read_json(ROOT / 'data/20261201_C08_replay_diagnostic/output/result.json')
    require(diagnostic['status'] == 'DIAGNOSTIC_PASS' and all(diagnostic['checks'].values()), 'Diagnostic evidence mismatch')
    for relative, expected in diagnostic['input_hashes'].items():
        require(hash_file(safe_path(relative)) == expected, 'Diagnostic input hash mismatch')
    summary = read_json(ROOT / 'results_20261202/summary.json')
    require(summary['strict_array_comparison_pass'] is False and summary['strict_array_total'] == len(checked)
            and len(summary['strict_array_failed']) == 1, 'Summary hides strict-array failure')
    print(json.dumps({'publication_integrity': 'PASS', 'checksummed_files': verified,
                      'copied_source_records': len(publication['copied_files']), 'python_sources_parsed': len(sources),
                      'property_checks_passed': 5, 'strict_arrays_passed': len(checked) - len(failed),
                      'strict_arrays_total': len(checked), 'strict_arrays_all_pass': False,
                      'retained_failure': failed, 'new_model_inference': False}, indent=2))


if __name__ == '__main__':
    main()
