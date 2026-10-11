#!/usr/bin/env python3
"""Select publication source data from completed finite-measurement records."""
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
    independent = json.loads((args.run_dir / "independent-analysis/independent-summary.json").read_text())
    if completed["status"] != "COMPLETED" or not independent["all_requested_checks_passed"]:
        raise ValueError("publication data require the completed independent readout")
    constructed = json.loads((args.run_dir / "measurement-results/measurement-readout.json").read_text())
    rows = []
    for result, verified in zip(constructed["results"], independent["measurements"], strict=True):
        if (result["issue_time_s"], result["design_id"]) != (verified["issue_time_s"], verified["design_id"]):
            raise ValueError("publication rows must retain the independently evaluated order")
        posterior = result["posterior"]
        panel = result["observation_panel"]
        rows.append({
            "issue_time_s": verified["issue_time_s"],
            "observation_design": verified["design_id"],
            "available_observation_count": verified["observation_count"],
            "effective_atom_count": verified["effective_support"],
            "candidate_ids": posterior["candidate_ids"],
            "prior_weights": posterior["prior_weights"],
            "posterior_weights": posterior["posterior_weights"],
            "target_atoms": result["target_atoms"],
            "evaluation_truth": constructed["evaluation_truth"][result["issue_time_s"]],
            "prior_score": verified["prior_score"],
            "posterior_score": verified["posterior_score"],
            "conditional_recovery_weights": verified["conditional_recovery_weights"],
            "observation_clock": [{key: record[key] for key in
                ("channel_id", "observed_at_s", "available_at_s", "revised_at_s")}
                for record in panel["observations"]],
            "maximum_standardized_candidate_observation_discrepancy": verified["maximum_standardized_observation_discrepancy"],
            "maximum_raw_candidate_discrepancy_by_channel": verified["maximum_raw_discrepancy_by_channel"],
        })
    data = {
        "table": "Extended Data Table 3, parts a–b",
        "event_source": "Prescribed synthetic road-internal supply loss in a two-signal corridor",
        "state_observation_source": "Fine cell transmission model with 6.25-m cells and 0.25-s steps",
        "candidate_source": "Continuous-time cumulative boundary solutions",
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
