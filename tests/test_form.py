"""The program's screens send a form. These tests check how it becomes a study and back."""

import csv
import shutil
from pathlib import Path

import pytest
from pytest import approx

from conftest import ROOT
from lca.form import calculate_form, empty_form, read_form, save_form, slim_study, study_to_form
from lca.library import example_study
from lca.study import LcaError, load_study


def line(number, **values):
    row = {"line_id": number, "stage": "Raw Material", "part": "Body", "factor_id": "STEEL",
           "quantity": "2", "low": "", "high": "", "per": "unit", "source": "", "note": ""}
    return {**row, **values}


def form(*lines, **values):
    return {**empty_form(), "name": "Lamp", "lines": list(lines), **values}


def test_a_filled_line_is_counted():
    # 2 kg of steel x 2.86158251
    assert calculate_form(form(line(1)))["total"] == approx(5.72316502)


def test_every_year_uses_the_years_of_use():
    lamp = form(line(1, stage="Use", factor_id="GRID_DE", quantity="10", per="year"),
                service_years="4", life_years="8")
    assert calculate_form(lamp)["total"] == approx(10 * 4 * 0.334117)


def test_unfinished_lines_are_named_and_left_out():
    outcome = calculate_form(form(line(1), line(2, quantity=""), line(3, factor_id=""),
                                  line(4, quantity="lots"), line(5, low="3")))
    assert outcome["total"] == approx(5.72316502)
    assert [problem["line"] for problem in outcome["problems"]] == [2, 3, 4, 5]
    assert "quantity" in outcome["problems"][0]["text"]


def test_an_empty_form_gives_zero_and_no_crash():
    outcome = calculate_form(empty_form())
    assert outcome["total"] == 0 and outcome["parts"] == []


@pytest.mark.parametrize(("typed", "read"), [("1,5", 3.0), ("0,250", 0.5), (" 1.5 ", 3.0), ("1000", 2000)])
def test_decimal_commas(typed, read):
    own = [{"factor_id": "OWN-1", "name": "Cork", "unit": "kg", "climate": "2"}]
    lamp = form(line(1, factor_id="OWN-1", quantity=typed), factors=own)
    assert calculate_form(lamp)["total"] == approx(read)


def test_a_thousands_comma_is_questioned():
    """1,000 may mean one or a thousand. Guessing wrong would be a factor of 1000."""
    outcome = calculate_form(form(line(1, quantity="1,000")))
    assert outcome["total"] == 0
    assert "write 1000 or 1," in outcome["problems"][0]["text"]
    # With a decimal point behind it there is no doubt: 1,250.5 is English for 1250.5.
    counted = calculate_form(form(line(1, quantity="1,250.5")))
    assert counted["total"] == approx(1250.5 * 2.86158251)


def test_scenarios():
    lamp = form(line(1), service_years="2", life_years="2", scenarios=[
        {"name": "Recycled", "lines": [{"line": 1, "factor": "STEEL_RECYCLED", "quantity": ""}]},
        {"name": "Lasts longer", "life_years": "4", "lines": []},
        {"name": "Wrong unit", "lines": [{"line": 1, "factor": "GRID_DE", "quantity": ""}]},
        {"name": "Other unit", "lines": [{"line": 1, "factor": "GRID_DE", "quantity": "1"}]},
    ])
    outcome = calculate_form(lamp)
    totals = {row["name"]: row["total"] for row in outcome["scenarios"]}
    assert totals["Recycled"] == approx(2 * 1.82158251)
    assert totals["Lasts longer"] == approx(5.72316502 / 2)
    assert totals["Other unit"] == approx(0.334117)
    assert "Wrong unit" not in totals
    assert outcome["problems"][0]["scenario"] == 2 and "kWh" in outcome["problems"][0]["text"]


def test_the_checklist_follows_the_form():
    def open_points(filled):
        return {point["id"] for point in calculate_form(filled)["checklist"] if not point["done"]}

    assert {"goal", "functional_unit", "inventory", "conclusions"} <= open_points(empty_form())
    filled = form(line(1), goal="Learn", functional_unit="One lamp")
    assert not {"goal", "functional_unit", "inventory"} & open_points(filled)
    assert "sources" in open_points(filled)
    assert "sources" not in open_points(form(line(1, source="Weighed")))


def test_save_and_open_again(tmp_path):
    lamp = form(line(1, source="Weighed", low="1", high="3"), line(2, quantity=""),
                assumptions="One\nTwo", goal="Learn: a lot",
                scenarios=[{"name": "Recycled", "description": "", "life_years": "",
                            "lines": [{"line": 1, "factor": "STEEL_RECYCLED", "quantity": ""}]}])
    folder = save_form(lamp, None, tmp_path)
    assert folder == tmp_path / "lamp"
    study = load_study(folder)  # the command line reads the same folder
    assert [part.part for part in study.lines] == ["Body"]
    assert study.info["assumptions"] == ["One", "Two"]
    again = study_to_form(study)
    assert calculate_form(again)["total"] == approx(calculate_form(lamp)["total"])
    assert [row["quantity"] for row in again["lines"]] == ["2", ""]  # unfinished work is kept
    assert again["lines"][0]["source"] == "Weighed"
    assert again["goal"] == "Learn: a lot"
    assert calculate_form(again)["scenarios"][0]["total"] == approx(2 * 1.82158251)


def test_a_new_study_never_overwrites_another(tmp_path):
    first = save_form(form(line(1)), None, tmp_path)
    second = save_form(form(line(1, quantity="9")), None, tmp_path)
    assert first != second
    assert load_study(first).lines[0].quantity == 2
    assert save_form(form(line(1, quantity="5")), first.name, tmp_path) == first
    assert load_study(first).lines[0].quantity == 5


@pytest.mark.parametrize("name", ["../outside", "a/b", "..", "C:\\x", ""])
def test_a_folder_name_cannot_leave_the_studies(tmp_path, name):
    with pytest.raises(LcaError):
        save_form(form(line(1)), name, tmp_path / "studies")
    assert not (tmp_path / "outside").exists()


def test_odd_product_names_get_a_plain_folder(tmp_path):
    assert save_form(form(name="../../Café: Mug?"), None, tmp_path).parent == tmp_path
    assert save_form(form(name="???"), None, tmp_path).parent == tmp_path
    assert save_form(form(name="CON"), None, tmp_path).name.lower() != "con"


def test_the_example_survives_the_form():
    kettle = example_study()
    study, problems = read_form(study_to_form(kettle))
    assert problems == []
    assert [(part.part, part.quantity, part.low, part.high) for part in study.lines] == [
        (part.part, part.quantity, part.low, part.high) for part in kettle.lines
    ]
    assert len(study.scenarios) == 3


def test_a_study_made_by_hand_survives_open_and_save(tmp_path):
    """The laptop has everything the screens do not show: water, scores, ranges, a change log."""
    place = tmp_path / "laptop"
    shutil.copytree(ROOT / "studies" / "laptop", place)
    with open(place / "inventory.csv", encoding="utf-8", newline="") as file:
        rows = list(csv.reader(file))
    with open(place / "inventory.csv", "w", encoding="utf-8", newline="") as file:
        csv.writer(file).writerows([rows[0] + ["supplier"], *[row + ["A, B"] for row in rows[1:]]])
    before = load_study(place)
    save_form(study_to_form(before), "laptop", tmp_path)
    after = load_study(place)

    def plain(study):
        info = {key: " ".join(value.split()) if isinstance(value, str) else value
                for key, value in study.info.items() if key != "date"}
        scenarios = [
            {**row, "lines": [{k: v for k, v in change.items() if k != "unit"}
                              for change in row.get("lines") or []]} for row in study.scenarios
        ]
        return info, study.factors, study.lines, scenarios, study.sources, study.changes

    for old, new in zip(plain(before), plain(after), strict=True):
        assert new == old
    assert "supplier" in (place / "inventory.csv").read_text(encoding="utf-8").splitlines()[0]
    assert (place / "inventory.csv").read_text(encoding="utf-8").count('"A, B"') == len(before.lines)


@pytest.mark.parametrize("typed", ["1.000,5", "1.234,56", "1,5,3", "12,34.5"])
def test_numbers_that_could_be_misread_are_refused(typed):
    outcome = calculate_form(form(line(1, quantity=typed)))
    assert outcome["total"] == 0 and "thousands" in outcome["problems"][0]["text"]


def test_nothing_typed_is_lost_when_saving(tmp_path):
    cork = {"factor_id": "OWN-1", "name": "Cork", "unit": "kg", "climate": "abc"}
    lamp = form(line(1), line(2, factor_id="OWN-1"), service_years="4 years", shipped_mass_kg="heavy",
                factors=[cork], completeness=[{"item": "", "status": "Left out", "comment": "Screws"}])
    assert "climate" in calculate_form(lamp)["problems"][-1]["text"]  # the line says what is wrong
    again = study_to_form(load_study(save_form(lamp, None, tmp_path)))
    assert (again["service_years"], again["shipped_mass_kg"]) == ("4 years", "heavy")
    assert again["completeness"][0]["comment"] == "Screws"
    assert again["factors"][0]["climate"] == "abc" and len(again["lines"]) == 2


def test_the_report_names_what_it_leaves_out():
    study = slim_study(form(line(1), line(2, part="Shade", quantity="")))
    assert "Shade still needs a quantity" in study.info["limitations"][-1]


def test_a_part_or_a_name_cannot_be_used_twice_in_scenarios():
    change = {"line": 1, "factor": "", "quantity": "5"}
    outcome = calculate_form(form(line(1), scenarios=[
        {"name": "A", "lines": [change]}, {"name": "A", "lines": [change]},
        {"name": "B", "lines": [change, change]},
    ]))
    assert [row["name"] for row in outcome["scenarios"]] == ["A"]
    assert [problem["scenario"] for problem in outcome["problems"]] == [1, 2]


def test_a_line_in_another_unit_is_not_relabelled():
    outcome = calculate_form(form(line(1, quantity="500", unit="g")))
    assert outcome["total"] == 0 and "in g" in outcome["problems"][0]["text"]


def test_a_failed_save_changes_nothing(tmp_path, monkeypatch):
    place = save_form(form(line(1)), None, tmp_path)
    before = {path.name: path.read_bytes() for path in place.iterdir()}
    real = Path.open

    def locked(path, mode="r", *args, **kwargs):  # Excel keeps an open file to itself
        if path.name == "factors.csv" and "+" in mode:
            raise PermissionError(13, "in use", str(path))
        return real(path, mode, *args, **kwargs)

    monkeypatch.setattr(Path, "open", locked)
    with pytest.raises(LcaError, match="factors.csv"):
        save_form(form(line(1, quantity="9")), place.name, tmp_path)
    assert {path.name: path.read_bytes() for path in place.iterdir()} == before


def test_a_scenario_can_raise_a_part_from_zero():
    lamp = form(line(1, quantity="0"), scenarios=[
        {"name": "With steel", "lines": [{"line": 1, "factor": "", "quantity": "5"}]}])
    assert calculate_form(lamp)["scenarios"][0]["total"] == approx(5 * 2.86158251)


def test_two_parts_with_one_number_are_reported():
    study, problems = read_form(form(line(1), line(1, part="Lid")))
    assert [item.part for item in study.lines] == ["Body"]
    assert "same number" in problems[0]["text"]
