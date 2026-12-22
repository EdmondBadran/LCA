"""Import the original Excel workbook (LCA Tool.xlsx) into a Study.

The data is imported as found: typos and suspicious values are kept, and the validator
reports them. Only surrounding whitespace is removed.
"""

import math
import re
import warnings
import zipfile
from collections.abc import Iterator
from datetime import date
from pathlib import Path
from typing import Any

from openpyxl import load_workbook
from openpyxl.utils.exceptions import InvalidFileException
from openpyxl.workbook import Workbook
from openpyxl.worksheet.worksheet import Worksheet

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

# Project field -> label in column A of the Goal & Scope sheet.
_PROJECT_LABELS = {
    "title": "project title",
    "functional_unit": "functional unit",
    "system_boundary": "system boundary",
    "audience": "audience",
    "review_type": "review type",
    "owner": "owner",
    "date": "date",
}


def import_workbook(path: Path) -> Study:
    """Read the LCA workbook at `path` into a Study. Raises DataError if it cannot be read."""
    workbook = _open(path)
    project_sheet = _sheet(workbook, "Goal & Scope")
    library_sheet = _sheet(workbook, "Library")
    inventory_sheet = _sheet(workbook, "Inventory")
    supplier_sheet = _sheet(workbook, "Supplier Sheet")
    interpretation_sheet = _sheet(workbook, "Interperation Sheet", "Interpretation Sheet")

    processes = _read_library(library_sheet)
    inventory = _read_inventory(inventory_sheet, processes)
    return Study(
        project=_read_project(project_sheet),
        processes=processes,
        inventory=inventory,
        suppliers=_read_suppliers(supplier_sheet),
        notes=_read_notes(interpretation_sheet, inventory),
    )


def _open(path: Path) -> Workbook:
    """Load a workbook with formulas replaced by their cached values."""
    try:
        with warnings.catch_warnings():
            warnings.filterwarnings("ignore", message="Data Validation extension")
            return load_workbook(path, data_only=True)
    except FileNotFoundError:
        raise DataError(f"workbook not found: {path}") from None
    except (InvalidFileException, zipfile.BadZipFile, KeyError):  # KeyError: a zip, not a workbook
        raise DataError(f"{path.name} is not a valid .xlsx workbook") from None


def _sheet(workbook: Workbook, *names: str) -> Worksheet:
    """Find a sheet by any of `names`, ignoring case and surrounding spaces."""
    by_title = {title.strip().lower(): workbook[title] for title in workbook.sheetnames}
    for name in names:
        if name.lower() in by_title:
            return by_title[name.lower()]
    raise DataError(f"workbook has no sheet named {' or '.join(repr(n) for n in names)}")


def _rows(
    sheet: Worksheet, width: int, stop_at_blank: bool = True
) -> Iterator[tuple[str, tuple[Any, ...]]]:
    """Yield ("<sheet> row <n>", first `width` cells) for each data row below the header.

    With `stop_at_blank`, reading ends at the first row whose column A is blank.
    """
    name = sheet.title.strip()
    for number, row in enumerate(sheet.iter_rows(min_row=2, max_col=width, values_only=True), 2):
        if stop_at_blank and not _text(row[0]):
            return
        yield f"{name} row {number}", row


def _text(value: Any) -> str:
    """A cell as text with surrounding whitespace removed ("" when empty)."""
    return "" if value is None else str(value).strip()


def _number(value: Any, label: str, where: str) -> float:
    """A cell as a finite number; text such as "nan" or "inf" is rejected like any other text."""
    try:
        number = float(value)
    except (TypeError, ValueError):
        number = math.nan
    if not math.isfinite(number):
        raise DataError(f"{where}: {label} must be a number, got {value!r}")
    return number


def _whole_number(value: Any, label: str, where: str) -> int:
    """A cell as a whole number: 1 and 1.0 are accepted, 1.5 is not (it is never rounded)."""
    number = _number(value, label, where)
    if number != int(number):
        raise DataError(f"{where}: {label} must be a whole number, got {value!r}")
    return int(number)


def _read_project(sheet: Worksheet) -> Project:
    fields = {_text(row[0]).lower(): row[1] for _, row in _rows(sheet, 2)}
    values = {}
    for key, label in _PROJECT_LABELS.items():
        if label not in fields:
            raise DataError(f"{sheet.title.strip()}: no '{label}' field")
        value = fields[label]
        values[key] = value.strftime("%Y-%m-%d") if isinstance(value, date) else _text(value)
    return Project(**values)


def _read_library(sheet: Worksheet) -> dict[str, Process]:
    processes: dict[str, Process] = {}
    for where, row in _rows(sheet, 7):
        process = Process(
            process_id=_text(row[0]),
            category=_text(row[1]),
            name=_text(row[2]),
            unit=_text(row[3]),
            gwp=_number(row[4], "GWP", where),
            energy=_number(row[5], "energy", where),
            water=_number(row[6], "water", where),
        )
        if process.process_id in processes:
            raise DataError(f"{where}: duplicate ProcessID {process.process_id!r}")
        processes[process.process_id] = process
    return processes


def _read_inventory(
    sheet: Worksheet, processes: dict[str, Process]
) -> tuple[InventoryLine, ...]:
    """Read the inventory; a blank unit (an empty XLOOKUP result) takes the library unit."""
    lines = []
    for where, row in _rows(sheet, 11):
        process_id = _text(row[5])
        library_unit = processes[process_id].unit if process_id in processes else ""
        lines.append(InventoryLine(
            product_id=_text(row[0]),
            product_name=_text(row[1]),
            scenario=_text(row[2]),
            line_id=_whole_number(row[3], "LineID", where),
            stage=_text(row[4]),
            process_id=process_id,
            description=_text(row[6]),
            quantity_in=_number(row[7], "input quantity", where),
            quantity_out=0.0 if row[8] is None else _number(row[8], "output quantity", where),
            unit=_text(row[9]) or library_unit,
            source=_text(row[10]),
        ))
    return tuple(lines)


def _read_suppliers(sheet: Worksheet) -> tuple[Supplier, ...]:
    """Read columns A-H and J; the workbook's computed columns I and K-N are not imported."""
    suppliers = []
    for where, row in _rows(sheet, 10):
        certifications = (c.strip() for c in _text(row[9]).split(","))
        suppliers.append(Supplier(
            supplier_id=_text(row[0]),
            name=_text(row[1]),
            process_id=_text(row[2]),
            material=_text(row[3]),
            region=_text(row[4]),
            supply_share_pct=_number(row[5], "supply share", where),
            emission_factor=_number(row[6], "emission factor", where),
            renewable_pct=_number(row[7], "renewable %", where),
            certifications=tuple(c for c in certifications if c),
        ))
    return tuple(suppliers)


def _read_notes(
    sheet: Worksheet, inventory: tuple[InventoryLine, ...]
) -> tuple[InterpretationNote, ...]:
    """Read the interpretation notes, working out which product each one is about."""
    notes = []
    for where, row in _rows(sheet, 6, stop_at_blank=False):
        impact, process_id = _text(row[0]).lower(), _text(row[1])
        if not impact or not process_id:
            continue
        if impact not in IMPACT_NAMES:
            raise DataError(f"{where}: unknown impact category {_text(row[0])!r}")
        stage_label = _text(row[2])
        notes.append(InterpretationNote(
            impact=impact,
            product_id=_note_product(where, stage_label, process_id, inventory),
            process_id=process_id,
            stage_label=stage_label,
            insight=_text(row[4]),
            recommendation=_text(row[5]),
        ))
    return tuple(notes)


def _words(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", text.lower())


def _note_product(
    where: str, stage_label: str, process_id: str, inventory: tuple[InventoryLine, ...]
) -> str:
    """Find a note's product from the "(...)" in its stage label, else from its process.

    The last word inside the last parentheses (as in "Component (Laptop)") must be a whole
    word of exactly one product name. Otherwise the process must be used by exactly one product.
    """
    names = {line.product_id: line.product_name for line in inventory}
    bracketed = re.findall(r"\(([^()]*)\)", stage_label)
    label_words = _words(bracketed[-1]) if bracketed else []
    if label_words:
        matches = [pid for pid, name in names.items() if label_words[-1] in _words(name)]
        if len(matches) == 1:
            return matches[0]
    users = {line.product_id for line in inventory if line.process_id == process_id}
    if len(users) == 1:
        return users.pop()
    raise DataError(
        f"{where}: cannot tell which product the note on {process_id} "
        f"({stage_label!r}) is about"
    )
