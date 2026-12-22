"""Tests for the workbook importer, using the original LCA Tool.xlsx as fixture."""

import warnings
import zipfile
from collections.abc import Callable
from pathlib import Path

import pytest
from openpyxl import Workbook, load_workbook

from lca.errors import DataError
from lca.models import Study
from lca.xlsx_import import import_workbook

FIXTURE = Path(__file__).parent / "fixtures" / "LCA Tool.xlsx"


@pytest.fixture(scope="module")
def study() -> Study:
    return import_workbook(FIXTURE)


def edited_copy(tmp_path: Path, edit: Callable[[Workbook], None]) -> Path:
    """Save a copy of the fixture workbook after applying `edit` to it.

    The big sheets the importer never reads are dropped to keep the copy fast to save.
    """
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        workbook = load_workbook(FIXTURE, data_only=True)
    for unused in ("Calc", "Helpers", "Dashboard"):
        del workbook[unused]
    edit(workbook)
    path = tmp_path / "edited.xlsx"
    workbook.save(path)
    return path


def test_counts(study):
    assert len(study.processes) == 26
    assert len(study.inventory) == 23
    assert len(study.suppliers) == 17
    assert len(study.notes) == 10


def test_project(study):
    assert study.project.title == "Laptop , Water Bottle, Car Tire"
    assert study.project.system_boundary == "Cradle-to-Grave"
    assert study.project.owner == "Edmond Bassam Badran"
    assert study.project.date == "2025-08-16"


def test_values(study):
    assert study.processes["ELEC_EU_KWH"].gwp == 0.35
    line = study.inventory[3]
    assert (line.stage, line.unit, line.process_id) == (
        "Component", "kWh capacity", "BATTERY_NMC_KWH",
    )
    hydro = next(s for s in study.suppliers if s.supplier_id == "S-Hydro")
    assert (
        hydro.supply_share_pct, hydro.emission_factor, hydro.renewable_pct, hydro.certifications
    ) == (40, 6.5, 95, ("ISO14001", "RE100"))
    assert any(s.name == "AT&S; Austria" for s in study.suppliers)


def test_strings_are_trimmed(study):
    suppliers = {s.supplier_id: s for s in study.suppliers}
    assert "S-MICHELIN" in suppliers and "S-BEKAERT" in suppliers
    assert suppliers["S-LGES"].region == "Poland"
    records = [*study.processes.values(), *study.inventory, *study.suppliers, *study.notes]
    for record in records:
        for value in vars(record).values():
            if isinstance(value, str):
                assert value == value.strip()


def test_data_is_imported_as_is(study):
    # Typos in the workbook are kept; the example data is patched later, not here.
    assert "STEER_WIRE_KG" in study.processes and "STEEL_WIRE_KG" not in study.processes
    assert any(s.process_id == "STEEL_WIRE_KG" for s in study.suppliers)
    catl = next(s for s in study.suppliers if s.supplier_id == "S-CATL")
    assert catl.certifications == ("IS014001", "ISO45001")


def test_note_product_mapping(study):
    def product(impact: str, process_id: str, label: str) -> str:
        note = next(
            n for n in study.notes if (n.impact, n.process_id, n.stage_label) == (
                impact, process_id, label,
            )
        )
        return note.product_id

    assert product("gwp", "BATTERY_NMC_KWH", "Component (Laptop)") == "LAP-13-ALU"
    assert product("energy", "ELEC_EU_KWH", "Manufacturing (1.5L Bottle)") == "PET-1.5L"
    assert product("energy", "ELEC_EU_KWH", "Manafacturing (Tire)") == "TIRE-205-55R16"
    assert [n.impact for n in study.notes[:4]] == ["gwp", "gwp", "energy", "water"]


def test_note_without_label_falls_back_to_process(tmp_path):
    def edit(workbook: Workbook) -> None:
        workbook["Interperation Sheet "]["C2"] = "Component"

    notes = import_workbook(edited_copy(tmp_path, edit)).notes
    assert notes[0].product_id == "LAP-13-ALU"


def test_ambiguous_note_raises(tmp_path):
    def edit(workbook: Workbook) -> None:
        workbook["Interperation Sheet "]["C7"] = "Manufacturing"  # ELEC_EU_KWH: bottle and tire

    with pytest.raises(DataError, match=r"Interperation Sheet row 7.*ELEC_EU_KWH"):
        import_workbook(edited_copy(tmp_path, edit))


def test_unknown_impact_raises(tmp_path):
    def edit(workbook: Workbook) -> None:
        workbook["Interperation Sheet "]["A2"] = "Noise"

    with pytest.raises(DataError, match=r"Interperation Sheet row 2.*Noise"):
        import_workbook(edited_copy(tmp_path, edit))


def test_incomplete_note_rows_are_skipped(tmp_path):
    def edit(workbook: Workbook) -> None:
        sheet = workbook["Interperation Sheet "]
        sheet["A12"] = "GWP"  # impact but no process id
        sheet["B13"] = "ELEC_EU_KWH"  # process id but no impact

    assert len(import_workbook(edited_copy(tmp_path, edit)).notes) == 10


def test_interpretation_sheet_spelled_correctly(tmp_path):
    def edit(workbook: Workbook) -> None:
        workbook["Interperation Sheet "].title = "Interpretation Sheet"

    assert len(import_workbook(edited_copy(tmp_path, edit)).notes) == 10


def test_blank_inventory_unit_falls_back_to_library(tmp_path):
    def edit(workbook: Workbook) -> None:
        workbook["Inventory "]["J5"] = None  # BATTERY_NMC_KWH, library unit "kWh capacity "

    line = import_workbook(edited_copy(tmp_path, edit)).inventory[3]
    assert line.unit == "kWh capacity"


def test_blank_output_quantity_is_zero(tmp_path):
    def edit(workbook: Workbook) -> None:
        workbook["Inventory "]["I2"] = None

    assert import_workbook(edited_copy(tmp_path, edit)).inventory[0].quantity_out == 0.0


def test_non_numeric_cell_names_sheet_and_row(tmp_path):
    def edit(workbook: Workbook) -> None:
        workbook["Library"]["E3"] = "abc"

    with pytest.raises(DataError, match=r"Library row 3.*GWP"):
        import_workbook(edited_copy(tmp_path, edit))


def test_missing_sheet(tmp_path):
    def edit(workbook: Workbook) -> None:
        del workbook["Library"]

    with pytest.raises(DataError, match="Library"):
        import_workbook(edited_copy(tmp_path, edit))


def test_missing_goal_field(tmp_path):
    def edit(workbook: Workbook) -> None:
        workbook["Goal & Scope"]["A8"] = "Created"

    with pytest.raises(DataError, match="date"):
        import_workbook(edited_copy(tmp_path, edit))


def test_missing_file(tmp_path):
    with pytest.raises(DataError, match="not found"):
        import_workbook(tmp_path / "nope.xlsx")


def test_not_a_workbook(tmp_path):
    path = tmp_path / "fake.xlsx"
    path.write_text("not a zip file", encoding="utf-8")
    with pytest.raises(DataError, match="not a valid"):
        import_workbook(path)


def test_zip_that_is_not_a_workbook(tmp_path):
    path = tmp_path / "x.xlsx"
    with zipfile.ZipFile(path, "w") as archive:  # a valid zip, as a renamed .docx would be
        archive.writestr("word/document.xml", "<document/>")
    with pytest.raises(DataError, match=r"x\.xlsx is not a valid \.xlsx workbook"):
        import_workbook(path)


@pytest.mark.parametrize("text", ["nan", "NaN", "inf", "-inf", "Infinity", "1e999"])
def test_non_finite_number_is_rejected(tmp_path, text):
    def edit(workbook: Workbook) -> None:
        workbook["Library"]["E3"] = text

    with pytest.raises(DataError, match=r"Library row 3.*GWP must be a number"):
        import_workbook(edited_copy(tmp_path, edit))


def test_fractional_line_id_is_rejected(tmp_path):
    def edit(workbook: Workbook) -> None:
        workbook["Inventory "]["D2"] = 1.5

    with pytest.raises(DataError, match=r"Inventory row 2.*LineID must be a whole number"):
        import_workbook(edited_copy(tmp_path, edit))


def test_whole_number_line_id_stored_as_float_is_accepted(tmp_path):
    def edit(workbook: Workbook) -> None:
        workbook["Inventory "]["D2"] = 7.0

    line = import_workbook(edited_copy(tmp_path, edit)).inventory[0]
    assert line.line_id == 7 and isinstance(line.line_id, int)


def test_no_warnings_leak():
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        import_workbook(FIXTURE)
