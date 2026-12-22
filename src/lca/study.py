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
    climate_range: tuple[float, float] | None = None  # known 95% range, used before the scores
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
    check_info(info)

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
        benchmarks=read_benchmarks(folder / "benchmarks.csv"),
    )


def read_benchmarks(path: Path) -> list[dict]:
    rows = optional_rows(path, ("name", "climate"))
    for row in rows:
        number(row["climate"], f"{path}: climate of {row['name'] or 'a row without a name'}")
    return rows


def check_info(info: dict) -> None:
    for key in ("service_years", "life_years", "shipped_mass_kg"):
        if key in info:
            info[key] = above_zero(info[key], f"study.yaml: {key}")
    if not isinstance(info.get("original") or "", str):
        raise LcaError("study.yaml: original must be the path of a study folder")
    for key in ("method", "assumptions", "limitations", "conclusions"):
        if not isinstance(info.get(key) or [], list):
            raise LcaError(f"study.yaml: {key} must be a list")
    for key in ("completeness", "consistency"):
        rows = info.get(key) or []
        if not isinstance(rows, list) or not all(isinstance(row, dict) for row in rows):
            raise LcaError(f"study.yaml: {key} must be a list with item, status and comment")


def load_original(study: Study) -> Study | None:
    """The uncorrected workbook study this one started from, if there is one."""
    if not study.info.get("original"):
        return None
    return load_study(study.folder / study.info["original"])


def read_factor(row: dict, where: str) -> Factor:
    climate = number(row["climate"], f"{where}: climate")
    return Factor(
        id=row["factor_id"],
        name=row.get("name") or row["factor_id"],
        unit=row["unit"],
        climate=climate,
        climate_range=read_range(row, climate, where),
        energy=optional_number(row.get("energy"), f"{where}: energy"),
        water=optional_number(row.get("water"), f"{where}: water"),
        region=row.get("region", ""),
        year=row.get("year", ""),
        source=row.get("source", ""),
        energy_water_source=row.get("energy_water_source", ""),
        quality=read_quality(row.get("quality", ""), where),
        note=row.get("note", ""),
    )


def read_range(row: dict, climate: float, where: str) -> tuple[float, float] | None:
    low = optional_number(row.get("climate_low"), f"{where}: climate_low")
    high = optional_number(row.get("climate_high"), f"{where}: climate_high")
    if low is None and high is None:
        return None
    if low is None or high is None or not 0 < low <= climate <= high:
        raise LcaError(f"{where}: climate must lie between climate_low and climate_high")
    return low, high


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
    seen, names = {"baseline"}, set()
    for scenario in scenarios:
        if not isinstance(scenario, dict) or not scenario.get("id") or not scenario.get("name"):
            raise LcaError(f"{path.name}: every scenario needs an id and a name")
        if not isinstance(scenario["id"], str):
            raise LcaError(f"{path.name}: a scenario id must be text, got {scenario['id']}")
        if scenario["id"] in seen:
            raise LcaError(f"{path.name}: the id '{scenario['id']}' is already taken")
        if scenario["name"] in names:
            raise LcaError(f"{path.name}: two scenarios are called '{scenario['name']}'")
        names.add(scenario["name"])
        check_scenario(scenario, f"{path.name}: scenario {scenario['name']}")
        seen.add(scenario["id"])
    return scenarios


def check_scenario(scenario: dict, where: str) -> None:
    """Refuse unknown words: a typo would otherwise leave the baseline unchanged unnoticed."""
    refuse_unknown(scenario, ("id", "name", "description", "life_years", "lines"), where)
    changes = scenario.get("lines") or []
    if not isinstance(changes, list) or not all(isinstance(change, dict) for change in changes):
        raise LcaError(f"{where}: lines must be a list of changes")
    for change in changes:
        refuse_unknown(change, ("line", "factor", "unit", "quantity", "low", "high"), where)
        if not isinstance(change.get("factor", ""), str):
            raise LcaError(f"{where}: factor must be text")
        whole_number(change.get("line"), f"{where}: line")
    changed = [change["line"] for change in changes]
    if len(set(changed)) < len(changed):
        raise LcaError(f"{where}: the same line is changed twice. Put both changes in one entry")


def refuse_unknown(row: dict, known: tuple[str, ...], where: str) -> None:
    for key in row:
        if key not in known:
            raise LcaError(f"{where}: does not know '{key}'")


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
                if any(raw.get(None) or []):  # a comma in a text cell shifts every later column
                    raise LcaError(
                        f"{path.name} line {reader.line_num}: too many cells. "
                        "Put quotes around text that contains a comma"
                    )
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
    except (yaml.YAMLError, ValueError) as error:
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


def above_zero(value, label: str) -> float:
    result = number(value, label)
    if result <= 0:
        raise LcaError(f"{label} must be more than zero")
    return result
