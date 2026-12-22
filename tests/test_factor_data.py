"""Tests of the bundled factor CSVs under src/lca/data/factors.

These read the committed files with csv.DictReader, independently of lca.factors. The pinned
values were worked out by hand from the cells of the source files (see the plan, D7), with exact
decimal arithmetic for the three converted EPA rows.
"""

import csv
import math
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "src" / "lca" / "data" / "factors"
COLUMNS = (
    "factor_id", "source", "dataset", "category", "name", "unit", "region", "gwp_kg_co2e",
    "energy_mj", "water_l", "year", "licence", "url", "source_ref", "notes",
)
FILES = ("defra.csv", "epa.csv", "ember.csv")
LICENCE = {"defra.csv": "OGL-UK-3.0", "epa.csv": "US-Gov-Public-Domain", "ember.csv": "CC-BY-4.0"}
UNITS = {"kg", "kWh", "L", "m3", "tonne-km", "GJ", "kWh (net CV)", "kWh (gross CV)"}

PINNED = [  # (factor_id, gwp kg CO2e per unit, unit)
    # DEFRA: source cell as is, or divided by 1000 for tonnes (2575.25292, 9.00687, 3033.38067)
    ("DEFRA2026-19_505_5144_15_1", 2.57525292, "kg"),
    ("DEFRA2026-1_101_1012_8_1", 2.66155, "L"),
    ("DEFRA2026-11_101_1012_8_1", 0.62409, "L"),
    ("DEFRA2026-7_400_4000_5_1", 0.13096, "kWh"),
    ("DEFRA2026-17_404_4005_1_1", 0.1913, "m3"),
    ("DEFRA2026-27_315_3151_14_1", 0.02583, "tonne-km"),
    ("DEFRA2026-20_505_5432_15_1", 0.00900687, "kg"),
    ("DEFRA2026-1_100_1000_15_1", 3.03338067, "kg"),
    # EPA, exact decimal arithmetic from the cells (GWP 28 and 265 read from the file):
    # T6 US Average: (771.523 + 28 x 0.057 + 265 x 0.008) = 775.239 lb/MWh x 0.45359237 / 1000
    ("EPA2025-T6-US_AVERAGE", 0.35164249532643, "kWh"),
    # T8 Rail: (0.021 + 28 x 0.0016/1000 + 265 x 0.0005/1000) = 0.0211773 per short ton-mile,
    # divided by (0.90718474 x 1.609344) = 1.45997231821056
    ("EPA2025-T8-RAIL", 0.0145052750218965, "tonne-km"),
    # T9 HDPE combusted: 2.8 x 1000 / 907.18474
    ("EPA2025-T9-HDPE-COMBUSTED", 3.08647167058829, "kg"),
    # Ember: gCO2e/kWh divided by 1000
    ("EMBER2025-WORLD", 0.458957, "kWh"),
    ("EMBER2025-GBR", 0.218001, "kWh"),
    ("EMBER2025-NOR", 0.028073, "kWh"),
]


def read(name):
    with open(DATA / name, encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        header = tuple(reader.fieldnames or ())
        return header, list(reader)


@pytest.fixture(scope="module")
def tables():
    return {name: read(name) for name in FILES}


@pytest.fixture(scope="module")
def by_id(tables):
    return {row["factor_id"]: row for _, rows in tables.values() for row in rows}


@pytest.mark.parametrize(("factor_id", "gwp", "unit"), PINNED)
def test_pinned_values(by_id, factor_id, gwp, unit):
    row = by_id[factor_id]
    assert math.isclose(float(row["gwp_kg_co2e"]), gwp, rel_tol=1e-9)
    assert row["unit"] == unit


def test_per_gas_rows_absent(by_id):
    assert "DEFRA2026-1_100_1000_15_2" not in by_id
    assert not [i for i in by_id if i.startswith("DEFRA") and re.search(r"_[234]$", i)]


def test_only_latest_ember_year(tables, by_id):
    rows = tables["ember.csv"][1]
    assert [r["factor_id"] for r in rows if r["factor_id"].endswith("-WORLD")] == [
        "EMBER2025-WORLD"
    ]
    assert "EMBER2024-WORLD" not in by_id
    areas = [r["source_ref"].split(",")[0] for r in rows]
    assert len(areas) == len(set(areas))


def test_header_and_ids_unique(tables):
    seen = set()
    for name, (header, rows) in tables.items():
        assert header == COLUMNS, name
        ids = [r["factor_id"] for r in rows]
        assert len(ids) == len(set(ids)), name
        assert not seen & set(ids), name
        seen |= set(ids)


def test_every_row_is_cited(tables):
    for name, (_, rows) in tables.items():
        assert rows, name
        for row in rows:
            for column in ("factor_id", "source", "dataset", "name", "unit", "region",
                           "licence", "url", "source_ref"):
                assert row[column].strip(), (name, row["factor_id"], column)
            assert int(row["year"]) >= 2000
            assert row["url"].startswith("https://")
            assert row["licence"] in {"OGL-UK-3.0", "US-Gov-Public-Domain", "CC-BY-4.0"}
            assert math.isfinite(float(row["gwp_kg_co2e"]))
            assert len(row["notes"]) < 160


def test_energy_and_water_not_covered(tables):
    for name, (_, rows) in tables.items():
        assert all(r["energy_mj"] == "" and r["water_l"] == "" for r in rows), name


def test_licence_per_file(tables):
    for name, (_, rows) in tables.items():
        assert {r["licence"] for r in rows} == {LICENCE[name]}, name


def test_units_are_the_normalised_spellings(tables):
    for name, (_, rows) in tables.items():
        assert {r["unit"] for r in rows} <= UNITS, name


def test_row_counts_near_the_plan(tables):
    assert 700 <= len(tables["defra.csv"][1]) <= 900
    assert 160 <= len(tables["epa.csv"][1]) <= 200
    assert 200 <= len(tables["ember.csv"][1]) <= 250


def test_sources_file_attribution():
    text = (DATA / "SOURCES.md").read_text(encoding="utf-8")
    assert "Contains public sector information licensed under the Open Government Licence v3.0." \
        in text
    assert "https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/" in text
    assert "https://creativecommons.org/licenses/by/4.0/" in text
    assert "Ember" in text and "Changes:" in text
    assert "17 U.S.C. 105" in text
    assert "MIT" in text
    assert "ISO 14040" not in text
    assert text.count("verified") == text.count("not verified")  # never claims verification


def test_bundled_size_under_budget():
    assert sum(p.stat().st_size for p in DATA.glob("*.csv")) < 700_000


def test_package_data_declared():
    text = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    assert "data/factors/*.csv" in text and "data/factors/*.md" in text
