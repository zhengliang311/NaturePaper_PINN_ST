"""Eight artificial parent-entry cases; no server or traffic execution."""
import importlib.util
import json
import os
from pathlib import Path
import sys
import types

import pytest

PARENT = Path(__file__).resolve().parents[1]/"scripts/remote/run_t1_parallel_measurement_development.py"


def artificial_attempt(monkeypatch, *, smc=False, exits=(0,0), failure=None):
    if sys.platform=="win32":
        monkeypatch.setitem(sys.modules,"resource",types.SimpleNamespace(RUSAGE_SELF=0))
    monkeypatch.syspath_prepend(str(PARENT.parent))
    # Explicit remote-helper binding avoids cached constructor modules sharing
    # the same basename; monkeypatch restores the original cache afterwards.
    for name in ("run_t1_signal_reference_attempt","run_t1_two_signal_supply_loss_reference"):
        spec=importlib.util.spec_from_file_location(name,PARENT.parent/(name+".py"))
        helper=importlib.util.module_from_spec(spec)
        monkeypatch.setitem(sys.modules,name,helper)
        spec.loader.exec_module(helper)
    spec=importlib.util.spec_from_file_location("parallel_measurement_artificial",PARENT)
    entry=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(entry)
    root=PARENT.parents[2]/"tests/ARTIFICIAL_PARALLEL_NO_FILES"
    repo,output,dataset=root/"source",root/"output",root/"existing-dataset"
    config=repo/("configs/physics/t1_stratified_supply_smc_development_design.json" if smc
                 else "configs/physics/t1_conservative_density_update_development_design.json")
    profile=repo/"configs/environments/ARTIFICIAL_RUNTIME.json"
    observed={"system":"Linux","machine":"x86_64","kernel":"ARTIFICIAL","hostname":"ARTIFICIAL",
        "python_executable":sys.executable,"python_version":"3.11.15","numpy_version":"ARTIFICIAL",
        "numpy_file":"ARTIFICIAL","float64_itemsize":8,"cpu_affinity":[23],
        "thread_environment":{"OMP_NUM_THREADS":"1"}}
    files={config:{"scope":"ARTIFICIAL_FINITE_DEVELOPMENT","budget":{},
        "runtime_profile_path":profile.relative_to(repo).as_posix(),
        ("base_design_path" if smc else "base_config_path"):"configs/physics/ARTIFICIAL_BASE.json",
        "population_design_path":"configs/physics/ARTIFICIAL_POPULATION.json",
        "input_path":"dataset-results/inference-inputs.json"},profile:{"expected_runtime":observed}}
    calls,saved=[],{}
    monkeypatch.setattr(entry,"REPO",repo)
    monkeypatch.setattr(entry.platform,"system",lambda:"Linux")
    monkeypatch.setattr(Path,"mkdir",lambda *a,**kw:None)
    monkeypatch.setattr(Path,"is_file",lambda path:path in files)
    monkeypatch.setattr(Path,"read_text",lambda path,*a,**kw:json.dumps(files[path]))
    monkeypatch.setattr(entry,"write",lambda path,value:saved.__setitem__(path.name,value))
    monkeypatch.setattr(entry,"runtime",lambda keys:{**observed,"cpu_affinity":[22]}
        if failure=="preflight" or (failure=="environment" and calls) else observed)
    original_source={"commit":"ARTIFICIAL_FIXED","dirty":False,"status_porcelain":""}
    monkeypatch.setattr(entry,"source",lambda:{**original_source,"dirty":True}
        if failure=="source" and calls else original_source)
    monkeypatch.setenv("T1_REFERENCE_ALLOCATION_ID","ARTIFICIAL_BEFORE")
    def process(**kwargs):
        index=len(calls)
        calls.append({**kwargs,"input_paths":dict(kwargs["input_paths"])})
        args=kwargs["arguments"]
        allocation=args[args.index("--allocation-id")+1]
        environment={"hostname":observed["hostname"],"machine":observed["machine"],
            "kernel_release":observed["kernel"],"python_executable":observed["python_executable"],
            "python":observed["python_version"],"numpy":observed["numpy_version"],
            "numpy_module_file":observed["numpy_file"],"cpu_affinity":[23],
            "thread_environment":observed["thread_environment"],"ppid":os.getpid(),
            "analysis_allocation_id":allocation,"measurement_allocation_id":allocation}
        if failure=="allocation":
            environment["analysis_allocation_id"]=environment["measurement_allocation_id"]="ARTIFICIAL_WRONG"
        files[kwargs["output_paths"]["summary"]]={"source_commit":"ARTIFICIAL_FIXED","environment":environment,
            "all_requested_checks_passed":exits[index]==0,"error":None,
            "scientific_status":"ARTIFICIAL_COMPLETE" if exits[index]==0 else "PARTIAL"}
        before={name:{"state":"REGULAR_FILE"} for name in kwargs["input_paths"]}
        after={**before,"base_design":{"state":"ABSENT"}} if failure=="inputs" else before
        return {"exit_code":exits[index],"input_state_before":before,"input_state_after":after}
    monkeypatch.setattr(entry,"_process_evidence",process)
    args=[str(PARENT),"--config",str(config),"--runtime-profile",str(profile),"--output-dir",str(output),
          "--source-commit","ARTIFICIAL_FIXED"]
    if smc:
        args.extend(["--dataset-dir",str(dataset)])
    monkeypatch.setattr(sys,"argv",args)
    return entry.main(),calls,saved


@pytest.mark.parametrize("smc",[False,True])
def test_real_branch_cli_complete_receipts_and_all_inputs(monkeypatch,smc):
    result,calls,saved=artificial_attempt(monkeypatch,smc=smc)
    final=saved["host-completion.json"]
    assert result==0 and len(calls)==2 and final["status"]=="COMPLETED"
    assert final["actual_child_exit_code"]==final["actual_independent_exit_code"]==0
    assert final["child_runtime_and_allocation_match"]==[True,True]
    assert final["child_inputs_unchanged"]==[True,True]
    for call in calls:
        args=call["arguments"]
        assert args[args.index("--allocation-id")+1]==final["allocation_id"]
        assert args[args.index("--source-commit")+1]=="ARTIFICIAL_FIXED"
        assert call["environment"]["T1_REFERENCE_ALLOCATION_ID"]==final["allocation_id"]
        assert ("--dataset-dir" in args)==smc
    assert calls[0]["arguments"][-1]==("ACK_SERVER_ONLY_T1_STRATIFIED_SUPPLY_SMC" if smc
                                         else "ACK_SERVER_ONLY_T1_CONSERVATIVE_DENSITY_UPDATE")
    assert ("--input-dir" if smc else "--construction-dir") in calls[1]["arguments"]
    initial={"design","runtime_profile","base_design"}
    if smc:
        initial|={"inference_inputs","population_design"}
    assert set(calls[0]["input_paths"])==initial
    extra={"constructor_summary","constructor_readout"}
    if smc:
        extra|={"forward-records.jsonl","likelihood-calls.jsonl","transitions.jsonl"}
    assert set(calls[1]["input_paths"])==initial|extra
    assert saved["preflight.json"]["admitted"] is True


def test_partial_real_exits_retained_without_completion(monkeypatch):
    result,calls,saved=artificial_attempt(monkeypatch,smc=True,exits=(2,2))
    final=saved["host-completion.json"]
    assert result==3 and len(calls)==2 and final["scientific_status"]=="PARTIAL"
    assert final["actual_child_exit_code"]==final["actual_independent_exit_code"]==2
    assert final["status"]=="FAILED_OR_INCOMPLETE" and final["all_requested_checks_passed"] is False
    assert final["process_record_failure"] is None


@pytest.mark.parametrize("failure",["allocation","inputs","source","environment"])
def test_current_evidence_changes_stop_before_independent(monkeypatch,failure):
    result,calls,saved=artificial_attempt(monkeypatch,failure=failure)
    final=saved["host-completion.json"]
    assert result==3 and len(calls)==1 and final["actual_independent_exit_code"] is None
    assert final["status"]=="FAILED_OR_INCOMPLETE" and final["all_requested_checks_passed"] is False
    assert final["process_record_failure"]["type"]=="RuntimeError"


def test_runtime_mismatch_is_rejected_before_any_child_step(monkeypatch):
    result,calls,saved=artificial_attempt(monkeypatch,failure="preflight")
    final=saved["host-completion.json"]
    assert result==3 and calls==[] and final["scientific_status"]=="NOT_RUN"
    assert saved["preflight.json"]["admitted"] is False
    assert final["actual_child_exit_code"] is None and final["actual_independent_exit_code"] is None
