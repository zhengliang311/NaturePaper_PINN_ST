"""Cross-implementation prescribed-input agreement; no traffic evolution."""
from fractions import Fraction as Q
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))
from cascade_pinn.physics.competing_service import component_specs, component_design, network_cases
from analyze_t1_competing_service import capacities, component_specs as independent_specs, expected_cases


def test_new_constructor_and_independent_input_contract():
    config = json.loads((ROOT / "configs/physics/t1_competing_service_development_design.json").read_text(encoding="utf-8"))
    independent = independent_specs(config)
    assert network_cases(config) == expected_cases(config)
    for spec in component_specs(config):
        design = component_design(config, spec)
        other = independent[spec["component_id"]]
        assert [link.length_m for link in design.links] == other["lengths"]
        assert design.node_caps[0].rate_at(Q(0)) == other["demand"]
        cuts = sorted({Q(0), design.horizon, *(p.start for cap in design.node_caps for p in cap.segments)})
        for a, b in zip(cuts, cuts[1:]):
            t = (a+b)/2
            assert [cap.rate_at(t) for cap in design.node_caps] == capacities(t, other, config)
