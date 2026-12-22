"""Load a study: a folder of small CSV and YAML files that describe one product."""

import csv
import math
from dataclasses import dataclass, field
from pathlib import Path

import yaml

CATEGORIES = ("climate", "energy", "water")
UNITS = {"climate": "kg CO2e", "energy": "MJ", "water": "L"}

STAGES = (
    "Raw Material",
    "Component",
    "Manufacturing",
    "Packaging",
    "Transport",
    "Resource Use",
    "Use",
    "End-of-Life",
)


class LcaError(Exception):
    """A problem the user can fix. The command line prints it as a single line."""


@dataclass(frozen=True)
class Factor:
    """Impact of one unit of a material, an energy source or a service.

    A category is None when the source does not cover it. That is not the same as zero.
    """

    id: str
    name: str
    unit: str
    climate: float
    energy: float | None = None
    water: float | None = None
    region: str = ""
    year: str = ""
    source: str = ""
    energy_water_source: str = ""
    quality: tuple[int, ...] = ()
    note: str = ""


@dataclass(frozen=True)
class Line:
    """One row of the inventory: how much of a factor the product needs."""

    id: int
    stage: str
    part: str
    factor_id: str
    quantity: float
    low: float
    high: float
    unit: str
    per_year: bool = False  # counted for each year of use instead of once per product
    original_line: int | None = None
    source: str = ""
    note: str = ""


@dataclass(frozen=True)
class Study:
    folder: Path
    info: dict
    factors: dict[str, Factor]
    lines: list[Line]
    scenarios: list[dict] = field(default_factory=list)
    changes: list[dict] = field(default_factory=list)
    sources: dict[str, dict] = field(default_factory=dict)
    benchmarks: list[dict] = field(default_factory=list)

    @property
    def name(self) -> str:
        return self.info["name"]

    @property
    def service_years(self) -> float:
        """Years of use that the results are given for."""
        return self.info.get("service_years", 1)

    @property
    def life_years(self) -> float:
        """Years one product lasts."""
        return self.info.get("life_years", self.service_years)


def load_study(folder: Path) -> Study:
    folder = Path(folder)
    if not folder.is_dir():
        raise LcaError(f"study folder not found: {folder}")

    info = read_yaml(folder / "study.yaml")
    if not isinstance(info, dict) or not info.get("name"):
        raise LcaError(f"{folder / 'study.yaml'}: 'name' is missing")
    for key in ("service_years", "life_years"):
        if key in info:
            check_years(info[key], f"study.yaml: {key}")

    factors = {}
    for where, row in read_csv(folder / "factors.csv", ("factor_id", "unit", "climate")):
        factor = read_factor(row, where)
        if factor.id in factors:
            raise LcaError(f"{where}: factor {factor.id} is listed twice")
        factors[factor.id] = factor

    needed = ("line_id", "stage", "part", "factor_id", "quantity", "unit")
    lines = [read_line(row, where) for where, row in read_csv(folder / "inventory.csv", needed)]

    scenarios = []
    if (folder / "scenarios.yaml").exists():
        scenarios = read_scenarios(folder / "scenarios.yaml")
    return Study(
        folder=folder,
        info=info,
        factors=factors,
        lines=lines,
        scenarios=scenarios,
        changes=optional_rows(folder / "changes.csv", ("line_id", "kind", "step", "reason")),
        sources={
            row["source_id"]: row
            for row in optional_rows(folder / "sources.csv", ("source_id", "kind", "citation"))
        },
        benchmarks=optional_rows(folder / "benchmarks.csv", ("name", "climate")),
    )


def load_original(study: Study) -> Study | None:
    """The uncorrected workbook study this one started from, if there is one."""
    if not study.info.get("original"):
        return None
    return load_study(study.folder / study.info["original"])


def read_factor(row: dict, where: str) -> Factor:
    return Factor(
        id=row["factor_id"],
        name=row.get("name") or row["factor_id"],
        unit=row["unit"],
        climate=number(row["climate"], f"{where}: climate"),
        energy=optional_number(row.get("energy"), f"{where}: energy"),
        water=optional_number(row.get("water"), f"{where}: water"),
        region=row.get("region", ""),
        year=row.get("year", ""),
        source=row.get("source", ""),
        energy_water_source=row.get("energy_water_source", ""),
        quality=read_quality(row.get("quality", ""), where),
        note=row.get("note", ""),
    )


def read_quality(text: str, where: str) -> tuple[int, ...]:
    """Five scores from 1 (best) to 5 (worst), such as "2 1 3 1 1"."""
    if not text:
        return ()
    scores = text.split()
    if len(scores) != 5 or any(score not in "12345" for score in scores):
        raise LcaError(f"{where}: quality needs five scores from 1 to 5, got '{text}'")
    return tuple(int(score) for score in scores)


def read_line(row: dict, where: str) -> Line:
    quantity = number(row["quantity"], f"{where}: quantity")
    low = optional_number(row.get("low"), f"{where}: low")
    high = optional_number(row.get("high"), f"{where}: high")
    original = row.get("original_line")
    if row.get("per", "") not in ("", "unit", "year"):
        raise LcaError(f"{where}: per must be 'unit' or 'year', got '{row['per']}'")
    return Line(
        id=whole_number(row["line_id"], f"{where}: line_id"),
        stage=row["stage"],
        part=row["part"],
        factor_id=row["factor_id"],
        quantity=quantity,
        low=quantity if low is None else low,
        high=quantity if high is None else high,
        unit=row["unit"],
        per_year=row.get("per") == "year",
        original_line=whole_number(original, f"{where}: original_line") if original else None,
        source=row.get("source", ""),
        note=row.get("note", ""),
    )


def read_scenarios(path: Path) -> list[dict]:
    scenarios = read_yaml(path) or []
    if not isinstance(scenarios, list):
        raise LcaError(f"{path.name}: expected a list of scenarios")
    seen = {"baseline"}
    for scenario in scenarios:
        if not isinstance(scenario, dict) or not scenario.get("id") or not scenario.get("name"):
            raise LcaError(f"{path.name}: every scenario needs an id and a name")
        if scenario["id"] in seen:
            raise LcaError(f"{path.name}: the id '{scenario['id']}' is already taken")
        seen.add(scenario["id"])
    return scenarios


def read_csv(path: Path, needed: tuple[str, ...]) -> list[tuple[str, dict]]:
    """Return ("file line n", row) pairs, with spaces trimmed and empty rows skipped."""
    try:
        with open(path, encoding="utf-8-sig", newline="") as file:
            reader = csv.DictReader(file)
            columns = [(name or "").strip() for name in reader.fieldnames or []]
            reader.fieldnames = columns
            missing = [name for name in needed if name not in columns]
            if missing:
                raise LcaError(f"{path.name}: missing column {', '.join(missing)}")
            rows = []
            for raw in reader:
                row = {key: (value or "").strip() for key, value in raw.items() if key}
                if any(row.values()):
                    rows.append((f"{path.name} line {reader.line_num}", row))
            return rows
    except FileNotFoundError:
        raise LcaError(f"file not found: {path}") from None
    except (UnicodeDecodeError, csv.Error) as error:
        raise LcaError(f"cannot read {path.name}: {error}") from None


def optional_rows(path: Path, needed: tuple[str, ...]) -> list[dict]:
    return [row for _, row in read_csv(path, needed)] if path.exists() else []


def read_yaml(path: Path):
    try:
        return yaml.safe_load(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise LcaError(f"file not found: {path}") from None
    except (yaml.YAMLError, UnicodeDecodeError) as error:
        reason = str(error).splitlines()[0]
        raise LcaError(f"cannot read {path.name}: {reason}") from None


def number(value, label: str) -> float:
    try:
        result = float(value)
    except (TypeError, ValueError):
        result = math.nan
    if not math.isfinite(result):
        raise LcaError(f"{label} must be a number, got '{value}'")
    return result


def optional_number(value, label: str) -> float | None:
    return None if value in (None, "") else number(value, label)


def whole_number(value, label: str) -> int:
    result = number(value, label)
    if result != int(result):
        raise LcaError(f"{label} must be a whole number, got '{value}'")
    return int(result)


def check_years(value, label: str) -> float:
    years = number(value, label)
    if years <= 0:
        raise LcaError(f"{label} must be more than zero")
    return years
