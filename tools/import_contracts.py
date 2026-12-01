"""Custom import-linter contracts for ADR-0001 rules the built-in contract types cannot express.

Registered in ``[tool.importlinter] contract_types`` in pyproject.toml. ``lint-imports`` puts the
current working directory on ``sys.path``, so it must run from the repository root (the Makefile,
pre-commit and CI all do).

* ``AdapterIsolationContract``: only allowed importers (entrypoints) and other adapters may import
  an adapters package, at any nesting depth and including from the adapter's own domain module.
* ``ExternalPackageAllowlistContract``: source modules may import only the standard library and an
  explicit allowlist of third-party packages, so new dependencies are a visible config change.
"""

import sys
from dataclasses import dataclass
from typing import cast

from grimp import ImportGraph
from importlinter.application import output
from importlinter.domain import fields
from importlinter.domain.contract import Contract, ContractCheck


@dataclass(frozen=True)
class _Violation:
    importer: str
    imported: str
    line_numbers: tuple[int, ...]


def _is_within(module: str, package: str) -> bool:
    return module == package or module.startswith(package + ".")


def _has_segment(module: str, segment: str) -> bool:
    return segment in module.split(".")


def _violation(graph: ImportGraph, importer: str, imported: str) -> _Violation:
    details = graph.get_import_details(importer=importer, imported=imported)
    return _Violation(importer, imported, tuple(sorted(d["line_number"] for d in details)))


def _check_result(violations: list[_Violation]) -> ContractCheck:
    return ContractCheck(kept=not violations, metadata={"violations": violations})


def _render_violations(check: ContractCheck, description: str) -> None:
    for violation in cast(list[_Violation], check.metadata["violations"]):
        lines = ", ".join(f"l.{n}" for n in violation.line_numbers)
        output.print_error(f"{violation.importer} {description} {violation.imported}:")
        output.print_error(
            f"-   {violation.importer} -> {violation.imported} ({lines})", bold=False
        )
        output.new_line()


class AdapterIsolationContract(Contract):
    """Only ``allowed_importers`` and other adapters may import an adapters package.

    An adapters package is any module with a dotted-path segment equal to ``adapter_segment``,
    e.g. ``foresight_engine.evidence.adapters`` or ``foresight_engine.evidence.sources.adapters``.
    """

    adapter_segment = fields.StringField(required=False, default="adapters")
    allowed_importers = fields.ListField(subfield=fields.StringField())

    def check(self, graph: ImportGraph, verbose: bool) -> ContractCheck:  # noqa: ARG002
        violations = [
            _violation(graph, importer, imported)
            for importer in sorted(graph.modules)
            if self._is_restricted(importer)
            for imported in sorted(graph.find_modules_directly_imported_by(importer))
            if self._is_adapter(imported)
        ]
        return _check_result(violations)

    def render_broken_contract(self, check: ContractCheck) -> None:
        _render_violations(check, "is not allowed to import adapters package")

    def _is_adapter(self, module: str) -> bool:
        return _has_segment(module, cast(str, self.adapter_segment))

    def _is_restricted(self, importer: str) -> bool:
        allowed = cast(list[str], self.allowed_importers)
        return not self._is_adapter(importer) and not any(_is_within(importer, a) for a in allowed)


class ExternalPackageAllowlistContract(Contract):
    """``source_modules`` may import only the standard library and ``allowed_external_packages``.

    Descendants of each source module are checked too unless ``include_descendants`` is false.
    Modules with a dotted-path segment in ``exempt_segments`` (e.g. adapters) are not checked.
    """

    source_modules = fields.ListField(subfield=fields.StringField())
    allowed_external_packages = fields.ListField(subfield=fields.StringField())
    include_descendants = fields.BooleanField(required=False, default=True)
    exempt_segments = fields.ListField(subfield=fields.StringField(), required=False, default=[])

    def check(self, graph: ImportGraph, verbose: bool) -> ContractCheck:  # noqa: ARG002
        violations = [
            _violation(graph, importer, imported)
            for importer in sorted(self._checked_modules(graph))
            for imported in sorted(graph.find_modules_directly_imported_by(importer))
            if self._is_disallowed_external(imported)
        ]
        return _check_result(violations)

    def render_broken_contract(self, check: ContractCheck) -> None:
        _render_violations(check, "may not depend on external package")

    def _checked_modules(self, graph: ImportGraph) -> set[str]:
        exempt = cast(list[str], self.exempt_segments)
        modules: set[str] = set()
        for source in cast(list[str], self.source_modules):
            modules.add(source)
            if self.include_descendants:
                modules |= graph.find_descendants(source)
        return {m for m in modules if not any(_has_segment(m, s) for s in exempt)}

    def _is_disallowed_external(self, imported: str) -> bool:
        root_packages = cast(list[str], self.session_options["root_packages"])
        if any(_is_within(imported, root) for root in root_packages):
            return False
        top_level = imported.split(".", maxsplit=1)[0]
        allowed = cast(list[str], self.allowed_external_packages)
        return top_level not in sys.stdlib_module_names and top_level not in allowed
