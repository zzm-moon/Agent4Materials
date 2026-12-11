"""Combine verified partial-parent + fresh continuation with the converged far branch."""
import argparse,json,pathlib
import numpy as np
from qe_reference import digest
from relax_evidence import parse_relax
from relax_trajectory import evaluated_geometries
from relax_pair_analysis import analyze,relaxation_input,displacement

def verify_restart_geometry(parent_input, child_input, evaluated):
    parent, pc=relaxation_input(parent_input); child, cc=relaxation_input(child_input)
    if parent['signature']!=child['signature'] or pc!=cc or child['labels']!=evaluated['labels']:
        raise ValueError('Continuation changes physical method, controls or labels')
    if not np.allclose(child['positions_angstrom'],evaluated['positions_angstrom'],rtol=0,atol=1e-12):
        raise ValueError('Continuation does not start from last evaluated geometry')
    return parent,child

def analyze_continuation(parent, child, baseline):
    parent=pathlib.Path(parent);child=pathlib.Path(child)
    parent_report=analyze(parent,baseline)
    base=json.loads(pathlib.Path(baseline).read_text())
    pr=json.loads((parent/'request.json').read_text()); cr=json.loads((child/'request.json').read_text())
    receipt=json.loads((child/'results.json').read_text())
    if receipt['status']=='RUNNING':
        scheduler=child/'scheduler_reconciliation.json'
        if not scheduler.exists(): raise ValueError('Continuation still running')
        verified=json.loads(scheduler.read_text())
        if verified.get('state')!='COMPLETED' or verified.get('exit_code')!='0:0': raise ValueError('Scheduler does not verify successful completion')
        receipt=dict(receipt,status='COMPLETE',completion_reconciled_from_scheduler=True)
    if len(cr['tasks'])!=1 or len(receipt['results'])!=1: raise ValueError('Expected exactly one continuation')
    task=cr['tasks'][0];raw=receipt['results'][0];name='Ag_small_near_relax'
    if task['name']!=name or raw['name']!=name: raise ValueError('Unexpected continuation task')
    pp=parent/'tasks'/name; cp=child/'tasks'/name
    if digest(pp/'pw.out')!=task['parent_output_sha256'] or digest(pp/'pw.in')!=task['parent_input_sha256']: raise ValueError('Parent identity mismatch')
    for f,k in [('pw.in','input_sha256'),('pw.out','output_sha256'),('pw.err','stderr_sha256')]:
        expected=task[k] if f=='pw.in' else raw[k]
        if digest(cp/f)!=expected: raise ValueError('Continuation evidence hash mismatch: '+f)
    if pr['binary_sha256']!=cr['binary_sha256']: raise ValueError('QE binary changed')
    for symbol,meta in pr['pseudopotentials'].items():
        cm=cr['pseudopotentials'][symbol]
        if digest(child/'pseudos'/cm['file'])!=meta['sha256'] or cm['sha256']!=meta['sha256']: raise ValueError('Pseudopotential changed')
    initial,_=relaxation_input((pp/'pw.in').read_text())
    p_raw=next(x for x in json.loads((parent/'results.json').read_text())['results'] if x['name']==name)
    p_parsed=parse_relax((pp/'pw.out').read_text(),p_raw['process_returncode'],initial['labels'])
    evaluated=evaluated_geometries((pp/'pw.out').read_text(),initial,p_parsed['scf_records'])[-1]
    original,restart=verify_restart_geometry((pp/'pw.in').read_text(),(cp/'pw.in').read_text(),evaluated)
    if evaluated['scf_index']!=task['parent_scf_index']: raise ValueError('Parent SCF index mismatch')
    near=parse_relax((cp/'pw.out').read_text(),raw['process_returncode'],initial['labels'])
    fp=parent/'tasks/Ag_small_far_relax'
    far_raw=next(x for x in json.loads((parent/'results.json').read_text())['results'] if x['name']=='Ag_small_far_relax')
    far=parse_relax((fp/'pw.out').read_text(),far_raw['process_returncode'],base['far']['geometry']['labels'])
    if near['program_versions']!=far['program_versions']: raise ValueError('Version mismatch')
    first=near['scf_records'][0] if near['scf_records'] else None
    replay=first['energy_ev']-evaluated['energy_ev'] if first else None
    force_replay=float(np.max(np.abs(np.asarray(first['forces_ev_per_angstrom'])-np.asarray(p_parsed['scf_records'][-1]['forces_ev_per_angstrom'])))) if first and first['complete_scf_force_record'] else None
    reasons=['near:'+s for s in near['rejection_reasons']]+['far:'+s for s in far['rejection_reasons']]
    if replay is None or abs(replay)>1e-5: reasons.append('restart_energy_not_reproduced_within_1e-5_eV')
    if force_replay is None or force_replay>1e-4: reasons.append('restart_force_not_reproduced_within_1e-4_eV_A')
    accepted=not reasons
    result={'accepted_relaxed_pair':accepted,'rejection_reasons':reasons,'definition':'Delta F = F_far - F_near; same 31-atom fixed periodic cell, finite electronic smearing','baseline_delta_ev':parent_report['baseline_delta_ev'],'mlip_relaxed_delta_ev':parent_report['mlip_relaxed_delta_ev'],'restart_energy_difference_ev':replay,'restart_force_component_difference_ev_A':force_replay,'relaxed_delta_ev':None,'records':{'near':near,'far':far},'provenance':{'parent_request_sha256':digest(parent/'request.json'),'continuation_request_sha256':digest(child/'request.json'),'parent_near_output_sha256':digest(pp/'pw.out'),'near_output_sha256':digest(cp/'pw.out'),'far_output_sha256':digest(fp/'pw.out'),'scheduler_reconciliation':str(child/'scheduler_reconciliation.json') if (child/'scheduler_reconciliation.json').exists() else None},'limitations':parent_report['limitations']+['Near continuation used a fresh BFGS and converged at the supplied initial geometry; no optimizer history was carried across the restart.'],'paper_reproduction':False,'finite_size_converged':False}
    if accepted:
        result['relaxed_delta_ev']=far['final_energy_ev']-near['final_energy_ev']
        result['relaxation_effect_on_delta_ev']=result['relaxed_delta_ev']-result['baseline_delta_ev']
        result['reference_minus_mlip_delta_ev']=result['relaxed_delta_ev']-result['mlip_relaxed_delta_ev']
        for key,v in [('near',near),('far',far)]:
            v['energy_change_from_mlip_geometry_ev']=v['final_energy_ev']-base[key]['parsed']['energy_ev']
            v['displacement_from_mlip_geometry']=displacement(base[key]['geometry']['positions_angstrom'],v['final_positions_angstrom'],base[key]['geometry']['signature']['cell_angstrom'])
    return result

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--parent',required=True);p.add_argument('--child',required=True);p.add_argument('--baseline',required=True);p.add_argument('--output',required=True);a=p.parse_args()
    value=analyze_continuation(a.parent,a.child,a.baseline);pathlib.Path(a.output).write_text(json.dumps(value,indent=2,allow_nan=False),encoding='utf-8');print(json.dumps({k:v for k,v in value.items() if k!='records'},indent=2))
