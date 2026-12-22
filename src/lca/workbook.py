"""Read the original "LCA Tool.xlsx" and save each product as a study folder.

Values are copied exactly as they are, mistakes included, so there is always an honest
starting point to compare with.
"""

import csv
import warnings
import zipfile
from pathlib import Path

import yaml
from openpyxl import load_workbook
from openpyxl.utils.exceptions import InvalidFileException

from lca.study import LcaError, number, whole_number

FACTOR_COLUMNS = ("factor_id", "name", "unit", "climate", "energy", "water")
LINE_COLUMNS = ("line_id", "stage", "part", "factor_id", "quantity", "unit", "note")
SUPPLIER_COLUMNS = (
    "supplier_id", "name", "factor_id", "material", "region", "share_percent",
    "emission_factor", "renewable_percent", "certifications",
)


def import_workbook(path: Path, out: Path) -> list[Path]:
    """Write one study folder per product, plus suppliers.csv, and return the folders."""
    book = open_workbook(path)
    scope = {text(row[0]): text(row[1]) for _, row in rows(book, "Goal & Scope")}

    factors = {}
    for where, row in rows(book, "Library"):
        factor_id = text(row[0])
        if factor_id in factors:
            raise LcaError(f"{where}: {factor_id} is listed twice")
        factors[factor_id] = {
            "factor_id": factor_id,
            "name": text(row[2]),
            "unit": text(row[3]),
            "climate": number(row[4], f"{where}: GWP"),
            "energy": number(row[5], f"{where}: energy"),
            "water": number(row[6], f"{where}: water"),
        }

    products: dict[str, dict] = {}
    for where, row in rows(book, "Inventory"):
        if any(mark in text(row[0]) for mark in ("/", "\\", ":", "..")):
            raise LcaError(f"{where}: product id {text(row[0])} cannot be used as a folder name")
        product = products.setdefault(text(row[0]), {"name": text(row[1]), "lines": []})
        factor_id = text(row[5])
        if factor_id not in factors:
            raise LcaError(f"{where}: {factor_id} is not in the Library sheet")
        product["lines"].append({
            "line_id": whole_number(row[3], f"{where}: LineID"),
            "stage": text(row[4]),
            "part": text(row[6]),
            "factor_id": factor_id,
            "quantity": number(row[7], f"{where}: quantity"),
            "unit": text(row[9]) or factors[factor_id]["unit"],
            "note": f"Workbook source: {text(row[10])}",
        })

    folders = []
    for product_id, product in products.items():
        folder = out / product_id
        folder.mkdir(parents=True, exist_ok=True)
        info = {
            "name": product["name"],
            "owner": scope.get("Owner", ""),
            "date": scope.get("Date", "")[:10],
            "functional_unit": "1 unit delivered to the customer",
            "boundary": scope.get("System Boundary", ""),
        }
        (folder / "study.yaml").write_text(
            yaml.safe_dump(info, sort_keys=False, allow_unicode=True), encoding="utf-8"
        )
        used = {line["factor_id"] for line in product["lines"]}
        write_csv(
            folder / "factors.csv", FACTOR_COLUMNS,
            [factor for factor_id, factor in factors.items() if factor_id in used],
        )
        write_csv(folder / "inventory.csv", LINE_COLUMNS, product["lines"])
        folders.append(folder)

    write_csv(out / "suppliers.csv", SUPPLIER_COLUMNS, read_suppliers(book))
    return folders


def read_suppliers(book) -> list[dict]:
    suppliers = []
    for where, row in rows(book, "Supplier Sheet"):
        names = [part.strip() for part in text(row[9]).split(",")]
        suppliers.append({
            "supplier_id": text(row[0]),
            "name": text(row[1]),
            "factor_id": text(row[2]),
            "material": text(row[3]),
            "region": text(row[4]),
            "share_percent": number(row[5], f"{where}: supply share"),
            "emission_factor": number(row[6], f"{where}: emission factor"),
            "renewable_percent": number(row[7], f"{where}: renewable %"),
            "certifications": ";".join(name for name in names if name),
        })
    return suppliers


def open_workbook(path: Path):
    try:
        with warnings.catch_warnings():
            warnings.filterwarnings("ignore", message="Data Validation extension")
            return load_workbook(path, data_only=True)
    except FileNotFoundError:
        raise LcaError(f"workbook not found: {path}") from None
    except (InvalidFileException, zipfile.BadZipFile, KeyError, OSError):
        raise LcaError(f"{Path(path).name} is not a readable .xlsx workbook") from None


def rows(book, title: str):
    """Yield ("<sheet> row <n>", cells) for every row that has something in its first cell."""
    sheets = {name.strip().lower(): book[name] for name in book.sheetnames}
    if title.lower() not in sheets:
        raise LcaError(f"the workbook has no sheet named '{title}'")
    sheet = sheets[title.lower()]
    cells = sheet.iter_rows(min_row=2, min_col=1, max_col=11, values_only=True)
    for index, row in enumerate(cells, start=2):
        if text(row[0]):
            yield f"{title} row {index}", row
        elif any(text(cell) for cell in row):
            raise LcaError(f"{title} row {index}: the first cell is empty")


def text(value) -> str:
    return "" if value is None else str(value).strip()


def write_csv(path: Path, columns: tuple[str, ...], records: list[dict]) -> None:
    with open(path, "w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, columns, lineterminator="\n")
        writer.writeheader()
        writer.writerows(records)
