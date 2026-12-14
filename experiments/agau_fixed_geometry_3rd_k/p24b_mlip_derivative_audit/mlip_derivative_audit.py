"""Run a bounded MLIP-only derivative and symmetry audit."""
import hashlib,json,pathlib,signal,time
import numpy as np
from binary_core import Calculator, fcc

def digest(path): return hashlib.sha256(path.read_bytes()).hexdigest()
def save(path,value):
    def native(item):
        if isinstance(item,np.ndarray): return item.tolist()
        if isinstance(item,np.generic): return item.item()
        raise TypeError(type(item).__name__)
    path.write_text(json.dumps(value,indent=2,allow_nan=False,default=native),encoding='utf-8')
def maxabs(a): return float(np.max(np.abs(a)))
def main():
    root=pathlib.Path.cwd(); req=json.loads((root/'request.json').read_text(encoding='utf-8')); out=root/'output'; out.mkdir(exist_ok=False)
    assert req['automatic_retries']==0 and req['max_evaluations']==24
    assert all(digest(root/'source'/n)==h for n,h in req['source_sha256'].items())
    def expired(a,b): raise TimeoutError('Internal 240-second limit')
    signal.signal(signal.SIGALRM,expired); signal.alarm(req['internal_alarm_seconds']); started=time.monotonic(); calc=None
    try:
        calc=Calculator(req['model_path'],req['model_sha256'],out,req['max_evaluations'])
        positions,cell=fcc(4.15,2); rng=np.random.default_rng(20261215); positions=positions+rng.normal(0,0.025,positions.shape); types=np.arange(len(positions))%2
        ref=calc.evaluate(positions,cell,types,'reference')
        translated=calc.evaluate(positions+[1.32,-2.78,0.57],cell,types,'translation')
        permutation=rng.permutation(len(types)); permuted=calc.evaluate(positions[permutation],cell,types[permutation],'permutation')
        angle=0.371; rotation=np.array([[np.cos(angle),-np.sin(angle),0],[np.sin(angle),np.cos(angle),0],[0,0,1]])
        rotated=calc.evaluate(positions@rotation.T,cell@rotation.T,types,'rotation')
        errors={
          'translation_energy_ev':abs(ref['energy_ev']-translated['energy_ev']),
          'translation_force_ev_per_angstrom':maxabs(ref['forces']-translated['forces']),
          'translation_virial_ev':maxabs(ref['virial_ev']-translated['virial_ev']),
          'permutation_energy_ev':abs(ref['energy_ev']-permuted['energy_ev']),
          'permutation_force_ev_per_angstrom':maxabs(ref['forces'][permutation]-permuted['forces']),
          'permutation_virial_ev':maxabs(ref['virial_ev']-permuted['virial_ev']),
          'rotation_energy_ev':abs(ref['energy_ev']-rotated['energy_ev']),
          'rotation_force_ev_per_angstrom':maxabs(ref['forces']@rotation.T-rotated['forces']),
          'rotation_virial_ev':maxabs(rotation@ref['virial_ev']@rotation.T-rotated['virial_ev'])}
        delta=1e-4; fd=[]
        for atom in [0,1]:
          for component in [0,1,2]:
            plus=positions.copy(); minus=positions.copy(); plus[atom,component]+=delta; minus[atom,component]-=delta
            ep=calc.evaluate(plus,cell,types,'fd_plus')['energy_ev']; em=calc.evaluate(minus,cell,types,'fd_minus')['energy_ev']
            estimate=-(ep-em)/(2*delta); error=abs(estimate-ref['forces'][atom,component]); fd.append({'atom':atom,'component':component,'step_angstrom':delta,'finite_difference_force_ev_per_angstrom':estimate,'model_force_ev_per_angstrom':float(ref['forces'][atom,component]),'plus_energy_ev':ep,'minus_energy_ev':em,'absolute_error':float(error)})
        errors['force_finite_difference_ev_per_angstrom']=max(item['absolute_error'] for item in fd)
        strain=[]
        for sign in [-1,1]:
            deformation=np.eye(3); deformation[0,0]+=sign*delta
            strain.append(calc.evaluate(positions@deformation.T,cell@deformation.T,types,'strain')['energy_ev'])
        errors['virial_energy_derivative_ev']=abs((strain[1]-strain[0])/(2*delta)+ref['virial_ev'][0,0])
        save(out/'samples.json',{'positions_angstrom':positions,'cell_angstrom':cell,'types':types,'seed':20261215,'reference':ref,'translated':translated,'translation_angstrom':[1.32,-2.78,0.57],'permutation':permutation,'permuted':permuted,'rotation':rotation,'rotated':rotated,'strain_step':delta,'strain_energies_ev':strain,'finite_difference_samples':fd})
        checks={key:bool(errors[key]<=req['limits'][key]) for key in errors}; status='numerical_checks_pass' if all(checks.values()) else 'numerical_checks_failed'
        result={'status':status,'scope':req['scope'],'evaluations':calc.count,'errors':errors,'limits':req['limits'],'checks':checks,'finite_difference_samples':fd,'strain_energies_ev':strain,'model_sha256':req['model_sha256'],'limitations':['MLIP-only audit; no DFT labels','Deterministic 32-atom mixed Ag-Au periodic cell','Passing derivative checks does not establish transferability, relaxation validity, or accuracy against DFT']}
    except Exception as exc:
        result={'status':'failed','scope':req['scope'],'error':str(exc),'model_sha256':req['model_sha256']}
    finally:
        signal.alarm(0)
        if calc is not None: calc.close()
    result['runtime_seconds']=time.monotonic()-started; save(out/'results.json',result); return 0 if result['status']=='numerical_checks_pass' else 2
if __name__=='__main__': raise SystemExit(main())
