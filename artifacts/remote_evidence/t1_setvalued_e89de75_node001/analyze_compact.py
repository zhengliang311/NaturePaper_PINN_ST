from __future__ import annotations

import json
import statistics
from collections import defaultdict
from pathlib import Path


summary = json.loads((Path(__file__).parent / "run-summary.json").read_text())
mechanisms = (
    "SUPPLY_LOSS",
    "FLOW_EQUIVALENT_DEMAND_CONTRACTION",
)


def stats(values):
    ordered = sorted(float(value) for value in values)
    return {
        "min": ordered[0],
        "median": statistics.median(ordered),
        "max": ordered[-1],
    }


records = []
for cohort in ("development", "holdout"):
    for row in summary[cohort]["rows"]:
        truth = row["truth_mechanism"]
        wrong = next(item for item in mechanisms if item != truth)
        correct_search = row["mechanism_searches"][truth]
        wrong_search = row["mechanism_searches"][wrong]
        records.append(
            {
                "cohort": cohort,
                "design": row["information_design"],
                "issue": int(row["issue_time_seconds"]),
                "truth": truth,
                "correct_count": int(correct_search["finite_feasible_candidate_count"]),
                "correct_min_residual": float(correct_search["minimum_exact_residual_vehicles"]),
                "wrong_min_residual": float(wrong_search["minimum_exact_residual_vehicles"]),
                "diameter": float(
                    correct_search["finite_candidate_normalized_linf_diameter_lower_bound"]
                ),
                "truth_min_distance": float(
                    correct_search["post_search_truth_diagnostic"][
                        "minimum_normalized_linf_distance_from_truth_to_finite_candidate"
                    ]
                ),
                "truth_max_distance": float(
                    correct_search["post_search_truth_diagnostic"][
                        "maximum_normalized_linf_distance_from_truth_to_finite_candidate"
                    ]
                ),
                "spans": {
                    key: float(value["span"])
                    for key, value in correct_search["parameter_extents_lower_bound"].items()
                },
            }
        )


def summarize(rows):
    result = {
        "row_count": len(rows),
        "correct_candidate_count": stats(row["correct_count"] for row in rows),
        "correct_min_residual_vehicles": stats(
            row["correct_min_residual"] for row in rows
        ),
        "incorrect_min_residual_vehicles": stats(
            row["wrong_min_residual"] for row in rows
        ),
        "incorrect_margin_above_0.5_vehicles": stats(
            row["wrong_min_residual"] - 0.5 for row in rows
        ),
        "finite_candidate_normalized_linf_diameter_lower_bound": stats(
            row["diameter"] for row in rows
        ),
        "truth_to_nearest_finite_candidate_normalized_linf": stats(
            row["truth_min_distance"] for row in rows
        ),
        "truth_to_farthest_finite_candidate_normalized_linf": stats(
            row["truth_max_distance"] for row in rows
        ),
    }
    for parameter in (
        "plateau_supply_fraction_descriptor",
        "recovery_start_seconds",
        "recovery_duration_seconds",
    ):
        values = [row["spans"][parameter] for row in rows if parameter in row["spans"]]
        if values:
            result[f"{parameter}_span_lower_bound"] = stats(values)
    return result


groups = defaultdict(list)
for record in records:
    groups[
        (
            record["cohort"],
            record["design"],
            record["issue"],
            record["truth"],
        )
    ].append(record)

closest_wrong = min(records, key=lambda row: row["wrong_min_residual"])
smallest_diameter = min(records, key=lambda row: row["diameter"])
payload = {
    "overall": summarize(records),
    "by_cohort": {
        cohort: summarize([row for row in records if row["cohort"] == cohort])
        for cohort in ("development", "holdout")
    },
    "by_design_and_issue": {
        f"{design}|{issue}": summarize(
            [
                row
                for row in records
                if row["design"] == design and row["issue"] == issue
            ]
        )
        for design in ("sparse_async", "full_zero_delay_reference")
        for issue in (1500, 3600)
    },
    "by_full_group": {
        "|".join(map(str, key)): summarize(rows) for key, rows in sorted(groups.items())
    },
    "closest_incorrect_mechanism_row": closest_wrong,
    "smallest_correct_set_diameter_row": smallest_diameter,
}
print(json.dumps(payload, indent=2, sort_keys=True))
