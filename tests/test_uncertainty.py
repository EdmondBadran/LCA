import math
from dataclasses import replace

from pytest import approx

from lca.scenarios import apply_scenario
from lca.study import Factor
from lca.uncertainty import monte_carlo, sensitivity, spread_of, triangle


def test_spread_from_quality_scores():
    # Scores of 2 add 0.0006 + 0.0001 + 0.0002 + 0.000025 + 0.0006, plus 0.0006 basic variance.
    factor = Factor("A", "A", "kg", 1.0, quality=(2, 2, 2, 2, 2))
    assert spread_of(factor) == approx(math.sqrt(0.002125))
    assert spread_of(Factor("B", "B", "kg", 1.0)) == 0


def test_triangle_ends_and_middle():
    assert triangle(1, 2, 3, 0) == 1
    assert triangle(1, 2, 3, 0.5) == 2
    assert triangle(1, 2, 3, 1) == 3
    assert triangle(5, 5, 5, 0.3) == 5
    # Mode at the low end: chance = 1 - (3 - x)^2 / 4, so 0.75 gives x = 2.
    assert triangle(1, 1, 3, 0.75) == 2


def test_same_seed_same_answer(small_study):
    first = monte_carlo({"baseline": small_study}, runs=200, seed=1)["baseline"]
    again = monte_carlo({"baseline": small_study}, runs=200, seed=1)["baseline"]
    other = monte_carlo({"baseline": small_study}, runs=200, seed=2)["baseline"]
    assert first == again
    assert first.runs != other.runs


def test_the_range_surrounds_the_answer(small_study):
    spread = monte_carlo({"baseline": small_study}, runs=4000)["baseline"]
    assert spread.low < 26 < spread.high
    assert spread.median == approx(26, abs=0.3)
    # Steel alone varies: 1 to 3 kg at about 3 keeps the total between roughly 23 and 29.
    assert spread.low > 22.5
    assert spread.high < 29.8


def test_scenarios_share_their_draws(small_study):
    longer = apply_scenario(small_study, {"name": "Longer", "life_years": 8})
    result = monte_carlo({"baseline": small_study, "longer": longer}, runs=300)
    assert result["longer"].chance_lower == 1
    pairs = zip(result["baseline"].runs, result["longer"].runs, strict=True)
    assert all((base - 20) / 2 == approx(new - 20) for base, new in pairs)


def test_sensitivity_puts_the_largest_swing_first(small_study):
    swings = sensitivity(small_study)
    assert swings[0].name == "Body: quantity"
    assert (swings[0].low, swings[0].high) == (23, 29)  # 1 x 3 + 20 and 3 x 3 + 20


def test_exact_data_does_not_swing(small_study):
    factors = {key: replace(value, quality=()) for key, value in small_study.factors.items()}
    study = replace(small_study, factors=factors, lines=small_study.lines[1:])
    assert all(swing.size == 0 for swing in sensitivity(study))
