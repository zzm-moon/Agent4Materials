"""Fail-closed comparison of one frozen k4 -> k5 near/far pair.
No cluster access, job submission, fitting or alteration of raw evidence.
"""
import argparse,json,math
from pathlib import Path

def finite(x):
    return isinstance(x,(int,float)) and not isinstance(x,bool) and math.isfinite(x)

def force_array(a):
    if not isinstance(a,list) or len(a)!=31 or any(not isinstance(r,list) or len(r)!=3 or not all(finite(x) for x in r) for r in a):
        raise ValueError('Expected finite, atom-matched 31x3 force array')
    return a

def analyze(d):
    if set(d['rows']) != {'near','far'} or d['mpi_ranks']!=16:
        raise ValueError('Wrong pair or MPI configuration')
    target=d['frozen_targets']
    if target['deltaF_change_ev_target']!=0.002 or target['max_force_component_change_ev_A_target']!=0.005:
        raise ValueError('Frozen targets were changed')
    rows=d['rows']; parent=d['parent']
    if parent['cpus']!=16 or parent['k_grid']!=4 or parent['degauss_ry']!=0.01:
        raise ValueError('Wrong parent calculation')
    complete=all(r['accepted'] is True for r in rows.values())
    attempt=d.get('attempt','P18')
    expected=attempt+('_TWO_SCF_ACCEPTED' if complete else '_INCOMPLETE_NO_PAIR_ENERGY')
    if d['status']!=expected: raise ValueError('Contradictory execution status')
    out={'status':'INCOMPLETE_REFERENCE_TEST','job_id':d['job_id'],'deltaF_ev':None,'deltaE_ev':None,'delta_minus_TS_ev':None,'energy_change_ev':None,'force_changes':None,'energy_target_pass':None,'force_target_pass':None,'local_sensitivity_pass':None,'limitations':['Two fixed periodic configurations, not dilute-limit binding energy.','A successful local sensitivity test is not global MLIP validation.','No k4 MPI-repeat was performed; older 8-rank/16-rank comparisons remain confounded.','Historical Cu strict-array 103/104 result is not modified.']}
    for kind,row in rows.items():
        if row['accepted']:
            if not row.get('strict_1e_minus_10_ry') or not all(finite(row.get(k)) for k in ('F_ev','E_internal_ev','minus_TS_ev')):
                raise ValueError('Accepted row lacks strict SCF or finite energies')
            force_array(row['forces_ev_A'])
        elif any(row.get(k) is not None for k in ('F_ev','E_internal_ev','minus_TS_ev','forces_ev_A')):
            raise ValueError('Rejected row must not expose unconverged values as accepted results')
    if not complete:
        out['reason']='At least one SCF failed or was gated. No paired energy or target decision is available.'
        return out
    energies={'deltaF_ev':'F_ev','deltaE_ev':'E_internal_ev','delta_minus_TS_ev':'minus_TS_ev'}
    for key,field in energies.items(): out[key]=rows['far'][field]-rows['near'][field]
    out['energy_change_ev']={key:out[key]-parent[key] for key in energies}
    out['force_changes']={}
    for kind,row in rows.items():
        a=force_array(row['forces_ev_A']); b=force_array(parent['rows'][kind]['forces_ev_A'])
        dif=[[x-y for x,y in zip(ar,br)] for ar,br in zip(a,b)]
        coords=max(((i,j) for i in range(31) for j in range(3)),key=lambda ij:abs(dif[ij[0]][ij[1]]))
        maximum=abs(dif[coords[0]][coords[1]])
        out['force_changes'][kind]={'max_abs_component_ev_A':maximum,'rms_component_ev_A':math.sqrt(sum(x*x for r in dif for x in r)/93),'max_vector_norm_ev_A':max(math.sqrt(sum(x*x for x in r)) for r in dif),'atom_1based':coords[0]+1,'component':'xyz'[coords[1]],'target_pass':maximum<=0.005}
    out['energy_target_pass']=abs(out['energy_change_ev']['deltaF_ev'])<=0.002
    out['force_target_pass']=all(v['target_pass'] for v in out['force_changes'].values())
    out['local_sensitivity_pass']=out['energy_target_pass'] and out['force_target_pass']
    out['status']='LOCAL_TARGETS_PASSED' if out['local_sensitivity_pass'] else 'LOCAL_TARGETS_FAILED'
    return out

if __name__=='__main__':
    p=argparse.ArgumentParser(); p.add_argument('observations',type=Path); p.add_argument('output',type=Path); a=p.parse_args()
    result=analyze(json.loads(a.observations.read_text(encoding='utf-8')))
    a.output.write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8'); print(json.dumps(result,indent=2))
