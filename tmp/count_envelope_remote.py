"""This task's bounded key-authenticated GPU2 access; private key stays local."""
import json
import sys
from pathlib import Path
import shlex
import paramiko

HOST = 'tf290q6n.zjz-service.cn'
BASE = '/home/erzhu419/NaturePaper_PINN_ST_runs'
PY = '/home/erzhu419/NaturePaper_PINN_ST_envs/pinn_py311_torch260_cu118/bin/python'
COMMIT = 'cf7285689d6658adc8a38c855999481512211b01'
STAGE = BASE+'/t1_envelope_cf72856_stage'
RUN = BASE+'/t1_envelope_cf72856_r1'


def connect():
    clients = []
    try:
        gateway = paramiko.SSHClient()
        gateway.load_system_host_keys(str(Path.home()/'.ssh/known_hosts'))
        clients.append(gateway)
        gateway.connect(HOST, port=24856, username='zhengliang',
                        key_filename=str(Path.home()/'.ssh/id_ed25519'),
                        look_for_keys=False, allow_agent=False, timeout=15, banner_timeout=15, auth_timeout=15)
        channel = gateway.get_transport().open_channel('direct-tcpip', (HOST,23035), ('127.0.0.1',0), timeout=15)
        target = paramiko.SSHClient()
        target.load_system_host_keys(str(Path.home()/'.ssh/known_hosts'))
        clients.append(target)
        target.connect(HOST, port=23035, username='erzhu419', sock=channel,
                       key_filename=str(Path.home()/'.ssh/id_ed25519'),
                       look_for_keys=False, allow_agent=False, timeout=15, banner_timeout=15, auth_timeout=15)
        return clients
    except Exception:
        for client in reversed(clients):
            client.close()
        raise


def remote(target, code, timeout=45):
    _, stdout, stderr = target.exec_command(shlex.quote(PY)+' -B -c '+shlex.quote(code), timeout=timeout)
    out, err = stdout.read(131073), stderr.read(8193)
    result = {'exit_code':stdout.channel.recv_exit_status(), 'stdout':out.decode(), 'stderr':err.decode()}
    if len(out)>131072 or len(err)>8192:
        raise RuntimeError('bounded remote output exceeded')
    print(json.dumps(result))
    if result['exit_code']:
        raise RuntimeError('remote command failed')


if __name__ == '__main__':
    clients = connect()
    try:
        target=clients[-1]
        if len(sys.argv)>1 and sys.argv[1]=='deploy':
            remote(target, f'''import pathlib,json
stage=pathlib.Path({STAGE!r}); run=pathlib.Path({RUN!r})
if stage.exists() or run.exists(): raise RuntimeError('existing stage/run: read status, do not redeploy')
stage.mkdir()
print(json.dumps({{'stage_created':str(stage)}}))
''')
            with target.open_sftp() as transfer:
                transfer.put('artifacts/t1_count_envelope_cf72856_source.bundle',STAGE+'/source.bundle')
            watcher = f'''import json,os,pathlib,subprocess,sys,datetime
stage=pathlib.Path({STAGE!r}); source=stage/'source'
os.sched_setaffinity(0,{{23}})
os.environ.update({{'OMP_NUM_THREADS':'1','OPENBLAS_NUM_THREADS':'1','MKL_NUM_THREADS':'1','PYTHONNOUSERSITE':'1','PYTHONHASHSEED':'0'}})
args=[sys.executable,'-B',str(source/'scripts/remote/run_t1_cumulative_count_envelope.py'),'--config',str(source/'configs/physics/t1_cumulative_count_envelope_design.json'),'--runtime-profile',str(source/'configs/environments/t1_two_signal_supply_loss_cpu_runtime.json'),'--source-commit',{COMMIT!r},'--output-dir',{RUN!r}]
started=datetime.datetime.now(datetime.timezone.utc).isoformat()
child=subprocess.Popen(args,cwd=source)
(stage/'parent-start.json').write_text(json.dumps({{'parent_pid':child.pid,'watcher_pid':os.getpid(),'started_at_utc':started,'arguments':args}}))
code=child.wait()
(stage/'parent-exit.json').write_text(json.dumps({{'parent_pid':child.pid,'watcher_pid':os.getpid(),'started_at_utc':started,'finished_at_utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'actual_exit_code':code}}))
'''
            remote(target, f'''import pathlib,subprocess,json,os,sys
stage=pathlib.Path({STAGE!r}); source=stage/'source'
subprocess.run(['git','clone','--quiet','--no-checkout',{BASE+'/t1_memory_23107fb_stage/source'!r},str(source)],check=True)
subprocess.run(['git','-C',str(source),'fetch','--quiet',str(stage/'source.bundle'),'HEAD'],check=True)
subprocess.run(['git','-C',str(source),'checkout','--quiet','--detach',{COMMIT!r}],check=True)
if subprocess.check_output(['git','-C',str(source),'status','--porcelain']).strip(): raise RuntimeError('deployed source dirty')
env=dict(os.environ); env.update({{'OMP_NUM_THREADS':'1','OPENBLAS_NUM_THREADS':'1','MKL_NUM_THREADS':'1','PYTHONNOUSERSITE':'1','PYTHONHASHSEED':'0'}})
checks=[]
for script in ['scripts/read_t1_cumulative_count_envelope.py','scripts/analyze_t1_cumulative_count_envelope.py','scripts/remote/run_t1_cumulative_count_envelope.py']:
 p=subprocess.run([sys.executable,'-B',str(source/script),'--help'],cwd=source,env=env,capture_output=True,text=True)
 checks.append({{'script':script,'exit_code':p.returncode,'stderr':p.stderr}})
 if p.returncode: raise RuntimeError(json.dumps(checks))
with (stage/'launch.log').open('x') as log:
 p=subprocess.Popen([sys.executable,'-B','-c',{watcher!r}],cwd=source,env=env,stdin=subprocess.DEVNULL,stdout=log,stderr=subprocess.STDOUT,start_new_session=True)
print(json.dumps({{'source_commit':{COMMIT!r},'help_checks':checks,'watcher_pid':p.pid,'run_dir':{RUN!r}}}))
''',60)
        elif len(sys.argv)>1 and sys.argv[1]=='collect':
            remote(target, f'''import pathlib,json,tarfile
stage=pathlib.Path({STAGE!r}); run=pathlib.Path({RUN!r})
names=['preflight.json','host-completion.json','0-process.json','1-process.json','0-stdout.log','0-stderr.log','1-stdout.log','1-stderr.log','envelope-results/envelope-summary.json','envelope-results/run.log','independent-analysis/independent-summary.json','independent-analysis/run.log','independent-analysis/scientific-source-data.json']
records=[(run/n,n) for n in names]+[(stage/n,'stage/'+n) for n in ['parent-start.json','parent-exit.json','launch.log']]
total=sum(p.stat().st_size for p,_ in records)
if total>131072: raise RuntimeError('small record limit exceeded')
with tarfile.open(run/'small-records-r1.tar.gz','x:gz') as archive:
 for p,name in records: archive.add(p,arcname=name,recursive=False)
print(json.dumps({{'record_count':len(records),'uncompressed_bytes':total,'package_bytes':(run/'small-records-r1.tar.gz').stat().st_size}}))
''')
            destination=Path('artifacts/remote_evidence/t1_envelope_cf72856_gpu2_r1')
            destination.mkdir(parents=True,exist_ok=False)
            with target.open_sftp() as transfer:
                transfer.get(RUN+'/small-records-r1.tar.gz',str(destination/'small-records-r1.tar.gz'))
            print(json.dumps({'downloaded_package':str(destination/'small-records-r1.tar.gz')}))
        elif len(sys.argv)>1 and sys.argv[1]=='status':
            remote(target, f'''import pathlib,json,subprocess
stage=pathlib.Path({STAGE!r}); run=pathlib.Path({RUN!r})
paths=[stage/'parent-start.json',stage/'parent-exit.json',stage/'launch.log',run/'preflight.json',run/'host-completion.json',run/'envelope-results/envelope-summary.json',run/'envelope-results/run.log',run/'independent-analysis/independent-summary.json',run/'independent-analysis/run.log',run/'0-process.json',run/'1-process.json']
records={{}}
for p in paths:
 if p.is_file():
  if p.stat().st_size>60000: raise RuntimeError('record exceeds small read')
  records[str(p.relative_to(stage) if p.is_relative_to(stage) else p.relative_to(run))]=p.read_text()
print(json.dumps({{'records':records}}))
''')
        else:
            remote(target, '''import json, pathlib, platform, sys
base=pathlib.Path('/home/erzhu419/NaturePaper_PINN_ST_runs')
origin=base/'t1_train_tune_6a18a97_r1'
print(json.dumps({'python':sys.executable,'version':platform.python_version(),'hostname':platform.node(),
'inputs':{str(p.relative_to(origin)):{'exists':p.is_file(),'bytes':p.stat().st_size if p.is_file() else None} for p in [origin/'host-completion.json',origin/'independent-analysis/independent-summary.json',origin/'dataset-results/inference-inputs.json',origin/'dataset-results/dataset-readout.json']},
'source_for_local_clone':(base/'t1_memory_23107fb_stage/source/.git').is_dir()}))
''')
    finally:
        for client in reversed(clients):
            client.close()
