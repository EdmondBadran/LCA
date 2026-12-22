"""Tests for the impact calculator, using the hand-checkable tiny_study."""

from dataclasses import replace

import pytest
from pytest import approx

from lca.calculator import (
    STAGE_ORDER,
    by_process,
    by_stage,
    calculate,
    coverage_gaps,
    top_contributors,
    total,
)
from lca.errors import DataError, UnknownProcessError
from lca.models import Impacts, Process


def test_totals_no_double_count(tiny_study):
    results = calculate(tiny_study, "P1", "Base")
    t = total(results)
    assert t.gwp == approx(9.0)
    assert t.energy == approx(86.0)
    assert t.water == approx(24.2)
    # The ELEC line is 10 kWh x 0.5 = 5.0, not 10.0 (output quantity is never added).
    assert [r.impacts.gwp for r in results] == approx([4.0, 5.0])


def test_no_filters_returns_every_line_in_order(tiny_study):
    results = calculate(tiny_study)
    assert [(r.line.scenario, r.line.line_id) for r in results] == [
        ("Base", 1),
        ("Base", 2),
        ("Alt", 1),
    ]


def test_scenarios_not_mixed(tiny_study):
    assert total(calculate(tiny_study, "P1", "Alt")).gwp == approx(2.0)


def test_scenario_filter_without_product(tiny_study):
    assert len(calculate(tiny_study, scenario="Alt")) == 1


def test_per_output_unit(tiny_study):
    results = calculate(tiny_study, "P1", "Base")
    assert results[1].per_output_unit.gwp == approx(5.0)
    assert results[1].per_output_unit.energy == approx(36.0)
    # quantity_out 0 gives None, not a ZeroDivisionError.
    assert results[0].per_output_unit is None


def test_per_output_unit_divides_by_quantity_out(tiny_study):
    line = replace(tiny_study.inventory[1], quantity_out=4.0)
    study = replace(tiny_study, inventory=(line,))
    result = calculate(study)[0]
    assert result.per_output_unit.gwp == approx(5.0 / 4.0)


def test_unit_ok_when_units_match(tiny_study):
    assert all(r.unit_ok for r in calculate(tiny_study))


def test_unit_mismatch_flag(tiny_study):
    bad = replace(tiny_study.inventory[0], unit="lb")
    study = replace(tiny_study, inventory=(bad, *tiny_study.inventory[1:]))
    results = calculate(study, "P1", "Base")
    assert results[0].unit_ok is False
    assert results[0].impacts.gwp == approx(4.0)  # impacts are still computed
    assert results[1].unit_ok is True


def test_unknown_process_raises(tiny_study):
    bad = replace(tiny_study.inventory[0], process_id="NOPE")
    study = replace(tiny_study, inventory=(bad, *tiny_study.inventory[1:]))
    with pytest.raises(UnknownProcessError, match="NOPE") as excinfo:
        calculate(study)
    assert "P1" in str(excinfo.value)
    assert "line 1" in str(excinfo.value)


def test_unknown_product_raises(tiny_study):
    with pytest.raises(DataError, match="unknown product"):
        calculate(tiny_study, "ZZZ")


def test_unknown_scenario_raises(tiny_study):
    with pytest.raises(DataError, match="unknown scenario"):
        calculate(tiny_study, "P1", "Nope")


def test_by_stage_order_and_sum(tiny_study):
    results = calculate(tiny_study, "P1", "Base")
    stages = by_stage(results)
    assert list(stages) == ["Raw Material", "Manufacturing"]
    assert sum(v.gwp for v in stages.values()) == approx(total(results).gwp)


def test_unknown_stage_sorts_last(make_result):
    results = [
        make_result(stage="Zeta"),
        make_result(stage="Alpha"),
        make_result(stage="Transport"),
    ]
    assert list(by_stage(results)) == ["Transport", "Alpha", "Zeta"]


def test_stage_order_is_canonical():
    assert STAGE_ORDER == (
        "Raw Material",
        "Component",
        "Manufacturing",
        "Packaging",
        "Transport",
        "Resource Use",
        "Use",
        "End-of-Life",
    )


def test_by_stage_sums_lines_in_same_stage(make_result):
    results = [
        make_result(stage="Transport", gwp=1.0, energy=2.0),
        make_result(stage="Transport", gwp=3.0, energy=4.0),
    ]
    assert by_stage(results)["Transport"].gwp == approx(4.0)
    assert by_stage(results)["Transport"].energy == approx(6.0)


def test_by_process_first_seen_order(make_result):
    results = [
        make_result(process_id="B", gwp=1.0),
        make_result(process_id="A", gwp=2.0),
        make_result(process_id="B", gwp=3.0),
    ]
    grouped = by_process(results)
    assert list(grouped) == ["B", "A"]
    assert grouped["B"].gwp == approx(4.0)


def test_total_of_nothing_is_zero():
    assert total([]).gwp == 0.0


def test_top_contributors(tiny_study):
    results = calculate(tiny_study, "P1", "Base")
    assert [r.line.process_id for r in top_contributors(results, "gwp", 1)] == ["ELEC"]
    assert [r.line.process_id for r in top_contributors(results, "water", 2)] == ["STEEL", "ELEC"]


def test_top_contributors_default_limit(make_result):
    results = [make_result(line_id=i, gwp=float(i)) for i in range(1, 15)]
    top = top_contributors(results, "gwp")
    assert len(top) == 10
    assert top[0].line.line_id == 14


def with_grid(study):
    """Add GRID (energy and water not covered) and line P1/Base/3 using 10 kWh of it."""
    grid = Process("GRID", "Energy", "Grid", "kWh", 0.13096, 0.0, 0.0, ("energy", "water"))
    line = replace(
        study.inventory[1], line_id=3, stage="Manufacturing", process_id="GRID",
        description="Grid power", quantity_in=10.0, quantity_out=0.0,
    )
    return replace(
        study, processes={**study.processes, "GRID": grid}, inventory=study.inventory + (line,)
    )


def test_uncovered_line_flags_and_keeps_gwp(tiny_study):
    results = calculate(with_grid(tiny_study), "P1", "Base")

    line3 = results[2]
    assert line3.impacts.gwp == approx(1.3096)  # 10 kWh x 0.13096
    assert (line3.impacts.energy, line3.impacts.water) == (0.0, 0.0)
    assert line3.not_covered == ("energy", "water")
    assert results[0].not_covered == () and results[1].not_covered == ()
    # GWP 4.0 + 5.0 + 1.3096; energy 50.0 + 36.0 + 0; water 24.0 + 0.2 + 0
    assert total(results).gwp == approx(10.3096)
    assert total(results).energy == approx(86.0)
    assert total(results).water == approx(24.2)
    assert line3.impacts == Impacts(line3.impacts.gwp, 0.0, 0.0)


def test_coverage_gaps_counts_lines(tiny_study):
    study = with_grid(tiny_study)
    assert coverage_gaps(calculate(study, "P1", "Base")) == {"energy": 1, "water": 1}
    assert coverage_gaps(calculate(tiny_study, "P1", "Base")) == {"energy": 0, "water": 0}
    assert coverage_gaps([]) == {"energy": 0, "water": 0}
