"""Compare the original visible RG observations with true-parameter CTM/LTM means.

This result-after, server-only diagnostic reads archived RG minute counts. It
does not evolve traffic, rerun assimilation, touch RW, or rescore R+ v0.1.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import sys
from pathlib import Path
from types import ModuleType
from typing import Any

import numpy as np


ROOT = Path(__file__).resolve().parents[2]
REPLAY_PATH = ROOT / "scripts/experiments/run_t1_rplus_rg_posterior_endpoint_replay_v01.py"
REPLAY_LOG = ROOT / "artifacts/remote_evidence/t1_rplus_rg_endpoint_4a4d967_gpu2_r1/run.log"
SERVER_ACK = "ACK_SERVER_ONLY_T1_RPLUS_RG_VISIBLE_OBSERVATIONS_V01"
CASES = (
    ("RG03", "FLOW_EQUIVALENT_DEMAND_CONTRACTION"),
    ("RG01", "SUPPLY_LOSS"),
)
ISSUE = 2100


def _load_module(name: str, path: Path) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot import {path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


REPLAY = _load_module("t1_rplus_rg_visible_observation_replay_v01", REPLAY_PATH)
RPLUS = REPLAY.RPLUS


def preflight(replay_log_path: Path = REPLAY_LOG) -> dict[str, Any]:
    """Admit only the two already-consumed references; perform no traffic run."""

    archived = REPLAY.preflight()
    formal = archived["formal"]
    rg = REPLAY._read_json(REPLAY.RG_PATH)
    if (
        formal["source_commit"] != "d7510d8"
        or rg["source_commit"] != "8d9dff6"
        or rg["formal_v0_1_evidence"]["source_commit"] != "d7510d8"
        or formal["validation"]["profiles_consumed"] is not False
    ):
        raise ValueError("the original RG evidence provenance differs")
    lines = replay_log_path.read_text(encoding="utf-8").splitlines()
    if not lines or json.loads(lines[-1]).get("status") != "RG_POSTERIOR_ENDPOINT_REPLAY_PARITY_PASSED":
        raise ValueError("the original-observation replay parity record is missing")

    selected = []
    for profile_id, mechanism in CASES:
        matches = [
            row for row in archived["references"]
            if row["profile"]["profile_id"] == profile_id
            and row["truth_mechanism"] == mechanism
        ]
        if len(matches) != 1:
            raise ValueError("the selected RG reference is not unique")
        reference = matches[0]
        ref_id = reference["reference_id"]
        if lines.count(f"REFERENCE_V0_1_PARITY_PASSED {ref_id}") != 1:
            raise ValueError(f"the original-observation replay parity is missing for {ref_id}")
        formal_row = formal["development"]["references"][reference["reference_ordinal"]]
        if formal_row["reference"] != reference:
            raise ValueError(f"the formal reference definition differs for {ref_id}")
        truths = archived["truths"][ref_id]
        ctm = truths["old_ctm"]
        ltm = truths["same_coordinate_ltm"]
        if ctm.shape != (40, 3) or ltm.shape != (40, 3):
            raise ValueError("the archived original CTM/LTM count shape differs")
        bundle = RPLUS.build_observation_bundle(archived["config"], reference, ctm)
        archived_counts = formal_row["observation"]["available_slot_count_by_issue"]
        for issue in (2100, 2700):
            if int(archived_counts[str(issue)]) != int(np.count_nonzero(bundle.availability_by_issue[issue])):
                raise ValueError(f"the reconstructed visible-slot count differs for {ref_id}/{issue}")
        selected.append({"reference": reference, "ctm": ctm, "ltm": ltm, "packet": bundle.full_packets[ISSUE]})
    return {
        "config": archived["config"],
        "selected": selected,
        "audit": {
            "status": "ZERO_TRAFFIC_RG_VISIBLE_OBSERVATION_PREFLIGHT_PASSED",
            "reference_count": len(selected),
            "issue_time_seconds": ISSUE,
            "new_ctm_run_count": 0,
            "new_ltm_run_count": 0,
            "rw_run_count": 0,
            "observation_reconstruction": "ORIGINAL_CONFIG_SEEDS_AND_ARCHIVED_OLD_CTM_COUNTS",
            "consistency_evidence": "FORMAL_VISIBLE_SLOT_COUNTS_AND_RG_REPLAY_SCORE_PARITY",
        },
    }


def _residual_summary(ctm: np.ndarray, ltm: np.ndarray) -> dict[str, float | int]:
    return {
        "visible_count": int(ctm.size),
        "ctm_signed_mean_anscombe": float(np.mean(ctm)),
        "ltm_signed_mean_anscombe": float(np.mean(ltm)),
        "ctm_rmse_anscombe": float(np.sqrt(np.mean(ctm * ctm))),
        "ltm_rmse_anscombe": float(np.sqrt(np.mean(ltm * ltm))),
        "ctm_log_likelihood_kernel": float(-0.5 * np.sum(ctm * ctm)),
        "ltm_log_likelihood_kernel": float(-0.5 * np.sum(ltm * ltm)),
    }


def diagnose(admitted: dict[str, Any]) -> dict[str, Any]:
    """Use the exact frozen Anscombe/unit-variance observation likelihood."""

    ends = RPLUS.interval_end_seconds(1200, 3600, 60)
    sensors = admitted["config"]["observation_process"]["sensor_order"]
    results = []
    for row in admitted["selected"]:
        packet = row["packet"]
        indices = np.asarray(packet.flat_indices, dtype=np.int64)
        observed = np.asarray(packet.transformed_counts, dtype=np.float64)
        ctm = RPLUS.packet_predictions(row["ctm"][None, :, :], packet)[0] - observed
        ltm = RPLUS.packet_predictions(row["ltm"][None, :, :], packet)[0] - observed
        ctm_ll = float(RPLUS._packet_log_likelihoods(row["ctm"][None, :, :], packet)[0])
        ltm_ll = float(RPLUS._packet_log_likelihoods(row["ltm"][None, :, :], packet)[0])
        by_sensor = []
        for sensor_index, sensor in enumerate(sensors):
            mask = indices % len(sensors) == sensor_index
            by_sensor.append({"sensor": sensor, **_residual_summary(ctm[mask], ltm[mask])})
        by_minute = []
        for end in ends[ends <= ISSUE]:
            mask = ends[indices // len(sensors)] == end
            if np.any(mask):
                by_minute.append({"interval_end_seconds": int(end), **_residual_summary(ctm[mask], ltm[mask])})
        flat_ctm = row["ctm"].reshape(-1)[indices]
        flat_ltm = row["ltm"].reshape(-1)[indices]
        by_visible_slot = [
            {
                "interval_end_seconds": int(ends[index // len(sensors)]),
                "sensor": sensors[index % len(sensors)],
                "ctm_anscombe_residual": float(ctm[position]),
                "ltm_anscombe_residual": float(ltm[position]),
                "ctm_minus_ltm_mean_vehicles": float(flat_ctm[position] - flat_ltm[position]),
            }
            for position, index in enumerate(indices)
        ]
        results.append({
            "reference_id": row["reference"]["reference_id"],
            "profile_id": row["reference"]["profile"]["profile_id"],
            "mechanism": row["reference"]["truth_mechanism"],
            "visible_observation_count": int(indices.size),
            "all_visible": _residual_summary(ctm, ltm),
            "ltm_minus_ctm_log_likelihood_kernel": ltm_ll - ctm_ll,
            "by_sensor": by_sensor,
            "by_interval_end": by_minute,
            "by_visible_slot": by_visible_slot,
        })
    return {
        "status": "RG_VISIBLE_OBSERVATION_DIAGNOSTIC_COMPLETED",
        "role": "RESULT_AFTER_CONSUMED_RG_OBSERVATION_DIAGNOSTIC_NOT_FORMAL_SCORING",
        "issue_time_seconds": ISSUE,
        "new_ctm_run_count": 0,
        "new_ltm_run_count": 0,
        "rw_run_count": 0,
        "reference_count": len(results),
        "references": results,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--preflight", action="store_true")
    parser.add_argument("--replay-log", type=Path, default=REPLAY_LOG)
    parser.add_argument("--server-ack", default="")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args(argv)
    admitted = preflight(args.replay_log)
    if args.preflight:
        print(json.dumps(admitted["audit"], sort_keys=True))
        return 0
    if args.output is None:
        parser.error("--output is required")
    if args.server_ack != SERVER_ACK:
        raise RuntimeError("the visible-observation server acknowledgement is required")
    RPLUS._require_server_execution(
        admitted["config"], admitted["config"]["execution_policy"]["required_server_acknowledgement"]
    )
    result = diagnose(admitted)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("x", encoding="utf-8") as handle:
        json.dump(result, handle, sort_keys=True, separators=(",", ":"))
    print(json.dumps({"status": result["status"], "reference_count": result["reference_count"], "new_traffic_runs": 0}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
