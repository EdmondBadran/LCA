from dataclasses import replace

from lca.checks import check_study
from lca.study import Factor, Line


def messages(study, level):
    return [issue.message for issue in check_study(study) if issue.level == level]


def with_line(study, **changes):
    return replace(study, lines=[replace(study.lines[0], **changes), study.lines[1]])


def test_errors(small_study):
    assert messages(small_study, "error") == []
    assert "unknown factor" in messages(with_line(small_study, factor_id="X"), "error")[0]
    assert "unit is g" in messages(with_line(small_study, unit="g"), "error")[0]
    assert "between low and high" in messages(with_line(small_study, high=1.5), "error")[0]
    assert "below zero" in messages(with_line(small_study, quantity=-1), "error")[0]
    assert "appears 2 times" in messages(with_line(small_study, id=2), "error")[0]
    assert messages(replace(small_study, lines=[]), "error") == ["the inventory is empty"]


def test_a_broken_scenario_is_an_error(small_study):
    scenario = {"id": "x", "name": "Wrong unit", "lines": [{"line": 1, "factor": "POWER"}]}
    study = replace(small_study, scenarios=[scenario])
    assert messages(study, "error")[0].startswith("scenario Wrong unit: line 1")


def test_cradle_to_grave_needs_an_end(small_study):
    study = replace(small_study, info={**small_study.info, "boundary": "Cradle-to-Grave"})
    found = messages(study, "warning")
    assert any("no End-of-Life stage" in text for text in found)
    assert not any("no Use stage" in text for text in found)


def test_a_distance_typed_as_freight(small_study):
    ship = Factor("SHIP", "Ship", "tonne-km", 0.01)
    factors = {**small_study.factors, "SHIP": ship}

    def freight(amount):
        line = Line(3, "Transport", "Sea freight", "SHIP", amount, amount, amount, "tonne-km")
        study = replace(small_study, factors=factors, lines=[*small_study.lines, line])
        return [text for text in messages(study, "warning") if "distance entered" in text]

    assert freight(40) == []  # 2 kg over 20,000 km
    assert "10,000,000 km" in freight(20_000)[0]


def test_one_part_dominates(small_study):
    assert messages(small_study, "warning") == ["Light alone is 77% of the climate impact"]
