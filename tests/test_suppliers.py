"""Tests for supplier scoring (ESI), checked against hand calculations."""

import pytest
from pytest import approx

from lca.models import EsiWeights, Supplier
from lca.suppliers import certification_score, risk_category, round_half_up, score_suppliers


def make_supplier(
    supplier_id: str = "S1",
    emission_factor: float = 1.0,
    renewable_pct: float = 50.0,
    certifications: tuple[str, ...] = (),
) -> Supplier:
    return Supplier(
        supplier_id, "Name", "PROC", "Material", "EU", 100.0,
        emission_factor, renewable_pct, certifications,
    )


@pytest.fixture
def three_suppliers() -> list[Supplier]:
    """Hydro, CATL and ALPLA from the worked example: min ef 0.35, max ef 70.0."""
    return [
        make_supplier("S-Hydro", 6.5, 95.0, ("ISO14001", "RE100")),
        make_supplier("S-CATL", 70.0, 30.0, ("ISO14001", "IATF16949")),
        make_supplier("S.ALPHA", 0.35, 65.0, ("ISO14001", "ISO9001")),
    ]


def test_round_half_up():
    assert round_half_up(60.25, 1) == 60.3
    assert round_half_up(0.04, 1) == 0.0


def test_round_half_up_is_not_bankers_rounding():
    assert round_half_up(0.25, 1) == 0.3  # round() gives 0.2
    assert round_half_up(2.675, 2) == 2.68  # binary float is 2.67499...; Excel shows 2.68
    assert round_half_up(2.5, 0) == 3.0  # round() gives 2


def test_round_half_up_rounds_away_from_zero():
    assert round_half_up(-60.25, 1) == -60.3
    assert round_half_up(-2.5, 0) == -3.0


def test_certification_score():
    cases = [(), ("A",), ("A", "B"), ("A", "B", "C"), ("A", " ")]
    assert [certification_score(c) for c in cases] == [0, 50, 100, 100, 50]


def test_risk_boundaries():
    assert [risk_category(x) for x in (39.9, 40, 69.9, 70)] == ["High", "Medium", "Medium", "Low"]


def test_scores_match_hand_calc(three_suppliers):
    scores = {s.supplier.supplier_id: s for s in score_suppliers(three_suppliers)}
    assert scores["S-Hydro"].esi == 95.7
    assert scores["S-Hydro"].factor_score == approx(91.1701, abs=1e-4)  # (1 - 6.15 / 69.65) * 100
    assert scores["S-Hydro"].certification_score == 100
    assert scores["S-CATL"].esi == 45.0
    assert scores["S-CATL"].risk == "Medium"
    assert scores["S.ALPHA"].esi == 82.5
    assert scores["S.ALPHA"].risk == "Low"


def test_factor_score_spans_all_suppliers_not_one_process(three_suppliers):
    scores = {s.supplier.supplier_id: s for s in score_suppliers(three_suppliers)}
    assert scores["S-CATL"].factor_score == 0.0  # highest factor of all
    assert scores["S.ALPHA"].factor_score == 100.0  # lowest factor of all


def test_order_and_supplier_preserved(three_suppliers):
    scores = score_suppliers(three_suppliers)
    assert [s.supplier for s in scores] == three_suppliers


def test_single_supplier_factor_score_is_50():
    (score,) = score_suppliers([make_supplier(renewable_pct=40.0, certifications=("ISO14001",))])
    assert score.factor_score == 50.0
    assert score.esi == 45.0  # 0.5*40 + 0.3*50 + 0.2*50


def test_equal_emission_factors_give_50():
    scores = score_suppliers([make_supplier("A", 3.0), make_supplier("B", 3.0)])
    assert [s.factor_score for s in scores] == [50.0, 50.0]


def test_custom_weights(three_suppliers):
    weights = EsiWeights(renewable=1.0, certification=0.0, emission_factor=0.0)
    scores = score_suppliers(three_suppliers, weights)
    assert [s.esi for s in scores] == [95.0, 30.0, 65.0]


def test_esi_rounds_half_up():
    # 0.5*0.5 + 0.3*0 + 0.2*50 = 10.25 -> 10.3 (banker's rounding would give 10.2)
    (score,) = score_suppliers([make_supplier(renewable_pct=0.5)])
    assert score.esi == 10.3


def test_empty_list():
    assert score_suppliers([]) == []
