from conftest import ROOT
from lca.suppliers import risk, round_half_up, score_suppliers


def test_hydro_by_hand():
    scores = {s.name: s for s in score_suppliers(ROOT / "studies" / "original" / "suppliers.csv")}
    # 0.5 x 95 + 0.3 x 100 + 0.2 x 100 x (70 - 6.5) / (70 - 0.35) = 95.73
    assert scores["Hydro Aluminium ASA"].score == 95.7
    assert scores["CATL"].score == 45  # 0.5 x 30 + 0.3 x 100 + 0
    assert scores["CATL"].risk == "Medium"


def test_risk_limits():
    assert [risk(score) for score in (39.9, 40, 69.9, 70)] == ["High", "Medium", "Medium", "Low"]


def test_rounds_like_excel():
    assert round_half_up(60.25) == 60.3
