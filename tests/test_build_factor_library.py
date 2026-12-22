"""Tests of scripts/build_factor_library.py on small synthetic sources.

The synthetic workbooks and CSV files copy the layout of the real downloads (header rows, front
page, table blocks). The one test that needs the real downloads is skipped unless the environment
variable LCA_FACTOR_SOURCES points at the folder that holds them.
"""

import csv
import importlib.util
import math
import os
from collections import Counter
from pathlib import Path

import openpyxl
import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "build_factor_library.py"
DATA = ROOT / "src" / "lca" / "data" / "factors"


@pytest.fixture(scope="module")
def build():
    spec = importlib.util.spec_from_file_location("build_factor_library", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# --------------------------------------------------------------------------- DEFRA


DEFRA_HEADER = (
    "ID", "Scope", "Level 1", "Level 2", "Level 3", "Level 4", "Column Text", "UOM",
    "GHG/Unit", "GHG Conversion Factor 2026",
)


def drow(id_, level1, level2, level3, level4, text, uom, value, ghg="kg CO2e"):
    return (id_, "Scope 3", level1, level2, level3, level4, text, uom, ghg, value)


def make_defra(path, rows, *, year=2026, version=1.2, header=DEFRA_HEADER, with_year=True):
    wb = openpyxl.Workbook()
    front = wb.active
    front.title = "Front page"
    front["A1"] = "UK Government GHG Conversion Factors for Company Reporting"
    front["B4"] = "Next publication date: "
    front["C4"] = "June 2027"
    front["B5"] = "Version:"
    front["C5"] = version
    if with_year:
        front["D5"] = "Year:"
        front["E5"] = year
    sheet = wb.create_sheet("Factors by Category")
    sheet["A1"] = "UK Government GHG Conversion Factors for Company Reporting"
    sheet["A2"] = "Factors by Category"
    sheet["C5"] = "Category"
    for col, text in enumerate(header, start=1):
        sheet.cell(row=6, column=col, value=text)
    for r, row in enumerate(rows, start=7):
        for col, value in enumerate(row, start=1):
            sheet.cell(row=r, column=col, value=value)
    end = 7 + len(rows) + 1
    sheet.cell(row=end, column=2, value="END")
    wb.save(path)
    return path


PP = drow("19_505_5144_15_1", "Material use", "Plastic", "Plastics: PP (incl. forming)", None,
          "Primary material production", "tonnes", 2575.25292)


def test_defra_keeps_total_rows_only(build, tmp_path):
    rows = [
        drow("1_100_1000_15_1", "Fuels", "Gaseous fuels", "Butane", None, None, "tonnes", 3033.38),
        drow("1_100_1000_15_2", "Fuels", "Gaseous fuels", "Butane", None, None, "tonnes", 3029.26,
             ghg="kg CO2e of CO2 per unit"),
        drow("1_100_1000_15_3", "Fuels", "Gaseous fuels", "Butane", None, None, "tonnes", 2.52,
             ghg="kg CO2e of CH4 per unit"),
        drow("1_100_1000_15_4", "Fuels", "Gaseous fuels", "Butane", None, None, "tonnes", 1.6,
             ghg="kg CO2e of N2O per unit"),
        drow("1_100_1000_7_1", "Fuels", "Gaseous fuels", "Butane", None, None, "kWh (Net CV)",
             0.24107),
        drow("1_100_1000_7_5", "Fuels", "Gaseous fuels", "Butane", None, None, "kWh (Net CV)",
             12.5, ghg="kWh (Net CV)"),
    ]
    skipped = Counter()
    out = build.defra_rows(make_defra(tmp_path / "d.xlsx", rows), skipped)
    assert [r["factor_id"] for r in out] == [
        "DEFRA2026-1_100_1000_15_1", "DEFRA2026-1_100_1000_7_1",
    ]
    assert sum(skipped.values()) == 4


def test_defra_row_fields_and_tonnes_to_kg(build, tmp_path):
    (row,) = build.defra_rows(make_defra(tmp_path / "d.xlsx", [PP]))
    assert row["factor_id"] == "DEFRA2026-19_505_5144_15_1"
    assert row["gwp_kg_co2e"] == "2.57525292"
    assert row["unit"] == "kg"
    assert "divided by 1000" in row["notes"]
    assert row["source"] == "DESNZ"
    assert row["category"] == "Material use"
    assert row["name"] == "Plastic / Plastics: PP (incl. forming) / Primary material production"
    assert row["region"] == "UK"
    assert row["year"] == "2026"
    assert row["licence"] == "OGL-UK-3.0"
    assert row["source_ref"] == "ID 19_505_5144_15_1"
    assert row["dataset"] == (
        "UK Government GHG Conversion Factors for Company Reporting 2026, flat file v1.2"
    )
    assert row["url"].startswith("https://www.gov.uk/")
    assert row["energy_mj"] == "" and row["water_l"] == ""
    assert len(row["notes"]) < 160


def test_defra_unit_spellings(build, tmp_path):
    rows = [
        drow("A_1", "Fuels", "Liquid", "Diesel", None, None, "litres", 2.66155),
        drow("B_1", "Water supply", "Water supply", None, None, None, "cubic metres", 0.1913),
        drow("C_1", "Freighting goods", "Rail", "Freight train", None, None, "tonne.km", 0.02583),
        drow("D_1", "Fuels", "Gaseous", "Butane", None, None, "kWh (Net CV)", 0.24107),
        drow("E_1", "Fuels", "Gaseous", "Butane", None, None, "kWh (Gross CV)", 0.22),
        drow("F_1", "Bioenergy", "Biofuel", "Bioethanol", None, None, "GJ", 3.5),
        drow("G_1", "Bioenergy", "Biofuel", "Bioethanol", None, None, "kg", 1.0),
        drow("H_1", "UK electricity", "Electricity generated", "Electricity: UK", None, None,
             "kWh", 0.13096),
    ]
    out = {r["factor_id"]: r for r in build.defra_rows(make_defra(tmp_path / "d.xlsx", rows))}
    assert {k.split("-")[1]: v["unit"] for k, v in out.items()} == {
        "A_1": "L", "B_1": "m3", "C_1": "tonne-km", "D_1": "kWh (net CV)",
        "E_1": "kWh (gross CV)", "F_1": "GJ", "G_1": "kg", "H_1": "kWh",
    }
    assert out["DEFRA2026-A_1"]["gwp_kg_co2e"] == "2.66155"


def test_defra_skips_blank_values_and_vehicle_km(build, tmp_path):
    rows = [
        drow("A_1", "Fuels", "Liquid", "Diesel", None, None, "litres", None),
        drow("B_1", "Freighting goods", "HGV", "Rigid", None, None, "km", 0.5),
        drow("C_1", "Freighting goods", "HGV", "Rigid", None, None, "miles", 0.8),
        drow("D_1", "Water supply", "Water supply", None, None, None, "million litres", 191.3),
        drow("E_1", "Water supply", "Water supply", None, None, None, "cubic metres", 0.1913),
    ]
    skipped = Counter()
    out = build.defra_rows(make_defra(tmp_path / "d.xlsx", rows), skipped)
    assert [r["factor_id"] for r in out] == ["DEFRA2026-E_1"]
    assert sum(skipped.values()) == 4


def test_defra_unknown_unit_is_refused(build, tmp_path):
    rows = [drow("A_1", "Fuels", "Liquid", "Crude", None, None, "barrels", 400.0)]
    with pytest.raises(build.BuildError, match="unknown unit 'barrels' in A_1"):
        build.defra_rows(make_defra(tmp_path / "d.xlsx", rows))


def test_defra_unknown_unit_in_excluded_category_is_ignored(build, tmp_path):
    rows = [drow("A_1", "Business travel- air", "Flights", "Domestic", None, None, "barrels", 1.0)]
    assert build.defra_rows(make_defra(tmp_path / "d.xlsx", rows)) == []


def test_defra_excluded_category_dropped(build, tmp_path):
    rows = [
        drow("A_1", "Business travel- air", "Flights", "Domestic", None, None, "km", 0.2),
        drow("B_1", "Refrigerant & other", "Kyoto", "R-134a", None, None, "kg", 1430.0),
        drow("C_1", "Outside of scopes", "Biofuel", "Bioethanol", None, None, "litres", 1.5),
        drow("D_1", "Passenger vehicles", "Cars", "Small", None, None, "tonnes", 1.5),
        PP,
    ]
    out = build.defra_rows(make_defra(tmp_path / "d.xlsx", rows))
    assert [r["category"] for r in out] == ["Material use"]


def test_defra_year_mismatch_refused(build, tmp_path):
    header = DEFRA_HEADER[:-1] + ("GHG Conversion Factor 2025",)
    with pytest.raises(build.BuildError, match="2025"):
        build.defra_rows(make_defra(tmp_path / "d.xlsx", [PP], header=header))


def test_defra_header_drift_refused(build, tmp_path):
    header = DEFRA_HEADER[:7] + ("Unit of measure",) + DEFRA_HEADER[8:]
    with pytest.raises(build.BuildError, match="header"):
        build.defra_rows(make_defra(tmp_path / "d.xlsx", [PP], header=header))


def test_defra_front_page_without_year_refused(build, tmp_path):
    with pytest.raises(build.BuildError, match="Year"):
        build.defra_rows(make_defra(tmp_path / "d.xlsx", [PP], with_year=False))


def test_defra_name_skips_uom_and_repeats(build, tmp_path):
    rows = [
        drow("A_1", "Water supply", "Water supply", "Water supply", None, None, "cubic metres",
             0.1913),
        drow("B_1", "UK electricity", "Electricity generated", "Electricity: UK", "kWh", None,
             "kWh", 0.13096),
        drow("C_1", "Freighting goods", "Cargo ship", "Products tanker ", " All dwt", None,
             "tonne.km", 0.01),
    ]
    out = {r["factor_id"]: r for r in build.defra_rows(make_defra(tmp_path / "d.xlsx", rows))}
    assert out["DEFRA2026-A_1"]["name"] == "Water supply"
    assert out["DEFRA2026-B_1"]["name"] == "Electricity generated / Electricity: UK"
    assert out["DEFRA2026-C_1"]["name"] == "Cargo ship / Products tanker / All dwt"


def test_defra_notes_carry_scope_caveats(build, tmp_path):
    rows = [
        drow("A_1", "WTT- fuels", "Liquid fuels", "Diesel", None, None, "litres", 0.62409),
        drow("B_1", "Fuels", "Liquid fuels", "Diesel", None, None, "litres", 2.66155),
        drow("C_1", "Bioenergy", "Biofuel", "Bioethanol", None, None, "tonnes", 10.0),
        drow("D_1", "Freighting goods", "Rail", "Freight train", None, None, "tonne.km", 0.02583),
        drow("E_1", "Water supply", "Water supply", None, None, None, "cubic metres", 0.1913),
    ]
    out = {r["factor_id"].split("-")[1]: r["notes"]
           for r in build.defra_rows(make_defra(tmp_path / "d.xlsx", rows))}
    assert "well-to-tank only; add the matching combustion factor" in out["A_1"]
    assert "combustion/tank-to-wheel only; add the matching WTT factor" in out["B_1"]
    assert "excludes biogenic CO2 (reported outside of scopes)" in out["C_1"]
    assert "combustion/tank-to-wheel only" in out["C_1"] and "divided by 1000" in out["C_1"]
    assert "combustion/tank-to-wheel only" in out["D_1"]
    assert out["E_1"] == "UK factor set"
    assert all(len(n) < 160 for n in out.values())


def test_defra_duplicate_id_refused(build, tmp_path):
    rows = [PP, PP]
    with pytest.raises(build.BuildError, match="duplicate"):
        build.defra_rows(make_defra(tmp_path / "d.xlsx", rows))


def test_defra_non_numeric_factor_refused(build, tmp_path):
    rows = [drow("A_1", "Fuels", "Liquid", "Diesel", None, None, "litres", "n/a")]
    with pytest.raises(build.BuildError, match="not a number"):
        build.defra_rows(make_defra(tmp_path / "d.xlsx", rows))


# --------------------------------------------------------------------------- EPA


def _put(ws, row, cells):
    for col, value in cells.items():
        ws.cell(row=row, column=col + 1, value=value)


def make_epa(
    path, *, gwp=(10, 100), with_gwp=True, t6_units=("(lb CO2 / MWh)", "(lb CH4 / MWh)",
                                                      "(lb N2O / MWh)"),
    t8=None, t9_header=None, t9=None,
):
    """Write a workbook with the Hub's layout. Column numbers below are 0-based like the file."""
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Emission Factors Hub"
    _put(ws, 2, {1: "Emission Factors for Greenhouse Gas Inventories"})
    _put(ws, 3, {5: "Last Modified: January 15, 2025"})
    if with_gwp:
        _put(ws, 7, {2: "Gas", 3: "100-Year GWP"})
        _put(ws, 8, {2: "CH4", 3: gwp[0]})
        _put(ws, 9, {2: "N2O", 3: gwp[1]})
        _put(ws, 10, {2: "Source: Intergovernmental Panel on Climate Change (IPCC), \n"
                         "Fifth Assessment Report (AR5), 2013. "})
    _put(ws, 12, {1: "Table 1", 2: "   Stationary Combustion"})
    _put(ws, 13, {2: "Fuel Type", 3: "Heat Content (HHV)"})
    _put(ws, 14, {2: "Anthracite", 3: 25.09})
    # Table 6
    _put(ws, 20, {1: "Table 6", 2: "   Electricity"})
    _put(ws, 22, {4: "Total Output Emission Factors", 7: "Non-Baseload Emission Factors"})
    _put(ws, 23, {2: "eGRID Subregion Acronym", 3: "eGRID Subregion Name", 4: "CO2 Factor",
                  5: "CH4 Factor", 6: "N2O Factor", 7: "CO2 Factor", 8: "CH4 Factor",
                  9: "N2O Factor", 10: "Grid Gross Loss (%)"})
    _put(ws, 24, {4: t6_units[0], 5: t6_units[1], 6: t6_units[2], 7: "(lb CO2 / MWh)",
                  8: "(lb CH4 / MWh)", 9: "(lb N2O / MWh)"})
    _put(ws, 25, {2: "TEST", 3: "Test Grid", 4: 1000, 5: 1, 6: 1, 7: 5000, 8: 5, 9: 5, 10: 0.04})
    _put(ws, 26, {2: "US Average", 3: "US Average", 4: 771.523, 5: 0.057, 6: 0.008, 7: 1393.7,
                  8: 0.104, 9: 0.015, 10: 0.042})
    _put(ws, 27, {2: "Source: EPA eGRID2023, January 2025 (Summary Tables)"})
    _put(ws, 28, {2: "Notes:"})
    # Table 7 sits between 6 and 8, as in the file
    _put(ws, 32, {1: "Table 7", 2: "Steam and Heat"})
    _put(ws, 34, {3: "CO2 Factor \n(kg CO2 / mmBtu)"})
    _put(ws, 35, {2: "Steam and Heat", 3: 66.33})
    # Table 8
    t8 = t8 if t8 is not None else [
        ("Medium- and Heavy-Duty Truck", 1.298, 0.0115, 0.0376, "vehicle-mile"),
        ("Medium- and Heavy-Duty TruckC", 0.186, 0.0016, 0.0054, "short ton-mile"),
        ("Rail", 0.021, 0.0016, 0.0005, "short ton-mile"),
    ]
    _put(ws, 40, {1: "Table 8", 2: "   Scope 3 Category 4"})
    _put(ws, 41, {2: "These factors are intended for use in the distance-based method."})
    _put(ws, 42, {2: "Vehicle Type", 3: "CO2 Factor \n(kg CO2 / unit)",
                  4: "CH4 Factor \n(g CH4 / unit)", 5: "N2O Factor \n(g N2O / unit)",
                  6: "Units"})
    row = 43
    for entry in t8:
        _put(ws, row, dict(enumerate(entry, start=2)))
        row += 1
    _put(ws, row, {2: "Source: \nEPA (2024) Inventory"})
    # Table 9
    t9_header = t9_header or [
        "RecycledA", "LandfilledB", "CombustedC", "CompostedD",
        "Anaerobically Digested (Dry Digestate with Curing)",
        "Anaerobically Digested (Wet  Digestate with Curing)",
    ]
    t9 = t9 if t9 is not None else [
        ("HDPE", 0.21, 0.02, 2.8, "NA", "NA", "NA"),
        ("LDPE", "NA", 0.02, 2.8, "NA", "NA", "NA"),
        ("Food Waste (non-meat)", "NA", 0.67, 0.05, 0.11, 0.14, 0.11),
    ]
    _put(ws, 60, {1: "Table 9", 2: "Scope 3 Category 5: Waste Generated in Operations"})
    _put(ws, 62, {3: "Metric Tons CO2e / Short Ton Material"})
    _put(ws, 63, dict(enumerate(["Material", *t9_header], start=2)))
    row = 64
    for entry in t9:
        _put(ws, row, dict(enumerate(entry, start=2)))
        row += 1
    _put(ws, row, {2: "Source: "})
    # Table 10 must not be read as part of table 9
    _put(ws, row + 3, {1: "Table 10", 2: "Scope 3 Category 6: Business Travel"})
    _put(ws, row + 5, {2: "Vehicle Type", 3: "CO2 Factor \n(kg CO2 / unit)", 6: "Units"})
    _put(ws, row + 6, {2: "Passenger Car A", 3: 0.297, 4: 0.0059, 5: 0.0053,
                       6: "vehicle-mile"})
    wb.save(path)
    return path


def by_id(rows):
    return {r["factor_id"]: r for r in rows}


def test_epa_reads_gwp_from_file(build, tmp_path):
    rows = by_id(build.epa_rows(make_epa(tmp_path / "e.xlsx", gwp=(10, 100))))
    # (1000 + 10 x 1 + 100 x 1) lb/MWh x 0.45359237 / 1000 = 0.5034875307 kg CO2e/kWh
    test_row = rows["EPA2025-T6-TEST"]
    assert math.isclose(float(test_row["gwp_kg_co2e"]), 0.5034875307, rel_tol=1e-9)
    assert test_row["unit"] == "kWh"
    assert test_row["region"] == "US-eGRID-TEST"
    # US Average, with the file's GWPs 10 and 100:
    # (771.523 + 10 x 0.057 + 100 x 0.008) = 772.893 lb/MWh x 0.45359237 / 1000 = 0.35057836763
    us = rows["EPA2025-T6-US_AVERAGE"]
    assert math.isclose(float(us["gwp_kg_co2e"]), 0.35057836763, rel_tol=1e-9)
    assert us["region"] == "US"


def test_epa_row_fields(build, tmp_path):
    rows = by_id(build.epa_rows(make_epa(tmp_path / "e.xlsx")))
    row = rows["EPA2025-T6-TEST"]
    assert row["source"] == "US EPA"
    assert row["year"] == "2025"
    assert row["licence"] == "US-Gov-Public-Domain"
    assert row["category"] == "Electricity (eGRID)"
    assert row["dataset"] == "US EPA GHG Emission Factors Hub (Last Modified: January 15, 2025)"
    assert row["source_ref"] == "Table 6, TEST"
    assert row["url"] == "https://www.epa.gov/climateleadership/ghg-emission-factors-hub"
    assert row["energy_mj"] == "" and row["water_l"] == ""
    assert "eGRID2023" in row["notes"] and "AR5" in row["notes"] and len(row["notes"]) < 160


def test_epa_uses_total_output_not_non_baseload(build, tmp_path):
    rows = by_id(build.epa_rows(make_epa(tmp_path / "e.xlsx", gwp=(0, 0))))
    # gas weights 0: only CO2 counts. Total output 1000 lb/MWh, non-baseload 5000.
    assert math.isclose(float(rows["EPA2025-T6-TEST"]["gwp_kg_co2e"]), 0.45359237, rel_tol=1e-9)


def test_epa_missing_gwp_block_refused(build, tmp_path):
    with pytest.raises(build.BuildError, match="GWP"):
        build.epa_rows(make_epa(tmp_path / "e.xlsx", with_gwp=False))


def test_epa_unit_header_drift_refused(build, tmp_path):
    units = ("(kg CO2 / MWh)", "(lb CH4 / MWh)", "(lb N2O / MWh)")
    with pytest.raises(build.BuildError, match="kg CO2 / MWh"):
        build.epa_rows(make_epa(tmp_path / "e.xlsx", t6_units=units))


def test_epa_table9_na_skipped_and_converted(build, tmp_path):
    skipped = Counter()
    rows = by_id(build.epa_rows(make_epa(tmp_path / "e.xlsx"), skipped))
    # 2.8 metric t CO2e per short ton x 1000 / 907.18474 = 3.08647167058829 kg CO2e per kg
    hdpe = rows["EPA2025-T9-HDPE-COMBUSTED"]
    assert math.isclose(float(hdpe["gwp_kg_co2e"]), 3.08647167058829, rel_tol=1e-9)
    assert hdpe["unit"] == "kg"
    assert hdpe["name"] == "Waste, HDPE, Combusted"
    assert hdpe["source_ref"] == "Table 9, HDPE, Combusted"
    assert "EPA2025-T9-LDPE-RECYCLED" not in rows  # NA
    assert "EPA2025-T9-HDPE-COMPOSTED" not in rows  # NA
    # HDPE has 3 numbers, LDPE 2, Food Waste (non-meat) 5: 10 rows; the other 8 of 18 cells are NA
    t9 = [r for r in rows if r.startswith("EPA2025-T9-")]
    assert len(t9) == 3 + 2 + 5
    wet_id = "EPA2025-T9-FOOD_WASTE_NON_MEAT-ANAEROBICALLY_DIGESTED_WET_DIGESTATE_WITH_CURING"
    assert rows[wet_id]["name"] == (
        "Waste, Food Waste (non-meat), Anaerobically Digested (Wet Digestate with Curing)"
    )
    assert skipped["NA cell (Table 9)"] == 3 * 6 - 10


def test_epa_table9_non_number_refused(build, tmp_path):
    t9 = [("HDPE", 0.21, "n/a", 2.8, "NA", "NA", "NA")]
    with pytest.raises(build.BuildError, match="Table 9"):
        build.epa_rows(make_epa(tmp_path / "e.xlsx", t9=t9))


def test_epa_table9_unknown_method_refused(build, tmp_path):
    header = ["RecycledA", "LandfilledB", "CombustedC", "Pyrolysed",
              "Anaerobically Digested (Dry Digestate with Curing)",
              "Anaerobically Digested (Wet  Digestate with Curing)"]
    with pytest.raises(build.BuildError, match="Pyrolysed"):
        build.epa_rows(make_epa(tmp_path / "e.xlsx", t9_header=header))


def test_epa_table8_only_ton_mile(build, tmp_path):
    rows = by_id(build.epa_rows(make_epa(tmp_path / "e.xlsx", gwp=(28, 265))))
    assert "EPA2025-T8-MEDIUM_AND_HEAVY_DUTY_TRUCK" in rows  # the short ton-mile row, name cleaned
    assert len([r for r in rows if r.startswith("EPA2025-T8-")]) == 2  # vehicle-mile row absent
    # Rail: (0.021 + 28 x 0.0016/1000 + 265 x 0.0005/1000) = 0.0211773 per short ton-mile;
    # divided by (0.90718474 x 1.609344 = 1.45997231821056) = 0.0145052750219 per tonne-km
    rail = rows["EPA2025-T8-RAIL"]
    assert math.isclose(float(rail["gwp_kg_co2e"]), 0.0145052750219, rel_tol=1e-9)
    assert rail["unit"] == "tonne-km"
    assert rail["name"] == "Freight transport, Rail"
    truck = rows["EPA2025-T8-MEDIUM_AND_HEAVY_DUTY_TRUCK"]
    assert truck["name"] == "Freight transport, Medium- and Heavy-Duty Truck"


def test_epa_table8_unknown_name_refused(build, tmp_path):
    t8 = [("Hovercraft", 0.1, 0.001, 0.001, "short ton-mile")]
    with pytest.raises(build.BuildError, match="Hovercraft"):
        build.epa_rows(make_epa(tmp_path / "e.xlsx", t8=t8))


def test_epa_table8_unknown_units_refused(build, tmp_path):
    t8 = [("Rail", 0.021, 0.0016, 0.0005, "passenger-mile")]
    with pytest.raises(build.BuildError, match="passenger-mile"):
        build.epa_rows(make_epa(tmp_path / "e.xlsx", t8=t8))


def test_epa_year_comes_from_last_modified(build, tmp_path):
    path = make_epa(tmp_path / "e.xlsx")
    wb = openpyxl.load_workbook(path)
    wb.active["F3"] = "Last Modified: March 3, 2026"
    wb.save(path)
    rows = build.epa_rows(path)
    assert {r["year"] for r in rows} == {"2026"}
    assert all(r["factor_id"].startswith("EPA2026-") for r in rows)


# --------------------------------------------------------------------------- Ember


EMBER_HEADER = [
    "Area", "ISO 3 code", "Year", "Area type", "Electricity source", "Is aggregated source",
    "Generation (TWh)", "Generation YoY change (TWh)", "Generation YoY change (%)",
    "Share of generation (%)", "Share of generation YoY change (% points)", "Capacity (GW)",
    "Emissions (MtCO2e)", "Emissions YoY change (MtCO2e)", "Emissions YoY change (%)",
    "Share of emissions (%)", "Emissions intensity (gCO2e/kWh)", "Continent", "Ember region",
    "EU member", "OECD member", "G20 member", "G7 member", "ASEAN member",
]


def erow(area, iso, year, intensity, source="Total generation", area_type="Region"):
    cells = dict.fromkeys(EMBER_HEADER, "")
    cells.update({
        "Area": area, "ISO 3 code": iso, "Year": year, "Area type": area_type,
        "Electricity source": source, "Emissions intensity (gCO2e/kWh)": intensity,
    })
    return cells


def make_ember(path, rows, header=EMBER_HEADER):
    with open(path, "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=header, lineterminator="\n", extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)
    return path


def test_ember_latest_year_per_area(build, tmp_path):
    rows = [
        erow("World", "", 2024, "472.41"), erow("World", "", 2025, "458.957"),
        erow("Norway", "NOR", 2024, "29.65", area_type="Country or economy"),
    ]
    out = by_id(build.ember_rows(make_ember(tmp_path / "m.csv", rows)))
    assert sorted(out) == ["EMBER2024-NOR", "EMBER2025-WORLD"]
    world = out["EMBER2025-WORLD"]
    assert world["gwp_kg_co2e"] == "0.458957"
    assert world["unit"] == "kWh"
    assert world["year"] == "2025"
    assert world["region"] == "World"
    assert world["name"] == "Electricity, generation mix, World"
    assert world["category"] == "Electricity (generation mix)"
    assert world["licence"] == "CC-BY-4.0"
    assert world["source"] == "Ember"
    assert world["source_ref"] == "Area=World, Year=2025"
    assert world["url"] == "https://ember-energy.org/data/yearly-electricity-data/"
    assert "divided by 1000" in world["notes"] and "Region" in world["notes"]
    assert out["EMBER2024-NOR"]["region"] == "NOR"
    assert out["EMBER2024-NOR"]["gwp_kg_co2e"] == "0.02965"


def test_ember_max_year(build, tmp_path):
    rows = [erow("World", "", 2024, "472.41"), erow("World", "", 2025, "458.957")]
    out = by_id(build.ember_rows(make_ember(tmp_path / "m.csv", rows), max_year=2024))
    assert list(out) == ["EMBER2024-WORLD"]
    assert out["EMBER2024-WORLD"]["gwp_kg_co2e"] == "0.47241"


def test_ember_ignores_other_sources_and_blank_intensity(build, tmp_path):
    rows = [
        erow("World", "", 2025, "458.957"),
        erow("World", "", 2025, "900.0", source="Coal"),
        erow("World", "", 2026, "999.0", source="Coal"),
        erow("Chile", "CHL", 2025, "", source="Total generation", area_type="Country or economy"),
        erow("Chile", "CHL", 2024, "250.5", source="Total generation",
             area_type="Country or economy"),
    ]
    out = by_id(build.ember_rows(make_ember(tmp_path / "m.csv", rows)))
    assert sorted(out) == ["EMBER2024-CHL", "EMBER2025-WORLD"]


def test_ember_id_uses_slug_without_iso_code(build, tmp_path):
    rows = [erow("Latin America and Caribbean", "", 2025, "200")]
    out = build.ember_rows(make_ember(tmp_path / "m.csv", rows))
    assert out[0]["factor_id"] == "EMBER2025-LATIN_AMERICA_AND_CARIBBEAN"


def test_ember_rows_sorted_by_area(build, tmp_path):
    rows = [erow("Zambia", "ZMB", 2025, "1"), erow("Albania", "ALB", 2025, "2"),
            erow("Europe", "", 2025, "3")]
    out = build.ember_rows(make_ember(tmp_path / "m.csv", rows))
    assert [r["factor_id"] for r in out] == ["EMBER2025-ALB", "EMBER2025-EUROPE", "EMBER2025-ZMB"]


def test_ember_header_drift_refused(build, tmp_path):
    header = [h for h in EMBER_HEADER if h != "Emissions intensity (gCO2e/kWh)"]
    with pytest.raises(build.BuildError, match="Emissions intensity"):
        build.ember_rows(make_ember(tmp_path / "m.csv", [erow("World", "", 2025, "1")], header))


def test_ember_non_numeric_intensity_refused(build, tmp_path):
    with pytest.raises(build.BuildError, match="intensity"):
        build.ember_rows(make_ember(tmp_path / "m.csv", [erow("World", "", 2025, "n/a")]))


def test_ember_duplicate_area_year_refused(build, tmp_path):
    rows = [erow("World", "", 2025, "1"), erow("World", "", 2025, "2")]
    with pytest.raises(build.BuildError, match="duplicate"):
        build.ember_rows(make_ember(tmp_path / "m.csv", rows))


# --------------------------------------------------------------------------- output


def test_output_is_deterministic(build, tmp_path):
    rows = build.defra_rows(make_defra(tmp_path / "d.xlsx", [PP]))
    rows += build.epa_rows(make_epa(tmp_path / "e.xlsx"))
    rows += build.ember_rows(make_ember(tmp_path / "m.csv", [erow("World", "", 2025, "458.957")]))
    first, second = tmp_path / "one.csv", tmp_path / "two.csv"
    build.write_csv(rows, first)
    build.write_csv(rows, second)
    data = first.read_bytes()
    assert data == second.read_bytes()
    assert b"\r" not in data and not data.startswith(b"\xef\xbb\xbf")
    lines = data.decode("utf-8").split("\n")
    assert lines[0] == ",".join(build.COLUMNS)
    assert lines[-1] == ""
    with open(first, encoding="utf-8", newline="") as f:
        assert [r["factor_id"] for r in csv.DictReader(f)] == [r["factor_id"] for r in rows]


def test_write_csv_rejects_unknown_columns(build, tmp_path):
    with pytest.raises(build.BuildError, match="columns"):
        build.write_csv([{"factor_id": "X"}], tmp_path / "x.csv")


def test_main_writes_only_requested_sources(build, tmp_path, capsys):
    defra = make_defra(tmp_path / "d.xlsx", [PP])
    out = tmp_path / "out"
    assert build.main(["--defra", str(defra), "--out", str(out)]) == 0
    assert [p.name for p in out.iterdir()] == ["defra.csv"]
    text = capsys.readouterr().out
    assert "defra.csv" in text and "1 rows" in text
    assert text.isascii()


def test_main_reports_build_error_without_traceback(build, tmp_path, capsys):
    rows = [drow("A_1", "Fuels", "Liquid", "Crude", None, None, "barrels", 400.0)]
    defra = make_defra(tmp_path / "d.xlsx", rows)
    out = tmp_path / "out"
    assert build.main(["--defra", str(defra), "--out", str(out)]) == 1
    captured = capsys.readouterr()
    assert captured.err.startswith("error: ") and "unknown unit" in captured.err
    assert "Traceback" not in captured.err
    assert not out.exists() or not any(out.iterdir())


def test_main_missing_file_is_a_build_error(build, tmp_path, capsys):
    assert build.main(["--ember", str(tmp_path / "nope.csv"), "--out", str(tmp_path)]) == 1
    assert capsys.readouterr().err.startswith("error: ")


def test_main_needs_a_source(build, tmp_path, capsys):
    assert build.main(["--out", str(tmp_path)]) == 1
    assert capsys.readouterr().err.startswith("error: ")


# --------------------------------------------------------------------------- real files


@pytest.mark.skipif(
    not os.environ.get("LCA_FACTOR_SOURCES"), reason="raw source files not available"
)
def test_rebuild_matches_committed_data(build, tmp_path):
    base = Path(os.environ["LCA_FACTOR_SOURCES"])
    args = [
        "--defra", str(base / "defra" / "ghg-conversion-factors-2026-flat-format-revised.xlsx"),
        "--epa", str(base / "epa" / "ghg-emission-factors-hub-2025.xlsx"),
        "--ember", str(base / "ember" / "release_generation_yearly_global.csv"),
        "--out", str(tmp_path),
    ]
    assert build.main(args) == 0
    for name in ("defra.csv", "epa.csv", "ember.csv"):
        assert (tmp_path / name).read_bytes() == (DATA / name).read_bytes(), name
