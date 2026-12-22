"""Impact calculation and aggregation. Pure functions, no file I/O."""

from collections.abc import Callable, Sequence

from lca.errors import DataError, UnknownProcessError
from lca.models import IMPACT_NAMES, Impacts, InventoryLine, LineResult, Study

STAGE_ORDER = (
    "Raw Material",
    "Component",
    "Manufacturing",
    "Packaging",
    "Transport",
    "Resource Use",
    "Use",
    "End-of-Life",
)


def calculate(
    study: Study, product_id: str | None = None, scenario: str | None = None
) -> list[LineResult]:
    """Return the impacts of every inventory line, optionally for one product and scenario.

    A line's impact is `quantity_in x process factor` for each category. The output quantity
    is only used for the per-output-unit figure and is never added to the line total.
    """
    lines = [line for line in study.inventory if product_id in (None, line.product_id)]
    if product_id is not None and not lines:
        raise DataError(f"unknown product: {product_id}")
    if scenario is not None and not any(line.scenario == scenario for line in lines):
        where = f" for product {product_id}" if product_id is not None else ""
        raise DataError(f"unknown scenario: {scenario}{where}")
    return [_calculate_line(study, line) for line in lines if scenario in (None, line.scenario)]


def _calculate_line(study: Study, line: InventoryLine) -> LineResult:
    process = study.processes.get(line.process_id)
    if process is None:
        raise UnknownProcessError(
            f"product {line.product_id}, scenario {line.scenario}, line {line.line_id}: "
            f"unknown process {line.process_id}"
        )
    impacts = Impacts(process.gwp, process.energy, process.water).scaled(line.quantity_in)
    per_output_unit = impacts.scaled(1 / line.quantity_out) if line.quantity_out > 0 else None
    return LineResult(
        line, impacts, per_output_unit, line.unit == process.unit, process.not_covered
    )


def total(results: Sequence[LineResult]) -> Impacts:
    """Sum the impacts of all results."""
    return sum((r.impacts for r in results), Impacts())


def coverage_gaps(results: Sequence[LineResult]) -> dict[str, int]:
    """Count the results whose process does not cover energy or water (0 when none)."""
    return {
        name: sum(name in r.not_covered for r in results)
        for name in IMPACT_NAMES
        if name != "gwp"
    }


def by_stage(results: Sequence[LineResult]) -> dict[str, Impacts]:
    """Sum impacts per life-cycle stage: STAGE_ORDER first, then unknown stages alphabetically."""
    totals = _group(results, lambda r: r.line.stage)

    def order(stage: str) -> tuple[int, str]:
        if stage in STAGE_ORDER:
            return STAGE_ORDER.index(stage), ""
        return len(STAGE_ORDER), stage

    return {stage: totals[stage] for stage in sorted(totals, key=order)}


def by_process(results: Sequence[LineResult]) -> dict[str, Impacts]:
    """Sum impacts per process id, in first-seen order."""
    return _group(results, lambda r: r.line.process_id)


def top_contributors(results: Sequence[LineResult], impact: str, n: int = 10) -> list[LineResult]:
    """Return the n results with the largest value of one impact, largest first."""
    return sorted(results, key=lambda r: r.impacts.get(impact), reverse=True)[:n]


def _group(
    results: Sequence[LineResult], key: Callable[[LineResult], str]
) -> dict[str, Impacts]:
    grouped: dict[str, Impacts] = {}
    for result in results:
        k = key(result)
        grouped[k] = grouped.get(k, Impacts()) + result.impacts
    return grouped
