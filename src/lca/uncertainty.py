"""How sure are we? Monte Carlo runs and a one-at-a-time sensitivity test.

Two things are uncertain on every line. The quantity lies in a triangle between its low and high
value. The factor follows a lognormal curve whose width comes from its five data-quality scores
(the pedigree matrix used by the ecoinvent database), or from a range when one is known.
"""

import math
import random
from dataclasses import dataclass, replace

from lca.impacts import calculate, times_needed, total
from lca.study import Factor, Study

# Extra variance for scores 1 to 5, as listed in the slides of B. Weidema (2011), "Uncertainty
# reduction in consequential LCA models":
# https://forum.ecoinvent.org/files/20111004_weidema_uncertainty_reduction_in_consequential_lca_models.pdf
QUALITY_VARIANCE = {
    "reliability": (0.0, 0.0006, 0.002, 0.008, 0.04),
    "completeness": (0.0, 0.0001, 0.0006, 0.002, 0.008),
    "time": (0.0, 0.0002, 0.002, 0.008, 0.04),
    "place": (0.0, 0.000025, 0.0001, 0.0006, 0.002),
    "technology": (0.0, 0.0006, 0.008, 0.04, 0.12),
}
BASIC_VARIANCE = 0.0006  # what remains even for perfect data


@dataclass(frozen=True)
class Spread:
    """The outcome of many random runs."""

    median: float
    low: float  # 95% of the runs lie between low and high
    high: float
    chance_lower: float | None  # share of runs that beat the baseline
    runs: list[float]


@dataclass(frozen=True)
class Swing:
    """The total when one input takes its low or its high value."""

    name: str
    low: float
    high: float

    @property
    def size(self) -> float:
        return abs(self.high - self.low)


def spread_of(factor: Factor) -> float:
    """Standard deviation of the factor's logarithm. Unscored factors do not vary."""
    if factor.climate_range:
        low, high = factor.climate_range
        return math.log(high / low) / (2 * 1.96)  # 95% of a bell curve is 1.96 sd each way
    if not factor.quality:
        return 0.0
    tables = QUALITY_VARIANCE.values()
    extra = sum(table[score - 1] for table, score in zip(tables, factor.quality, strict=True))
    return math.sqrt(BASIC_VARIANCE + extra)


def triangle(low: float, mode: float, high: float, chance: float) -> float:
    """The value below which a `chance` share of a triangular distribution lies."""
    if high <= low:
        return mode
    split = (mode - low) / (high - low)
    if chance < split:
        return low + math.sqrt(chance * (high - low) * (mode - low))
    return high - math.sqrt((1 - chance) * (high - low) * (high - mode))


def monte_carlo(versions: dict[str, Study], runs: int = 10_000, seed: int = 14044):
    """Run every version of the study with the same random draws and return a Spread for each.

    Sharing the draws matters. If aluminium happens to be dirty in one run, it is dirty in every
    scenario of that run, so the scenarios are compared on equal terms.
    """
    rng = random.Random(seed)
    baseline = versions["baseline"]
    factors = baseline.factors
    spreads = {factor_id: spread_of(factor) for factor_id, factor in factors.items()}
    prepared = {
        name: [(line, times_needed(study, line)) for line in study.lines]
        for name, study in versions.items()
    }

    totals = {name: [] for name in versions}
    for _ in range(runs):
        climate = {
            factor_id: factor.climate * math.exp(rng.gauss(0, 1) * spreads[factor_id])
            for factor_id, factor in factors.items()
        }
        chance = {line.id: rng.random() for line in baseline.lines}
        for name, lines in prepared.items():
            totals[name].append(
                sum(
                    triangle(line.low, line.quantity, line.high, chance[line.id])
                    * times
                    * climate[line.factor_id]
                    for line, times in lines
                )
            )
    return {
        name: summarise(values, None if name == "baseline" else totals["baseline"])
        for name, values in totals.items()
    }


def summarise(values: list[float], baseline: list[float] | None) -> Spread:
    ordered = sorted(values)
    count = len(ordered)
    chance_lower = None
    if baseline is not None:
        wins = sum(value < base for value, base in zip(values, baseline, strict=True))
        chance_lower = wins / count
    return Spread(
        median=ordered[count // 2],
        low=ordered[int(count * 0.025)],
        high=ordered[int(count * 0.975)],
        chance_lower=chance_lower,
        runs=values,
    )


def sensitivity(study: Study) -> list[Swing]:
    """Move one input at a time to its low and high value; the largest swing comes first."""
    swings = []
    for line in study.lines:
        ends = []
        for quantity in (line.low, line.high):
            lines = [
                replace(other, quantity=quantity) if other.id == line.id else other
                for other in study.lines
            ]
            ends.append(total(calculate(replace(study, lines=lines))))
        swings.append(Swing(f"{line.part}: quantity", *ends))

    used = {line.factor_id for line in study.lines}
    for factor_id in used:
        factor = study.factors[factor_id]
        reach = math.exp(1.96 * spread_of(factor))  # the 95% range of the factor
        ends = []
        for climate in (factor.climate / reach, factor.climate * reach):
            factors = {**study.factors, factor_id: replace(factor, climate=climate)}
            ends.append(total(calculate(replace(study, factors=factors))))
        swings.append(Swing(f"{factor.name}: factor", *ends))
    return sorted(swings, key=lambda swing: (-swing.size, swing.name))
