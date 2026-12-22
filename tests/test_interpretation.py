"""Tests for contribution shares and data-quality flags."""

from pytest import approx

from lca.interpretation import data_quality, interpret
from lca.models import InterpretationNote


def note(impact: str, product_id: str, process_id: str) -> InterpretationNote:
    return InterpretationNote(impact, product_id, process_id, "Stage (Product)", "insight", "advice")


def test_data_quality_boundaries():
    assert [data_quality(x) for x in (0.1500001, 0.15, 0.05, 0.0499)] == [
        "High",
        "Medium",
        "Medium",
        "Low",
    ]


def test_share_scoped_to_product(make_result):
    results = [
        make_result(product_id="P1", process_id="STEEL", gwp=4.0),
        make_result(product_id="P1", process_id="ELEC", gwp=5.0, line_id=2),
        make_result(product_id="P2", process_id="ELEC", gwp=100.0),
    ]
    rows = interpret([note("gwp", "P1", "ELEC")], results)
    assert rows[0].share == approx(5 / 9)  # P2 is not mixed in
    assert rows[0].data_quality == "High"


def test_other_impact_columns(make_result):
    results = [
        make_result(process_id="STEEL", gwp=9.0, energy=30.0, water=1.0),
        make_result(process_id="ELEC", gwp=1.0, energy=10.0, water=3.0, line_id=2),
    ]
    notes = [note("energy", "P1", "ELEC"), note("water", "P1", "ELEC")]
    rows = interpret(notes, results)
    assert rows[0].share == approx(10 / 40)
    assert rows[1].share == approx(3 / 4)


def test_zero_total_and_missing_product(make_result):
    results = [make_result(process_id="STEEL", gwp=0.0)]
    rows = interpret([note("gwp", "P1", "STEEL"), note("gwp", "NOPE", "STEEL")], results)
    assert [r.share for r in rows] == [0.0, 0.0]
    assert [r.data_quality for r in rows] == ["Low", "Low"]


def test_same_process_two_lines_summed(make_result):
    results = [
        make_result(process_id="ELEC", gwp=2.0, line_id=1),
        make_result(process_id="STEEL", gwp=6.0, line_id=2),
        make_result(process_id="ELEC", gwp=2.0, line_id=3),
    ]
    rows = interpret([note("gwp", "P1", "ELEC")], results)
    assert rows[0].share == approx(0.4)


def test_note_order_preserved_and_note_kept(make_result):
    results = [make_result(process_id="STEEL", gwp=1.0), make_result(process_id="ELEC", gwp=1.0)]
    notes = [note("gwp", "P1", "ELEC"), note("gwp", "P1", "STEEL")]
    rows = interpret(notes, results)
    assert [r.note for r in rows] == notes


def test_no_notes_gives_no_rows(make_result):
    assert interpret([], [make_result(gwp=1.0)]) == []
