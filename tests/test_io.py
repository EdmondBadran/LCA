import csv
import re
from dataclasses import replace
from pathlib import Path

import pytest

from lca.errors import DataError
from lca.io import load_study, save_library, save_study, study_from_rows, study_to_rows
from lca.models import InterpretationNote, Process, Supplier

EXAMPLE = Path(__file__).resolve().parent.parent / "examples" / "laptop-bottle-tire"
INVENTORY_HEADER = [
    "product_id", "product_name", "scenario", "line_id", "stage", "process_id",
    "description", "quantity_in", "quantity_out", "unit", "source",
]
LIBRARY_HEADER = ["process_id", "category", "name", "unit", "gwp_kg_co2e", "energy_mj", "water_l"]


def write_excel_csv(path: Path, rows: list[list[str]]) -> None:
    """Write rows the way Excel saves a CSV: UTF-8 BOM, CRLF and blank trailing rows."""
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        for row in rows:
            f.write(",".join(row) + "\r\n")
        f.write("\r\n,,,,,,,,,,\r\n")


def set_cell(path: Path, file_line: int, column: str, value: str) -> None:
    """Overwrite one cell of a CSV; file_line is the physical line (header = 1)."""
    with path.open(encoding="utf-8", newline="") as f:
        rows = list(csv.reader(f))
    rows[file_line - 1][rows[0].index(column)] = value
    with path.open("w", encoding="utf-8", newline="") as f:
        csv.writer(f).writerows(rows)


def test_roundtrip(tiny_study, tmp_path):
    save_study(tiny_study, tmp_path / "s")
    assert load_study(tmp_path / "s") == tiny_study


def test_roundtrip_suppliers_notes_and_unicode(tiny_study, tmp_path):
    first = replace(tiny_study.inventory[0], description='Cell → pack, "quoted"')
    study = replace(
        tiny_study,
        project=replace(tiny_study.project, title="Tiny → study"),
        inventory=(first, *tiny_study.inventory[1:]),
        suppliers=(
            Supplier("S-1", "AT&S; Austria", "STEEL", "Steel", "Austria", 40, 6.5, 95,
                     ("ISO14001", "RE100")),
            Supplier("S-2", "Plain", "ELEC", "Power", "Spain", 100, 0.35, 65, ()),
        ),
        notes=(
            InterpretationNote(
                "gwp", "P1", "STEEL", "Raw Material (Steel)", "Big, very big → 55%", "Recycle"
            ),
        ),
    )
    save_study(study, tmp_path / "s")
    assert load_study(tmp_path / "s") == study


def test_save_creates_nested_folder(tiny_study, tmp_path):
    save_study(tiny_study, tmp_path / "a" / "b")
    assert (tmp_path / "a" / "b" / "inventory.csv").is_file()


def test_excel_style_csv(tiny_study, tmp_path):
    folder = tmp_path / "s"
    save_study(tiny_study, folder)
    write_excel_csv(folder / "library.csv", [
        LIBRARY_HEADER,
        ["STEEL ", "Material", " Steel", "kg", "2.0", "25.0", "12.0"],
        ["ELEC", "Energy", "Electricity", "kWh ", "0.5", "3.6", "0.02"],
    ])
    write_excel_csv(folder / "inventory.csv", [
        INVENTORY_HEADER,
        ["P1", "Product One", "Base", "1", "Component ", "STEEL", "Steel body",
         " 2.0 ", "0.0", "kWh capacity ", "Test"],
        ["P1", "Product One", "Base", "2", "Manufacturing", "ELEC", "Assembly",
         "10.0", "1.0", "kWh", "Test"],
        ["P1", "Product One", "Alt", "1", "Raw Material", "STEEL", "Steel body",
         "1.0", "0.0", "kg", "Test"],
    ])

    study = load_study(folder)

    inv = study.inventory
    assert inv[0].stage == "Component"
    assert inv[0].unit == "kWh capacity"
    assert inv[0].quantity_in == 2.0
    assert len(inv) == 3
    assert study.processes == tiny_study.processes


@pytest.mark.parametrize(
    ("filename", "column", "value"),
    [
        ("inventory.csv", "quantity_in", "abc"),
        ("inventory.csv", "quantity_in", ""),
        ("inventory.csv", "line_id", "1.5"),
        ("library.csv", "energy_mj", "n/a"),
    ],
)
def test_bad_number_names_file_and_line(tiny_study, tmp_path, filename, column, value):
    folder = tmp_path / "s"
    save_study(tiny_study, folder)
    set_cell(folder / filename, 3, column, value)  # the 2nd data row is file line 3
    with pytest.raises(DataError, match=rf"{re.escape(filename)}.*line 3.*{column}"):
        load_study(folder)


def test_missing_column_is_named(tiny_study, tmp_path):
    folder = tmp_path / "s"
    save_study(tiny_study, folder)
    path = folder / "library.csv"
    path.write_text("process_id,category,name,unit\nSTEEL,Material,Steel,kg\n", encoding="utf-8")
    with pytest.raises(DataError, match=r"library\.csv.*gwp_kg_co2e"):
        load_study(folder)


def test_unknown_impact_in_notes(tiny_study, tmp_path):
    folder = tmp_path / "s"
    note = InterpretationNote("gwp", "P1", "STEEL", "Raw Material", "insight", "advice")
    save_study(replace(tiny_study, notes=(note,)), folder)
    set_cell(folder / "interpretation.csv", 2, "impact", "noise")
    with pytest.raises(DataError, match=r"interpretation\.csv line 2.*impact"):
        load_study(folder)


def test_missing_required_file(tmp_path):
    with pytest.raises(DataError, match=r"library\.csv"):
        load_study(tmp_path)


def test_missing_folder(tmp_path):
    with pytest.raises(DataError, match="not found"):
        load_study(tmp_path / "nope")


def test_optional_files_absent(tiny_study, tmp_path):
    folder = tmp_path / "s"
    save_study(tiny_study, folder)
    (folder / "suppliers.csv").unlink()
    (folder / "interpretation.csv").unlink()
    study = load_study(folder)
    assert study.suppliers == ()
    assert study.notes == ()


def test_project_yaml_coercion(tiny_study, tmp_path):
    folder = tmp_path / "s"
    save_study(tiny_study, folder)
    (folder / "project.yaml").write_text(
        "title: Tiny\nfunctional_unit: 1\nsystem_boundary: Cradle-to-Gate\n"
        "audience: Internal\nreview_type: Internal review\nowner: Tester\ndate: 2025-08-16\n",
        encoding="utf-8",
    )
    project = load_study(folder).project
    assert project.date == "2025-08-16"
    assert project.functional_unit == "1"


def test_project_yaml_missing_key(tiny_study, tmp_path):
    folder = tmp_path / "s"
    save_study(tiny_study, folder)
    (folder / "project.yaml").write_text("title: Tiny\n", encoding="utf-8")
    with pytest.raises(DataError, match=r"project\.yaml.*functional_unit"):
        load_study(folder)


def test_project_yaml_not_a_mapping(tiny_study, tmp_path):
    folder = tmp_path / "s"
    save_study(tiny_study, folder)
    (folder / "project.yaml").write_text("- just\n- a list\n", encoding="utf-8")
    with pytest.raises(DataError, match=r"project\.yaml"):
        load_study(folder)


def test_duplicate_process_id(tiny_study, tmp_path):
    folder = tmp_path / "s"
    save_study(tiny_study, folder)
    set_cell(folder / "library.csv", 3, "process_id", "STEEL")
    with pytest.raises(DataError, match=r"library\.csv.*duplicate process_id 'STEEL'"):
        load_study(folder)


def test_non_utf8_file(tiny_study, tmp_path):
    folder = tmp_path / "s"
    save_study(tiny_study, folder)
    (folder / "library.csv").write_bytes(b"process_id,category\nSTEEL,caf\xe9\n")
    with pytest.raises(DataError, match=r"library\.csv.*UTF-8"):
        load_study(folder)


def test_rows_roundtrip(tiny_study):
    assert study_from_rows(study_to_rows(tiny_study)) == tiny_study


def test_rows_roundtrip_example():
    study = load_study(EXAMPLE)  # has suppliers with certifications
    rows = study_to_rows(study)
    assert rows.suppliers[0]["certifications"] == "ISO14001;RE100"
    assert study_from_rows(rows) == study


def test_rows_are_typed(tiny_study):
    rows = study_to_rows(tiny_study)
    assert rows.library[0]["gwp_kg_co2e"] == 2.0
    assert rows.inventory[0]["line_id"] == 1 and isinstance(rows.inventory[0]["line_id"], int)
    assert isinstance(rows.inventory[0]["quantity_in"], float)


def test_rows_accept_editor_values(tiny_study):
    rows = study_to_rows(tiny_study)
    rows.inventory[0]["line_id"] = 1.0  # a float column in the editor
    rows.inventory[0]["quantity_in"] = "2"
    rows.inventory[1]["quantity_out"] = 1  # int where a float is expected
    rows.inventory[1]["description"] = None
    rows.inventory[1]["source"] = float("nan")
    rows.inventory[2]["source"] = ""
    rows.inventory.insert(1, {column: None for column in rows.inventory[0]})  # blank rows
    rows.inventory.append({column: float("nan") for column in rows.inventory[0]})
    rows.inventory.append({})
    rows.suppliers.append({"supplier_id": None})
    rows.notes.append({})

    study = study_from_rows(rows)

    first, second, third = study.inventory
    assert (first.line_id, first.quantity_in) == (1, 2.0)
    assert (second.description, second.source, second.quantity_out) == ("", "", 1.0)
    assert third.source == ""
    assert study.suppliers == () and study.notes == ()
    assert isinstance(study.inventory, tuple)


def test_rows_error_names_table_and_row(tiny_study):
    rows = study_to_rows(tiny_study)
    rows.inventory[1]["quantity_in"] = "abc"
    with pytest.raises(DataError, match=r"inventory row 2.*quantity_in"):
        study_from_rows(rows)


@pytest.mark.parametrize("bad", [None, float("nan"), "", 1.5])
def test_rows_blank_or_fractional_numbers_are_errors(tiny_study, bad):
    rows = study_to_rows(tiny_study)
    rows.inventory[0]["quantity_in" if bad != 1.5 else "line_id"] = bad
    with pytest.raises(DataError, match="inventory row 1"):
        study_from_rows(rows)


def test_rows_error_counts_blank_rows(tiny_study):
    rows = study_to_rows(tiny_study)
    rows.library.insert(0, {})  # the editor shows this blank row as row 1
    rows.library[2]["gwp_kg_co2e"] = "x"
    with pytest.raises(DataError, match=r"library row 3.*gwp_kg_co2e"):
        study_from_rows(rows)


def test_rows_unknown_impact_in_notes(tiny_study):
    rows = study_to_rows(tiny_study)
    rows.notes.append({"impact": "noise", "product_id": "P1", "process_id": "STEEL"})
    with pytest.raises(DataError, match=r"interpretation row 1.*impact"):
        study_from_rows(rows)


def test_rows_duplicate_process_id(tiny_study):
    rows = study_to_rows(tiny_study)
    rows.library[1]["process_id"] = "STEEL"
    with pytest.raises(DataError, match="duplicate process_id 'STEEL'"):
        study_from_rows(rows)


def test_rows_missing_project_key(tiny_study):
    rows = study_to_rows(tiny_study)
    del rows.project["owner"]
    with pytest.raises(DataError, match=r"project.*owner"):
        study_from_rows(rows)


def test_save_study_bytes_unchanged(tmp_path):
    save_study(load_study(EXAMPLE), tmp_path)
    for expected in EXAMPLE.iterdir():
        # Compare line endings loosely: a Windows checkout may turn LF into CRLF.
        written = (tmp_path / expected.name).read_bytes().replace(b"\r\n", b"\n")
        assert written == expected.read_bytes().replace(b"\r\n", b"\n"), expected.name


@pytest.mark.parametrize("text", ["nan", "inf", "-inf"])
def test_rows_reject_non_finite_numbers(tiny_study, text):
    rows = study_to_rows(tiny_study)
    rows.inventory[0]["quantity_in"] = text
    with pytest.raises(DataError, match="finite number"):
        study_from_rows(rows)


GRID = Process(
    "GRID", "Energy", "Grid", "kWh", 0.13096, 0.0, 0.0, ("energy", "water"),
    "DESNZ 2026; ID 7_400_4000_5_1",
)


def grid_study(tiny_study):
    """The tiny study with one library process, GRID, whose energy and water are not covered."""
    line = replace(tiny_study.inventory[0], process_id="GRID", unit="kWh")
    return replace(tiny_study, processes={"GRID": GRID}, inventory=(line,))


def test_blank_energy_and_water_are_not_covered(tiny_study, tmp_path):
    folder = tmp_path / "s"
    save_study(tiny_study, folder)
    set_cell(folder / "library.csv", 2, "energy_mj", "")  # the STEEL row is file line 2
    set_cell(folder / "library.csv", 2, "water_l", "")

    processes = load_study(folder).processes

    assert processes["STEEL"].energy == 0.0
    assert processes["STEEL"].water == 0.0
    assert processes["STEEL"].not_covered == ("energy", "water")
    assert processes["ELEC"].not_covered == ()


def test_blank_gwp_is_still_an_error(tiny_study, tmp_path):
    folder = tmp_path / "s"
    save_study(tiny_study, folder)
    set_cell(folder / "library.csv", 2, "gwp_kg_co2e", "")
    with pytest.raises(DataError, match=r"library\.csv.*line 2.*gwp_kg_co2e"):
        load_study(folder)


def test_not_covered_roundtrips_as_blank_cells(tiny_study, tmp_path):
    study = grid_study(tiny_study)
    save_study(study, tmp_path / "s")

    lines = (tmp_path / "s" / "library.csv").read_text(encoding="utf-8").splitlines()

    assert lines[1] == "GRID,Energy,Grid,kWh,0.13096,,,DESNZ 2026; ID 7_400_4000_5_1"
    assert load_study(tmp_path / "s") == study


def test_library_without_source_column_loads(tiny_study, tmp_path):
    folder = tmp_path / "s"
    save_study(tiny_study, folder)
    write_excel_csv(folder / "library.csv", [
        LIBRARY_HEADER,
        ["STEEL", "Material", "Steel", "kg", "2.0", "25.0", "12.0"],
        ["ELEC", "Energy", "Electricity", "kWh", "0.5", "3.6", "0.02"],
    ])
    processes = load_study(folder).processes
    assert processes["STEEL"].source == ""
    assert processes == tiny_study.processes


def test_saved_library_header_has_source_only_when_used(tiny_study, tmp_path):
    save_study(tiny_study, tmp_path / "plain")
    plain = (tmp_path / "plain" / "library.csv").read_text(encoding="utf-8").splitlines()
    assert plain[0] == "process_id,category,name,unit,gwp_kg_co2e,energy_mj,water_l"

    steel = replace(tiny_study.processes["STEEL"], source="X")
    cited = replace(tiny_study, processes={**tiny_study.processes, "STEEL": steel})
    save_study(cited, tmp_path / "cited")
    lines = (tmp_path / "cited" / "library.csv").read_text(encoding="utf-8").splitlines()
    assert lines[0] == "process_id,category,name,unit,gwp_kg_co2e,energy_mj,water_l,source"
    assert lines[1] == "STEEL,Material,Steel,kg,2.0,25.0,12.0,X"
    assert lines[2] == "ELEC,Energy,Electricity,kWh,0.5,3.6,0.02,"
    assert load_study(tmp_path / "cited") == cited


@pytest.mark.parametrize("blank", [None, float("nan"), ""])
def test_rows_blank_energy_is_not_covered(tiny_study, blank):
    rows = study_to_rows(tiny_study)
    rows.library[0]["energy_mj"] = blank
    process = study_from_rows(rows).processes["STEEL"]
    assert process.not_covered == ("energy",)
    assert process.energy == 0.0 and process.water == 12.0


def test_rows_write_none_for_not_covered(tiny_study):
    rows = study_to_rows(grid_study(tiny_study))
    assert rows.library[0]["energy_mj"] is None
    assert rows.library[0]["water_l"] is None
    assert rows.library[0]["source"] == "DESNZ 2026; ID 7_400_4000_5_1"
    assert study_from_rows(rows) == grid_study(tiny_study)


def test_save_library_rewrites_only_library(tiny_study, tmp_path):
    folder = tmp_path / "s"
    save_study(tiny_study, folder)
    (folder / "suppliers.csv").unlink()
    study = grid_study(tiny_study)

    save_library(study, folder)

    assert not (folder / "suppliers.csv").exists()
    assert load_study(folder).processes == study.processes
