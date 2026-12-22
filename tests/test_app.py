"""Tests for the Streamlit web app: its helper functions and whole-script runs with AppTest."""

from dataclasses import replace
from pathlib import Path

import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest

from lca.app import _fmt, editor_frame, load_uploaded_workbook, rows_from_frame
from lca.errors import DataError
from lca.io import (
    INVENTORY_COLUMNS,
    load_study,
    save_study,
    study_from_rows,
    study_to_rows,
)

ROOT = Path(__file__).resolve().parent.parent
APP = ROOT / "src" / "lca" / "app.py"
EXAMPLE = ROOT / "examples" / "laptop-bottle-tire"
WORKBOOK = Path(__file__).parent / "fixtures" / "LCA Tool.xlsx"
XLSX_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def start() -> AppTest:
    """Run the app once on the bundled example."""
    return AppTest.from_file(str(APP), default_timeout=30).run()


def open_folder(at: AppTest, folder: Path) -> AppTest:
    """Drive the sidebar: Open study folder, type the path, click Load."""
    at.sidebar.radio(key="source").set_value("Open study folder").run()
    at.sidebar.text_input(key="folder_path").set_value(str(folder)).run()
    return at.sidebar.button(key="load_folder").click().run()


def first_number(text: str) -> float:
    """The number at the start of a metric such as '1,234.5 kg CO2e'."""
    return float(text.split()[0].replace(",", ""))


def error_text(at: AppTest) -> str:
    return " ".join(error.value for error in at.error)


def seed_edits(at: AppTest, table: str, **edits: object) -> None:
    """Pretend the user edited a table: write the data_editor's edit state before the next run."""
    state = {"edited_rows": {}, "added_rows": [], "deleted_rows": []}
    state.update(edits)
    at.session_state[f"{table}_{at.session_state['load_id']}"] = state


def test_app_runs_with_example():
    at = start()
    assert not at.exception
    assert len(at.metric) == 3
    assert at.metric[0].value.startswith("368.5")
    assert at.metric[0].value.endswith("kg CO2e")
    assert [tab.label for tab in at.tabs] == [
        "Results", "Inventory", "Library", "Suppliers", "Interpretation", "Goal & Scope", "Checks",
    ]
    assert len(at.data_editor) == 4  # inventory, library, suppliers, interpretation
    assert not at.error


def test_root_entry_point_runs_the_same_app():
    at = AppTest.from_file(str(ROOT / "streamlit_app.py"), default_timeout=30).run()
    assert not at.exception
    assert len(at.metric) == 3 and at.metric[0].value.startswith("368.5")


@pytest.mark.parametrize("value, text", [
    (368.465, "368.5"), (0.6285, "0.6285"), (12345.67, "12,345.7"), (0, "0"),
    (-250.04, "-250.0"), (0.00003, "0.000030"),
])
def test_metric_numbers_never_use_e_notation(value, text):
    assert _fmt(value) == text


def test_switching_product_changes_metrics():
    at = start()
    at.sidebar.selectbox(key="product").select("PET-1.5L").run()
    assert not at.exception
    assert at.metric[0].value.startswith("0.6285")
    assert at.sidebar.selectbox(key="scenario").options == ["Base"]


def test_selectbox_labels_and_no_all_option():
    at = start()
    labels = {box.label: box for box in at.sidebar.selectbox}
    assert set(labels) == {"Product", "Scenario"}
    assert labels["Product"].options == ["LAP-13-ALU", "PET-1.5L", "TIRE-205-55R16"]


def test_study_with_errors_shows_message(tmp_path):
    study = load_study(EXAMPLE)
    bad_line = replace(study.inventory[0], process_id="NOPE")
    save_study(replace(study, inventory=(bad_line, *study.inventory[1:])), tmp_path / "bad")
    at = open_folder(start(), tmp_path / "bad")
    assert not at.exception
    assert len(at.metric) == 0
    assert "Checks" in error_text(at)
    assert any("UNKNOWN_PROCESS" in error.value for error in at.error)


def test_bad_upload_message():
    with pytest.raises(DataError, match=r"my\.xlsx"):
        load_uploaded_workbook(b"not excel", "my.xlsx")


def test_upload_of_real_workbook():
    study = load_uploaded_workbook(WORKBOOK.read_bytes(), "LCA Tool.xlsx")
    assert study.inventory and study.processes


def test_bad_upload_through_the_ui_has_no_traceback():
    at = start()
    at.sidebar.radio(key="source").set_value("Upload Excel workbook").run()
    at.sidebar.file_uploader[0].set_value(("my.xlsx", b"not excel", XLSX_MIME)).run()
    assert not at.exception
    assert any("my.xlsx" in error.value for error in at.sidebar.error)
    assert at.metric[0].value.startswith("368.5")  # the previous study stays


def test_good_upload_through_the_ui():
    at = start()
    at.sidebar.radio(key="source").set_value("Upload Excel workbook").run()
    at.sidebar.file_uploader[0].set_value(("LCA Tool.xlsx", WORKBOOK.read_bytes(), XLSX_MIME)).run()
    assert not at.exception and not at.sidebar.error
    assert at.sidebar.selectbox(key="product").options == [
        "LAP-13-ALU", "PET-1.5L", "TIRE-205-55R16"
    ]
    # The workbook's STEEL_WIRE_KG typo is an error the checks report: nothing is calculated.
    assert "SUPPLIER_UNKNOWN_PROCESS" in error_text(at) and "Checks" in error_text(at)


def test_editor_helpers():
    columns, numbers = ("name", "unit", "amount"), ("amount",)
    empty = editor_frame([], columns, numbers)
    assert list(empty.columns) == list(columns) and empty.empty

    frame = editor_frame([{"name": "a", "unit": "kg", "amount": 2}], columns, numbers)
    assert frame["amount"].dtype == "float64"

    messy = pd.DataFrame({
        "name": pd.array(["x", pd.NA, None], dtype="string"),
        "unit": pd.Series(["kg", None, float("nan")], dtype=object),
        "amount": [1.0, float("nan"), None],
    })
    rows = rows_from_frame(messy)
    assert rows[0] == {"name": "x", "unit": "kg", "amount": 1.0}
    assert rows[1] == {"name": None, "unit": None, "amount": None}
    assert rows[2] == {"name": None, "unit": None, "amount": None}
    assert "<NA>" not in str(rows)


def test_unedited_tables_roundtrip_to_the_same_study():
    """The editors' typed frames must give back exactly the study that was loaded."""
    study = load_study(EXAMPLE)
    rows = study_to_rows(study)
    inventory = rows_from_frame(editor_frame(
        rows.inventory, INVENTORY_COLUMNS, ("line_id", "quantity_in", "quantity_out")
    ))
    rebuilt = study_from_rows(replace(rows, inventory=inventory))
    assert rebuilt == study


def test_valid_edit_changes_the_results():
    at = start()
    before = first_number(at.metric[0].value)
    seed_edits(at, "inventory", edited_rows={0: {"quantity_in": 0.0}})  # no aluminium
    at.run()
    assert not at.exception and not at.error
    assert first_number(at.metric[0].value) < before


def test_bad_edit_keeps_last_valid_results():
    at = start()
    duplicate = {
        "process_id": "ALUMINIUM_PRIMARY_KG", "category": "Material", "name": "Again", "unit": "kg",
        "gwp_kg_co2e": 1.0, "energy_mj": 1.0, "water_l": 1.0,
    }
    seed_edits(at, "library", added_rows=[duplicate])
    at.run()
    assert not at.exception
    assert "duplicate" in error_text(at)
    assert at.metric[0].value.startswith("368.5")  # results from the last valid study
    assert at.sidebar.button(key="save_study").disabled  # nothing misleading can be saved


def test_half_filled_row_is_a_message_not_a_crash():
    at = start()
    seed_edits(at, "inventory", added_rows=[{"product_id": "X", "quantity_in": 1.0}])
    at.run()
    assert not at.exception
    assert "inventory row" in error_text(at)
    assert at.metric[0].value.startswith("368.5")


def test_blank_added_row_is_ignored():
    at = start()
    seed_edits(at, "library", added_rows=[{}])
    at.run()
    assert not at.exception and not at.error
    assert at.metric[0].value.startswith("368.5")


def test_goal_and_scope_edit_is_saved(tmp_path):
    at = start()
    at.text_input(key=f"project_title_{at.session_state['load_id']}").set_value("My study").run()
    at.sidebar.text_input(key="save_path").set_value(str(tmp_path / "out")).run()
    at.sidebar.button(key="save_study").click().run()
    assert not at.exception and not at.sidebar.error
    assert load_study(tmp_path / "out").project.title == "My study"


def test_save_to_a_new_folder(tmp_path):
    at = start()
    target = tmp_path / "saved"
    at.sidebar.text_input(key="save_path").set_value(str(target)).run()
    at.sidebar.button(key="save_study").click().run()
    assert not at.exception and not at.sidebar.error
    assert any(str(target) in success.value for success in at.sidebar.success)
    assert load_study(target) == load_study(EXAMPLE)


def test_save_asks_before_overwriting_a_study(tmp_path):
    target = tmp_path / "existing"
    target.mkdir()
    marker = target / "project.yaml"
    marker.write_text("keep: me\n", encoding="utf-8")

    at = start()
    at.sidebar.text_input(key="save_path").set_value(str(target)).run()
    assert at.sidebar.warning and at.sidebar.checkbox
    at.sidebar.button(key="save_study").click().run()
    assert marker.read_text(encoding="utf-8") == "keep: me\n"  # not confirmed: untouched
    assert at.sidebar.error

    at.sidebar.checkbox[0].check().run()
    at.sidebar.button(key="save_study").click().run()
    assert load_study(target) == load_study(EXAMPLE)


def test_save_to_unwritable_target_is_a_message(tmp_path):
    blocker = tmp_path / "file"
    blocker.write_text("x", encoding="utf-8")
    at = start()
    at.sidebar.text_input(key="save_path").set_value(str(blocker / "inside")).run()
    at.sidebar.button(key="save_study").click().run()
    assert not at.exception
    assert at.sidebar.error


def test_missing_folder_is_a_message(tmp_path):
    at = open_folder(start(), tmp_path / "nope")
    assert not at.exception
    assert any("not found" in error.value for error in at.sidebar.error)
    assert at.metric[0].value.startswith("368.5")  # the example is still shown


def test_checks_tab_lists_warnings_of_the_example():
    at = start()
    assert not at.exception
    assert at.warning  # the example has warnings (for example the boundary gap)


def folder_controls(at: AppTest) -> dict[str, bool]:
    """Which of the server-filesystem controls the sidebar currently shows."""
    return {
        "open study folder option": "Open study folder" in at.sidebar.radio(key="source").options,
        "folder path field": "folder_path" in [box.key for box in at.sidebar.text_input],
        "load button": "load_folder" in [button.key for button in at.sidebar.button],
        "save path field": "save_path" in [box.key for box in at.sidebar.text_input],
        "save button": "save_study" in [button.key for button in at.sidebar.button],
    }


def test_folder_controls_are_shown_when_not_hosted(monkeypatch):
    monkeypatch.delenv("LCA_HOSTED", raising=False)
    at = start()
    assert folder_controls(at)["open study folder option"]
    assert folder_controls(at)["save path field"] and folder_controls(at)["save button"]
    at.sidebar.radio(key="source").set_value("Open study folder").run()
    assert folder_controls(at)["folder path field"] and folder_controls(at)["load button"]


def test_empty_hosted_variable_means_not_hosted(monkeypatch):
    monkeypatch.setenv("LCA_HOSTED", "")
    at = start()
    assert folder_controls(at)["open study folder option"]
    assert folder_controls(at)["save button"]


def test_hosted_mode_hides_open_folder_and_save(monkeypatch):
    monkeypatch.setenv("LCA_HOSTED", "1")
    at = start()
    assert not at.exception
    assert not any(folder_controls(at).values())
    assert at.sidebar.radio(key="source").options == ["Bundled example", "Upload Excel workbook"]
    assert len(at.metric) == 3 and at.metric[0].value.startswith("368.5")
    assert len(at.data_editor) == 4  # editing keeps working


def test_hosted_mode_keeps_upload_and_downloads(monkeypatch):
    monkeypatch.setenv("LCA_HOSTED", "1")
    at = start()
    at.sidebar.radio(key="source").set_value("Upload Excel workbook").run()
    at.sidebar.file_uploader[0].set_value(("LCA Tool.xlsx", WORKBOOK.read_bytes(), XLSX_MIME)).run()
    assert not at.exception and not at.sidebar.error
    assert at.sidebar.selectbox(key="product").options == [
        "LAP-13-ALU", "PET-1.5L", "TIRE-205-55R16"
    ]
    assert not any(folder_controls(at).values())
    at.sidebar.radio(key="source").set_value("Bundled example").run()
    labels = [button.label for button in at.get("download_button")]
    assert labels == ["Download dashboard.html", "Download results.csv", "Download results.xlsx"]


def test_download_buttons_exist():
    at = start()
    labels = [button.label for button in at.get("download_button")]
    assert labels == ["Download dashboard.html", "Download results.csv", "Download results.xlsx"]
