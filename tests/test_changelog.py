from dataclasses import replace

import pytest
from pytest import approx

from lca.changelog import by_step, explain_changes
from lca.study import Factor, LcaError, Line


def row(line_id, kind, step="Fix"):
    return {"line_id": str(line_id), "kind": kind, "step": step, "reason": "because"}


@pytest.fixture
def original(small_study):
    lines = [Line(1, "Raw Material", "Body", "STEEL", 2, 2, 2, "kg")]
    return replace(small_study, info={"name": "Old"}, lines=lines)


def corrected(original, changes, extra=(), **line_changes):
    line = replace(original.lines[0], original_line=1, **line_changes)
    return replace(original, lines=[line, *extra], changes=changes)


def test_quantity_first_then_factor(original):
    # 2 x 3 = 6 becomes 5 x 1 = 5: +9 for the quantity at the old factor, then -10.
    study = corrected(
        original, [row(1, "quantity"), row(1, "factor")], quantity=5, factor_id="GREEN_STEEL"
    )
    assert [change.effect for change in explain_changes(original, study)] == [9, -10]


def test_added_line(original):
    power = Line(2, "Use", "Light", "POWER", 4, 4, 4, "kWh")
    study = corrected(original, [row(2, "added", "Use added")], extra=[power])
    assert by_step(explain_changes(original, study)) == {"Use added": 2}


def test_new_unit_counts_as_a_factor_change(original):
    factors = {**original.factors, "SHEET": Factor("SHEET", "Sheet", "m2", 8.0)}
    study = corrected(
        original, [row(1, "factor")], quantity=0.5, unit="m2", factor_id="SHEET"
    )
    study = replace(study, factors=factors)
    assert explain_changes(original, study)[0].effect == approx(4 - 6)


def test_a_hidden_change_is_refused(original):
    study = corrected(original, [], quantity=5)
    with pytest.raises(LcaError, match="does not match"):
        explain_changes(original, study)


def test_a_change_that_never_happened_is_refused(original):
    study = corrected(original, [row(1, "quantity")])
    with pytest.raises(LcaError, match="does not match"):
        explain_changes(original, study)


def test_a_dropped_line_is_refused(original):
    study = replace(original, lines=[], changes=[])
    with pytest.raises(LcaError, match="carried over"):
        explain_changes(original, study)


def test_a_unit_spelled_differently_does_not_hide_a_quantity(original):
    old = replace(original, lines=[replace(original.lines[0], unit="kg^2")])
    study = corrected(original, [row(1, "factor")], quantity=1, unit="kg2", factor_id="GREEN_STEEL")
    with pytest.raises(LcaError, match="does not match"):
        explain_changes(old, study)
