#!/usr/bin/env python3
"""Select scientific source data for the unenumerated supply-history comparison."""
from __future__ import annotations

import argparse
import json
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-dir", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    completed = json.loads((args.run_dir / "host-completion.json").read_text())
    verified = json.loads((args.run_dir / "independent-analysis/independent-summary.json").read_text())
    if completed["status"] != "COMPLETED" or not verified["all_requested_checks_passed"]:
        raise ValueError("scientific source data require completed independent evaluation")
    study = json.loads((args.run_dir / "study-results/study-readout.json").read_text())
    rows = []
    for result, independent in zip(study["measurements"], verified["measurements"], strict=True):
        if (result["issue_time_s"], result["design_id"]) != (independent["issue_time_s"], independent["design_id"]):
            raise ValueError("source-data rows must retain the independently evaluated order")
        posterior, panel = result["posterior"], result["observation_panel"]
        rows.append({
            "issue_time_s": result["issue_time_s"],
            "observation_design": result["design_id"],
            "available_observation_count": independent["observation_count"],
            "effective_atom_count": independent["effective_support"],
            "candidate_ids": posterior["candidate_ids"],
            "prior_weights": posterior["prior_weights"],
            "posterior_weights": independent["posterior_weights"],
            "target_atoms": result["target_atoms"],
            "fine_ctm_evaluation_truth": study["primary_truth"][result["issue_time_s"]],
            "continuous_reference_evaluation_truth": study["secondary_truth"][result["issue_time_s"]],
            **{key: independent[key] for key in (
                "primary_prior_score", "primary_posterior_score", "secondary_prior_score", "secondary_posterior_score",
                "conditional_recovery_weights", "continuous_minus_ctm_normalized_state", "continuous_minus_ctm_inventory_veh")},
            "observation_clock": [{key: observation[key] for key in (
                "channel_id", "observed_at_s", "available_at_s", "revised_at_s")}
                for observation in panel["observations"]],
            "maximum_standardized_candidate_observation_discrepancy": independent["maximum_standardized_observation_discrepancy"],
            "maximum_raw_candidate_discrepancy_by_channel": independent["maximum_raw_discrepancy_by_channel"],
        })
    data = {
        "table": "Extended Data Table 3, parts c–d",
        "event_source": "Prescribed road-internal supply history absent from the fixed eight-trajectory catalogue",
        "capacity_fraction_stages": [[0, 1200, 1], [1200, 2100, 0.125], [2100, 2550, 0.375], [2550, 5400, 1]],
        "observation_source": "Cell transmission model with 6.25-m cells and 0.25-s steps",
        "predictive_atoms": "Unchanged continuous-time cumulative boundary trajectories",
        "physical_road_jam_storage_veh": [37.5, 37.5, 37.5],
        "future_supply_loss_target_times_s": [2250, 2450, 2650],
        "working_standard_deviation": {"count_veh": 1, "spatial_mean_density_veh_per_m": 0.01},
        "score": "Marginal weighted-CDF continuous ranked probability score",
        "semantic_component_weights": [1 / 3, 1 / 3, 1 / 3],
        "interval": "Central weighted-CDF 95 percent",
        "measurements": rows,
    }
    with args.output.open("x", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2, allow_nan=False)
        handle.write("\n")
    print(json.dumps({"bytes": args.output.stat().st_size, "measurement_rows": len(rows)}))


if __name__ == "__main__":
    main()
