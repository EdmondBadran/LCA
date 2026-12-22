"""Build the bundled emission-factor library from the three raw publisher downloads.

Maintainer tool. It is not shipped in the wheel and imports nothing from the `lca` package.
It turns

  * the UK Government GHG Conversion Factors for Company Reporting, flat file (DESNZ/DEFRA),
  * the US EPA GHG Emission Factors Hub, and
  * Ember's yearly electricity data (global release file)

into three CSV files with one shared header (COLUMNS), one row per factor, under
src/lca/data/factors/. Every factor value is read from the downloaded file; the only constants
typed here are exact unit definitions (pound, short ton, mile, tonne, gram, MWh). The script
refuses to build, with one `error:` line, when the layout drifts: a changed header, an unknown
unit, an unknown name or a missing GWP block. It does not guess.

The raw downloads are untrusted data and are NOT committed. Run this script with `python -I`
(isolated mode), keep it outside the folder that holds the downloads, and pass the files as
arguments:

    python -I scripts/build_factor_library.py --defra DEFRA.xlsx --epa EPA.xlsx \\
        --ember EMBER.csv --out src/lca/data/factors

Only the sources whose option is given are (re)written. Where to download them (as listed by
the publishers when this version was built; see also src/lca/data/factors/SOURCES.md):

  DEFRA  ghg-conversion-factors-2026-flat-format-revised.xlsx, linked from
         https://www.gov.uk/government/collections/government-conversion-factors-for-company-reporting
  EPA    ghg-emission-factors-hub-2025.xlsx, linked from
         https://www.epa.gov/climateleadership/ghg-emission-factors-hub
  Ember  release_generation_yearly_global.csv, linked from
         https://ember-energy.org/data/yearly-electricity-data/

Output is deterministic: running twice on the same inputs gives byte-identical files.
Numbers are written as repr(float(value)) after rounding to 15 significant digits, which only
removes binary noise such as 2.9393609499999998 (a division result) and never changes a value
at the precision of the sources.
"""

from __future__ import annotations

import argparse
import csv
import math
import re
import sys
import warnings
import zipfile
from collections import Counter
from collections.abc import Callable, Iterable
from pathlib import Path

import openpyxl
from openpyxl.utils.exceptions import InvalidFileException

COLUMNS = (
    "factor_id", "source", "dataset", "category", "name", "unit", "region",
    "gwp_kg_co2e", "energy_mj", "water_l", "year", "licence", "url", "source_ref", "notes",
)

DEFRA_URL = "https://www.gov.uk/government/collections/government-conversion-factors-for-company-reporting"
EPA_URL = "https://www.epa.gov/climateleadership/ghg-emission-factors-hub"
EMBER_URL = "https://ember-energy.org/data/yearly-electricity-data/"

# Exact unit definitions (the only hand-typed numbers in this file).
LB_KG = 0.45359237  # 1 lb in kg
SHORT_TON_KG = 907.18474  # 1 short ton (2000 lb) in kg
MILE_KM = 1.609344  # 1 mile in km

MAX_NOTES = 160  # notes must stay shorter than this


class BuildError(Exception):
    """The source does not look like the layout this script was written for."""


# --------------------------------------------------------------------------- shared helpers


def _text(value: object) -> str:
    """A cell as text: stripped, inner runs of whitespace (incl. newlines) collapsed to one space."""
    return " ".join(str(value).split()) if value is not None else ""


def _is_number(value: object) -> bool:
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(value)
    )


def _slug(text: str) -> str:
    """Upper-case, runs of non-alphanumerics become one underscore, no leading/trailing one."""
    return re.sub(r"[^A-Z0-9]+", "_", text.upper()).strip("_")


def _fmt(value: float) -> str:
    """repr of the value rounded to 15 significant digits (drops binary noise only)."""
    return repr(float(format(value, ".15g")))


def _cell(row: tuple, index: int) -> object:
    return row[index] if index < len(row) else None


def _record(
    *, factor_id: str, source: str, dataset: str, category: str, name: str, unit: str,
    region: str, gwp: float, year: int, licence: str, url: str, source_ref: str, notes: str,
) -> dict[str, str]:
    if not math.isfinite(gwp):
        raise BuildError(f"{factor_id}: GWP value is not finite")
    if not name:
        raise BuildError(f"{factor_id}: empty name")
    if len(notes) >= MAX_NOTES:
        raise BuildError(f"{factor_id}: notes are {len(notes)} characters, limit {MAX_NOTES - 1}")
    return {
        "factor_id": factor_id, "source": source, "dataset": dataset, "category": category,
        "name": name, "unit": unit, "region": region, "gwp_kg_co2e": _fmt(gwp),
        "energy_mj": "", "water_l": "", "year": str(year), "licence": licence, "url": url,
        "source_ref": source_ref, "notes": notes,
    }


def _check_unique(rows: Iterable[dict[str, str]], where: str) -> None:
    seen: set[str] = set()
    for row in rows:
        factor_id = row["factor_id"]
        if factor_id in seen:
            raise BuildError(f"{where}: duplicate factor_id {factor_id}")
        seen.add(factor_id)


def _sheet_rows(path: Path, sheet: str) -> list[tuple]:
    """All rows of one worksheet as tuples of cell values (cached values, no formulas)."""
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")  # openpyxl notes unreadable headers/footers
            workbook = openpyxl.load_workbook(path, read_only=True, data_only=True)
    except (OSError, ValueError, zipfile.BadZipFile, InvalidFileException) as exc:
        raise BuildError(f"cannot read {path}: {exc}") from exc
    try:
        if sheet not in workbook.sheetnames:
            raise BuildError(f"{path.name}: sheet {sheet!r} not found")
        return [tuple(row) for row in workbook[sheet].iter_rows(values_only=True)]
    finally:
        workbook.close()


# --------------------------------------------------------------------------- DEFRA / DESNZ

DEFRA_INCLUDE = frozenset({
    "Fuels", "WTT- fuels", "Bioenergy", "WTT- bioenergy", "UK electricity",
    "Transmission and distribution", "WTT- UK electricity", "Heat and steam",
    "WTT- heat and steam", "Material use", "Waste disposal", "Water supply", "Water treatment",
    "Freighting goods", "WTT- delivery vehs & freight",
})

# source UOM -> (library unit, divisor); a divisor of None means the value is used as is.
UNIT_MAP: dict[str, tuple[str, float | None]] = {
    "tonnes": ("kg", 1000.0),
    "kg": ("kg", None),
    "kWh": ("kWh", None),
    "kWh (Net CV)": ("kWh (net CV)", None),
    "kWh (Gross CV)": ("kWh (gross CV)", None),
    "GJ": ("GJ", None),
    "litres": ("L", None),
    "cubic metres": ("m3", None),
    "tonne.km": ("tonne-km", None),
}
# Vehicle distance is not attributable to a product; million-litre water rows duplicate m3 rows.
SKIP_UNITS = frozenset({"km", "miles", "million litres"})

_PER_UNIT_WORD = {"tonnes": "tonne"}  # singular used in the conversion note

DEFRA_TOTAL = "kg CO2e"
DEFRA_PER_GAS = frozenset({
    "kg CO2e of CO2 per unit", "kg CO2e of CH4 per unit", "kg CO2e of N2O per unit",
})
DEFRA_ENERGY_BASIS = frozenset({"kWh (Net CV)", "kWh (net)"})  # SECR conversion rows

_DEFRA_FIXED_HEADER = (
    "ID", "Scope", "Level 1", "Level 2", "Level 3", "Level 4", "Column Text", "UOM", "GHG/Unit",
)
_DEFRA_WTT = frozenset({
    "WTT- fuels", "WTT- bioenergy", "WTT- UK electricity", "WTT- heat and steam",
    "WTT- delivery vehs & freight",
})
_DEFRA_COMBUSTION = frozenset({"Fuels", "Bioenergy", "Freighting goods"})


def _front_page_value(rows: list[tuple], label: str) -> object:
    """The cell right of the first cell whose stripped text is `label`."""
    for row in rows:
        for index, cell in enumerate(row):
            if isinstance(cell, str) and cell.strip() == label:
                return _cell(row, index + 1)
    return None


def _defra_edition(rows: list[tuple]) -> tuple[int, str]:
    """(year, version) from the Front page sheet."""
    year_cell = _front_page_value(rows, "Year:")
    version_cell = _front_page_value(rows, "Version:")
    try:
        if isinstance(year_cell, bool) or year_cell is None:
            raise ValueError
        year_number = float(year_cell)
        if year_number != int(year_number):
            raise ValueError
        year = int(year_number)
    except (TypeError, ValueError):
        raise BuildError(f"Front page: no usable 'Year:' value (found {year_cell!r})") from None
    if _is_number(version_cell):
        version = format(version_cell, "g")
    else:
        version = _text(version_cell)
    if not version:
        raise BuildError(f"Front page: no usable 'Version:' value (found {version_cell!r})")
    return year, version


def _defra_notes(level1: str, uom: str, divisor: float | None) -> str:
    parts = []
    if divisor is not None:
        word = _PER_UNIT_WORD.get(uom, uom)
        parts.append(f"per {word} in source, divided by {divisor:g}")
    if level1 == "Bioenergy":
        parts.append("excludes biogenic CO2 (reported outside of scopes)")
    if level1 in _DEFRA_WTT:
        parts.append("well-to-tank only; add the matching combustion factor")
    if level1 in _DEFRA_COMBUSTION:
        parts.append("combustion/tank-to-wheel only; add the matching WTT factor")
    if not any(not part.startswith("per ") for part in parts):
        parts.append("UK factor set")
    return "; ".join(parts)


def _defra_name(row: tuple, uom: str) -> str:
    parts: list[str] = []
    for cell in row[3:7]:  # Level 2, Level 3, Level 4, Column Text
        part = _text(cell)
        if not part or part == uom or (parts and parts[-1] == part):
            continue
        parts.append(part)
    return " / ".join(parts)


def defra_rows(path: Path, skipped: Counter | None = None) -> list[dict[str, str]]:
    """Factor rows from the DESNZ/DEFRA flat file (rules: plan D2 and D3)."""
    skipped = Counter() if skipped is None else skipped
    year, version = _defra_edition(_sheet_rows(path, "Front page"))
    rows = _sheet_rows(path, "Factors by Category")
    header_at = next(
        (i for i, row in enumerate(rows) if _text(_cell(row, 0)) == "ID"), None
    )
    if header_at is None:
        raise BuildError("Factors by Category: no header row (a row whose first cell is 'ID')")
    header = tuple(_text(_cell(rows[header_at], i)) for i in range(10))
    if header[:9] != _DEFRA_FIXED_HEADER:
        raise BuildError(
            f"Factors by Category: unexpected header {header[:9]!r}, expected "
            f"{_DEFRA_FIXED_HEADER!r}"
        )
    factor_header = f"GHG Conversion Factor {year}"
    if header[9] != factor_header:
        raise BuildError(
            f"Factors by Category: factor column header {header[9]!r} does not match the "
            f"front-page year {year} (expected {factor_header!r})"
        )
    dataset = (
        f"UK Government GHG Conversion Factors for Company Reporting {year}, "
        f"flat file v{version}"
    )

    out: list[dict[str, str]] = []
    for raw in rows[header_at + 1:]:
        row = tuple(raw) + (None,) * (10 - len(raw))
        id_ = _text(row[0])
        if not id_:
            continue
        level1 = _text(row[2])
        ghg = _text(row[8])
        if ghg in DEFRA_PER_GAS:
            skipped["per-gas component rows"] += 1
            continue
        if ghg in DEFRA_ENERGY_BASIS:
            skipped["energy-basis (kWh) rows"] += 1
            continue
        if ghg != DEFRA_TOTAL:
            if level1 in DEFRA_INCLUDE:
                raise BuildError(f"unknown GHG/Unit {ghg!r} in {id_}")
            skipped["excluded categories"] += 1
            continue
        value = row[9]
        if value is None or (isinstance(value, str) and not value.strip()):
            skipped["blank factor cells"] += 1
            continue
        if level1 not in DEFRA_INCLUDE:
            skipped["excluded categories"] += 1
            continue
        if not _is_number(value):
            raise BuildError(f"factor of {id_} is not a number: {value!r}")
        uom = _text(row[7])
        if uom in SKIP_UNITS:
            skipped[f"unit {uom!r} (not attributable to a product)"] += 1
            continue
        if uom not in UNIT_MAP:
            raise BuildError(
                f"unknown unit {uom!r} in {id_}; add it to UNIT_MAP or SKIP_UNITS deliberately"
            )
        unit, divisor = UNIT_MAP[uom]
        gwp = value / divisor if divisor is not None else float(value)
        out.append(_record(
            factor_id=f"DEFRA{year}-{id_}", source="DESNZ", dataset=dataset, category=level1,
            name=_defra_name(row, uom), unit=unit, region="UK", gwp=gwp, year=year,
            licence="OGL-UK-3.0", url=DEFRA_URL, source_ref=f"ID {id_}",
            notes=_defra_notes(level1, uom, divisor),
        ))
    _check_unique(out, "DEFRA")
    return out


# --------------------------------------------------------------------------- US EPA

_EPA_SHEET = "Emission Factors Hub"
_T6_HEADER = ("eGRID Subregion Acronym", "eGRID Subregion Name", "CO2 Factor", "CH4 Factor",
              "N2O Factor")
_T6_UNITS = ("(lb CO2 / MWh)", "(lb CH4 / MWh)", "(lb N2O / MWh)")
_T8_HEADER = ("Vehicle Type", "CO2 Factor (kg CO2 / unit)", "CH4 Factor (g CH4 / unit)",
              "N2O Factor (g N2O / unit)", "Units")
# Footnote letters are glued to the names in the source; any other name is refused.
T8_NAMES = {
    "Medium- and Heavy-Duty TruckC": "Medium- and Heavy-Duty Truck",
    "Rail": "Rail",
    "Waterborne Craft": "Waterborne Craft",
    "Aircraft": "Aircraft",
}
_T9_UNITS = "Metric Tons CO2e / Short Ton Material"
T9_METHODS = {
    "RecycledA": "Recycled",
    "LandfilledB": "Landfilled",
    "CombustedC": "Combusted",
    "CompostedD": "Composted",
    "Anaerobically Digested (Dry Digestate with Curing)":
        "Anaerobically Digested (Dry Digestate with Curing)",
    "Anaerobically Digested (Wet Digestate with Curing)":
        "Anaerobically Digested (Wet Digestate with Curing)",
}


def _epa_edition(rows: list[tuple]) -> tuple[int, str]:
    """(year, 'Last Modified: ...' text) from the sheet's header area."""
    for row in rows[:20]:
        for cell in row:
            if isinstance(cell, str) and _text(cell).startswith("Last Modified:"):
                match = re.search(r"\b((?:19|20)\d{2})\b", _text(cell))
                if match:
                    return int(match.group(1)), _text(cell)
    raise BuildError(f"{_EPA_SHEET}: no 'Last Modified:' line with a year")


def _epa_gwp(rows: list[tuple]) -> tuple[float, float, str]:
    """(GWP of CH4, GWP of N2O, assessment report label) from the 'Gas | 100-Year GWP' block."""
    start = next(
        (i for i, row in enumerate(rows)
         if _text(_cell(row, 2)) == "Gas" and _text(_cell(row, 3)) == "100-Year GWP"),
        None,
    )
    weights: dict[str, float] = {}
    note = ""
    if start is not None:
        i = start + 1
        while i < len(rows) and _text(_cell(rows[i], 2)) and _is_number(_cell(rows[i], 3)):
            weights[_text(_cell(rows[i], 2))] = float(_cell(rows[i], 3))
            i += 1
        if i < len(rows):
            note = _text(_cell(rows[i], 2))
    if "CH4" not in weights or "N2O" not in weights:
        raise BuildError(
            f"{_EPA_SHEET}: GWP block ('Gas' / '100-Year GWP') with CH4 and N2O not found"
        )
    match = re.search(r"\bAR\d\b", note)
    if not note.startswith("Source") or not match:
        raise BuildError(
            f"{_EPA_SHEET}: the GWP block is not followed by a source note naming the IPCC "
            "assessment report (AR4, AR5 ...)"
        )
    return weights["CH4"], weights["N2O"], match.group(0)


def _epa_table(rows: list[tuple], number: int) -> list[tuple]:
    """The rows of 'Table <number>', up to (not including) the next 'Table N' row."""
    label = f"Table {number}"
    start = next((i for i, row in enumerate(rows) if _text(_cell(row, 1)) == label), None)
    if start is None:
        raise BuildError(f"{_EPA_SHEET}: {label} not found")
    end = len(rows)
    for i in range(start + 1, len(rows)):
        if re.fullmatch(r"Table \d+", _text(_cell(rows[i], 1))):
            end = i
            break
    return rows[start:end]


def _find(block: list[tuple], test: Callable[[tuple], bool], what: str) -> int:
    for i, row in enumerate(block):
        if test(row):
            return i
    raise BuildError(f"{_EPA_SHEET}: {what} not found")


def _expect(found: Iterable[object], expected: tuple[str, ...], what: str) -> None:
    got = tuple(_text(x) for x in found)
    if got != expected:
        raise BuildError(f"{what}: expected {expected!r}, found {got!r}")


def _data_rows(block: list[tuple], first: int, what: str) -> tuple[list[tuple], tuple]:
    """Rows from `first` to the 'Source...' row; returns (data rows, the source row)."""
    data: list[tuple] = []
    for row in block[first:]:
        if _text(_cell(row, 2)).startswith("Source"):
            return data, row
        data.append(row)
    raise BuildError(f"{what}: no 'Source' row after the data")


def _numbers(row: tuple, indexes: range, what: str) -> list[float]:
    values = [_cell(row, i) for i in indexes]
    if not all(_is_number(v) for v in values):
        raise BuildError(f"{what}: non-numeric factor cell in {values!r}")
    return [float(v) for v in values]


def _epa_table6(rows, ctx) -> list[dict[str, str]]:
    block = _epa_table(rows, 6)
    head = _find(block, lambda r: _text(_cell(r, 2)) == "eGRID Subregion Acronym",
                 "Table 6 header ('eGRID Subregion Acronym')")
    _expect([_cell(block[head], i) for i in range(2, 7)], _T6_HEADER, "Table 6 header")
    group = block[head - 1] if head > 0 else ()
    _expect([_cell(group, 4), _cell(group, 7)],
            ("Total Output Emission Factors", "Non-Baseload Emission Factors"),
            "Table 6 column groups")
    _expect([_cell(block[head + 1], i) for i in range(4, 7)], _T6_UNITS, "Table 6 unit row")
    data, source_row = _data_rows(block, head + 2, "Table 6")
    edition = re.search(r"eGRID\d{4}", _text(_cell(source_row, 2)))
    if not edition:
        raise BuildError("Table 6: the source note does not name an eGRID edition")
    out = []
    for row in data:
        acronym = _text(_cell(row, 2))
        if not acronym:
            continue
        co2, ch4, n2o = _numbers(row, range(4, 7), f"Table 6 {acronym}")
        gwp = (co2 + ctx.ch4 * ch4 + ctx.n2o * n2o) * LB_KG / 1000
        us = acronym == "US Average"
        name = _text(_cell(row, 3))
        out.append(_record(
            factor_id=f"EPA{ctx.year}-T6-{_slug(acronym)}", source="US EPA",
            dataset=ctx.dataset, category="Electricity (eGRID)",
            name=("Electricity, eGRID total output, US Average" if us
                  else f"Electricity, eGRID total output, {name} ({acronym})"),
            unit="kWh", region="US" if us else f"US-eGRID-{acronym}", gwp=gwp, year=ctx.year,
            licence="US-Gov-Public-Domain", url=EPA_URL, source_ref=f"Table 6, {acronym}",
            notes=(f"{edition.group(0)} total output rate; combustion only, no upstream or "
                   f"T&D losses; gases combined with the Hub's {ctx.assessment} GWPs"),
        ))
    return out


def _epa_table8(rows, ctx, skipped) -> list[dict[str, str]]:
    block = _epa_table(rows, 8)
    head = _find(block, lambda r: _text(_cell(r, 2)) == "Vehicle Type",
                 "Table 8 header ('Vehicle Type')")
    _expect([_cell(block[head], i) for i in range(2, 7)], _T8_HEADER, "Table 8 header")
    data, _ = _data_rows(block, head + 1, "Table 8")
    out = []
    for row in data:
        raw_name = _text(_cell(row, 2))
        if not raw_name:
            continue
        units = _text(_cell(row, 6))
        if units == "vehicle-mile":
            skipped["vehicle-mile rows (Table 8, whole vehicle)"] += 1
            continue
        if units != "short ton-mile":
            raise BuildError(f"Table 8: unknown unit {units!r} for {raw_name!r}")
        if raw_name not in T8_NAMES:
            raise BuildError(f"Table 8: unknown short ton-mile vehicle type {raw_name!r}")
        name = T8_NAMES[raw_name]
        co2, ch4, n2o = _numbers(row, range(3, 6), f"Table 8 {name}")
        gwp = (co2 + ctx.ch4 * ch4 / 1000 + ctx.n2o * n2o / 1000) / (
            SHORT_TON_KG / 1000 * MILE_KM
        )
        out.append(_record(
            factor_id=f"EPA{ctx.year}-T8-{_slug(name)}", source="US EPA",
            dataset=ctx.dataset, category="Freight transport",
            name=f"Freight transport, {name}", unit="tonne-km", region="US", gwp=gwp,
            year=ctx.year, licence="US-Gov-Public-Domain", url=EPA_URL,
            source_ref=f"Table 8, {name}",
            notes="per short ton-mile in source, converted to tonne-km; tank-to-wheel only",
        ))
    return out


def _epa_table9(rows, ctx, skipped) -> list[dict[str, str]]:
    block = _epa_table(rows, 9)
    units_at = _find(block, lambda r: _text(_cell(r, 3)) == _T9_UNITS,
                     f"Table 9 unit row ({_T9_UNITS!r})")
    head = block[units_at + 1]
    if _text(_cell(head, 2)) != "Material":
        raise BuildError(f"Table 9: expected a 'Material' header row, found {_text(_cell(head, 2))!r}")
    methods = []
    index = 3
    while _text(_cell(head, index)):
        raw = _text(_cell(head, index))
        if raw not in T9_METHODS:
            raise BuildError(f"Table 9: unknown method column {raw!r}")
        methods.append(T9_METHODS[raw])
        index += 1
    if sorted(methods) != sorted(T9_METHODS.values()):
        raise BuildError(f"Table 9: method columns {methods!r} differ from the expected set")
    data, _ = _data_rows(block, units_at + 2, "Table 9")
    out = []
    for row in data:
        material = _text(_cell(row, 2))
        if not material:
            continue
        for offset, method in enumerate(methods):
            value = _cell(row, 3 + offset)
            if isinstance(value, str) and value.strip() == "NA":
                skipped["NA cell (Table 9)"] += 1
                continue
            if not _is_number(value):
                raise BuildError(f"Table 9 {material} / {method}: unexpected cell {value!r}")
            out.append(_record(
                factor_id=f"EPA{ctx.year}-T9-{_slug(material)}-{_slug(method)}",
                source="US EPA", dataset=ctx.dataset, category="Waste disposal",
                name=f"Waste, {material}, {method}", unit="kg", region="US",
                gwp=value * 1000 / SHORT_TON_KG, year=ctx.year, licence="US-Gov-Public-Domain",
                url=EPA_URL, source_ref=f"Table 9, {material}, {method}",
                notes=("metric t CO2e per short ton in source, converted to per kg; excludes "
                       "avoided emissions (EPA note)"),
            ))
    return out


class _EpaContext:
    """What the EPA tables share: edition, dataset title and the GWP weights."""

    def __init__(self, rows: list[tuple]):
        self.year, modified = _epa_edition(rows)
        self.dataset = f"US EPA GHG Emission Factors Hub ({modified})"
        self.ch4, self.n2o, self.assessment = _epa_gwp(rows)


def epa_rows(path: Path, skipped: Counter | None = None) -> list[dict[str, str]]:
    """Factor rows from the US EPA Emission Factors Hub: Tables 6, 8 and 9 (plan D2, D3)."""
    skipped = Counter() if skipped is None else skipped
    rows = _sheet_rows(path, _EPA_SHEET)
    ctx = _EpaContext(rows)
    out = _epa_table6(rows, ctx) + _epa_table8(rows, ctx, skipped) + _epa_table9(
        rows, ctx, skipped
    )
    _check_unique(out, "EPA")
    return out


# --------------------------------------------------------------------------- Ember

_EMBER_REQUIRED = (
    "Area", "ISO 3 code", "Year", "Area type", "Electricity source",
    "Emissions intensity (gCO2e/kWh)",
)
_EMBER_DATASET = "Ember Yearly Electricity Data (release_generation_yearly_global.csv)"


def ember_rows(
    path: Path, max_year: int | None = None, skipped: Counter | None = None
) -> list[dict[str, str]]:
    """One row per Area: its latest year of total-generation emissions intensity (plan D2)."""
    skipped = Counter() if skipped is None else skipped
    latest: dict[str, tuple[int, dict[str, str]]] = {}
    seen: set[tuple[str, int]] = set()
    try:
        with open(path, encoding="utf-8", newline="") as f:
            reader = csv.DictReader(f)
            missing = [c for c in _EMBER_REQUIRED if c not in (reader.fieldnames or [])]
            if missing:
                raise BuildError(f"{path.name}: missing column(s) {missing!r}")
            for row in reader:
                if row["Electricity source"] != "Total generation":
                    continue
                intensity_text = (row["Emissions intensity (gCO2e/kWh)"] or "").strip()
                area = (row["Area"] or "").strip()
                if not intensity_text:
                    skipped["blank intensity"] += 1
                    continue
                try:
                    year = int(row["Year"])
                    intensity = float(intensity_text)
                except ValueError:
                    raise BuildError(
                        f"{path.name}: unusable year or intensity for {area!r}: "
                        f"{row['Year']!r}, {intensity_text!r}"
                    ) from None
                if not math.isfinite(intensity) or not area:
                    raise BuildError(f"{path.name}: unusable intensity {intensity_text!r} for {area!r}")
                if max_year is not None and year > max_year:
                    skipped["years after --ember-max-year"] += 1
                    continue
                if (area, year) in seen:
                    raise BuildError(f"{path.name}: duplicate Total generation row for {area}, {year}")
                seen.add((area, year))
                if area in latest and latest[area][0] > year:
                    skipped["older years"] += 1
                    continue
                if area in latest:
                    skipped["older years"] += 1
                latest[area] = (year, row)
    except (OSError, UnicodeDecodeError, csv.Error) as exc:
        raise BuildError(f"cannot read {path}: {exc}") from exc

    out = []
    for area in sorted(latest, key=lambda a: (a.casefold(), a)):
        year, row = latest[area]
        iso = row["ISO 3 code"].strip()
        code = iso.upper() if iso else _slug(area)
        if not code:
            raise BuildError(f"{path.name}: no usable id for area {area!r}")
        out.append(_record(
            factor_id=f"EMBER{year}-{code}", source="Ember", dataset=_EMBER_DATASET,
            category="Electricity (generation mix)", name=f"Electricity, generation mix, {area}",
            unit="kWh", region=iso or area, gwp=float(row["Emissions intensity (gCO2e/kWh)"]) / 1000,
            year=year, licence="CC-BY-4.0", url=EMBER_URL,
            source_ref=f"Area={area}, Year={year}",
            notes=("g CO2e/kWh in source, divided by 1000; generation-based, excludes T&D "
                   f"losses; {row['Area type'].strip()}"),
        ))
    _check_unique(out, "Ember")
    return out


# --------------------------------------------------------------------------- output and CLI


def write_csv(rows: list[dict[str, str]], path: Path) -> None:
    """Write rows with the COLUMNS header: UTF-8 without BOM, LF line ends."""
    for row in rows:
        if set(row) != set(COLUMNS):
            raise BuildError(f"row {row.get('factor_id')!r} does not have exactly the columns")
    with open(path, "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=COLUMNS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Build the bundled emission-factor CSVs from the raw publisher downloads.",
    )
    parser.add_argument("--defra", type=Path, help="DESNZ/DEFRA flat-format .xlsx")
    parser.add_argument("--epa", type=Path, help="US EPA GHG Emission Factors Hub .xlsx")
    parser.add_argument("--ember", type=Path, help="Ember release_generation_yearly_global.csv")
    parser.add_argument("--ember-max-year", type=int, help="ignore Ember data after this year")
    parser.add_argument(
        "--out", type=Path,
        default=Path(__file__).resolve().parents[1] / "src" / "lca" / "data" / "factors",
        help="output folder (default: src/lca/data/factors)",
    )
    args = parser.parse_args(argv)

    jobs: list[tuple[str, Callable[[Counter], list[dict[str, str]]]]] = []
    if args.defra:
        jobs.append(("defra.csv", lambda s: defra_rows(args.defra, s)))
    if args.epa:
        jobs.append(("epa.csv", lambda s: epa_rows(args.epa, s)))
    if args.ember:
        jobs.append(("ember.csv", lambda s: ember_rows(args.ember, args.ember_max_year, s)))
    if not jobs:
        print("error: give at least one of --defra, --epa, --ember", file=sys.stderr)
        return 1

    built: list[tuple[str, list[dict[str, str]], Counter]] = []
    try:
        for name, build in jobs:
            skipped: Counter = Counter()
            built.append((name, build(skipped), skipped))
        _check_unique([row for _, rows, _ in built for row in rows], "all sources")
        args.out.mkdir(parents=True, exist_ok=True)
        for name, rows, _ in built:
            write_csv(rows, args.out / name)
    except (BuildError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    for name, rows, skipped in built:
        size = (args.out / name).stat().st_size
        print(f"{name}: {len(rows)} rows, {size} bytes")
        for reason, count in sorted(skipped.items()):
            print(f"  skipped {count}: {reason}")
        units = Counter(row["unit"] for row in rows)
        print("  units: " + ", ".join(f"{u} x {n}" for u, n in sorted(units.items())))
    return 0


if __name__ == "__main__":
    sys.exit(main())
