"""Tests for the dashboard, CSV and XLSX reports."""

import codecs
import csv
from dataclasses import replace

import pytest
from openpyxl import load_workbook
from pytest import approx

from lca.models import (
    Impacts,
    InterpretationNote,
    InterpretationRow,
    Issue,
    Supplier,
    SupplierScore,
)
from lca.report import RESULT_COLUMNS, render_dashboard, write_results_csv, write_results_xlsx


def tiny_results(make_result):
    """Steel body (4.0 gwp) and Assembly (5.0 gwp, with per-output-unit impacts)."""
    steel = make_result(
        gwp=4.0, energy=50.0, water=24.0, description="Steel body", line_id=1
    )
    assembly = replace(
        make_result(
            process_id="ELEC", gwp=5.0, energy=36.0, water=0.2,
            stage="Manufacturing", description="Assembly", line_id=2, unit="kWh",
        ),
        per_output_unit=Impacts(5.0, 36.0, 0.2),
    )
    return [steel, assembly]


def supplier_score(name="Acme", esi=82.5, risk="Low"):
    supplier = Supplier("S1", name, "STEEL", "Steel", "EU", 100.0, 1.0, 50.0, ("ISO14001",))
    return SupplierScore(supplier, 50.0, 100.0, esi, risk)


def interpretation_row(share=0.1234, quality="Medium"):
    note = InterpretationNote(
        "gwp", "P1", "ELEC", "Manufacturing (Product One)", "Power is a hotspot", "Buy green power"
    )
    return InterpretationRow(note, share, quality)


# CSV and XLSX ---------------------------------------------------------------------------------


def test_csv_columns_and_rows(tmp_path, make_result):
    results = tiny_results(make_result)
    path = tmp_path / "results.csv"
    write_results_csv(results, path)
    with path.open(encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.DictReader(handle))
    assert tuple(rows[0]) == RESULT_COLUMNS
    assert len(rows) == len(results)
    assert float(rows[0]["gwp_kg_co2e"]) == approx(4.0)
    assert rows[1]["description"] == "Assembly"


def test_csv_per_output_blank_when_none(tmp_path, make_result):
    path = tmp_path / "results.csv"
    write_results_csv(tiny_results(make_result), path)
    with path.open(encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.DictReader(handle))
    assert rows[0]["gwp_per_output_unit"] == ""
    assert float(rows[1]["gwp_per_output_unit"]) == approx(5.0)


def test_csv_blank_for_uncovered_cells(make_result, tmp_path):
    result = make_result(
        process_id="GRID", gwp=1.3096, energy=0.0, water=0.0, unit="kWh",
        not_covered=("energy", "water"),
    )
    path = tmp_path / "results.csv"
    write_results_csv([result], path)
    with path.open(encoding="utf-8-sig", newline="") as handle:
        row = next(csv.DictReader(handle))
    assert row["gwp_kg_co2e"] == "1.3096"
    assert row["energy_mj"] == "" and row["water_l"] == ""
    assert row["energy_per_output_unit"] == ""


def test_csv_blank_per_output_cells_for_uncovered_impacts(make_result, tmp_path):
    result = replace(
        make_result(process_id="GRID", gwp=1.3096, unit="kWh", not_covered=("energy", "water")),
        per_output_unit=Impacts(0.5, 0.0, 0.0),
    )
    path = tmp_path / "results.csv"
    write_results_csv([result], path)
    with path.open(encoding="utf-8-sig", newline="") as handle:
        row = next(csv.DictReader(handle))
    assert row["gwp_per_output_unit"] == "0.5"
    assert row["energy_per_output_unit"] == "" and row["water_per_output_unit"] == ""


def test_csv_only_the_uncovered_impact_is_blank(make_result, tmp_path):
    result = make_result(gwp=1.0, energy=7.0, water=0.0, not_covered=("water",))
    path = tmp_path / "results.csv"
    write_results_csv([result], path)
    with path.open(encoding="utf-8-sig", newline="") as handle:
        row = next(csv.DictReader(handle))
    assert row["energy_mj"] == "7.0" and row["water_l"] == ""


def test_csv_has_utf8_bom(tmp_path, make_result):
    path = tmp_path / "results.csv"
    write_results_csv([make_result(description="A → B")], path)
    assert path.read_bytes().startswith(codecs.BOM_UTF8)


def test_xlsx_rows(tmp_path, make_result):
    results = tiny_results(make_result)
    path = tmp_path / "results.xlsx"
    write_results_xlsx(results, path)
    ws = load_workbook(path)["Results"]
    assert ws.max_row == len(results) + 1
    assert [cell.value for cell in ws[1]] == list(RESULT_COLUMNS)
    assert ws["A1"].font.bold
    assert ws["J2"].value == approx(4.0)
    assert ws["M2"].value is None  # no per-output-unit value
    assert ws["M3"].value == approx(5.0)


def test_xlsx_blank_for_uncovered_cells(make_result, tmp_path):
    result = replace(
        make_result(
            process_id="GRID", gwp=1.3096, energy=0.0, water=0.0, unit="kWh",
            not_covered=("energy", "water"),
        ),
        per_output_unit=Impacts(0.5, 0.0, 0.0),
    )
    path = tmp_path / "results.xlsx"
    write_results_xlsx([result], path)
    ws = load_workbook(path)["Results"]
    cells = {name: ws.cell(row=2, column=i).value for i, name in enumerate(RESULT_COLUMNS, 1)}
    assert cells["gwp_kg_co2e"] == approx(1.3096)
    assert cells["energy_mj"] is None and cells["water_l"] is None
    assert cells["gwp_per_output_unit"] == approx(0.5)
    assert cells["energy_per_output_unit"] is None and cells["water_per_output_unit"] is None


def test_xlsx_text_starting_with_equals_is_not_a_formula(tmp_path, make_result):
    path = tmp_path / "results.xlsx"
    write_results_xlsx([make_result(description="=1+1")], path)
    cell = load_workbook(path)["Results"]["G2"]
    assert cell.data_type == "s" and cell.value == "=1+1"


# Dashboard ------------------------------------------------------------------------------------


def render(study, results, scores=(), interpretation=(), issues=()):
    return render_dashboard(study, results, scores, interpretation, issues)


def test_html_self_contained(tiny_study, make_result):
    html = render(tiny_study, tiny_results(make_result))
    assert html.lstrip().lower().startswith("<!doctype html>")
    assert '<meta charset="utf-8">' in html
    assert "<svg" in html
    assert "<script" not in html and "<link" not in html
    assert "http" not in html  # no external resources
    assert "Product One" in html
    assert "Tiny" in html and "1 unit" in html and "Cradle-to-Gate" in html


def test_html_escapes_text(tiny_study, make_result):
    results = [make_result(gwp=1.0, description="<b>x</b> & Co")]
    html = render(tiny_study, results, scores=[supplier_score(name="AT&S; Austria")])
    assert "AT&amp;S; Austria" in html
    assert "&lt;b&gt;x&lt;/b&gt; &amp; Co" in html
    assert "<b>x</b>" not in html


def test_top_contributor_order(tiny_study, make_result):
    html = render(tiny_study, tiny_results(make_result))
    assert html.index("Assembly") < html.index("Steel body")  # ELEC 5.0 > STEEL 4.0


def test_top_contributors_capped_at_ten(tiny_study, make_result):
    results = [
        make_result(gwp=float(i), description=f"Line number {i:02d}", line_id=i)
        for i in range(1, 13)
    ]
    html = render(tiny_study, results)
    assert "Line number 12" in html and "Line number 03" in html
    assert "Line number 02" not in html and "Line number 01" not in html


def test_stage_order_canonical_then_alphabetical(tiny_study, make_result):
    results = [
        make_result(gwp=1.0, stage="Zeta"),
        make_result(gwp=1.0, stage="Transport"),
        make_result(gwp=1.0, stage="Alpha"),
        make_result(gwp=1.0, stage="Raw Material"),
    ]
    html = render(tiny_study, results)
    positions = [html.index(name) for name in ("Raw Material", "Transport", "Alpha", "Zeta")]
    assert positions == sorted(positions)


def test_one_section_per_product_and_scenario(tiny_study, make_result):
    results = [
        make_result(gwp=1.0, scenario="Base"),
        make_result(gwp=2.0, scenario="Alt"),
        make_result(product_id="P2", product_name="Second Product", gwp=3.0, scenario="Base"),
    ]
    html = render(tiny_study, results)
    assert html.count('<section class="run">') == 3
    assert html.index("Product One") < html.index("Second Product")
    assert html.index("Base") < html.index("Alt")  # first-seen order


def test_key_totals_formatted(tiny_study, make_result):
    results = [make_result(gwp=368.465, energy=5801.8, water=184.5)]
    html = render(tiny_study, results)
    assert "368.5" in html and "5,802" in html and "184.5" in html
    assert "kg CO2e" in html and "MJ" in html


def test_zero_total_renders(tiny_study, make_result):
    html = render(tiny_study, [make_result(), make_result(line_id=2)])
    assert "0.0%" in html


@pytest.mark.parametrize("value, text", [
    (float("inf"), "inf"), (float("-inf"), "-inf"), (float("nan"), "nan"),
])
def test_non_finite_numbers_render_without_raising(tiny_study, make_result, value, text):
    results = [make_result(gwp=value, energy=value, water=value), make_result(gwp=1.0, line_id=2)]
    html = render(tiny_study, results)
    assert f">{text}<" in html


@pytest.mark.parametrize("value", [float("inf"), float("-inf"), float("nan")])
def test_non_finite_numbers_are_written_to_csv_and_xlsx(tmp_path, make_result, value):
    results = [make_result(gwp=value, energy=value, water=value)]
    write_results_csv(results, tmp_path / "results.csv")
    write_results_xlsx(results, tmp_path / "results.xlsx")
    with (tmp_path / "results.csv").open(encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.DictReader(handle))
    assert len(rows) == 1
    assert load_workbook(tmp_path / "results.xlsx")["Results"].max_row == 2


def test_empty_results_render(tiny_study):
    assert "No results" in render(tiny_study, [])


def test_dashboard_marks_partial_totals(tiny_study, make_result):
    results = [
        make_result(gwp=1.0, energy=10.0, water=2.0, description="Steel body", line_id=1),
        make_result(gwp=2.0, energy=20.0, water=3.0, description="Assembly", line_id=2),
        make_result(
            process_id="GRID", gwp=1.3096, description="Grid power", line_id=3, unit="kWh",
            not_covered=("energy", "water"),
        ),
    ]
    html = render(tiny_study, results)
    assert html.count("partial: 1 of 3 lines not covered") == 2  # energy and water


def test_dashboard_partial_only_names_the_uncovered_impact(tiny_study, make_result):
    results = [
        make_result(gwp=1.0, energy=10.0, water=2.0, line_id=1),
        make_result(gwp=1.0, energy=10.0, line_id=2, not_covered=("water",)),
    ]
    html = render(tiny_study, results)
    assert html.count("partial: 1 of 2 lines not covered") == 1  # water only


def test_dashboard_no_partial_when_covered(tiny_study, make_result):
    html = render(tiny_study, tiny_results(make_result))
    assert "partial" not in html


def test_dashboard_partial_with_uncovered_stays_self_contained(tiny_study, make_result):
    results = [make_result(gwp=1.0, not_covered=("energy", "water"))]
    html = render(tiny_study, results)
    assert "partial: 1 of 1 lines not covered" in html
    assert "<script" not in html and "<link" not in html and "http" not in html


def test_issues_shown(tiny_study, make_result):
    issues = [
        Issue("warning", "DOMINANT_LINE", "Line 2 is 65% of the total"),
        Issue("error", "UNKNOWN_PROCESS", "Line 3 uses <NOPE>"),
    ]
    html = render(tiny_study, tiny_results(make_result), issues=issues)
    assert "DOMINANT_LINE" in html and "Line 2 is 65% of the total" in html
    assert "Line 3 uses &lt;NOPE&gt;" in html


def test_supplier_table(tiny_study, make_result):
    html = render(tiny_study, tiny_results(make_result), scores=[supplier_score()])
    assert "Acme" in html and "STEEL" in html and "82.5" in html and "Low" in html


def test_interpretation_table(tiny_study, make_result):
    html = render(tiny_study, tiny_results(make_result), interpretation=[interpretation_row()])
    assert "12.3%" in html and "Medium" in html
    assert "Power is a hotspot" in html and "Buy green power" in html
    assert "GWP (kg CO2e)" in html
