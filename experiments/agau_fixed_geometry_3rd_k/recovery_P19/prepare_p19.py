import hashlib,json,pathlib
root=pathlib.Path(__file__).resolve().parents[3]
base=root/'experiments/agau_fixed_geometry_3rd_k'
out=pathlib.Path(__file__).resolve().parent
sha=lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
assert out.name=='recovery_P19'
# Only execution caps differ from P18; all scientific input lines otherwise match.
for kind in ('near','far'):
 p18=(base/'inputs/P18'/kind/'pw.in').read_text()
 p19=(out/'inputs'/kind/'pw.in').read_text()
 assert p19.replace('max_seconds=1000','max_seconds=800').replace('max_seconds=650','max_seconds=800')==p18
request={
 'status':'PREPARED_NOT_EXECUTED','session':'20261213_QE_P19_k5_sigma001_time_recovery',
 'cpus':16,'memory_gib':64,'gpus':0,'slurm_walltime_seconds':1800,
 'automatic_retries':0,'max_submissions':1,
 'binary_sha256':'1c84b196905ec77ff804fd83ddc83bdbd5ee5a59a9c0f47b2c1a947bb458f400',
 'pseudopotentials':json.loads((base/'request.json').read_text())['pseudopotentials'],
 'tasks':[
  {'name':'Ag_near_k5_sigma001_scf_m1000','atoms':31,'method':'pbe_d3zero_2body','dry_run':False,'timeout_seconds':1050,'input_sha256':sha(out/'inputs/near/pw.in'),'parent_input_sha256':sha(base/'inputs/P18/near/pw.in')},
  {'name':'Ag_far_k5_sigma001_scf_m650','atoms':31,'method':'pbe_d3zero_2body','dry_run':False,'timeout_seconds':700,'input_sha256':sha(out/'inputs/far/pw.in'),'parent_input_sha256':sha(base/'inputs/P18/far/pw.in')}
 ],
 'scope':'Recovery attempt for P18 timeout. Same fixed Ag30Au1 geometries, 5x5x5 k grid, sigma 0.01 Ry and 16 MPI ranks. Only QE max_seconds and per-task timeout allocation change; no relaxation, training or extrapolation.',
 'predeclared_comparison':json.loads((base/'request.json').read_text())['predeclared_comparison'],
 'kpoint_grid':[5,5,5,0,0,0],'smearing_width_ry':0.01,'comparison_to':'20261212_QE_P17_k4_sigma001','recovery_from':'20261212_QE_P18_k5_sigma001',
 'execution_only_change':{'near_qe_max_seconds':1000,'far_qe_max_seconds':650,'near_timeout_seconds':1050,'far_timeout_seconds':700}
}
assert sum(t['timeout_seconds']+10 for t in request['tasks'])<=request['slurm_walltime_seconds']-30
(out/'request.json').write_text(json.dumps(request,indent=2)+'\n')
provenance={'status':'PREPARED_NOT_EXECUTED','p18_inputs':{k:sha(base/'inputs/P18'/k/'pw.in') for k in ('near','far')},'p19_inputs':{k:sha(out/'inputs'/k/'pw.in') for k in ('near','far')},'scientific_line_diff_only':'max_seconds and task names/timeouts'}
(out/'provenance.json').write_text(json.dumps(provenance,indent=2)+'\n')
print(json.dumps(request,indent=2))
