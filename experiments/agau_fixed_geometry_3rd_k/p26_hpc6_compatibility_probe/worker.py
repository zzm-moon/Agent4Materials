import pathlib,json,hashlib,time,traceback
root=pathlib.Path.cwd(); req=json.loads((root/'request.json').read_text()); started=time.monotonic(); out=root/'output'; out.mkdir(exist_ok=False)
r={'status':'failed','scope':req['scope'],'evaluations':0}
try:
    import numpy as np
    import deepmd
    from deepmd.infer import DeepPot
    r['actual_version']=deepmd.__version__
    assert deepmd.__version__=='3.2.0'
    sha=lambda p:hashlib.sha256(pathlib.Path(p).read_bytes()).hexdigest()
    assert sha(req['model_path'])==req['model_sha256']
    assert sha('geometries.json')==req['geometries_sha256']
    assert sha('worker.py')==req['worker_sha256']
    pot=DeepPot(req['model_path'],auto_batch_size=False)
    assert pot.get_type_map()==['Ag','Au'] and pot.get_ntypes()==2
    f=json.loads((root/'geometries.json').read_text())[0]; pos=np.asarray(f['positions_angstrom']); cell=np.asarray(f['cell_angstrom']); types=[['Ag','Au'].index(s) for s in f['labels']]
    wrapped=((pos@np.linalg.inv(cell))%1)@cell
    vals=[np.asarray(v) for v in pot.eval(wrapped.reshape(1,-1),cell.reshape(1,9),types,atomic=True)]; r['evaluations']=1
    assert [v.shape for v in vals]==[(1,1),(1,31,3),(1,9),(1,31,1),(1,31,9)]
    assert all(np.isfinite(v).all() for v in vals)
    r.update(status='finite_outputs',model_sha256=sha(req['model_path']),energy_ev=float(vals[0][0,0]),forces_ev_per_angstrom=vals[1][0].tolist(),virial_ev=vals[2][0].tolist(),atomic_energy_error_ev=float(abs(vals[3].sum()-vals[0][0,0])),atomic_virial_error_ev=float(np.max(abs(vals[4].sum(axis=1)-vals[2]))))
except Exception as exc:
    r.update(error=str(exc),traceback=traceback.format_exc())
r['runtime_seconds']=time.monotonic()-started
(out/'results.json').write_text(json.dumps(r,indent=2,allow_nan=False))
raise SystemExit(0 if r['status']=='finite_outputs' else 2)
