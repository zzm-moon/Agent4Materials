import json,os,pathlib,re,shutil,subprocess,time
from qe_reference import digest,write_json
from relax_evidence import parse_relax

def main():
    root=pathlib.Path.cwd();req=json.loads((root/'request.json').read_text()); receipt=root/'results.json'
    assert not receipt.exists(),'Never reuse a run'
    assert req['automatic_retries']==0 and req['slurm_walltime_seconds']==3600
    assert req['cpus']==8 and int(os.environ['SLURM_NTASKS'])==8
    expected_tasks=len(req['tasks'])
    assert expected_tasks>=1 and sum(t['timeout_seconds']+10 for t in req['tasks'])<3500
    exe=os.environ['QE_EXECUTABLE'];assert digest(exe)==req['binary_sha256']
    for meta in req['pseudopotentials'].values(): assert digest(root/'pseudos'/meta['file'])==meta['sha256']
    records=[]; start=time.monotonic(); fatal=False
    for task in req['tasks']:
        assert re.fullmatch(r'[A-Za-z0-9_]+',task['name'])
        folder=root/'tasks'/task['name'];assert digest(folder/'pw.in')==task['input_sha256']
        if fatal or time.monotonic()-start+task['timeout_seconds']>req['slurm_walltime_seconds']-90:
            record=dict(task,status='NOT_EXECUTED_BUDGET_OR_FATAL',accepted=False)
        else:
            command=['timeout','--signal=TERM','--kill-after=10',str(task['timeout_seconds'])]
            timer=shutil.which('time')
            if timer is not None:
                command.extend([timer,'-v','-o','resource_usage.txt'])
            command.extend(['mpirun','-np','8',exe,'-in','pw.in'])
            before=time.monotonic()
            with (folder/'pw.out').open('w') as out,(folder/'pw.err').open('w') as err:
                proc=subprocess.run(command,cwd=str(folder),stdout=out,stderr=err)
            text=(folder/'pw.out').read_text(errors='replace')
            try: parsed=parse_relax(text,proc.returncode,task['labels'])
            except Exception as exc: parsed={'accepted':False,'parser_error':str(exc)}
            record=dict(task,**parsed);record.update(elapsed_seconds=time.monotonic()-before,command=command,output_sha256=digest(folder/'pw.out'),stderr_sha256=digest(folder/'pw.err'),status='ACCEPTED_RELAX' if parsed['accepted'] else 'PARTIAL_OR_FAILED_NO_RETRY')
            fatal='Error in routine' in text or 'convergence NOT achieved' in text or 'parser_error' in parsed
        records.append(record)
        write_json(receipt,{'status':'COMPLETE' if len(records)==expected_tasks else 'RUNNING','runtime_seconds':time.monotonic()-start,'results':records})
        print(task['name'],record['status'],flush=True)
    return 0 if all(t['accepted'] for t in records) else 2

if __name__=='__main__':raise SystemExit(main())
