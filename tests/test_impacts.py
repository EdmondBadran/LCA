from dataclasses import replace

import pytest
from pytest import approx

from lca.impacts import by_stage, calculate, coverage, largest, total
from lca.study import LcaError, Line


def test_quantity_times_factor(small_study):
    results = calculate(small_study)
    assert [result.climate for result in results] == [6, 20]
    assert total(results) == 26


def test_stages_add_up_and_follow_the_life_cycle(small_study):
    study = replace(small_study, lines=list(reversed(small_study.lines)))
    stages = by_stage(calculate(study))
    assert list(stages) == ["Raw Material", "Use"]
    assert sum(stages.values()) == 26


def test_a_longer_life_spreads_the_product_but_not_its_use(small_study):
    study = replace(small_study, info={**small_study.info, "life_years": 8})
    assert [result.climate for result in calculate(study)] == [3, 20]


def test_missing_energy_is_left_out_and_reported(small_study):
    results = calculate(small_study)
    assert results[1].energy is None
    assert total(results, "energy") == 50
    assert coverage(results, "energy") == approx(6 / 26)


def test_largest_first(small_study):
    assert [result.line.part for result in largest(calculate(small_study))] == ["Light", "Body"]


def test_unknown_factor(small_study):
    lines = [Line(9, "Use", "Mystery", "NOPE", 1, 1, 1, "kg")]
    with pytest.raises(LcaError, match="unknown factor NOPE"):
        calculate(replace(small_study, lines=lines))
