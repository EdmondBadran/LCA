"""Regression tests on the shipped laptop / water bottle / car tire study.

Every expected number was worked out by hand from examples/laptop-bottle-tire/*.csv
(line impact = quantity_in x factor); none of them comes from running the code under test.
"""

from collections import Counter
from pathlib import Path

import pytest

from lca.calculator import by_stage, calculate, total
from lca.cli import main
from lca.interpretation import interpret
from lca.io import load_study
from lca.models import Study
from lca.suppliers import score_suppliers
from lca.validation import validate

EXAMPLE = Path(__file__).resolve().parent.parent / "examples" / "laptop-bottle-tire"
TOL = 1e-6

# (product_id, impact) -> hand-computed Base-scenario total (kg CO2e, MJ, L).
EXPECTED = {
    ("LAP-13-ALU", "gwp"): 368.465,
    ("LAP-13-ALU", "energy"): 5801.8,
    ("LAP-13-ALU", "water"): 184.5,
    ("PET-1.5L", "gwp"): 0.6285,
    ("PET-1.5L", "energy"): 10.632,
    ("PET-1.5L", "water"): 0.42765,
    ("TIRE-205-55R16", "gwp"): 34.395,
    ("TIRE-205-55R16", "energy"): 707.0,
    ("TIRE-205-55R16", "water"): 229.05,
}

# Laptop GWP by stage, by hand:
#   Raw Material  1.2*9.2 + 0.2*2.7 + 0.25*1.2          = 11.04 + 0.54 + 0.3 = 11.88
#   Component     0.6*80 + 0.3*17 + 12*5                 = 48 + 5.1 + 60     = 113.1
#   Manufacturing 5*0.6                                  = 3.0 (counted once)
#   Packaging     0.5*0.7                                = 0.35
#   Transport     20000*0.012 + 1.5*0.09                 = 240 + 0.135       = 240.135
LAPTOP_GWP_BY_STAGE = {
    "Raw Material": 11.88,
    "Component": 113.1,
    "Manufacturing": 3.0,
    "Packaging": 0.35,
    "Transport": 240.135,
}


@pytest.fixture(scope="module")
def study() -> Study:
    return load_study(EXAMPLE)


@pytest.fixture(scope="module")
def issues(study):
    return validate(study)


def test_example_loads(study):
    assert len(study.processes) == 26
    assert len(study.inventory) == 23
    assert len(study.suppliers) == 17
    assert len(study.notes) == 10
    assert study.product_ids() == ("LAP-13-ALU", "PET-1.5L", "TIRE-205-55R16")
    assert study.scenarios() == ("Base",)


def test_typos_fixed_in_example_data(study):
    assert "ELEC_NO_KWH" in study.processes and "ELEC_NO_KWG" not in study.processes
    assert "STEEL_WIRE_KG" in study.processes and "STEER_WIRE_KG" not in study.processes
    assert any(line.process_id == "STEEL_WIRE_KG" for line in study.inventory)
    catl = next(s for s in study.suppliers if s.supplier_id == "S-CATL")
    assert catl.certifications == ("ISO14001", "ISO45001")


@pytest.mark.parametrize(("product_id", "impact"), list(EXPECTED))
def test_totals(study, product_id, impact):
    t = total(calculate(study, product_id, "Base"))
    assert t.get(impact) == pytest.approx(EXPECTED[(product_id, impact)], abs=TOL)


def test_laptop_gwp_by_stage(study):
    stages = by_stage(calculate(study, "LAP-13-ALU", "Base"))
    assert list(stages) == list(LAPTOP_GWP_BY_STAGE)
    for stage, expected in LAPTOP_GWP_BY_STAGE.items():
        assert stages[stage].gwp == pytest.approx(expected, abs=TOL)
    assert sum(v.gwp for v in stages.values()) == pytest.approx(368.465, abs=TOL)


def test_validate_no_errors_expected_warnings(issues):
    assert [i for i in issues if i.level == "error"] == []
    warnings = [i for i in issues if i.level == "warning"]
    assert Counter(i.code for i in warnings) == {"DOMINANT_LINE": 2, "BOUNDARY_GAP": 1}

    # Laptop ocean freight: 240 of 368.465 kg CO2e = 65%.
    assert any(
        i.code == "DOMINANT_LINE" and "LAP-13-ALU" in i.message and "SHIP_TKM_OCEAN" in i.message
        for i in warnings
    )
    # Bottle truck leg: 0.45 of 0.6285 kg CO2e = 72%.
    assert any(
        i.code == "DOMINANT_LINE" and "PET-1.5L" in i.message and "TRUCK_TKM_EUO06" in i.message
        for i in warnings
    )
    # The tire's largest line (SBR, 29%) is below the 50% threshold.
    assert not any("TIRE-205-55R16" in i.message for i in warnings)


def test_hydro_esi(study):
    # 0.5*95 + 0.3*100 + 0.2*(1 - (6.5 - 0.35)/(70 - 0.35))*100 = 47.5 + 30 + 18.234 -> 95.7
    scores = {s.supplier.supplier_id: s for s in score_suppliers(study.suppliers)}
    assert scores["S-Hydro"].esi == pytest.approx(95.7, abs=TOL)
    assert scores["S-Hydro"].risk == "Low"


def test_interpretation_levels(study):
    rows = interpret(study.notes, calculate(study, scenario="Base"))

    def row(impact, product_id, process_id):
        return next(
            r for r in rows
            if (r.note.impact, r.note.product_id, r.note.process_id) == (impact, product_id, process_id)
        )

    battery = row("gwp", "LAP-13-ALU", "BATTERY_NMC_KWH")      # 48 / 368.465 = 13.0%
    aluminium = row("gwp", "LAP-13-ALU", "ALUMINIUM_PRIMARY_KG")  # 11.04 / 368.465 = 3.0%
    sbr = row("gwp", "TIRE-205-55R16", "SBR_KG")               # 9.84 / 34.395 = 28.6%

    assert battery.share == pytest.approx(48 / 368.465, abs=TOL)
    assert battery.data_quality == "Medium"
    assert aluminium.share == pytest.approx(11.04 / 368.465, abs=TOL)
    assert aluminium.data_quality == "Low"
    assert sbr.share == pytest.approx(9.84 / 34.395, abs=TOL)
    assert sbr.data_quality == "High"


def test_cli_validate_on_example(capsys):
    assert main(["validate", str(EXAMPLE)]) == 0
    assert "0 errors, 3 warnings" in capsys.readouterr().out


def test_cli_run_on_example(tmp_path, capsys):
    out = tmp_path / "out"
    assert main(["run", str(EXAMPLE), "--out", str(out)]) == 0
    assert {p.name for p in out.iterdir()} == {"dashboard.html", "results.csv", "results.xlsx"}
    assert "Laptop" in (out / "dashboard.html").read_text(encoding="utf-8")
    assert "GWP 368.465 kg CO2e" in capsys.readouterr().out
