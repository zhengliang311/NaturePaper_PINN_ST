"""One fixed zero-traffic replay, using the already working key-only route."""
import json
from pathlib import Path
import sys
import tarfile

from count_envelope_remote import connect, remote, BASE

commit = sys.argv[2]
if len(commit) != 40 or any(c not in '0123456789abcdef' for c in commit):
    raise ValueError('fixed full source commit required')
stage = BASE + '/t1_message_' + commit[:7] + '_stage'
output = BASE + '/t1_message_' + commit[:7] + '_r1'
files = ['preflight.json', 'host-completion.json', '0-process.json', '1-process.json',
         '0-stdout.log', '0-stderr.log', '1-stdout.log', '1-stderr.log',
         'message-results/message-summary.json', 'message-results/run.log',
         'independent-analysis/independent-summary.json', 'independent-analysis/run.log',
         'independent-analysis/scientific-source-data.json']
stage_files = ['parent-start.json', 'parent-exit.json', 'launch.log']
clients = connect()
try:
    target = clients[-1]
    if sys.argv[1] == 'deploy':
        remote(target, f'''import pathlib,json
stage=pathlib.Path({stage!r}); output=pathlib.Path({output!r})
if stage.exists() or output.exists(): raise RuntimeError('existing attempt; inspect, do not relaunch')
stage.mkdir()
print(json.dumps({{'stage_created':str(stage)}}))
''')
        with target.open_sftp() as transfer:
            transfer.put(f'artifacts/t1_message_{commit[:7]}_source.bundle', stage+'/source.bundle')
        watcher = f'''import json,os,pathlib,subprocess,sys,datetime
stage=pathlib.Path({stage!r}); source=stage/'source'
os.sched_setaffinity(0,{{23}})
os.environ.update({{'OMP_NUM_THREADS':'1','OPENBLAS_NUM_THREADS':'1','MKL_NUM_THREADS':'1','PYTHONNOUSERSITE':'1','PYTHONHASHSEED':'0'}})
args=[sys.executable,'-B',str(source/'scripts/remote/run_t1_clearance_message_reselection.py'),'--config',str(source/'configs/physics/t1_clearance_message_reselection_design.json'),'--runtime-profile',str(source/'configs/environments/t1_two_signal_supply_loss_cpu_runtime.json'),'--source-commit',{commit!r},'--output-dir',{output!r}]
start=datetime.datetime.now(datetime.timezone.utc).isoformat()
p=subprocess.Popen(args,cwd=source)
(stage/'parent-start.json').write_text(json.dumps({{'parent_pid':p.pid,'watcher_pid':os.getpid(),'started_at_utc':start,'arguments':args}}))
code=p.wait()
(stage/'parent-exit.json').write_text(json.dumps({{'parent_pid':p.pid,'watcher_pid':os.getpid(),'started_at_utc':start,'finished_at_utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'actual_exit_code':code}}))
'''
        remote(target, f'''import pathlib,subprocess,json,os,sys
stage=pathlib.Path({stage!r}); source=stage/'source'
subprocess.run(['git','clone','--quiet','--no-checkout',{BASE+'/t1_competing_2e0ef42_stage/source'!r},str(source)],check=True)
subprocess.run(['git','-C',str(source),'fetch','--quiet',str(stage/'source.bundle'),'HEAD'],check=True)
subprocess.run(['git','-C',str(source),'checkout','--quiet','--detach',{commit!r}],check=True)
if subprocess.check_output(['git','-C',str(source),'status','--porcelain']).strip(): raise RuntimeError('deployed source dirty')
env=dict(os.environ); env.update({{'OMP_NUM_THREADS':'1','OPENBLAS_NUM_THREADS':'1','MKL_NUM_THREADS':'1','PYTHONNOUSERSITE':'1','PYTHONHASHSEED':'0'}})
checks=[]
for script in ['scripts/read_t1_clearance_message_reselection.py','scripts/analyze_t1_clearance_message_reselection.py','scripts/remote/run_t1_clearance_message_reselection.py']:
 p=subprocess.run([sys.executable,'-B',str(source/script),'--help'],cwd=source,env=env,capture_output=True,text=True)
 checks.append({{'script':script,'exit_code':p.returncode,'stderr':p.stderr}})
 if p.returncode: raise RuntimeError(json.dumps(checks))
with (stage/'launch.log').open('x') as log:
 p=subprocess.Popen([sys.executable,'-B','-c',{watcher!r}],cwd=source,env=env,stdin=subprocess.DEVNULL,stdout=log,stderr=subprocess.STDOUT,start_new_session=True)
print(json.dumps({{'source_commit':{commit!r},'help_checks':checks,'watcher_pid':p.pid,'run_dir':{output!r}}}))
''', 60)
    elif sys.argv[1] == 'status':
        remote(target, f'''import pathlib,json
root=pathlib.Path({output!r}); stage=pathlib.Path({stage!r}); result={{}}
paths=[(stage,p) for p in {stage_files!r}]+[(root,p) for p in {files[:-1]!r}]
for parent,p in paths:
 f=parent/p
 if f.is_file():
  if f.stat().st_size>32768: raise RuntimeError('small record limit exceeded')
  result[str(f)]=json.loads(f.read_text()) if p.endswith('.json') else f.read_text()
 else: result[str(f)]='ABSENT'
f=stage/'parent-start.json'
if f.is_file(): result['parent_process_exists']=(pathlib.Path('/proc')/str(json.loads(f.read_text())['parent_pid'])).exists()
print(json.dumps(result))
''')
    elif sys.argv[1] == 'collect':
        remote(target, f'''import pathlib,tarfile,json
root=pathlib.Path({output!r}); stage=pathlib.Path({stage!r}); bundle=root/'small-records-r1.tar.gz'
members=[(root/p,p) for p in {files!r}]+[(stage/p,'stage/'+p) for p in {stage_files!r}]
total=sum(p.stat().st_size for p,_ in members)
if total>65536: raise RuntimeError('fixed local small record budget exceeded')
if not bundle.exists():
 with tarfile.open(bundle,'x:gz') as tar:
  for p,name in members: tar.add(p,arcname=name,recursive=False)
print(json.dumps({{'bytes':total,'archive_bytes':bundle.stat().st_size,'members':len(members)}}))
''')
        destination = Path(f'artifacts/remote_evidence/t1_message_{commit[:7]}_gpu2_r1')
        destination.mkdir(parents=True, exist_ok=False)
        with target.open_sftp() as transfer:
            transfer.get(output+'/small-records-r1.tar.gz', str(destination/'small-records-r1.tar.gz'))
        with tarfile.open(destination/'small-records-r1.tar.gz', 'r:gz') as tar:
            if set(tar.getnames()) != set(files+['stage/'+p for p in stage_files]):
                raise RuntimeError('unexpected small record members')
            tar.extractall(destination, filter='data')
        print(json.dumps({'saved':str(destination)}))
    else:
        raise ValueError(sys.argv[1])
finally:
    for client in reversed(clients): client.close()
