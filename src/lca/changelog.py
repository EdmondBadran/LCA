"""Explain, step by step, how the original workbook total became the new one."""

from dataclasses import dataclass

from lca.impacts import Result, calculate
from lca.study import LcaError, Study


@dataclass(frozen=True)
class Change:
    """One correction and what it did to the climate total."""

    step: str
    part: str
    before: str
    after: str
    effect: float
    reason: str
    source: str


def explain_changes(original: Study, study: Study) -> list[Change]:
    """Return every correction in the order of changes.csv.

    The effects add up exactly to the difference between the two totals. When both the quantity
    and the factor of a line changed, the quantity goes first and is valued at the old factor.
    """
    old_results = {result.line.id: result for result in calculate(original)}
    new_results = {result.line.id: result for result in calculate(study)}
    check_all_documented(old_results, new_results, study.changes)

    changes = []
    for row in study.changes:
        new = new_results[int(row["line_id"])]
        old = old_results.get(new.line.original_line)
        if row["kind"] == "added":
            before = "not counted"
            after = f"{amount(new.amount)} {new.line.unit}"
            effect = new.climate
            source = f"{new.line.source}, {new.factor.source}"
        elif row["kind"] == "quantity":
            before = f"{amount(old.amount)} {old.line.unit}"
            after = f"{amount(new.amount)} {new.line.unit}"
            effect = (new.amount - old.amount) * old.factor.climate
            source = new.line.source
        else:
            before = f"{amount(old.factor.climate)} per {old.line.unit}"
            after = f"{amount(new.factor.climate)} per {new.line.unit}"
            # With a new unit the old and new quantities cannot be compared, so the whole
            # difference belongs to the factor.
            same_unit = unit(old) == unit(new)
            start = new.amount * old.factor.climate if same_unit else old.climate
            effect = new.climate - start
            source = new.factor.source
        changes.append(
            Change(row["step"], new.line.part, before, after, effect, row["reason"], source)
        )
    return changes


def by_step(changes: list[Change]) -> dict[str, float]:
    steps: dict[str, float] = {}
    for change in changes:
        steps[change.step] = steps.get(change.step, 0.0) + change.effect
    return steps


def check_all_documented(old_results: dict, new_results: dict, rows: list[dict]) -> None:
    """Refuse to hide a change: what differs must be in changes.csv, and nothing else."""
    documented = [(row["line_id"], row["kind"]) for row in rows]
    actual = []
    for line_id, new in new_results.items():
        if new.line.original_line is None:
            actual.append((str(line_id), "added"))
            continue
        old = old_results.get(new.line.original_line)
        if old is None:
            raise LcaError(f"line {line_id}: the original has no line {new.line.original_line}")
        if unit(old) != unit(new):
            actual.append((str(line_id), "factor"))
            continue
        if old.amount != new.amount:
            actual.append((str(line_id), "quantity"))
        if old.factor.climate != new.factor.climate:
            actual.append((str(line_id), "factor"))

    if sorted(documented) != sorted(actual):
        wrong = sorted(set(documented) ^ set(actual)) or "a row is repeated"
        raise LcaError(f"changes.csv does not match the data: {wrong}")
    kept = [new.line.original_line for new in new_results.values() if new.line.original_line]
    if sorted(kept) != sorted(old_results):
        raise LcaError("every line of the original must be carried over exactly once")


def unit(result: Result) -> str:
    """The unit without spelling differences: the workbook writes cm^2 for cm2."""
    return result.line.unit.replace("^", "").lower()


def amount(value: float) -> str:
    """A readable number: 20000, 54.618, 0.06."""
    return f"{value:.5g}"
