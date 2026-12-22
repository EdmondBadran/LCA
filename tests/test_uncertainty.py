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
    # A different score in each place: 0 + 0.0001 + 0.002 + 0.0006 + 0.12, plus 0.0006.
    mixed = Factor("C", "C", "kg", 1.0, quality=(1, 2, 3, 4, 5))
    assert spread_of(mixed) == approx(math.sqrt(0.1233))


def test_triangle_ends_and_middle():
    assert triangle(1, 2, 3, 0) == 1
    assert triangle(1, 2, 3, 0.5) == 2
    assert triangle(1, 2, 3, 1) == 3
    assert triangle(5, 5, 5, 0.3) == 5
    assert triangle(0, 2, 4, 0.125) == 1  # below the mode: x^2 / 8 = 0.125
    assert triangle(0, 2, 4, 0.875) == 3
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


def test_a_known_range_becomes_the_95_percent_range(small_study):
    steel = replace(small_study.factors["STEEL"], climate=1, climate_range=(0.5, 2), quality=())
    body = replace(small_study.lines[0], quantity=1, low=1, high=1)
    study = replace(small_study, factors={"STEEL": steel}, lines=[body])
    spread = monte_carlo({"baseline": study}, runs=20_000)["baseline"]
    assert (spread.low, spread.median, spread.high) == (
        approx(0.5, rel=0.05), approx(1, rel=0.03), approx(2, rel=0.05)
    )
    swing = sensitivity(study)[0]
    assert (swing.low, swing.high) == (approx(0.5), approx(2))
