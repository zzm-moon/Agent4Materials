import argparse, hashlib, json
from pathlib import Path


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('root', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    parent_request = json.loads((args.root / 'experiments/agau_fixed_geometry_2x2/request_template_source.json').read_text(encoding='utf-8')) if (args.root / 'experiments/agau_fixed_geometry_2x2/request_template_source.json').exists() else None
    records = []
    for kind in ('near', 'far'):
        parent = args.root / 'experiments/agau_fixed_geometry_2x2/inputs/P17' / kind / 'pw.in'
        child = args.root / 'experiments/agau_fixed_geometry_3rd_k/inputs/P18' / kind / 'pw.in'
        parent_text = parent.read_text(encoding='utf-8-sig')
        child_text = child.read_text(encoding='utf-8-sig')
        assert parent_text.replace('4 4 4 0 0 0', '5 5 5 0 0 0') == child_text
        records.append({'kind': kind, 'parent_sha256': sha256(parent), 'child_sha256': sha256(child)})
    request = json.loads((args.root / 'experiments/agau_fixed_geometry_3rd_k/request.json').read_text(encoding='utf-8-sig'))
    assert request['status'] == 'PREPARED_NOT_EXECUTED'
    assert request['slurm_walltime_seconds'] == 1800
    assert request['automatic_retries'] == 0 and request['max_submissions'] == 1
    assert request['cpus'] == 16 and len(request['tasks']) == 2
    for task, record in zip(request['tasks'], records):
        assert task['input_sha256'] == record['child_sha256']
        assert task['parent_input_sha256'] == record['parent_sha256']
    args.output.write_text(json.dumps({'status': 'PREPARED_NOT_EXECUTED', 'records': records}, indent=2) + '\n', encoding='utf-8')


if __name__ == '__main__':
    main()
