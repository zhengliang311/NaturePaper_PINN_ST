"""Static dependency guards for executable-reference provenance.

This is defense in depth for repository-controlled source files.  It detects
ordinary, relative, and common dynamic import paths plus forbidden symbol
references.  It cannot prove intellectual or human independence and must not
be reported as such.
"""

from __future__ import annotations

import ast
from collections.abc import Collection
from dataclasses import dataclass

_DANGEROUS_BUILTINS = frozenset(
    {
        "__import__",
        "compile",
        "eval",
        "exec",
        "getattr",
        "globals",
        "locals",
        "vars",
    }
)

@dataclass(frozen=True, slots=True)
class SourceDependencyAudit:
    """Immutable result of one syntax-tree dependency audit."""

    passed: bool
    imported_roots: tuple[str, ...]
    unexpected_import_roots: tuple[str, ...]
    forbidden_identifiers_found: tuple[str, ...]
    relative_import_count: int
    dynamic_import_calls: tuple[str, ...]
    dangerous_builtin_references: tuple[str, ...]


def audit_source_dependencies(
    source: str,
    *,
    allowed_import_roots: Collection[str],
    forbidden_identifiers: Collection[str],
) -> SourceDependencyAudit:
    """Audit imports and named references in Python ``source`` using its AST."""

    if not isinstance(source, str):
        raise TypeError("source must be text")
    allowed = frozenset(allowed_import_roots)
    forbidden = frozenset(forbidden_identifiers)
    if any(not isinstance(item, str) or not item for item in allowed | forbidden):
        raise ValueError("dependency audit names must be non-empty strings")

    tree = ast.parse(source)
    imported_roots: set[str] = set()
    identifiers: set[str] = set()
    relative_import_count = 0
    dynamic_import_calls: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported_roots.update(alias.name.split(".", 1)[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                relative_import_count += 1
            if node.module:
                imported_roots.add(node.module.split(".", 1)[0])
        elif isinstance(node, ast.Name):
            identifiers.add(node.id)
        elif isinstance(node, ast.Attribute):
            identifiers.add(node.attr)
        elif isinstance(node, ast.Call):
            if isinstance(node.func, ast.Name) and node.func.id == "__import__":
                dynamic_import_calls.add("__import__")
            elif isinstance(node.func, ast.Attribute) and node.func.attr == "import_module":
                dynamic_import_calls.add("import_module")

    unexpected = imported_roots - allowed
    forbidden_found = identifiers & forbidden
    dangerous_builtins = identifiers & _DANGEROUS_BUILTINS
    passed = not (
        unexpected
        or forbidden_found
        or relative_import_count
        or dynamic_import_calls
        or dangerous_builtins
    )
    return SourceDependencyAudit(
        passed=passed,
        imported_roots=tuple(sorted(imported_roots)),
        unexpected_import_roots=tuple(sorted(unexpected)),
        forbidden_identifiers_found=tuple(sorted(forbidden_found)),
        relative_import_count=relative_import_count,
        dynamic_import_calls=tuple(sorted(dynamic_import_calls)),
        dangerous_builtin_references=tuple(sorted(dangerous_builtins)),
    )
