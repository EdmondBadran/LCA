"""The Excel workbook. Its formulas must give what the program gives."""

import os
import shutil
import subprocess
import sys
import zipfile

import pytest
from openpyxl import load_workbook

from conftest import ROOT
from lca.report import gather
from lca.screening import write_workbook
from lca.site import pack_program
from lca.study import load_study

EXCEL = r"C:\Program Files\Microsoft Office\root\Office16\EXCEL.EXE"

# Opens the workbook, recalculates everything, then turns the laptop into the six-year scenario by
# hand (six years, twice the battery) and prints both totals and the number of formula errors.
RECALCULATE = """
$excel = New-Object -ComObject Excel.Application
$excel.DisplayAlerts = $false
try {
  $book = $excel.Workbooks.Open($env:LCA_BOOK, 0, $true)
  $excel.CalculateFullRebuild()
  $total = $book.Worksheets["Summary"].Range("B5")
  $errors = 0
  foreach ($sheet in $book.Worksheets) {
    foreach ($value in $sheet.UsedRange.Value2) { if ($value -is [int]) { $errors++ } }
  }
  $first = $total.Value2
  $book.Worksheets["Goal and scope"].Range("B6").Value2 = 6
  $book.Worksheets["Inventory"].Range("E8").Value2 = 0.12
  foreach ($number in $first, $total.Value2, $errors) {
    $number.ToString([Globalization.CultureInfo]::InvariantCulture)
  }
  $book.Close($false)
} finally { $excel.Quit() }
"""


@pytest.fixture(scope="module")
def laptop_book(tmp_path_factory):
    study = load_study(ROOT / "studies" / "laptop")
    path = tmp_path_factory.mktemp("book") / "lca-screening.xlsx"
    return write_workbook(study, gather(study, 200), path)


def test_results_show_before_excel_recalculates(laptop_book):
    book = load_workbook(laptop_book, data_only=True)
    summary = book["Summary"]
    assert summary["B5"].value == pytest.approx(135.34, abs=0.005)
    stages = [summary[f"B{row}"].value for row in range(13, 21)]
    assert sum(stages) == pytest.approx(summary["B5"].value)
    # Enclosure: 1.2 kg x 14.8 kg CO2e per kg = 17.76
    assert book["Inventory"]["L5"].value == pytest.approx(17.76)
    formulas = load_workbook(laptop_book)
    assert formulas["Inventory"]["L5"].value.startswith("=")


def test_every_line_and_correction_is_in_the_workbook(laptop_book):
    study = load_study(ROOT / "studies" / "laptop")
    book = load_workbook(laptop_book, data_only=True)
    parts = [cell.value for cell in book["Inventory"]["C"][4:] if cell.value]
    assert parts == [line.part for line in study.lines]
    effects = {row[0].value: row for row in book["Corrections"].iter_rows()}
    assert effects["Total"][5].value == pytest.approx(368.465)
    assert effects["This study"][6].value == pytest.approx(135.34, abs=0.005)


def test_a_small_study_without_extras(write_study, tmp_path):
    study = load_study(write_study())
    book = load_workbook(write_workbook(study, gather(study, 10), tmp_path / "small.xlsx"))
    assert "Scenarios" not in book.sheetnames
    assert "Corrections" not in book.sheetnames


@pytest.mark.skipif(
    sys.platform != "win32" or not shutil.which(EXCEL), reason="needs Microsoft Excel"
)
def test_excel_agrees_with_the_program(laptop_book):
    done = subprocess.run(
        ["powershell", "-NoProfile", "-Command", RECALCULATE],
        env={**os.environ, "LCA_BOOK": str(laptop_book)}, capture_output=True, text=True, timeout=90,
        check=False,
    )
    first, six_years, errors = map(float, done.stdout.split())
    assert first == pytest.approx(135.34, abs=0.005)
    assert six_years == pytest.approx(100.0, abs=0.05)
    assert errors == 0


def test_the_program_download_has_no_private_files(tmp_path):
    pack_program(tmp_path / "program.zip")
    names = zipfile.ZipFile(tmp_path / "program.zip").namelist()
    assert {"lca/start.bat", "lca/pyproject.toml", "lca/src/lca/cli.py"} <= set(names)
    assert "lca/studies/laptop/study.yaml" in names
    for private in ("CLAUDE.md", "ERRORS.md", "suppliers.csv", ".env"):
        assert not any(name.endswith(private) for name in names)
