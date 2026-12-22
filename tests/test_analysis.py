"""Tests for the analysis shared by the command line and the web app."""

import io
from dataclasses import replace
from pathlib import Path

import pytest
from openpyxl import load_workbook

from lca.analysis import analyze, report_files
from lca.calculator import total
from lca.errors import DataError
from lca.io import load_study
from lca.models import InterpretationNote

EXAMPLE = Path(__file__).resolve().parent.parent / "examples" / "laptop-bottle-tire"


def test_analyze_example_totals():
    analysis = analyze(load_study(EXAMPLE), "LAP-13-ALU", "Base")
    assert not analysis.has_errors
    assert total(analysis.results).gwp == pytest.approx(368.465)
    assert analysis.interpretation
    assert {row.note.product_id for row in analysis.interpretation} == {"LAP-13-ALU"}
    assert len(analysis.supplier_scores) == len(analysis.study.suppliers)


def test_analyze_with_errors(tiny_study):
    first = replace(tiny_study.inventory[0], process_id="NOPE")
    study = replace(tiny_study, inventory=(first, *tiny_study.inventory[1:]))
    analysis = analyze(study)
    assert analysis.has_errors
    assert "UNKNOWN_PROCESS" in [issue.code for issue in analysis.issues]
    assert analysis.results == () and analysis.interpretation == ()
    assert analysis.supplier_scores == ()  # the tiny study has no suppliers


def test_analyze_with_errors_still_scores_suppliers():
    study = load_study(EXAMPLE)
    first = replace(study.inventory[0], process_id="NOPE")
    analysis = analyze(replace(study, inventory=(first, *study.inventory[1:])))
    assert analysis.has_errors and analysis.results == ()
    assert len(analysis.supplier_scores) == len(study.suppliers) > 0


def test_analyze_unknown_product_and_scenario(tiny_study):
    with pytest.raises(DataError, match="unknown product"):
        analyze(tiny_study, "ZZZ")
    with pytest.raises(DataError, match="unknown scenario"):
        analyze(tiny_study, scenario="Nope")


def test_analyze_default_scenario_is_first_in_results(tiny_study):
    p2_alt = replace(tiny_study.inventory[2], product_id="P2", product_name="Product Two")
    note = InterpretationNote("gwp", "P2", "STEEL", "Raw Material", "insight", "advice")
    study = replace(tiny_study, inventory=(*tiny_study.inventory, p2_alt), notes=(note,))

    assert [row.share for row in analyze(study, "P2").interpretation] == [1.0]  # Alt, not Base
    assert [row.share for row in analyze(study).interpretation] == [0.0]  # P2 has no Base lines


def test_analyze_interpretation_uses_only_one_scenario(tiny_study):
    note = InterpretationNote("gwp", "P1", "ELEC", "Manufacturing", "insight", "advice")
    study = replace(tiny_study, notes=(note,))
    (row,) = analyze(study).interpretation  # no scenario given: Base only
    assert row.share == pytest.approx(5 / 9)  # counting Alt as well would give 5 / 11


def test_report_files(tiny_study):
    files = report_files(analyze(tiny_study))
    assert set(files) == {"dashboard.html", "results.csv", "results.xlsx"}
    assert "Product One" in files["dashboard.html"].decode("utf-8")
    assert files["results.csv"].startswith(b"\xef\xbb\xbf")
    workbook = load_workbook(io.BytesIO(files["results.xlsx"]))
    assert "Results" in workbook.sheetnames
