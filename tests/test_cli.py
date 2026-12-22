import csv
import re

import pytest
from openpyxl import load_workbook

from conftest import ROOT
from lca.cli import main

LAPTOP = str(ROOT / "studies" / "laptop")


def test_run_prints_the_total_and_writes_tables(tmp_path, capsys):
    assert main(["run", LAPTOP, "--out", str(tmp_path)]) == 0
    assert "135.34 kg CO2e" in capsys.readouterr().out
    with open(tmp_path / "results.csv", encoding="utf-8-sig", newline="") as file:
        rows = list(csv.DictReader(file))
    assert sum(float(row["Climate (kg CO2e)"]) for row in rows) == pytest.approx(135.34, abs=0.005)
    display = next(row for row in rows if row["Part"] == "Display")
    assert display["Energy (MJ)"] == ""  # no data, so not zero


def test_report(tmp_path):
    assert main(["report", LAPTOP, "--out", str(tmp_path), "--runs", "200"]) == 0
    page = (tmp_path / "report.html").read_text(encoding="utf-8")
    assert "<strong>135 kg CO2e</strong>" in page
    for heading in (
        "Goal and scope", "Inventory", "Impact assessment", "Interpretation", "Completeness check",
        "Consistency check", "Sensitivity", "What changed from the original workbook",
    ):
        assert heading in page
    assert "<script" not in page


def test_report_escapes_text_and_works_without_extras(write_study, tmp_path):
    folder = write_study(study_yaml="name: <script>alert(1)</script>\n")
    assert main(["report", str(folder), "--out", str(tmp_path), "--runs", "10"]) == 0
    page = (tmp_path / "report.html").read_text(encoding="utf-8")
    assert "<script" not in page
    assert "None" not in page


def test_formulas_in_text_are_defused(write_study, tmp_path):
    folder = write_study(
        inventory_csv="line_id,stage,part,factor_id,quantity,unit\n1,Use,=1+1,STEEL,2,kg\n"
    )
    assert main(["run", str(folder), "--out", str(tmp_path)]) == 0
    assert "'=1+1" in (tmp_path / "results.csv").read_text(encoding="utf-8-sig")
    assert main(["excel", str(folder), "--out", str(tmp_path), "--runs", "10"]) == 0
    cell = load_workbook(tmp_path / "lca-screening.xlsx")["Inventory"]["C5"]
    assert (cell.value, cell.data_type) == ("=1+1", "s")  # text, not a formula


def test_errors_are_one_line(write_study, tmp_path, capsys):
    assert main(["run", "nowhere"]) == 1
    assert capsys.readouterr().err == "error: study folder not found: nowhere\n"

    folder = write_study(factors_csv="factor_id,unit,climate\nSTEEL,g,3\n")
    assert main(["run", str(folder), "--out", str(tmp_path / "out")]) == 1
    printed = capsys.readouterr()
    assert "ERROR: line 1 (Body): unit is kg but the factor is per g" in printed.out
    assert printed.err == "error: fix the errors above first\n"
    assert not (tmp_path / "out").exists()


def test_import_and_suppliers(tmp_path, capsys):
    workbook = ROOT / "tests" / "fixtures" / "LCA Tool.xlsx"
    assert main(["import", str(workbook), "--out", str(tmp_path)]) == 0
    assert main(["suppliers", str(tmp_path / "suppliers.csv")]) == 0
    assert "Hydro" in capsys.readouterr().out


def test_no_report_claims_compliance(tmp_path):
    for name in ("laptop", "bottle", "tire"):
        study = str(ROOT / "studies" / name)
        assert main(["report", study, "--out", str(tmp_path), "--runs", "20"]) == 0
        page = (tmp_path / "report.html").read_text(encoding="utf-8").lower()
        assert "compliant" not in page and "certified" not in page
        assert ("structured following iso" in page) == (name == "laptop")


def test_the_printed_change_table_adds_up(tmp_path):
    main(["report", LAPTOP, "--out", str(tmp_path), "--runs", "20"])
    page = (tmp_path / "report.html").read_text(encoding="utf-8")
    table = page.split("What changed from the original workbook")[1].split("</table>")[0]
    shown = [float(value.replace(",", "")) for value in re.findall(r">([+-]?[\d,]+\.\d+)<", table)]
    assert sum(shown[:-1]) == pytest.approx(shown[-1], abs=0.03)


def test_report_for_an_empty_template(write_study, tmp_path):
    zero = "line_id,stage,part,factor_id,quantity,unit\n1,Use,Body,STEEL,0,kg\n"
    folder = write_study(
        inventory_csv=zero, benchmarks_csv="name,climate,url\nBad,1,javascript:alert(1)\n"
    )
    assert main(["report", str(folder), "--out", str(tmp_path), "--runs", "10"]) == 0
    page = (tmp_path / "report.html").read_text(encoding="utf-8")
    assert "uncertainty of this figure is unknown" in page
    assert "javascript:" not in page


def test_each_study_gets_its_own_folder(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    assert main(["run", LAPTOP]) == 0
    assert (tmp_path / "out" / "laptop" / "results.csv").exists()
