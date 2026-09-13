"""Compare cut-loop and return-on event effects without comparing raw totals."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

CUT_TOPOLOGY = "MATCHED_RETURN_CUT_INDEPENDENT"
ON_TOPOLOGY = "MATCHED_RETURN_ON"
GRIDS = ("G2", "G3")
WINDOWS = ("2_to_20", "2_to_32")
COMMON_METRICS = (
    "network_time_spent",
    "total_time_spent",
    "maximum_density",
    "cumulative_admitted",
    "cumulative_discharged",
    "terminal_network_mass",
    "terminal_queue",
    "terminal_total_mass",
)
G4_SIGN_REVERSAL_METRICS = (
    "network_time_spent",
    "total_time_spent",
    "terminal_network_mass",
    "terminal_total_mass",
)


def _read(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _sign(value: float, tolerance: float = 1e-12) -> int:
    return 0 if abs(value) <= tolerance else (1 if value > 0.0 else -1)


def _time_pair(cut_value: float | None, on_value: float | None) -> dict[str, Any]:
    return {
        "cut": cut_value,
        "return_on": on_value,
        "cut_minus_return_on": (
            None if cut_value is None or on_value is None else float(cut_value - on_value)
        ),
    }


def _returned_to_reference(row: dict[str, Any]) -> bool:
    terminal = row["terminal_state_difference_at_32"]
    if "returned_to_zero_event_reference" in terminal:
        return bool(terminal["returned_to_zero_event_reference"])
    return bool(
        terminal["maximum_absolute_density_difference"] <= 1e-12
        and terminal["absolute_queue_difference"] <= 1e-12
        and abs(terminal["total_mass_difference"]) <= 1e-12
    )


def compare_summaries(cut: dict[str, Any], on: dict[str, Any]) -> dict[str, Any]:
    if cut.get("status") != "COMPLETE" or on.get("status") != "COMPLETE":
        raise ValueError("both scientific summaries must be COMPLETE")
    if cut.get("execution_complete") is not True or cut.get(
        "scientific_checks_passed"
    ) is not True:
        raise ValueError("cut summary execution and scientific checks must both pass")
    if cut.get("topology_id") != CUT_TOPOLOGY:
        raise ValueError("cut summary has an unexpected topology")
    cut_rows = {
        (
            row["case"]["solver_grid_id"],
            row["case"]["restriction_structure_id"],
        ): row
        for row in cut["cases"]
        if row["status"] == "COMPLETE" and row["case"]["epsilon"] == 0.8
    }
    on_rows = {
        (
            row["case"]["solver_grid_id"],
            row["case"]["restriction_structure_id"],
        ): row
        for row in on["cases"]
        if row["status"] == "COMPLETE"
        and row["case"]["epsilon"] == 0.8
        and row["case"]["topology_id"] == ON_TOPOLOGY
    }
    expected = {
        (grid, structure)
        for grid in GRIDS
        for structure in (
            "PF0_CROSS_FIFO_NONE",
            "PF1_NESTED_TWO_STRIP",
            "PF2_ACTIVE_PAIR_FULL_FIFO",
        )
    }
    if set(cut_rows) != expected or set(on_rows) != expected:
        raise ValueError("one or both summaries lack the fixed high-dose comparison matrix")

    rows = []
    differences: dict[tuple[str, str], dict[str, dict[str, float]]] = {}
    for grid, structure in sorted(expected):
        cut_row = cut_rows[(grid, structure)]
        on_row = on_rows[(grid, structure)]
        windows = {}
        for window in WINDOWS:
            cut_effect = cut_row["traffic_metrics"][window]["case_minus_reference"]
            on_effect = on_row["traffic_metrics"][window]["case_minus_reference"]
            windows[window] = {
                metric: float(cut_effect[metric]) - float(on_effect[metric])
                for metric in COMMON_METRICS
            }
        differences[(grid, structure)] = windows
        cut_boundary = cut_row["boundaries"]
        on_boundary = on_row["boundaries"]
        rows.append(
            {
                "solver_grid_id": grid,
                "restriction_structure_id": structure,
                "cut_classification": cut_row["classification"],
                "return_on_classification": on_row["classification"],
                "qualified_ordered_prefix": {
                    "cut": cut_row["qualified_ordered_prefix"],
                    "return_on": on_row["qualified_ordered_prefix"],
                },
                "single_blocker_interpretable": {
                    "cut": cut_row["single_blocker_interpretable"],
                    "return_on": on_row["single_blocker_interpretable"],
                },
                "first_persistent_start_time": {
                    node: _time_pair(
                        cut_boundary[node]["physical_receiving_constraint"][
                            "first_persistent_start_time"
                        ],
                        on_boundary[node]["physical_receiving_constraint"][
                            "first_persistent_start_time"
                        ],
                    )
                    for node in ("B", "A")
                },
                "first_multi_blocker_time": _time_pair(
                    cut_row["partial_fifo_node_C"]["first_multi_blocker_time"],
                    on_row["partial_fifo_node_C"]["first_multi_blocker_time"],
                ),
                "maximum_simultaneous_blocker_count": {
                    "cut": cut_row["partial_fifo_node_C"][
                        "maximum_simultaneous_blocker_count"
                    ],
                    "return_on": on_row["partial_fifo_node_C"][
                        "maximum_simultaneous_blocker_count"
                    ],
                },
                "returned_to_own_zero_event_reference_at_32": {
                    "cut": _returned_to_reference(cut_row),
                    "return_on": _returned_to_reference(on_row),
                },
                "cut_minus_return_on_event_effect": windows,
            }
        )

    cross_grid = []
    for structure in sorted({key[1] for key in expected}):
        signs = {
            window: {
                metric: {
                    grid: _sign(differences[(grid, structure)][window][metric])
                    for grid in GRIDS
                }
                for metric in COMMON_METRICS
            }
            for window in WINDOWS
        }
        cross_grid.append(
            {
                "restriction_structure_id": structure,
                "classification_pairs_by_grid": {
                    grid: {
                        "cut": cut_rows[(grid, structure)]["classification"],
                        "return_on": on_rows[(grid, structure)]["classification"],
                    }
                    for grid in GRIDS
                },
                "classification_pair_agreement": (
                    (
                        cut_rows[("G2", structure)]["classification"],
                        on_rows[("G2", structure)]["classification"],
                    )
                    == (
                        cut_rows[("G3", structure)]["classification"],
                        on_rows[("G3", structure)]["classification"],
                    )
                ),
                "qualified_ordered_prefix_pairs_by_grid": {
                    grid: {
                        "cut": cut_rows[(grid, structure)]["qualified_ordered_prefix"],
                        "return_on": on_rows[(grid, structure)][
                            "qualified_ordered_prefix"
                        ],
                    }
                    for grid in GRIDS
                },
                "qualified_ordered_prefix_pair_agreement": (
                    (
                        cut_rows[("G2", structure)]["qualified_ordered_prefix"],
                        on_rows[("G2", structure)]["qualified_ordered_prefix"],
                    )
                    == (
                        cut_rows[("G3", structure)]["qualified_ordered_prefix"],
                        on_rows[("G3", structure)]["qualified_ordered_prefix"],
                    )
                ),
                "event_effect_difference_sign_by_grid": signs,
                "event_effect_difference_sign_agreement": {
                    window: {
                        metric: len(set(signs[window][metric].values())) == 1
                        for metric in COMMON_METRICS
                    }
                    for window in WINDOWS
                },
                "g4_event_effect_sign_reversal": {
                    window: {
                        metric: (
                            signs[window][metric]["G2"]
                            * signs[window][metric]["G3"]
                            == -1
                        )
                        for metric in G4_SIGN_REVERSAL_METRICS
                    }
                    for window in WINDOWS
                },
            }
        )
    sign_reversal = any(
        reversal
        for item in cross_grid
        for window in item["g4_event_effect_sign_reversal"].values()
        for reversal in window.values()
    )
    classification_or_order_inconsistency = any(
        not item["classification_pair_agreement"]
        or not item["qualified_ordered_prefix_pair_agreement"]
        for item in cross_grid
    )
    cut_internal_triggered = bool(cut["g4_trigger_assessment"]["triggered"])
    return {
        "status": "COMPLETE",
        "comparison_basis": (
            "CUT_MINUS_RETURN_ON_OF_WITHIN_TOPOLOGY_EVENT_MINUS_ZERO_EFFECTS_ONLY"
        ),
        "raw_cross_topology_totals_compared": False,
        "cut_source_commit": cut["source_commit"],
        "return_on_source_commit": on["source_commit"],
        "rows": rows,
        "cross_grid_checks": cross_grid,
        "g4_trigger_assessment": {
            "cut_internal_triggered": cut_internal_triggered,
            "cut_on_classification_or_order_cross_grid_inconsistency": (
                classification_or_order_inconsistency
            ),
            "cut_on_event_effect_sign_reversal_cross_grid": sign_reversal,
            "triggered": bool(
                cut_internal_triggered
                or classification_or_order_inconsistency
                or sign_reversal
            ),
        },
        "limitations": [
            "The comparison estimates the effect of replacing dynamic return "
            "recirculation with a fixed independent baseline supply in this normalized "
            "model; it is not evidence of adaptive signal-control resilience.",
            "The event window ending at 32 is not called full-lifecycle unless each "
            "topology separately returned to its own zero-event reference.",
        ],
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cut-summary", type=Path, required=True)
    parser.add_argument("--on-summary", type=Path, required=True)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args(argv)
    result = compare_summaries(_read(args.cut_summary), _read(args.on_summary))
    text = json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
    if args.output is None:
        print(text, end="")
    else:
        with args.output.open("x", encoding="utf-8", newline="\n") as handle:
            handle.write(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
