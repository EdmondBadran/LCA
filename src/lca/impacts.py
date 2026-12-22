"""The core sum of an LCA: quantity x factor, added up by stage and by part."""

from dataclasses import dataclass

from lca.study import CATEGORIES, STAGES, Factor, LcaError, Line, Study


@dataclass(frozen=True)
class Result:
    """One inventory line with its impacts for the whole functional unit."""

    line: Line
    factor: Factor
    amount: float
    climate: float
    energy: float | None
    water: float | None


def calculate(study: Study) -> list[Result]:
    results = []
    for line in study.lines:
        factor = study.factors.get(line.factor_id)
        if factor is None:
            raise LcaError(f"line {line.id} ({line.part}): unknown factor {line.factor_id}")
        amount = line.quantity * times_needed(study, line)
        results.append(
            Result(
                line=line,
                factor=factor,
                amount=amount,
                climate=amount * factor.climate,
                energy=None if factor.energy is None else amount * factor.energy,
                water=None if factor.water is None else amount * factor.water,
            )
        )
    return results


def times_needed(study: Study, line: Line) -> float:
    """How often a line counts in the functional unit.

    Charging happens every year of use. Everything else happens once per laptop, and a laptop
    that lasts six years only owes four sixths of itself to a four-year study.
    """
    if line.per_year:
        return study.service_years
    return study.service_years / study.life_years


def total(results: list[Result], category: str = "climate") -> float:
    """Add up one category. Lines without data are left out; see coverage()."""
    return sum(getattr(result, category) or 0.0 for result in results)


def by_stage(results: list[Result], category: str = "climate") -> dict[str, float]:
    """Totals per life-cycle stage, in life-cycle order."""
    stages = {result.line.stage for result in results}
    ordered = [stage for stage in STAGES if stage in stages]
    ordered += sorted(stages.difference(STAGES))
    return {
        stage: total([result for result in results if result.line.stage == stage], category)
        for stage in ordered
    }


def largest(results: list[Result], count: int | None = None) -> list[Result]:
    return sorted(results, key=lambda result: result.climate, reverse=True)[:count]


def coverage(results: list[Result], category: str) -> float:
    """Share of the climate impact that comes from lines with data for this category.

    Climate is the only category with data on every line, so it serves as the yardstick.
    """
    everything = sum(abs(result.climate) for result in results)
    if not everything:
        return 0.0
    covered = [result for result in results if getattr(result, category) is not None]
    return sum(abs(result.climate) for result in covered) / everything


def summary(results: list[Result]) -> dict[str, float]:
    return {category: total(results, category) for category in CATEGORIES}
