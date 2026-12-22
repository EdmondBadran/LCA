import pytest
from openpyxl import Workbook, load_workbook

from conftest import ROOT
from lca.study import LcaError
from lca.workbook import import_workbook

FIXTURE = ROOT / "tests" / "fixtures" / "LCA Tool.xlsx"


def files(folder):
    return {
        path.relative_to(folder).as_posix(): path.read_text(encoding="utf-8")
        for path in folder.rglob("*")
        if path.is_file()
    }


def test_the_published_originals_come_from_the_workbook(tmp_path):
    folders = import_workbook(FIXTURE, tmp_path)
    assert [folder.name for folder in folders] == ["LAP-13-ALU", "PET-1.5L", "TIRE-205-55R16"]
    assert files(tmp_path) == files(ROOT / "studies" / "original")


def test_not_a_workbook(tmp_path):
    path = tmp_path / "fake.xlsx"
    path.write_text("hello")
    with pytest.raises(LcaError, match="not a readable"):
        import_workbook(path, tmp_path)
    with pytest.raises(LcaError, match="workbook not found"):
        import_workbook(tmp_path / "none.xlsx", tmp_path)


def test_a_missing_sheet_is_named(tmp_path):
    path = tmp_path / "empty.xlsx"
    Workbook().save(path)
    with pytest.raises(LcaError, match="no sheet named 'Goal & Scope'"):
        import_workbook(path, tmp_path)


@pytest.mark.filterwarnings("ignore:Data Validation")
@pytest.mark.parametrize(
    ("sheet", "cell", "value", "message"),
    [
        ("Inventory", "A3", None, "first cell is empty"),
        ("Inventory", "A3", "../escape", "folder name"),
        ("Library", "A3", "same as A2", "listed twice"),
    ],
)
def test_broken_rows_are_named(tmp_path, sheet, cell, value, message):
    book = load_workbook(FIXTURE)
    page = next(page for page in book if page.title.strip().lower() == sheet.lower())
    page[cell] = page["A2"].value if value == "same as A2" else value
    book.save(tmp_path / "broken.xlsx")
    with pytest.raises(LcaError, match=message):
        import_workbook(tmp_path / "broken.xlsx", tmp_path / "out")
