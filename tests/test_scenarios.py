import pytest

from lca.impacts import calculate, total
from lca.scenarios import apply_scenario
from lca.study import LcaError


def climate(study, **scenario):
    return total(calculate(apply_scenario(study, {"name": "Test", **scenario})))


def test_swap_a_factor(small_study):
    assert climate(small_study, lines=[{"line": 1, "factor": "GREEN_STEEL"}]) == 22  # 2 x 1 + 20


def test_change_a_quantity_and_its_range(small_study):
    scenario = {"name": "Test", "lines": [{"line": 1, "quantity": 4}]}
    line = apply_scenario(small_study, scenario).lines[0]
    assert (line.low, line.quantity, line.high) == (2, 4, 6)


def test_longer_life(small_study):
    assert climate(small_study, life_years=8) == 23  # 6 / 2 + 20


def test_the_baseline_is_left_alone(small_study):
    climate(small_study, life_years=8, lines=[{"line": 1, "quantity": 100}])
    assert total(calculate(small_study)) == 26


@pytest.mark.parametrize(
    ("scenario", "message"),
    [
        ({"lines": [{"line": 7}]}, "no line 7"),
        ({"lines": [{"line": 1, "factor": "GOLD"}]}, "unknown factor GOLD"),
        ({"life_years": 0}, "more than zero"),
    ],
)
def test_mistakes_are_explained(small_study, scenario, message):
    with pytest.raises(LcaError, match=message):
        climate(small_study, **scenario)
