from __future__ import annotations

import pytest

from cascade_pinn.verification.source_independence import (
    audit_source_dependencies,
)


def test_static_dependency_audit_accepts_only_the_frozen_import_roots() -> None:
    result = audit_source_dependencies(
        "from __future__ import annotations\nfrom fractions import Fraction\n",
        allowed_import_roots={"__future__", "fractions"},
        forbidden_identifiers={"production_solver"},
    )

    assert result.passed is True
    assert result.imported_roots == ("__future__", "fractions")
    assert result.unexpected_import_roots == ()


@pytest.mark.parametrize(
    ("source", "field"),
    [
        ("import cascade_pinn.physics\n", "unexpected_import_roots"),
        ("from ..physics import solver\n", "relative_import_count"),
        ("module = __import__('cascade_pinn.physics')\n", "dynamic_import_calls"),
        ("import importlib\nmodule = importlib.import_module('x')\n", "dynamic_import_calls"),
        ("result = eval(expression)\n", "dangerous_builtin_references"),
        ("loader = getattr(module, name)\n", "dangerous_builtin_references"),
        ("production_solver(value)\n", "forbidden_identifiers_found"),
    ],
)
def test_static_dependency_audit_rejects_forbidden_paths(
    source: str,
    field: str,
) -> None:
    result = audit_source_dependencies(
        source,
        allowed_import_roots={"__future__", "fractions", "importlib"},
        forbidden_identifiers={"production_solver"},
    )

    assert result.passed is False
    assert getattr(result, field)


def test_static_dependency_audit_rejects_invalid_source_and_names() -> None:
    with pytest.raises(SyntaxError):
        audit_source_dependencies(
            "not valid python (",
            allowed_import_roots=set(),
            forbidden_identifiers=set(),
        )
    with pytest.raises(ValueError, match="non-empty"):
        audit_source_dependencies(
            "value = 1\n",
            allowed_import_roots={""},
            forbidden_identifiers=set(),
        )
