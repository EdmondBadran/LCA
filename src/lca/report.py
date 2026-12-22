"""Write results as a self-contained HTML dashboard, a CSV file and an XLSX workbook."""

import csv
import math
from collections.abc import Sequence
from dataclasses import dataclass
from math import floor, log10
from pathlib import Path

from jinja2 import Environment, PackageLoader, StrictUndefined
from openpyxl import Workbook
from openpyxl.styles import Font

from lca import __version__
from lca.calculator import coverage_gaps
from lca.models import (
    IMPACT_LABELS,
    Impacts,
    InterpretationRow,
    Issue,
    LineResult,
    Study,
    SupplierScore,
)

RESULT_COLUMNS = (
    "product_id", "product_name", "scenario", "line_id", "stage", "process_id", "description",
    "quantity_in", "unit", "gwp_kg_co2e", "energy_mj", "water_l", "gwp_per_output_unit",
    "energy_per_output_unit", "water_per_output_unit", "unit_ok",
)

_STAGE_ORDER = (
    "Raw Material", "Component", "Manufacturing", "Packaging", "Transport", "Resource Use",
    "Use", "End-of-Life",
)
_TOP_N = 10
_MAX_COLUMN_WIDTH = 40


def _num(value: float) -> str:
    """Format a number to 4 significant figures with thousands separators.

    inf, -inf and nan have no digits to round, so they are shown as plain text.
    """
    if not math.isfinite(value):
        return str(value)
    if value == 0:
        return "0"
    decimals = max(0, 3 - floor(log10(abs(value))))
    text = f"{value:,.{decimals}f}"
    return text.rstrip("0").rstrip(".") if "." in text else text


def _pct(share: float) -> str:
    """Format a fraction as a percentage with one decimal."""
    return f"{share:.1%}"


def _share(part: float, whole: float) -> float:
    return part / whole if whole else 0.0


def _stage_key(stage: str) -> tuple[int, str]:
    """Sort key: canonical stages first, in order; other stages after, alphabetically."""
    index = _STAGE_ORDER.index(stage) if stage in _STAGE_ORDER else len(_STAGE_ORDER)
    return index, stage


@dataclass(frozen=True)
class _Stage:
    name: str
    gwp: float
    share: float

    @property
    def bar_width(self) -> float:
        """Bar length in percent, kept within 0-100."""
        return min(max(self.share, 0.0), 1.0) * 100


@dataclass(frozen=True)
class _Contributor:
    rank: int
    result: LineResult
    share: float


@dataclass(frozen=True)
class _Section:
    """Everything the dashboard shows for one product and scenario."""

    product_id: str
    product_name: str
    scenario: str
    totals: Impacts
    stages: list[_Stage]
    contributors: list[_Contributor]
    gaps: dict[str, int]  # impact name -> number of lines whose process does not cover it
    line_count: int


def _section(results: Sequence[LineResult]) -> _Section:
    """Summarise the results of one product and scenario."""
    first = results[0].line
    totals = sum((r.impacts for r in results), Impacts())
    stage_gwp: dict[str, float] = {}
    for r in results:
        stage_gwp[r.line.stage] = stage_gwp.get(r.line.stage, 0.0) + r.impacts.gwp
    stages = [
        _Stage(name, stage_gwp[name], _share(stage_gwp[name], totals.gwp))
        for name in sorted(stage_gwp, key=_stage_key)
    ]
    top = sorted(results, key=lambda r: r.impacts.gwp, reverse=True)[:_TOP_N]
    contributors = [
        _Contributor(rank, r, _share(r.impacts.gwp, totals.gwp))
        for rank, r in enumerate(top, start=1)
    ]
    return _Section(first.product_id, first.product_name, first.scenario, totals, stages,
                    contributors, coverage_gaps(results), len(results))


def _sections(results: Sequence[LineResult]) -> list[_Section]:
    """One section per product and scenario, in first-seen order."""
    groups: dict[tuple[str, str], list[LineResult]] = {}
    for r in results:
        groups.setdefault((r.line.product_id, r.line.scenario), []).append(r)
    return [_section(group) for group in groups.values()]


def _facts(study: Study) -> list[tuple[str, str]]:
    """Label and value pairs describing the study; blank values are left out."""
    p = study.project
    pairs = (
        ("Functional unit", p.functional_unit),
        ("System boundary", p.system_boundary),
        ("Audience", p.audience),
        ("Review", p.review_type),
        ("Owner", p.owner),
        ("Date", p.date),
    )
    return [(label, value) for label, value in pairs if value]


_ENV = Environment(
    loader=PackageLoader("lca", "templates"),
    autoescape=True,
    trim_blocks=True,
    lstrip_blocks=True,
    undefined=StrictUndefined,
)
_ENV.filters["num"] = _num
_ENV.filters["pct"] = _pct


def render_dashboard(
    study: Study,
    results: Sequence[LineResult],
    supplier_scores: Sequence[SupplierScore],
    interpretation: Sequence[InterpretationRow],
    issues: Sequence[Issue],
) -> str:
    """Render the self-contained HTML dashboard (inline CSS and SVG, no scripts)."""
    return _ENV.get_template("dashboard.html.j2").render(
        project=study.project,
        facts=_facts(study),
        issues=issues,
        sections=_sections(results),
        supplier_scores=supplier_scores,
        interpretation=interpretation,
        product_names={line.product_id: line.product_name for line in study.inventory},
        impact_labels=IMPACT_LABELS,
        version=__version__,
    )


def _row(result: LineResult) -> list[object]:
    """One results row in RESULT_COLUMNS order.

    A per-output-unit value is None when absent. An impact the line's process does not cover is
    None too, in both its total and its per-output-unit cell: a blank, never a silent 0.
    """
    line, per_unit = result.line, result.per_output_unit
    covered = tuple(name not in result.not_covered for name in ("gwp", "energy", "water"))
    impacts = result.impacts
    totals = (impacts.gwp, impacts.energy, impacts.water)
    per_unit_values = (per_unit.gwp, per_unit.energy, per_unit.water) if per_unit else (None,) * 3
    return [
        line.product_id, line.product_name, line.scenario, line.line_id, line.stage,
        line.process_id, line.description, line.quantity_in, line.unit,
        *(v if ok else None for v, ok in zip(totals, covered)),
        *(v if ok else None for v, ok in zip(per_unit_values, covered)),
        result.unit_ok,
    ]


def write_results_csv(results: Sequence[LineResult], path: Path) -> None:
    """Write one row per inventory line (UTF-8 with BOM so Excel reads it correctly)."""
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(RESULT_COLUMNS)
        writer.writerows(_row(r) for r in results)


def write_results_xlsx(results: Sequence[LineResult], path: Path) -> None:
    """Write one row per inventory line to a sheet named "Results"."""
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Results"
    sheet.append(list(RESULT_COLUMNS))
    for r in results:
        sheet.append(_row(r))
    for row in sheet.iter_rows(min_row=2):
        for cell in row:
            if isinstance(cell.value, str) and cell.value.startswith("="):
                cell.data_type = "s"  # keep text such as "=1+1" from becoming a formula
    for cell in sheet[1]:
        cell.font = Font(bold=True)
    for column in sheet.columns:
        longest = max(len(str(cell.value)) for cell in column if cell.value is not None)
        sheet.column_dimensions[column[0].column_letter].width = min(longest + 2, _MAX_COLUMN_WIDTH)
    sheet.freeze_panes = "A2"
    workbook.save(path)
