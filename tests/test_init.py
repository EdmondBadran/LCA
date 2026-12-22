"""Tests for `lca init` and the starter study it writes."""

from pathlib import Path

import pytest

from lca.cli import main
from lca.io import load_study
from lca.starter import starter_study
from lca.validation import validate

STUDY_FILES = {
    "project.yaml", "library.csv", "inventory.csv", "suppliers.csv", "interpretation.csv",
}
OUTPUT_FILES = {"dashboard.html", "results.csv", "results.xlsx"}


@pytest.fixture
def started(tmp_path: Path) -> Path:
    """A folder written by `lca init`."""
    folder = tmp_path / "my study"
    assert main(["init", str(folder)]) == 0
    return folder


def test_starter_study_is_clean():
    study = starter_study()
    assert validate(study) == []  # no errors and no warnings
    assert study.project.system_boundary == "Cradle-to-Gate"


def test_starter_study_content():
    study = starter_study()
    assert set(study.processes) == {"ELECTRICITY_KWH", "STEEL_KG", "TRUCK_TKM"}
    assert study.product_ids() == ("P1",)
    assert study.scenarios() == ("Base",)
    assert {line.process_id for line in study.inventory} == set(study.processes)
    assert all(line.source for line in study.inventory)  # every line shows where to cite
    assert study.suppliers == () and study.notes == ()


def test_init_creates_five_files(tmp_path, capsys):
    folder = tmp_path / "my study"
    assert main(["init", str(folder)]) == 0
    assert {p.name for p in folder.iterdir()} == STUDY_FILES
    printed = capsys.readouterr().out
    assert "5 files" in printed and f"lca validate \"{folder}\"" in printed


def test_init_creates_missing_parent_folders(tmp_path):
    folder = tmp_path / "a" / "b" / "study"
    assert main(["init", str(folder)]) == 0
    assert {p.name for p in folder.iterdir()} == STUDY_FILES


def test_init_empty_optional_files_keep_their_headers(started):
    suppliers_header = (
        "supplier_id,name,process_id,material,region,supply_share_pct,emission_factor,"
        "renewable_pct,certifications"
    )
    assert (started / "suppliers.csv").read_text(encoding="utf-8").splitlines() == [suppliers_header]
    assert (started / "interpretation.csv").read_text(encoding="utf-8").splitlines() == [
        "impact,product_id,process_id,stage_label,insight,recommendation"
    ]


def test_init_study_loads_back_equal(started):
    study, expected = load_study(started), starter_study()
    assert study.processes == expected.processes
    assert study.inventory == expected.inventory
    assert study.suppliers == () and study.notes == ()


def test_init_then_validate_has_no_issues(started, capsys):
    capsys.readouterr()
    assert main(["validate", str(started)]) == 0
    assert capsys.readouterr().out.strip() == "0 errors, 0 warnings"


def test_init_then_run_works(started, tmp_path, capsys):
    out = tmp_path / "out"
    capsys.readouterr()
    assert main(["run", str(started), "--out", str(out)]) == 0
    assert {p.name for p in out.iterdir()} == OUTPUT_FILES
    printed = capsys.readouterr().out
    assert "P1 (" in printed and "[Base]: GWP" in printed
    assert "WARNING" not in printed


def test_init_refuses_a_non_empty_folder(started, capsys):
    before = {p.name: p.read_bytes() for p in started.iterdir()}
    capsys.readouterr()
    assert main(["init", str(started)]) == 1
    err = capsys.readouterr().err
    assert err.startswith("error:") and "--force" in err
    assert len(err.splitlines()) == 1
    assert {p.name: p.read_bytes() for p in started.iterdir()} == before


def test_init_refuses_any_file_in_the_folder(tmp_path, capsys):
    (tmp_path / "notes.txt").write_text("keep me", encoding="utf-8")
    assert main(["init", str(tmp_path)]) == 1
    assert capsys.readouterr().err.startswith("error:")
    assert {p.name for p in tmp_path.iterdir()} == {"notes.txt"}


def test_init_accepts_an_existing_empty_folder(tmp_path):
    assert main(["init", str(tmp_path)]) == 0
    assert {p.name for p in tmp_path.iterdir()} == STUDY_FILES


def test_init_force_overwrites_the_study_and_keeps_other_files(started):
    (started / "library.csv").write_text("process_id\nBROKEN\n", encoding="utf-8")
    (started / "notes.txt").write_text("keep me", encoding="utf-8")
    assert main(["init", str(started), "--force"]) == 0
    assert load_study(started).processes == starter_study().processes
    assert (started / "notes.txt").read_text(encoding="utf-8") == "keep me"


def test_init_onto_a_file_is_a_clean_error(tmp_path, capsys):
    target = tmp_path / "plain.txt"
    target.write_text("not a folder", encoding="utf-8")
    assert main(["init", str(target), "--force"]) == 1
    err = capsys.readouterr().err
    assert err.startswith("error:") and "Traceback" not in err
    assert target.read_text(encoding="utf-8") == "not a folder"


def test_init_needs_a_folder_argument():
    with pytest.raises(SystemExit) as error:
        main(["init"])
    assert error.value.code == 2


def test_init_help_is_ascii(capsys):
    with pytest.raises(SystemExit) as error:
        main(["init", "--help"])
    assert error.value.code == 0
    text = capsys.readouterr().out
    assert text.isascii() and "--force" in text
