"""Evaluate the audited Ag-Au potential on independently evaluated DFT geometries."""
import json,pathlib,signal,time
import numpy as np
from binary_core import Calculator,digest,save,ELEMENTS

def main():
    root=pathlib.Path.cwd(); req=json.loads((root/'request.json').read_text());out=root/'output';out.mkdir(exist_ok=False)
    assert req['automatic_retries']==0 and req['max_evaluations']<=8
    assert digest(root/'geometries.json')==req['geometries_sha256']
    frames=json.loads((root/'geometries.json').read_text());assert 1<=len(frames)<=req['max_evaluations']
    def expired(a,b):raise TimeoutError('Internal 240-second limit')
    signal.signal(signal.SIGALRM,expired);signal.alarm(240);start=time.monotonic();calc=None
    try:
        calc=Calculator(req['model_path'],req['model_sha256'],out,req['max_evaluations']);records=[]
        for frame in frames:
            labels=frame['labels']; types=np.array([ELEMENTS.index(s) for s in labels],dtype=int)
            value=calc.evaluate(frame['positions_angstrom'],frame['cell_angstrom'],types,frame['name'])
            dft=np.asarray(frame['dft_forces_ev_A']);mlip=np.asarray(value['forces']); assert dft.shape==mlip.shape
            error=mlip-dft
            records.append(dict(frame,mlip_energy_ev=value['energy_ev'],mlip_forces_ev_A=mlip.tolist(),mlip_fmax_ev_A=value['fmax_ev_per_angstrom'],force_component_rmse_ev_A=float(np.sqrt(np.mean(error**2))),force_vector_rmse_ev_A=float(np.sqrt(np.mean(np.sum(error**2,axis=1)))),max_force_vector_error_ev_A=float(np.linalg.norm(error,axis=1).max())))
        pairs={}
        for role in ['mlip_relaxed','dft_relaxed']:
            selected={x['arrangement']:x for x in records if x['geometry_role']==role}
            if set(selected)=={'near','far'}:
                near,far=selected['near'],selected['far'];pairs[role]={'dft_delta_ev':far['dft_energy_ev']-near['dft_energy_ev'],'mlip_delta_ev':far['mlip_energy_ev']-near['mlip_energy_ev']}
                pairs[role]['mlip_minus_dft_delta_ev']=pairs[role]['mlip_delta_ev']-pairs[role]['dft_delta_ev']
        changes={}
        for arrangement in ['near','far']:
            selected={x['geometry_role']:x for x in records if x['arrangement']==arrangement}
            if set(selected)=={'mlip_relaxed','dft_relaxed'}:
                a,b=selected['mlip_relaxed'],selected['dft_relaxed'];changes[arrangement]={'dft_energy_change_ev':b['dft_energy_ev']-a['dft_energy_ev'],'mlip_energy_change_ev':b['mlip_energy_ev']-a['mlip_energy_ev']}
        result={'status':'completed','records':records,'same_geometry_pair_contrasts':pairs,'changes_along_dft_relaxation':changes,'evaluations':calc.count,'limitations':['Four structures only, not independent global accuracy assessment','No training, no adjusted model','DFT and MLIP absolute energies have different reference offsets; compare only within-method contrasts','Fixed 31-atom periodic cell; no dilute limit or cell relaxation']}
    except Exception as exc:result={'status':'failed','error':str(exc)}
    finally:
        signal.alarm(0)
        if calc is not None:calc.close()
    result.update(runtime_seconds=time.monotonic()-start,model_sha256=req['model_sha256']);save(root/'results.json',result)
    return 0 if result['status']=='completed' else 2
if __name__=='__main__':raise SystemExit(main())
