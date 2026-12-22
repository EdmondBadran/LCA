"""The Excel workbook. Its formulas must give what the program gives."""

import os
import shutil
import subprocess
import sys
import zipfile
from dataclasses import replace

import pytest
from openpyxl import load_workbook

from conftest import ROOT
from lca.library import library_factors
from lca.report import gather
from lca.screening import write_blank, write_workbook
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
  $total = $book.Worksheets["Results"].Range("A6")
  $errors = 0
  foreach ($sheet in $book.Worksheets) {
    foreach ($value in $sheet.UsedRange.Value2) { if ($value -is [int]) { $errors++ } }
  }
  $first = $total.Value2
  $book.Worksheets["Goal and scope"].Range("B7").Value2 = 6
  $book.Worksheets["Inventory"].Range("E9").Value2 = 0.12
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
    results = book["Results"]
    assert results["A6"].value == pytest.approx(135.34, abs=0.005)
    stages = [results[f"B{row}"].value for row in range(12, 20)]
    assert sum(stages) == pytest.approx(results["A6"].value)
    # Enclosure: 1.2 kg x 14.8 kg CO2e per kg = 17.76
    assert book["Inventory"]["L6"].value == pytest.approx(17.76)
    formulas = load_workbook(laptop_book)
    assert formulas["Inventory"]["L6"].value.startswith("=")


def test_every_line_and_correction_is_in_the_workbook(laptop_book):
    study = load_study(ROOT / "studies" / "laptop")
    book = load_workbook(laptop_book, data_only=True)
    parts = [cell.value for cell in book["Inventory"]["C"][5:] if cell.value]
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


def test_the_blank_workbook_by_hand(tmp_path):
    book = load_workbook(write_blank(tmp_path / "blank.xlsx"), data_only=True)
    # Steel 1 kg x 2.86158251, truck 0.5 tonne-km x 0.09634, electricity 5 kWh x 3 years x 0.210839
    assert book["Results"]["A6"].value == pytest.approx(2.86158251 + 0.04817 + 3.162585)
    names = [cell.value for cell in book["Factors"]["A"][5:] if cell.value]
    assert len(names) == len(library_factors())
    assert "Corrections" not in book.sheetnames
    text = " ".join(str(value) for sheet in book for row in sheet.values for value in row if value)
    assert "Edmond" not in text


def test_the_program_download_is_general_and_private(tmp_path):
    pack_program(tmp_path / "program.zip")
    pack = zipfile.ZipFile(tmp_path / "program.zip")
    names = pack.namelist()
    assert {"lca/start.bat", "lca/pyproject.toml", "lca/README.md", "lca/src/lca/app.py",
            "lca/src/lca/library/factors.csv", "lca/src/lca/library/kettle/study.yaml"} <= set(names)
    assert not any("studies/" in name for name in names)
    assert "any product" in pack.read("lca/README.md").decode("utf-8")
    for private in ("CLAUDE.md", "ERRORS.md", "suppliers.csv", ".env"):
        assert not any(name.endswith(private) for name in names)


# Fills the blank workbook the way a careless reader might, and prints the check for each mistake.
CARELESS = """
$excel = New-Object -ComObject Excel.Application
$excel.DisplayAlerts = $false
try {
  $book = $excel.Workbooks.Open($env:LCA_BOOK, 0, $true)
  $lines = $book.Worksheets["Inventory"]; $factors = $book.Worksheets["Factors"]
  $null = $lines.Range("H6:I7").ClearContents()
  $lines.Range("E6").Value2 = 20; $lines.Range("E7").Value2 = 200
  $lines.Range("P7").Text
  $free = 6; while ($factors.Range("A$free").Value2) { $free++ }
  $factors.Range("A$free").Value2 = "Cork"; $factors.Range("B$free").Value2 = "kg"
  $lines.Range("B9").Value2 = "Raw Material"; $lines.Range("C9").Value2 = "Lid"
  $lines.Range("D9").Value2 = "Cork"; $lines.Range("E9").Value2 = 1
  $lines.Range("P9").Text
  $lines.Range("B8").Value2 = $null
  $lines.Range("P8").Text
  $lines.Range("E6").Value2 = 0; $lines.Range("E9").Value2 = 0; $lines.Range("P7").Text
  $book.Close($false)
} finally { $excel.Quit() }
"""


@pytest.mark.skipif(not os.path.exists(EXCEL), reason="needs Microsoft Excel")
def test_the_check_column_finds_mistakes(tmp_path):
    book = write_blank(tmp_path / "blank.xlsx")
    found = subprocess.run(
        ["powershell", "-NoProfile", "-Command", CARELESS], env={**os.environ, "LCA_BOOK": str(book)},
        capture_output=True, text=True, timeout=90, check=False,
    )
    # 200 tonne-km with a 20 kg product is 10,000 km: fine. Without any weight there is no check.
    assert found.stdout.splitlines() == ["OK", "Factor has no value", "Stage missing", "OK"]


def test_odd_characters_do_not_break_the_file(write_study, tmp_path):
    study = load_study(write_study())
    odd = replace(study, lines=[replace(study.lines[0], part="Bo\x02dy")])
    path = write_workbook(odd, gather(odd, 10), tmp_path / "odd.xlsx")
    assert load_workbook(path, data_only=True)["Inventory"]["C6"].value == "Body"
