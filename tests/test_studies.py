"""The published studies. Expected values are worked out by hand from the data files."""

import pytest
import yaml
from pytest import approx

from conftest import ROOT
from lca.changelog import explain_changes
from lca.checks import check_study
from lca.impacts import by_stage, calculate, largest, total
from lca.scenarios import all_versions
from lca.study import load_original, load_study
from lca.uncertainty import sensitivity

STUDIES = ROOT / "studies"
CORRECTED = ("laptop", "bottle", "tire")


@pytest.fixture(scope="module")
def laptop():
    return load_study(STUDIES / "laptop")


def climate(study):
    return total(calculate(study))


@pytest.mark.parametrize(
    ("folder", "expected"),
    [("LAP-13-ALU", 368.465), ("PET-1.5L", 0.6285), ("TIRE-205-55R16", 34.395)],
)
def test_original_workbook_totals(folder, expected):
    assert climate(load_study(STUDIES / "original" / folder)) == approx(expected)


def test_laptop_by_hand(laptop):
    parts = {
        "Aluminium enclosure": 1.2 * 14.8,
        "Keycaps and internal mounts": 0.2 * 3.35196455,
        "Display cover glass": 0.25 * 1.40276667,
        "Battery": 0.06 * 72.87,
        "Circuit boards": 0.03 * 179,
        "Chips": 12 * 2.8,
        "Display": 36.2,
        "Charger": 2.06,
        "Keyboard and small modules": 8.14,
        "Assembly electricity": 5 * 0.528278,
        "Retail box": 0.5 * 1.19823866,
        "Sea freight Shenzhen to Rotterdam": 3.0 * 18206 / 1000 * (0.01612 + 0.00365),
        "Truck Rotterdam to Berlin": 3.0 * 690 / 1000 * (0.07835 + 0.01799),
        "Charging the laptop": 15.4 * 4 * 0.334117,
        "Shredding and treatment": 2.5 * 0.685,
        "Recycling the box": 0.5 * 0.00465358,
    }
    assert {r.line.part: r.climate for r in calculate(laptop)} == approx(parts)
    assert climate(laptop) == approx(135.34, abs=0.005)


def test_air_freight_is_mass_times_distance(laptop):
    line = next(s for s in laptop.scenarios if s["id"] == "air_freight")["lines"][0]
    assert line["quantity"] == approx(3.0 * 9253 / 1000)
    assert laptop.factors["AIR"].climate == approx(0.5313 + 0.13516)


@pytest.mark.parametrize("name", CORRECTED)
def test_the_change_log_explains_the_whole_difference(name):
    study = load_study(STUDIES / name)
    original = load_original(study)
    explained = sum(change.effect for change in explain_changes(original, study))
    assert climate(original) + explained == approx(climate(study), abs=1e-9)


@pytest.mark.parametrize("name", CORRECTED)
def test_studies_have_no_errors_and_name_every_source(name):
    messages = [issue.message for issue in check_study(load_study(STUDIES / name))]
    assert not [text for text in messages if "alone is" not in text]


def test_stages_add_up_in_every_scenario(laptop):
    for study in all_versions(laptop).values():
        results = calculate(study)
        assert sum(by_stage(results).values()) == approx(total(results))


def test_the_written_conclusions_are_true(laptop):
    results = calculate(laptop)
    baseline = total(results)
    stages = by_stage(results)
    top = largest(results, 2)
    assert {result.line.part for result in top} == {"Display", "Chips"}
    assert 0.45 < sum(result.climate for result in top) / baseline < 0.55
    assert stages["Component"] > 3 * (stages["Use"] + stages["Transport"])
    assert sensitivity(laptop)[0].name == "Chips, front-end and packaging: factor"

    change = {name: climate(study) - baseline for name, study in all_versions(laptop).items()}
    single = {name: value for name, value in change.items() if name != "combined"}
    assert min(single, key=single.get) == "longer_life"
    assert change["air_freight"] == approx(-change["recycled"], rel=0.1)

    borrowed = [r.climate for r in results if r.factor.source == "framework2022"]
    assert 0.32 < sum(borrowed) / baseline < 0.37  # "about a third" in the limitations


def test_no_compliance_claims():
    for path in STUDIES.rglob("*.yaml"):
        text = str(yaml.safe_load(path.read_text(encoding="utf-8"))).lower()
        assert "compliant" not in text and "certified" not in text
