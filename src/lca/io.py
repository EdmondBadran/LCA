"""Read and write a study folder: project.yaml plus CSV files."""

import csv
import io
import math
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any, TypeVar

import yaml

from lca.errors import DataError
from lca.models import (
    IMPACT_NAMES,
    InterpretationNote,
    InventoryLine,
    Process,
    Project,
    Study,
    Supplier,
)

PROJECT_FILE = "project.yaml"
LIBRARY_FILE = "library.csv"
INVENTORY_FILE = "inventory.csv"
SUPPLIERS_FILE = "suppliers.csv"
INTERPRETATION_FILE = "interpretation.csv"

PROJECT_KEYS = (
    "title", "functional_unit", "system_boundary", "audience", "review_type", "owner", "date",
)
LIBRARY_COLUMNS = (
    "process_id", "category", "name", "unit", "gwp_kg_co2e", "energy_mj", "water_l",
)
LIBRARY_OPTIONAL = ("source",)  # read if present, written only when some process has one
LIBRARY_FIELDS = LIBRARY_COLUMNS + LIBRARY_OPTIONAL
INVENTORY_COLUMNS = (
    "product_id", "product_name", "scenario", "line_id", "stage", "process_id", "description",
    "quantity_in", "quantity_out", "unit", "source",
)
SUPPLIER_COLUMNS = (
    "supplier_id", "name", "process_id", "material", "region", "supply_share_pct",
    "emission_factor", "renewable_pct", "certifications",
)
INTERPRETATION_COLUMNS = (
    "impact", "product_id", "process_id", "stage_label", "insight", "recommendation",
)

Row = dict[str, str]
T = TypeVar("T")


@dataclass(frozen=True)
class StudyRows:
    """A study as plain tables, the shape the web app's editors work with."""

    project: dict[str, str]  # keys PROJECT_KEYS
    library: list[dict[str, Any]]  # keys LIBRARY_FIELDS; None = impact not covered
    inventory: list[dict[str, Any]]  # keys INVENTORY_COLUMNS
    suppliers: list[dict[str, Any]]  # keys SUPPLIER_COLUMNS
    notes: list[dict[str, Any]]  # keys INTERPRETATION_COLUMNS


def load_study(folder: Path) -> Study:
    """Load a study folder. Raises DataError for missing or malformed input."""
    if not folder.is_dir():
        raise DataError(f"study folder not found: {folder}")
    required = (PROJECT_FILE, LIBRARY_FILE, INVENTORY_FILE)
    missing = [name for name in required if not (folder / name).is_file()]
    if missing:
        raise DataError(f"{folder}: missing required file(s): {', '.join(missing)}")

    library = folder / LIBRARY_FILE
    return Study(
        project=_load_project(folder / PROJECT_FILE),
        processes=_index_processes(_read_table(library, LIBRARY_COLUMNS, _process), library.name),
        inventory=tuple(_read_table(folder / INVENTORY_FILE, INVENTORY_COLUMNS, _inventory_line)),
        suppliers=_read_optional(folder / SUPPLIERS_FILE, SUPPLIER_COLUMNS, _supplier),
        notes=_read_optional(folder / INTERPRETATION_FILE, INTERPRETATION_COLUMNS, _note),
    )


def save_study(study: Study, folder: Path) -> None:
    """Write a study to a folder, creating it if needed."""
    rows = study_to_rows(study)
    folder.mkdir(parents=True, exist_ok=True)
    (folder / PROJECT_FILE).write_text(
        yaml.safe_dump(rows.project, allow_unicode=True, sort_keys=False), encoding="utf-8"
    )
    _write_library(study, folder)
    _write_csv(folder / INVENTORY_FILE, INVENTORY_COLUMNS, rows.inventory)
    _write_csv(folder / SUPPLIERS_FILE, SUPPLIER_COLUMNS, rows.suppliers)
    _write_csv(folder / INTERPRETATION_FILE, INTERPRETATION_COLUMNS, rows.notes)


def save_library(study: Study, folder: Path) -> None:
    """Rewrite only library.csv in an existing study folder; every other file is left alone."""
    _write_library(study, folder)


def study_to_rows(study: Study) -> StudyRows:
    """Turn a study into typed tables: numbers stay numbers, certifications read "A;B".

    An impact the process does not cover is None (a blank cell), never 0.
    """
    return StudyRows(
        project={key: getattr(study.project, key) for key in PROJECT_KEYS},
        library=_library_rows(study),
        inventory=[
            dict(zip(INVENTORY_COLUMNS, (
                ln.product_id, ln.product_name, ln.scenario, ln.line_id, ln.stage, ln.process_id,
                ln.description, ln.quantity_in, ln.quantity_out, ln.unit, ln.source,
            )))
            for ln in study.inventory
        ],
        suppliers=[
            dict(zip(SUPPLIER_COLUMNS, (
                s.supplier_id, s.name, s.process_id, s.material, s.region, s.supply_share_pct,
                s.emission_factor, s.renewable_pct, ";".join(s.certifications),
            )))
            for s in study.suppliers
        ],
        notes=[
            dict(zip(INTERPRETATION_COLUMNS, (
                n.impact, n.product_id, n.process_id, n.stage_label, n.insight, n.recommendation,
            )))
            for n in study.notes
        ],
    )


def study_from_rows(rows: StudyRows) -> Study:
    """Build a study from tables, with the same checks as load_study.

    Cells may be any type: None, NaN and "" are blank, and a whole float such as 1.0 is a valid
    line_id. Blank rows are skipped. Raises DataError naming the table and row of a bad cell.
    """
    return Study(
        project=_project(rows.project, "project"),
        processes=_index_processes(_from_rows("library", rows.library, LIBRARY_FIELDS, _process)),
        inventory=tuple(_from_rows("inventory", rows.inventory, INVENTORY_COLUMNS, _inventory_line)),
        suppliers=tuple(_from_rows("suppliers", rows.suppliers, SUPPLIER_COLUMNS, _supplier)),
        notes=tuple(_from_rows("interpretation", rows.notes, INTERPRETATION_COLUMNS, _note)),
    )


def _read_text(path: Path) -> str:
    """Read a UTF-8 file, tolerating the byte-order mark that Excel adds."""
    try:
        return path.read_text(encoding="utf-8-sig")
    except UnicodeDecodeError:
        raise DataError(f"{path.name}: not valid UTF-8 (save it as 'CSV UTF-8')") from None


def _read_table(path: Path, columns: Sequence[str], build: Callable[[Row], T]) -> list[T]:
    """Build one object per non-blank data row; errors name the file and line."""
    reader = csv.reader(io.StringIO(_read_text(path)))
    header = [cell.strip() for cell in next(reader, [])]
    missing = [column for column in columns if column not in header]
    if missing:
        raise DataError(f"{path.name}: missing column(s): {', '.join(missing)}")

    items = []
    previous = reader.line_num
    for cells in reader:
        line, previous = previous + 1, reader.line_num  # a quoted cell may span several lines
        cells = [cell.strip() for cell in cells]
        if not any(cells):
            continue
        cells += [""] * (len(header) - len(cells))
        try:
            items.append(build(dict(zip(header, cells))))
        except ValueError as error:
            raise DataError(f"{path.name} line {line}: {error}") from None
    return items


def _read_optional(
    path: Path, columns: Sequence[str], build: Callable[[Row], T]
) -> tuple[T, ...]:
    """Like _read_table, but a missing file gives an empty tuple."""
    return tuple(_read_table(path, columns, build)) if path.is_file() else ()


def _from_rows(
    table: str, rows: Iterable[Mapping[str, Any]], columns: Sequence[str], build: Callable[[Row], T]
) -> list[T]:
    """Build one object per non-blank row; errors name the table and the 1-based row."""
    items = []
    for number, raw in enumerate(rows, start=1):
        row = {column: _cell(raw.get(column), whole=column == "line_id") for column in columns}
        if not any(row.values()):
            continue
        try:
            items.append(build(row))
        except ValueError as error:
            raise DataError(f"{table} row {number}: {error}") from None
    return items


def _cell(value: Any, whole: bool = False) -> str:
    """Turn an editor cell into stripped text; None and NaN are blank, 1.0 reads "1" if whole."""
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return ""
    if whole and isinstance(value, float) and value.is_integer():
        value = int(value)
    return _text(value)


def _index_processes(processes: Iterable[Process], source: str = "library") -> dict[str, Process]:
    """Index processes by id; a repeated id is an error."""
    index: dict[str, Process] = {}
    for process in processes:
        if process.process_id in index:
            raise DataError(f"{source}: duplicate process_id {process.process_id!r}")
        index[process.process_id] = process
    return index


def _float(row: Row, column: str) -> float:
    try:
        value = float(row[column])
    except ValueError:
        raise ValueError(f"{column} must be a number, got {row[column]!r}") from None
    if not math.isfinite(value):  # "nan" or "inf" would poison every total
        raise ValueError(f"{column} must be a finite number, got {row[column]!r}")
    return value


def _int(row: Row, column: str) -> int:
    try:
        return int(row[column])
    except ValueError:
        raise ValueError(f"{column} must be a whole number, got {row[column]!r}") from None


def _optional_float(row: Row, column: str) -> float | None:
    """Like _float, but a blank cell is None: the source does not cover that impact."""
    return None if row[column] == "" else _float(row, column)


def _process(row: Row) -> Process:
    gwp = _float(row, "gwp_kg_co2e")
    energy = _optional_float(row, "energy_mj")
    water = _optional_float(row, "water_l")
    not_covered = tuple(
        name for name, value in (("energy", energy), ("water", water)) if value is None
    )
    return Process(
        row["process_id"], row["category"], row["name"], row["unit"], gwp,
        0.0 if energy is None else energy, 0.0 if water is None else water,
        not_covered, row.get("source", ""),
    )


def _inventory_line(row: Row) -> InventoryLine:
    return InventoryLine(
        row["product_id"], row["product_name"], row["scenario"], _int(row, "line_id"),
        row["stage"], row["process_id"], row["description"],
        _float(row, "quantity_in"), _float(row, "quantity_out"), row["unit"], row["source"],
    )


def _supplier(row: Row) -> Supplier:
    certifications = tuple(c.strip() for c in row["certifications"].split(";") if c.strip())
    return Supplier(
        row["supplier_id"], row["name"], row["process_id"], row["material"], row["region"],
        _float(row, "supply_share_pct"), _float(row, "emission_factor"),
        _float(row, "renewable_pct"), certifications,
    )


def _note(row: Row) -> InterpretationNote:
    if row["impact"] not in IMPACT_NAMES:
        raise ValueError(f"impact must be one of {', '.join(IMPACT_NAMES)}, got {row['impact']!r}")
    return InterpretationNote(
        row["impact"], row["product_id"], row["process_id"], row["stage_label"],
        row["insight"], row["recommendation"],
    )


def _load_project(path: Path) -> Project:
    try:
        data = yaml.safe_load(_read_text(path))
    except yaml.YAMLError as error:
        raise DataError(f"{path.name}: invalid YAML: {error}") from None
    if not isinstance(data, dict):
        raise DataError(f"{path.name}: expected 'key: value' lines")
    return _project(data, path.name)


def _project(data: Mapping[str, Any], source: str) -> Project:
    missing = [key for key in PROJECT_KEYS if key not in data]
    if missing:
        raise DataError(f"{source}: missing key(s): {', '.join(missing)}")
    return Project(**{key: _cell(data[key]) for key in PROJECT_KEYS})


def _text(value: Any) -> str:
    """Turn a YAML scalar into a stripped string (an unquoted date becomes YYYY-MM-DD)."""
    if isinstance(value, date):
        return value.isoformat()
    return "" if value is None else str(value).strip()


def _library_rows(study: Study) -> list[dict[str, Any]]:
    """One row per process, keyed by LIBRARY_FIELDS, with None for an uncovered impact."""
    return [
        dict(zip(LIBRARY_FIELDS, (
            p.process_id, p.category, p.name, p.unit, p.gwp,
            None if "energy" in p.not_covered else p.energy,
            None if "water" in p.not_covered else p.water,
            p.source,
        )))
        for p in study.processes.values()
    ]


def _write_library(study: Study, folder: Path) -> None:
    """Write library.csv; the optional source column appears only if some process has one."""
    cited = any(p.source.strip() for p in study.processes.values())
    header = LIBRARY_FIELDS if cited else LIBRARY_COLUMNS
    _write_csv(folder / LIBRARY_FILE, header, _library_rows(study))


def _write_csv(path: Path, header: Sequence[str], rows: Iterable[Mapping[str, Any]]) -> None:
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(header)
        writer.writerows([row[column] for column in header] for row in rows)
