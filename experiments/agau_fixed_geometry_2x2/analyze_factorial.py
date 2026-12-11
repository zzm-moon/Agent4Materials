"""Analyze a complete, previously verified 2x2 fixed-geometry experiment.
No cluster access, resubmission, fitting, or modification of source evidence.
"""
import argparse
import json
from pathlib import Path
import numpy as np

EDGES = [('P14', 'P15', 'k mesh at sigma=0.02 Ry'),
         ('P16', 'P17', 'k mesh at sigma=0.01 Ry'),
         ('P14', 'P16', 'smearing at k=3'),
         ('P15', 'P17', 'smearing at k=4')]
ENERGIES = ('deltaF_ev', 'deltaE_ev', 'delta_minus_TS_ev')

def analyze(data):
    if data['status'] != 'VERIFIED_LOCAL_SENSITIVITY' or set(data['runs']) != {'P14','P15','P16','P17'}:
        raise ValueError('Four verified corners are required; partial data cannot pass.')
    runs = data['runs']
    expected = {'P14':(3,0.02),'P15':(4,0.02),'P16':(3,0.01),'P17':(4,0.01)}
    for k, pair in expected.items():
        if (runs[k]['k_grid'], runs[k]['degauss_ry']) != pair:
            raise ValueError('Wrong factorial corner '+k)
        for kind in ('near','far'):
            a = np.asarray(runs[k]['rows'][kind]['forces_ev_A'], dtype=float)
            if a.shape != (31,3) or not np.isfinite(a).all():
                raise ValueError('Malformed force array')
        if not all(np.isfinite(runs[k][e]) for e in ENERGIES):
            raise ValueError('Nonfinite energy')
    edges=[]
    for a,b,label in EDGES:
        x={'from':a,'to':b,'label':label,'energy_change_ev':{e:runs[b][e]-runs[a][e] for e in ENERGIES},'forces':{}}
        for kind in ('near','far'):
            d=np.asarray(runs[b]['rows'][kind]['forces_ev_A'])-np.asarray(runs[a]['rows'][kind]['forces_ev_A'])
            at,component=np.unravel_index(np.abs(d).argmax(),d.shape)
            x['forces'][kind]={'max_abs_component_ev_A':float(np.abs(d).max()),'rms_component_ev_A':float(np.sqrt(np.mean(d*d))), 'max_vector_norm_ev_A':float(np.linalg.norm(d,axis=1).max()),'largest_change_atom_1based':int(at+1),'largest_change_component':'xyz'[component], 'below_005_reference':bool(np.abs(d).max()<=0.005)}
        x['below_2meV_reference']=bool(abs(x['energy_change_ev']['deltaF_ev'])<=0.002)
        edges.append(x)
    interaction={e:runs['P17'][e]-runs['P16'][e]-runs['P15'][e]+runs['P14'][e] for e in ENERGIES}
    force_interaction={}
    for kind in ('near','far'):
        q={k:np.asarray(v['rows'][kind]['forces_ev_A']) for k,v in runs.items()}
        d=q['P17']-q['P16']-q['P15']+q['P14']
        force_interaction[kind]={'max_abs_component_ev_A':float(np.abs(d).max()),'rms_component_ev_A':float(np.sqrt(np.mean(d*d)))}
    return {'status':'COMPLETE_2X2_LOCAL_SENSITIVITY','edges':edges,'interaction_definition':'P17-P16-P15+P14; algebraic interaction, not a statistical significance test', 'interaction_ev':interaction,'force_interaction':force_interaction, 'all_edges_below_energy_reference':all(e['below_2meV_reference'] for e in edges), 'all_edges_below_force_reference':all(e['forces'][s]['below_005_reference'] for e in edges for s in ('near','far')), 'threshold_scope':'P15/P16/P17 baseline comparisons retain their original predeclared targets. Additional factorial edges use those same values as descriptive references, not new retrospectively declared acceptance tests.', 'limitations':['Two meshes and two widths do not establish a converged limit.','Two fixed geometries, not eight independent material samples.','MPI ranks differ between k3 and k4; numerical attribution is not uniquely isolated.','No geometry reoptimization at changed mesh or smearing.','Finite periodic cell, fixed functional and pseudopotentials; no global MLIP accuracy certification.']}

def render(data,result,dest):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    keys=['P14','P15','P16','P17']; runs=data['runs']
    labels=[f'{k}\nk={runs[k]["k_grid"]}, sigma={runs[k]["degauss_ry"]}' for k in keys]
    fig,axes=plt.subplots(1,3,figsize=(16,5),layout='constrained')
    ax=axes[0]
    for e,label in [('deltaF_ev','QE delta F'),('deltaE_ev','QE delta E (internal)')]:
        ax.plot(range(4),[1000*runs[k][e] for k in keys],'o-',label=label)
    ax.axhline(1000*data['mlip_same_geometry_delta_ev'],linestyle='--',color='gray',label='MLIP, same geometries')
    ax.set_xticks(range(4),labels); ax.set_ylabel('far - near (meV)');ax.set_title('Energy differences');ax.legend(fontsize=8)
    ax=axes[1]
    for kind,color in [('near','#1878a8'),('far','#d88920')]:
        ax.plot(range(4),[e['forces'][kind]['max_abs_component_ev_A'] for e in result['edges']],'o-',label=kind,color=color)
    ax.axhline(.005,ls='--',color='red',label='0.005 comparison reference')
    ax.set_xticks(range(4),[e['from']+' to\n'+e['to'] for e in result['edges']]);ax.set_ylabel('max matched force component change (eV/A)');ax.set_title('Force sensitivity');ax.legend(fontsize=8)
    ax=axes[2]
    vals=[1000*result['interaction_ev'][e] for e in ENERGIES]
    ax.bar(['delta F','delta E','delta (-TS)'],vals,color=['#1878a8','#d88920','#6d9159']);ax.axhline(0,color='gray',lw=.8)
    for i,v in enumerate(vals): ax.annotate(f'{v:+.3f}',(i,v),xytext=(0,5 if v>=0 else -12),textcoords='offset points',ha='center')
    ax.set_ylabel('P17 - P16 - P15 + P14 (meV)');ax.set_title('Mesh / smearing interaction')
    fig.suptitle('Ag30Au1 + vacancy: fixed 31-atom periodic cell | local sensitivity, NOT convergence certification')
    fig.savefig(dest/'sensitivity.png',dpi=170);fig.savefig(dest/'sensitivity.svg');plt.close(fig)

def main():
    p=argparse.ArgumentParser();p.add_argument('input',type=Path);p.add_argument('output',type=Path);p.add_argument('--plot',action='store_true');a=p.parse_args()
    data=json.loads(a.input.read_text(encoding='utf-8-sig'));result=analyze(data);a.output.mkdir(parents=True,exist_ok=True)
    (a.output/'factorial_analysis.json').write_text(json.dumps(result,indent=2,allow_nan=False)+'\n',encoding='utf-8')
    if a.plot: render(data,result,a.output)
    print(json.dumps(result,indent=2))
if __name__=='__main__':main()
