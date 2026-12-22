"""The published studies. Expected values are worked out by hand from the data files."""

import pytest
import yaml
from pytest import approx

from conftest import ROOT
from lca.changelog import by_step, explain_changes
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


def test_scenarios_by_hand(laptop):
    baseline = climate(laptop)
    use = 15.4 * 4 * 0.334117
    new_battery = 0.06 * 72.87
    expected = {
        "baseline": baseline,
        "recycled": baseline - 1.2 * (14.8 - 0.99359114),
        "clean_assembly": baseline - 5 * (0.528278 - 0.028073),
        "longer_life": (baseline - use + new_battery) * 4 / 6 + use,
        "air_freight": baseline + 27.759 * 0.66646 - 54.618 * 0.01977,
    }
    actual = {name: climate(study) for name, study in all_versions(laptop).items()}
    actual.pop("combined")
    assert actual == approx(expected)


@pytest.mark.parametrize(
    ("name", "parts"),
    [
        ("bottle", [0.045 * 2.8, 0.003 * 2.57525292, 0.0015 * 2.91494602, 0.12 * 0.210839,
                    3 * 0.00019130156, 0.0495 * 500 / 1000 * 0.09634]),
        ("tire", [3.5 * 2.1, 4.1 * 2.4, 2.5 * 2.9, 1.5 * 2.2, 0.4 * 3.2, 2.5 * 0.210839,
                  12 * 500 / 1000 * 0.09634]),
    ],
)
def test_small_examples_by_hand(name, parts):
    study = load_study(STUDIES / name)
    assert [result.climate for result in calculate(study)] == approx(parts)


def test_laptop_corrections_by_hand(laptop):
    steps = by_step(explain_changes(load_original(laptop), laptop))
    # Ship and truck: the change in tonne-km at the workbook's factors of 0.012 and 0.09.
    assert steps["Freight corrected"] == approx((54.618 - 20000) * 0.012 + (2.07 - 1.5) * 0.09)
    assert steps["Battery size corrected"] == approx((0.06 - 0.6) * 80)
    assert steps["Chip factor replaced"] == approx(12 * (2.8 - 5))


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

    # "About three quarters" in the limitations. The chip range comes from the same report.
    borrowed = [
        result.climate for result in results
        if {result.factor.source, result.line.source} & {"framework2022", "chips"}
    ]
    assert 0.72 < sum(borrowed) / baseline < 0.78


def test_no_compliance_claims():
    for path in STUDIES.rglob("*.yaml"):
        text = str(yaml.safe_load(path.read_text(encoding="utf-8"))).lower()
        assert "compliant" not in text and "certified" not in text


def test_the_walkthrough_quotes_the_study(laptop):
    text = (ROOT / "docs" / "WALKTHROUGH.md").read_text(encoding="utf-8")
    versions = all_versions(laptop)
    baseline = climate(laptop)
    for name, option in [
        ("longer_life", "Six-year life, with one new battery"),
        ("recycled", "Recycled aluminium"),
        ("clean_assembly", "Low-carbon assembly"),
        ("air_freight", "Air freight instead of sea"),
    ]:
        kg = climate(versions[name])
        change = kg - baseline
        digits = 0 if abs(change) >= 10 else 1
        assert f"| {option} | {kg:.0f} | {change:+.{digits}f} |" in text
    top = largest(calculate(laptop), 4)
    assert all(f"| {result.climate:.1f} |" in text for result in top)
    assert f"these four are {100 * sum(r.climate for r in top) / baseline:.0f}%" in text
    assert f"**{baseline:.0f} kg CO2e**" in text
    chips = sensitivity(laptop)[0]
    assert f"between {chips.low:.0f}\nand {chips.high:.0f}" in text
