"""Offline, fail-closed P15/P17/P19/P20 numerical-sensitivity analysis."""
import argparse
import json
import math
from pathlib import Path
import numpy as np

FIELDS = ('F_ev', 'E_internal_ev', 'minus_TS_ev')
NAMES = ('delta_F_meV', 'delta_E_internal_meV', 'delta_minus_TS_meV')
CORNERS = {'P15': ([4,4,4], .02), 'P17': ([4,4,4], .01), 'P19': ([5,5,5], .01), 'P20': ([5,5,5], .02)}
EDGES = [('k4_to_k5_sigma002','P15','P20'), ('k4_to_k5_sigma001','P17','P19'), ('sigma001_to_sigma002_k4','P17','P15'), ('sigma001_to_sigma002_k5','P19','P20')]
CHECKS = ('same_ordered_geometries','same_scientific_inputs_except_k_sigma','same_recorded_binary_pseudo_hashes','all_mpi_ranks_16')

def finite(v):
    return isinstance(v, (int,float)) and not isinstance(v,bool) and math.isfinite(v)

def forces(v):
    if not isinstance(v,list) or len(v)!=31 or any(not isinstance(row,list) or len(row)!=3 or not all(finite(x) for x in row) for row in v):
        raise ValueError('Expected finite numeric 31x3 atom-matched forces')
    return np.asarray(v,dtype=float)

def validate(d):
    if d.get('status')!='VERIFIED_K4_K5_MATRIX' or set(d.get('runs',{}))!=set(CORNERS):
        raise ValueError('A complete verified four-corner matrix is required')
    t=d['predeclared_targets']
    if t['deltaF_change_ev_target']!=.002 or t['max_force_component_change_ev_A_target']!=.005:
        raise ValueError('Frozen sensitivity targets changed')
    if any(d.get('verification',{}).get(k) is not True for k in CHECKS):
        raise ValueError('Missing input identity verification')
    for name,(grid,sigma) in CORNERS.items():
        r=d['runs'][name]
        if r['mpi_ranks']!=16 or r['k_grid']!=grid or r['degauss_ry']!=sigma:
            raise ValueError('Incorrect corner configuration')
        if r['binary_sha256']!=d['runs']['P20']['binary_sha256'] or r['pseudo_sha256']!=d['runs']['P20']['pseudo_sha256']:
            raise ValueError('Recorded software or pseudopotential identity mismatch')
        if set(r['rows'])!={'near','far'}:
            raise ValueError('Missing or extra geometry')
        for row in r['rows'].values():
            if row.get('accepted') is not True or row.get('process_returncode')!=0 or row.get('job_done') is not True:
                raise ValueError('Unaccepted SCF output')
            a=row.get('scf_accuracy_ry')
            if not finite(a) or not 0<=a<=1e-10:
                raise ValueError('Strict SCF target not met')
            if not all(finite(row.get(k)) for k in FIELDS):
                raise ValueError('Nonfinite or missing energy')
            forces(row.get('forces_ev_A'))
            # QE printed precision can cause sub-micro-eV differences.
            if abs(row['F_ev']-row['E_internal_ev']-row['minus_TS_ev'])>1e-6:
                raise ValueError('F = internal E + minus_TS consistency failure')

def analyze(d):
    validate(d)
    runs=d['runs']
    pairs={name:{key:1000*(r['rows']['far'][field]-r['rows']['near'][field]) for key,field in zip(NAMES,FIELDS)} for name,r in runs.items()}
    edges={}
    for edge,a,b in EDGES:
        changes={key:pairs[b][key]-pairs[a][key] for key in NAMES}
        f={}
        for kind in ('near','far'):
            delta=forces(runs[b]['rows'][kind]['forces_ev_A'])-forces(runs[a]['rows'][kind]['forces_ev_A'])
            index=np.unravel_index(np.abs(delta).argmax(),delta.shape)
            maximum=float(np.abs(delta).max())
            f[kind]={'max_abs_component_ev_A':maximum,'rms_component_ev_A':float(np.sqrt(np.mean(delta**2))),'atom_1based':int(index[0]+1),'component':'xyz'[index[1]],'target_pass':maximum<=.005}
        edges[edge]={'from':a,'to':b,'energy_change_meV':changes,'forces':f,'energy_target_pass':abs(changes['delta_F_meV'])<=2,'force_target_pass':all(v['target_pass'] for v in f.values())}
        edges[edge]['joint_target_pass']=edges[edge]['energy_target_pass'] and edges[edge]['force_target_pass']
    interaction={key:(pairs['P20'][key]-pairs['P15'][key])-(pairs['P19'][key]-pairs['P17'][key]) for key in NAMES}
    return {'status':('LOCAL_TARGETS_PASSED_NOT_ACCURACY_CERTIFICATION' if all(v['joint_target_pass'] for v in edges.values()) else 'COMPLETE_LOCAL_SENSITIVITY_NOT_CONVERGED'),'units':{'pair_values':'meV','edge_energy_changes':'meV','force_component_changes':'eV/angstrom'},'pair_values_meV':pairs,'edges':edges,'interaction_meV':interaction,'interaction_convention':'(P20-P15)-(P19-P17); each P denotes far-minus-near pair value','all_edges_joint_target_pass':all(v['joint_target_pass'] for v in edges.values()),'targets':{'absolute_edge_delta_F_meV':2,'max_matched_force_component_ev_A':.005},'limitations':['Two ordered periodic geometries; P20 adds no independent geometry.','All four corners use 16 MPI ranks. Older k3/k4 rank differences do not apply here.','Targets are local sensitivity criteria, not measured errors or MLIP acceptance criteria.','Interaction is an algebraic contrast, not statistical proof or a physical-mechanism identification.']}

def render(result,destination):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    fig,ax=plt.subplots(1,3,figsize=(15,4.8),layout='constrained')
    for sigma,names,color in [(.01,['P17','P19'],'#2166ac'),(.02,['P15','P20'],'#d98b16')]:
        ax[0].plot([4,5],[result['pair_values_meV'][n]['delta_F_meV'] for n in names],'o-',label=f'sigma={sigma} Ry',color=color)
    ax[0].set(xticks=[4,5],xlabel='k grid (k x k x k)',ylabel='far - near F (meV)',title='Four corners, all 16 MPI');ax[0].legend()
    labels=['k @ .02','k @ .01','sigma @ k4','sigma @ k5']
    edges=list(result['edges'].values())
    ax[1].bar(range(4),[e['energy_change_meV']['delta_F_meV'] for e in edges],color='#d98b16')
    ax[1].axhspan(-2,2,color='#48a56a',alpha=.25,label='+/-2 meV target')
    ax[1].set(xticks=range(4),xticklabels=labels,ylabel='change in pair F (meV)',title='All four energy edges fail');ax[1].legend()
    for kind in ['near','far']:ax[2].plot(range(4),[e['forces'][kind]['max_abs_component_ev_A'] for e in edges],'o-',label=kind)
    ax[2].axhline(.005,color='red',ls='--',label='0.005 eV/A target')
    ax[2].set(xticks=range(4),xticklabels=labels,ylabel='max matched force change (eV/A)',title='k5 smearing force edge passes');ax[2].legend(fontsize=8)
    for a in ax[1:]:a.tick_params(axis='x',labelrotation=15)
    fig.suptitle('Ag30Au1 | fixed geometries | local numerical sensitivity, NOT MLIP accuracy')
    for ext in ['png','svg']:fig.savefig(destination/f'four_corner_summary.{ext}',dpi=170)
    plt.close(fig)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('observations',type=Path);p.add_argument('output',type=Path);p.add_argument('--plot',action='store_true');a=p.parse_args()
    result=analyze(json.loads(a.observations.read_text(encoding='utf-8-sig')))
    a.output.mkdir(parents=True,exist_ok=True)
    (a.output/'p20_analysis.json').write_text(json.dumps(result,indent=2,allow_nan=False)+'\n',encoding='utf-8')
    if a.plot:render(result,a.output)
    print(json.dumps({k:v for k,v in result.items() if k not in ['limitations','edges']},indent=2))
