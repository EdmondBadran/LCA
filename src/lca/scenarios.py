"""What-if scenarios: the baseline study with a few lines changed."""

from dataclasses import replace

from lca.study import LcaError, Line, Study, above_zero, number


def apply_scenario(study: Study, scenario: dict) -> Study:
    """Return a copy of the study with one scenario's changes made."""
    name = scenario["name"]
    lines = {line.id: line for line in study.lines}
    for change in scenario.get("lines") or []:
        line = lines.get(change.get("line"))
        if line is None:
            raise LcaError(f"scenario {name}: there is no line {change.get('line')}")
        lines[line.id] = change_line(line, change, study, name)

    info = dict(study.info)
    if "life_years" in scenario:
        info["life_years"] = above_zero(scenario["life_years"], f"scenario {name}: life_years")
    return replace(study, info=info, lines=list(lines.values()))


def change_line(line: Line, change: dict, study: Study, name: str) -> Line:
    if "factor" in change:
        if change["factor"] not in study.factors:
            raise LcaError(f"scenario {name}: unknown factor {change['factor']}")
        line = replace(line, factor_id=change["factor"], unit=change.get("unit", line.unit))
    if "quantity" in change:
        quantity = number(change["quantity"], f"scenario {name}: quantity")
        # Unless the scenario gives its own range, keep the old one in proportion.
        if line.quantity:
            low, high = (value * quantity / line.quantity for value in (line.low, line.high))
        else:
            low, high = min(line.low, quantity), max(line.high, quantity)
        line = replace(
            line,
            quantity=quantity,
            low=number(change.get("low", low), f"scenario {name}: low"),
            high=number(change.get("high", high), f"scenario {name}: high"),
        )
    return line


def all_versions(study: Study) -> dict[str, Study]:
    """The baseline and every scenario, by id."""
    versions = {"baseline": study}
    for scenario in study.scenarios:
        versions[scenario["id"]] = apply_scenario(study, scenario)
    return versions
