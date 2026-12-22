"""Write a study's results as tables (CSV and Excel) and as a readable report."""

import csv
import datetime
from pathlib import Path

from jinja2 import Environment, PackageLoader
from openpyxl import Workbook
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from openpyxl.styles import Font

from lca.changelog import by_step, explain_changes
from lca.checks import check_study
from lca.impacts import by_stage, calculate, coverage, largest, summary, total
from lca.scenarios import all_versions
from lca.study import UNITS, Study, load_original
from lca.uncertainty import monte_carlo, sensitivity

COLUMNS = (
    "Line", "Stage", "Part", "Factor", "Amount", "Unit", "Climate (kg CO2e)", "Energy (MJ)",
    "Water (L)", "Quantity source", "Factor source",
)


def result_rows(study: Study) -> list[tuple]:
    """One row per line. An impact without data stays empty instead of showing as zero."""
    return [
        (
            result.line.id, result.line.stage, result.line.part, result.factor.name,
            result.amount, result.line.unit, result.climate, result.energy, result.water,
            result.line.source, result.factor.source,
        )
        for result in calculate(study)
    ]


def write_tables(study: Study, out: Path) -> list[Path]:
    out.mkdir(parents=True, exist_ok=True)
    rows = result_rows(study)

    csv_path = out / "results.csv"
    with open(csv_path, "w", encoding="utf-8-sig", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(COLUMNS)
        writer.writerows([[safe_text(value) for value in row] for row in rows])

    book = Workbook()
    sheet = book.active
    sheet.title = "Results"
    sheet.append(COLUMNS)
    for row in rows:
        sheet.append([safe_text(value) for value in row])
    for cell in sheet[1]:
        cell.font = Font(bold=True)
    for column in "BCD":
        sheet.column_dimensions[column].width = 34
    sheet.freeze_panes = "A2"

    scenarios = book.create_sheet("Scenarios")
    scenarios.append(["Scenario", *(f"{name.title()} ({unit})" for name, unit in UNITS.items())])
    names = {"baseline": "Baseline"} | {row["id"]: row["name"] for row in study.scenarios}
    for key, version in all_versions(study).items():
        scenarios.append([safe_text(names[key]), *summary(calculate(version)).values()])
    scenarios.column_dimensions["A"].width = 34
    for cell in scenarios[1]:
        cell.font = Font(bold=True)

    xlsx_path = out / "results.xlsx"
    book.save(xlsx_path)
    return [csv_path, xlsx_path]


def safe_text(value):
    """Stop a spreadsheet from running text in a data file as a formula."""
    if isinstance(value, str):
        value = ILLEGAL_CHARACTERS_RE.sub("", value)
    if isinstance(value, str) and value.startswith(("=", "+", "-", "@")):
        return "'" + value
    return value


def gather(study: Study, runs: int = 10_000) -> dict:
    """Everything the report shows, calculated once."""
    results = calculate(study)
    versions = all_versions(study)
    spreads = monte_carlo(versions, runs)
    baseline = total(results)

    scenarios = [
        {
            "id": row["id"],
            "name": row["name"],
            "description": row.get("description", ""),
            "climate": total(calculate(versions[row["id"]])),
            "spread": spreads[row["id"]],
        }
        for row in study.scenarios
    ]
    original = load_original(study)
    changes = explain_changes(original, study) if original else []
    # Only a study that has all four phases may say it follows the ISO structure.
    iso_parts = ("goal", "method", "completeness", "consistency", "conclusions")
    return {
        "study": study,
        "results": results,
        "ranked": largest(results),
        "totals": summary(results),
        "stages": by_stage(results),
        "coverage": {name: coverage(results, name) for name in UNITS},
        "baseline": baseline,
        "spread": spreads["baseline"],
        "runs": runs,
        "scenarios": scenarios,
        "swings": sensitivity(study)[:8],
        "original_total": total(calculate(original)) if original else None,
        "changes": changes,
        "steps": by_step(changes),
        "warnings": [issue.message for issue in check_study(study)],
        "units": UNITS,
        "follows_iso": all(study.info.get(part) for part in iso_parts),
    }


def page_environment() -> Environment:
    environment = Environment(
        loader=PackageLoader("lca"), autoescape=True, trim_blocks=True, lstrip_blocks=True
    )
    environment.filters["num"] = readable
    environment.filters["signed"] = lambda value: f"{value:+,.1f}".replace("-", "\u2212")
    environment.filters["share"] = lambda value, whole: 100 * value / whole if whole else 0
    environment.filters["exact"] = exact
    environment.tests["web_link"] = lambda url: str(url).startswith(("https://", "http://"))
    return environment


def write_report(study: Study, out: Path, runs: int = 10_000, facts: dict | None = None) -> Path:
    page = page_environment().get_template("report.html.j2").render(
        **(facts or gather(study, runs)), written=datetime.date.today().isoformat()
    )
    out.mkdir(parents=True, exist_ok=True)
    path = out / "report.html"
    path.write_text(page, encoding="utf-8")
    return path


def exact(value: float, whole: float, sign: bool = False) -> str:
    """Enough decimals that a column adds up: two for a large total, three for a small one."""
    decimals = 2 if abs(whole) >= 10 else 3
    return f"{value:{'+' if sign else ''},.{decimals}f}"


def readable(value: float) -> str:
    """Three significant figures below 100, whole numbers above."""
    return f"{value:,.0f}" if abs(value) >= 100 else f"{value:.3g}"
