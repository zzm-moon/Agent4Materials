"""Deterministic diagnostic subset of the public TRAINING archive, not a holdout."""

import argparse
import hashlib
import io
import json
import tarfile
import zipfile
from collections import defaultdict
from pathlib import Path, PurePosixPath

import numpy as np

from binary_core import ELEMENTS, save


ARCHIVE_SHA256 = 'b8a3389c5ab639cec1b36f62d30477d5c460b222e0ad809826464f9d1213bc2d'


def select(archive, output):
    if hashlib.sha256(archive.read_bytes()).hexdigest() != ARCHIVE_SHA256:
        raise ValueError('Training archive identity mismatch')
    output.mkdir(parents=True, exist_ok=False)
    groups = defaultdict(list)
    payload = {}
    selected = []
    with zipfile.ZipFile(archive) as outer:
        with tarfile.open(fileobj=io.BytesIO(outer.read('AgAu-nanoalloy/AgAuD3.tar'))) as inner:
            members = {entry.name: entry for entry in inner.getmembers() if entry.isfile()}
            def text(name):
                return inner.extractfile(members[name]).read().decode('utf-8')
            def array(name):
                return np.load(io.BytesIO(inner.extractfile(members[name]).read()), allow_pickle=False)
            for name in sorted(members):
                if not name.endswith('/set.000/coord.npy'):
                    continue
                system = str(PurePosixPath(name).parent.parent)
                names = text(system + '/type_map.raw').split()
                local_types = np.fromstring(text(system + '/type.raw'), sep=' ', dtype=int)
                if not 1 <= len(local_types) <= 500 or not set(names).issubset(ELEMENTS):
                    raise ValueError('Unexpected training type map or atom budget')
                symbols = [names[index] for index in local_types]
                composition = symbols[0] if len(set(symbols)) == 1 else 'mixed'
                bundle = 'seed_bundle' if system.startswith('init/') else 'alloy_iteration_bundle'
                groups[(composition, bundle)].append((system, names, local_types))
            for group, systems in sorted(groups.items()):
                indices = sorted(set(np.linspace(0, len(systems) - 1, min(4, len(systems))).astype(int)))
                for index in indices:
                    system, names, local_types = systems[index]
                    identifier = 'sample_%03d' % len(selected)
                    atom_count = len(local_types)
                    arrays = {field: array(system + '/set.000/' + field + '.npy') for field in ['coord', 'box', 'energy', 'force', 'virial']}
                    frames = len(arrays['coord'])
                    values = {'positions': arrays['coord'][0].reshape(atom_count, 3),
                              'cell': arrays['box'][0].reshape(3, 3),
                              'types': np.array([ELEMENTS.index(names[index]) for index in local_types], dtype=int),
                              'energy': np.asarray(arrays['energy'][0]).reshape(()),
                              'forces': arrays['force'][0].reshape(atom_count, 3),
                              'virial': arrays['virial'][0].reshape(3, 3)}
                    payload.update({identifier + '_' + key: value for key, value in values.items()})
                    selected.append({'sample_id': identifier, 'system': system, 'frame_index': 0,
                                     'system_frames': frames, 'stratum': list(group), 'atoms': atom_count,
                                     'origin_stage': 'iteration' if any(part.startswith('iter.') for part in PurePosixPath(system).parts) else 'initial',
                                     'original_type_map': names, 'model_type_map': ELEMENTS,
                                     'Au_count': int(np.sum(values['types'] == 1))})
    np.savez(output / 'selected_training_frames.npz', **payload)
    save(output / 'selection.json', {'archive_sha256': ARCHIVE_SHA256, 'nested_member': 'AgAu-nanoalloy/AgAuD3.tar',
        'selection_rule': 'Lexicographic systems, four evenly spaced indices per composition/top-level-bundle stratum, frame zero; frozen before inference',
        'strata_system_counts': {'/'.join(group): len(systems) for group, systems in groups.items()},
        'samples': selected, 'independence': 'Public training data; NOT an independent test',
        'npz_sha256': hashlib.sha256((output / 'selected_training_frames.npz').read_bytes()).hexdigest()})
    print('Selected', len(selected), 'training frames; not a holdout')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--archive', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    select(args.archive, args.output)
