import argparse, hashlib, json
from pathlib import Path


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('root', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    records = []
    for kind in ('near', 'far'):
        parent = args.root / 'experiments/agau_fixed_geometry_2x2/inputs/P17' / kind / 'pw.in'
        child = args.root / 'experiments/agau_fixed_geometry_3rd_k/inputs/P18' / kind / 'pw.in'
        parent_text = parent.read_text(encoding='utf-8-sig')
        child_text = child.read_text(encoding='utf-8-sig')
        assert '4 4 4 0 0 0' in parent_text
        assert '5 5 5 0 0 0' in child_text
        assert parent_text.replace('4 4 4 0 0 0', '5 5 5 0 0 0') == child_text
        records.append({'kind': kind, 'parent_sha256': sha256(parent), 'child_sha256': sha256(child)})
    args.output.write_text(json.dumps({'status': 'PREPARED_NOT_EXECUTED', 'records': records}, indent=2) + '\n', encoding='utf-8')


if __name__ == '__main__':
    main()
