"""Look for mistakes in a study before trusting its numbers."""

from collections import Counter
from dataclasses import dataclass

from lca.impacts import calculate, total
from lca.scenarios import apply_scenario
from lca.study import STAGES, Study

# Half the Earth's circumference is about 20,000 km. This leaves room for shipping detours.
LONGEST_TRIP_KM = 30_000


@dataclass(frozen=True)
class Issue:
    level: str  # "error" stops the calculation, "warning" does not
    message: str


def check_study(study: Study) -> list[Issue]:
    errors = find_errors(study)
    if not errors:
        for scenario in study.scenarios:
            changed = find_errors(apply_scenario(study, scenario))
            errors += [f"scenario {scenario['name']}: {message}" for message in changed]
    if errors:
        return [Issue("error", message) for message in errors]
    return [Issue("warning", message) for message in find_warnings(study)]


def find_errors(study: Study) -> list[str]:
    if not study.lines:
        return ["the inventory is empty"]
    errors = []
    for line_id, count in Counter(line.id for line in study.lines).items():
        if count > 1:
            errors.append(f"line {line_id} appears {count} times")
    for line in study.lines:
        where = f"line {line.id} ({line.part})"
        factor = study.factors.get(line.factor_id)
        if factor is None:
            errors.append(f"{where}: unknown factor {line.factor_id}")
        elif factor.unit != line.unit:
            errors.append(f"{where}: unit is {line.unit} but the factor is per {factor.unit}")
        if line.quantity < 0:
            errors.append(f"{where}: quantity is below zero")
        if not line.low <= line.quantity <= line.high:
            errors.append(f"{where}: quantity must lie between low and high")
    return errors


def find_warnings(study: Study) -> list[str]:
    warnings = []
    stages = {line.stage for line in study.lines}
    for stage in sorted(stages.difference(STAGES)):
        warnings.append(f"'{stage}' is not a standard life-cycle stage")
    if "grave" in str(study.info.get("boundary", "")).lower():
        for stage in ("Use", "End-of-Life"):
            if stage not in stages:
                warnings.append(f"the boundary is cradle-to-grave but there is no {stage} stage")

    warnings += impossible_freight(study)
    warnings += unknown_sources(study)
    if (study.folder / "unfinished.json").exists():
        warnings.append("some entries are unfinished and not counted. Open the study with 'lca app'")

    results = calculate(study)
    everything = total(results)
    for result in results:
        if len(results) > 1 and everything > 0 and result.climate > everything / 2:
            share = result.climate / everything
            warnings.append(f"{result.line.part} alone is {share:.0%} of the climate impact")
    return warnings


def impossible_freight(study: Study) -> list[str]:
    """Catch a distance typed as tonne-km, the mistake that inflated the original workbook."""
    mass = study.info.get("shipped_mass_kg")
    if not mass:
        mass = sum(line.quantity for line in study.lines if line.unit == "kg")
    if not mass:
        return []
    warnings = []
    for line in study.lines:
        if line.unit != "tonne-km":
            continue
        distance = line.quantity * 1000 / mass
        if distance > LONGEST_TRIP_KM:
            warnings.append(
                f"{line.part}: {line.quantity:g} tonne-km means carrying {mass:.3g} kg over "
                f"{distance:,.0f} km. Was a distance entered instead of mass x distance?"
            )
    return warnings


def unknown_sources(study: Study) -> list[str]:
    if not study.sources:
        return []
    used = {line.source for line in study.lines}
    for factor in study.factors.values():
        used.add(factor.source)
        if factor.energy is not None or factor.water is not None:
            used.add(factor.energy_water_source)
    unknown = sorted(used.difference(study.sources))
    return [f"source '{source or '(blank)'}' is not in sources.csv" for source in unknown]
