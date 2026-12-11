"""Compare independently relaxed, fixed-cell QE near/far configurations.

No partial relaxation is allowed to supply a final contrast.  The initial
geometry and physical settings must match the archived SCF baseline.
"""
import argparse
import copy
import json
import pathlib
import re
import numpy as np
from pair_evidence import input_signature
from qe_reference import digest, write_json, validate_pseudo
from relax_evidence import parse_relax


def relaxation_input(text):
    if text.count("calculation='relax'") != 1:
        raise ValueError('Expected one fixed-cell relax calculation')
    ions = re.findall(r'&IONS\s*(.*?)^/\s*$', text, re.M | re.S)
    if len(ions) != 1 or re.sub(r'\s', '', ions[0]) != "ion_dynamics='bfgs',":
        raise ValueError('Unsupported ionic settings')
    controls = {}
    for key in ['nstep', 'etot_conv_thr', 'forc_conv_thr']:
        matches = re.findall(r'\b'+key+r'\s*=\s*([-+0-9.eEdD]+)\s*,', text)
        if len(matches) != 1:
            raise ValueError('Missing or repeated relaxation control: '+key)
        controls[key] = float(matches[0].lower().replace('d', 'e'))
    scf = re.sub(r'&IONS\s*.*?^/\s*\n', '', text, flags=re.M | re.S)
    scf = scf.replace("calculation='relax'", "calculation='scf'")
    scf = re.sub(r'\bnstep\s*=\s*[-+0-9.eEdD]+\s*,', 'nstep=1,', scf)
    for key in ['etot_conv_thr', 'forc_conv_thr']:
        scf = re.sub(r'\b'+key+r'\s*=\s*[-+0-9.eEdD]+\s*,', '', scf)
    return input_signature(scf), controls


def displacement(initial, final, cell):
    cell = np.asarray(cell, dtype=float)
    if cell.shape != (3, 3) or not np.allclose(cell, np.diag(np.diag(cell)), atol=1e-12, rtol=0) or np.any(np.diag(cell) <= 0):
        raise ValueError('This minimum-image displacement implementation requires an orthogonal positive cell')
    delta = np.asarray(final, dtype=float)-np.asarray(initial, dtype=float)
    if delta.shape != np.asarray(initial).shape or delta.ndim != 2 or delta.shape[1] != 3 or not np.isfinite(delta).all():
        raise ValueError('Invalid displacement arrays')
    lengths = np.diag(cell)
    delta -= lengths*np.rint(delta/lengths)
    norms = np.linalg.norm(delta, axis=1)
    centered = delta-delta.mean(axis=0)
    return {'atomic_displacements_angstrom': delta.tolist(),
            'max_displacement_angstrom': float(norms.max()),
            'rms_displacement_angstrom': float(np.sqrt(np.mean(norms**2))),
            'mean_translation_angstrom': delta.mean(axis=0).tolist(),
            'translation_removed_rms_angstrom': float(np.sqrt(np.mean(np.sum(centered**2, axis=1)))),
            'atom_mapping': 'same species order, fixed index correspondence; orthogonal-cell minimum image'}


def analyze(archive, baseline):
    archive = pathlib.Path(archive)
    request = json.loads((archive/'request.json').read_text())
    receipt = json.loads((archive/'results.json').read_text())
    baseline = json.loads(pathlib.Path(baseline).read_text())
    if not baseline['comparison']['accepted_pair']:
        raise ValueError('Baseline pair was not accepted')
    allreasons=[]; records={}; settings=[]; pseudo_identity={}
    for symbol, meta in request['pseudopotentials'].items():
        path=archive/'pseudos'/meta['file']
        if digest(path)!=meta['sha256']:
            raise ValueError('UPF bytes differ from request')
        pseudo_identity[symbol]={'file':meta['file'], 'sha256':digest(path), 'header':validate_pseudo(path, symbol)}
    for arrangement in ['near', 'far']:
        name='Ag_small_'+arrangement+'_relax'
        task=next(t for t in request['tasks'] if t['name']==name)
        raw=next((t for t in receipt['results'] if t['name']==name), None)
        if raw is None or 'output_sha256' not in raw:
            records[arrangement]={'accepted':False, 'rejection_reasons':['task_not_executed_or_no_receipt']}
            allreasons.append(arrangement+':not_executed'); continue
        folder=archive/'tasks'/name
        if digest(folder/'pw.in')!=task['input_sha256'] or digest(folder/'pw.out')!=raw['output_sha256'] or digest(folder/'pw.err')!=raw['stderr_sha256']:
            raise ValueError('Input/output/stderr archive hash mismatch')
        geometry, control=relaxation_input((folder/'pw.in').read_text())
        parent=baseline[arrangement]
        if geometry['signature']!=parent['geometry']['signature'] or geometry['labels']!=parent['geometry']['labels'] or not np.allclose(geometry['positions_angstrom'], parent['geometry']['positions_angstrom'], rtol=0, atol=1e-12):
            raise ValueError('Relaxation initial geometry or method differs from baseline')
        if request['binary_sha256']!=parent['binary_sha256']:
            raise ValueError('QE binary differs from baseline')
        for symbol, meta in parent['pseudopotentials'].items():
            if pseudo_identity[symbol]['sha256']!=meta['sha256']:
                raise ValueError('Baseline pseudo identity mismatch')
        settings.append(control)
        parsed=parse_relax((folder/'pw.out').read_text(), raw['process_returncode'], geometry['labels'])
        if parsed['program_versions']!=parent['parsed']['program_versions']:
            raise ValueError('QE banner differs from baseline')
        parsed['input_sha256']=task['input_sha256']; parsed['output_sha256']=raw['output_sha256']
        parsed['initial_geometry']=geometry; parsed['ionic_controls']=control
        parsed['initial_scf_energy_ev']=parsed['scf_records'][0]['energy_ev'] if parsed['scf_records'] else None
        if parsed['accepted']:
            parsed['displacement']=displacement(geometry['positions_angstrom'],parsed['final_positions_angstrom'],geometry['signature']['cell_angstrom'])
            parsed['relaxation_energy_change_ev']=parsed['final_energy_ev']-parsed['initial_scf_energy_ev']
        else:
            allreasons.extend(arrangement+':'+reason for reason in parsed['rejection_reasons'])
        records[arrangement]=parsed
    if len(settings)==2 and settings[0]!=settings[1]:
        allreasons.append('ionic_settings_mismatch')
    accepted=not allreasons
    contrast=None
    if accepted:
        contrast=records['far']['final_energy_ev']-records['near']['final_energy_ev']
    return {'accepted_relaxed_pair':accepted, 'rejection_reasons':allreasons,
            'definition':'Delta F = F_far - F_near, same finite fixed cell and composition',
            'relaxed_delta_ev':contrast,
            'baseline_delta_ev':baseline['comparison']['reference_delta_ev'],
            'relaxation_effect_on_delta_ev':None if contrast is None else contrast-baseline['comparison']['reference_delta_ev'],
            'mlip_relaxed_delta_ev':baseline['comparison']['mlip_delta_ev'],
            'reference_minus_mlip_delta_ev':None if contrast is None else contrast-baseline['comparison']['mlip_delta_ev'],
            'records':records, 'pseudopotentials':pseudo_identity,
            'provenance':{'request_sha256':digest(archive/'request.json'),'runtime_receipt_sha256':digest(archive/'results.json')},
            'limitations':['Finite 31-atom periodic cell; far is not infinite separation.',
                           'Fixed cell; no zero-pressure cell relaxation.',
                           'Finite-smearing QE total energy; not a zero-temperature extrapolation.',
                           'Two local configurations, not a global model accuracy benchmark.',
                           'Baseline numerical sensitivity does not prove convergence of the relaxed geometry.'],
            'paper_reproduction':False, 'finite_size_converged':False}


def main():
    p=argparse.ArgumentParser();p.add_argument('--archive',required=True);p.add_argument('--baseline',required=True);p.add_argument('--output',required=True)
    a=p.parse_args(); result=analyze(a.archive,a.baseline);write_json(a.output,result)
    print(json.dumps({k:v for k,v in result.items() if k not in ['records','pseudopotentials']},indent=2))

if __name__=='__main__':main()
