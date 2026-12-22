"""Bounded key-authenticated transport for the one lagged-density readout."""
import json
from pathlib import Path
import shlex
import sys

from count_envelope_remote import connect, remote, BASE, PY


def run():
    action = sys.argv[1] if len(sys.argv) > 1 else 'precheck'
    commit = sys.argv[2] if len(sys.argv) > 2 else None
    if action != 'precheck' and (not commit or len(commit) != 40 or any(c not in '0123456789abcdef' for c in commit)):
        raise ValueError('one fixed full source commit required')
    stage = BASE + '/t1_density_bounds_' + (commit[:7] if commit else 'pending') + '_stage'
    output = BASE + '/t1_density_bounds_' + (commit[:7] if commit else 'pending') + '_r1'
    clients = connect()
    try:
        target = clients[-1]
        if action == 'precheck':
            remote(target, f'''import pathlib,json,sys,numpy,os
base=pathlib.Path({BASE!r})
paths=['t1_train_tune_6a18a97_r1/dataset-results/inference-inputs.json',
't1_train_tune_6a18a97_r1/dataset-results/dataset-readout.json',
't1_envelope_cf72856_r1/envelope-results/envelope-readout.json',
't1_envelope_cf72856_r1/host-completion.json',
't1_envelope_cf72856_r1/independent-analysis/independent-summary.json']
print(json.dumps({{'python':sys.executable,'numpy':numpy.__version__,
'files':[{{'path':p,'bytes':(base/p).stat().st_size}} for p in paths],
'cpu23_available':23 in os.sched_getaffinity(0)}}))
''')
        elif action == 'deploy':
            remote(target, f'''import pathlib,json
stage=pathlib.Path({stage!r}); out=pathlib.Path({output!r})
if stage.exists() or out.exists(): raise RuntimeError('existing stage or output; inspect, do not relaunch')
stage.mkdir()
print(json.dumps({{'stage_created':str(stage)}}))
''')
            with target.open_sftp() as transfer:
                transfer.put(f'artifacts/t1_density_bounds_{commit[:7]}_source.bundle', stage+'/source.bundle')
            watcher = f'''import os,sys,subprocess,pathlib,json,datetime
stage=pathlib.Path({stage!r}); source=stage/'source'
os.sched_setaffinity(0,{{23}})
os.environ.update({{'OMP_NUM_THREADS':'1','OPENBLAS_NUM_THREADS':'1','MKL_NUM_THREADS':'1','PYTHONNOUSERSITE':'1','PYTHONHASHSEED':'0'}})
args=[sys.executable,'-B',str(source/'scripts/remote/run_t1_lagged_density_bounds.py'),'--config',str(source/'configs/physics/t1_lagged_density_bounds_design.json'),'--runtime-profile',str(source/'configs/environments/t1_two_signal_supply_loss_cpu_runtime.json'),'--source-commit',{commit!r},'--output-dir',{output!r}]
start=datetime.datetime.now(datetime.timezone.utc).isoformat()
p=subprocess.Popen(args,cwd=source)
(stage/'parent-start.json').write_text(json.dumps({{'parent_pid':p.pid,'watcher_pid':os.getpid(),'started_at_utc':start,'arguments':args}}))
code=p.wait()
(stage/'parent-exit.json').write_text(json.dumps({{'parent_pid':p.pid,'watcher_pid':os.getpid(),'started_at_utc':start,'finished_at_utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'actual_exit_code':code}}))
'''
            remote(target, f'''import pathlib,subprocess,json,os,sys
stage=pathlib.Path({stage!r}); source=stage/'source'
subprocess.run(['git','clone','--quiet','--no-checkout',{BASE+'/t1_envelope_cf72856_stage/source'!r},str(source)],check=True)
subprocess.run(['git','-C',str(source),'fetch','--quiet',str(stage/'source.bundle'),'HEAD'],check=True)
subprocess.run(['git','-C',str(source),'checkout','--quiet','--detach',{commit!r}],check=True)
if subprocess.check_output(['git','-C',str(source),'status','--porcelain']).strip(): raise RuntimeError('deployed source dirty')
env=dict(os.environ); env.update({{'OMP_NUM_THREADS':'1','OPENBLAS_NUM_THREADS':'1','MKL_NUM_THREADS':'1','PYTHONNOUSERSITE':'1','PYTHONHASHSEED':'0'}})
checks=[]
for script in ['scripts/read_t1_lagged_density_bounds.py','scripts/analyze_t1_lagged_density_bounds.py','scripts/remote/run_t1_lagged_density_bounds.py']:
 p=subprocess.run([sys.executable,'-B',str(source/script),'--help'],cwd=source,env=env,capture_output=True,text=True)
 checks.append({{'script':script,'exit_code':p.returncode,'stderr':p.stderr}})
 if p.returncode: raise RuntimeError(json.dumps(checks))
with (stage/'launch.log').open('x') as log:
 p=subprocess.Popen([sys.executable,'-B','-c',{watcher!r}],cwd=source,env=env,stdin=subprocess.DEVNULL,stdout=log,stderr=subprocess.STDOUT,start_new_session=True)
print(json.dumps({{'source_commit':{commit!r},'help_checks':checks,'watcher_pid':p.pid,'run_dir':{output!r}}}))
''', 60)
        elif action == 'status':
            remote(target, f'''import pathlib,json,os
root=pathlib.Path({output!r}); stage=pathlib.Path({stage!r})
paths=[(stage,p) for p in ['parent-start.json','parent-exit.json','launch.log']]+[(root,p) for p in ['preflight.json','host-completion.json','0-process.json','1-process.json','0-stderr.log','1-stderr.log','density-results/density-summary.json','density-results/run.log','independent-analysis/independent-summary.json','independent-analysis/run.log']]
result={{}}
for parent,p in paths:
 f=parent/p
 if f.is_file():
  if f.stat().st_size>32768: result[str(f)]={{'bytes':f.stat().st_size,'content':'OMITTED_LARGE'}}
  else: result[str(f)]=json.loads(f.read_text()) if p.endswith('.json') else f.read_text()
 else: result[str(f)]='ABSENT'
f=stage/'parent-start.json'
if f.is_file():
 pid=json.loads(f.read_text())['parent_pid']
 result['parent_process_exists']=(pathlib.Path('/proc')/str(pid)).exists()
print(json.dumps(result))
''')
        elif action == 'collect':
            files=['preflight.json','host-completion.json','0-process.json','1-process.json',
                   '0-stdout.log','0-stderr.log','1-stdout.log','1-stderr.log',
                   'density-results/density-summary.json','density-results/run.log',
                   'independent-analysis/independent-summary.json','independent-analysis/run.log',
                   'independent-analysis/scientific-source-data.json']
            stage_files=['parent-start.json','parent-exit.json','launch.log']
            remote(target, f'''import pathlib,tarfile,json
root=pathlib.Path({output!r}); stage=pathlib.Path({stage!r}); bundle=root/'small-records-r1.tar.gz'
members=[(root/p,p) for p in {files!r}]+[(stage/p,'stage/'+p) for p in {stage_files!r}]
total=sum(p.stat().st_size for p,_ in members)
if total>131072: raise RuntimeError('small-record budget exceeded')
if not bundle.exists():
 with tarfile.open(bundle,'x:gz') as tar:
  for p,name in members: tar.add(p,arcname=name,recursive=False)
print(json.dumps({{'bytes':total,'archive_bytes':bundle.stat().st_size,'members':len(members)}}))
''')
            destination=Path(f'artifacts/remote_evidence/t1_density_bounds_{commit[:7]}_gpu2_r1')
            destination.mkdir(parents=True,exist_ok=False)
            with target.open_sftp() as transfer:
                transfer.get(output+'/small-records-r1.tar.gz',str(destination/'small-records-r1.tar.gz'))
            import tarfile
            with tarfile.open(destination/'small-records-r1.tar.gz','r:gz') as tar:
                expected=set(files+['stage/'+p for p in stage_files])
                if set(tar.getnames())!=expected: raise RuntimeError('unexpected small record members')
                tar.extractall(destination,filter='data')
            print(json.dumps({'saved':str(destination),'members':len(expected)}))
        else:
            raise ValueError(action)
    finally:
        for client in reversed(clients): client.close()


if __name__=='__main__':
    run()
