"""The analysis shared by the command line and the web app: validate, calculate, interpret."""

from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory

from lca.calculator import calculate
from lca.interpretation import interpret
from lca.models import InterpretationRow, Issue, LineResult, Study, SupplierScore
from lca.report import render_dashboard, write_results_csv, write_results_xlsx
from lca.suppliers import score_suppliers
from lca.validation import validate


@dataclass(frozen=True)
class Analysis:
    """A study with its issues and, when it has no errors, its results."""

    study: Study
    issues: tuple[Issue, ...]
    results: tuple[LineResult, ...]  # empty when any issue is an error
    supplier_scores: tuple[SupplierScore, ...]
    interpretation: tuple[InterpretationRow, ...]  # one scenario only

    @property
    def has_errors(self) -> bool:
        """True when a validation error stopped the calculation."""
        return any(issue.level == "error" for issue in self.issues)


def analyze(
    study: Study, product_id: str | None = None, scenario: str | None = None
) -> Analysis:
    """Validate a study and, if it has no errors, calculate and interpret it.

    Raises DataError for an unknown product or scenario. The interpretation covers one
    scenario (the given one, else the first in the results) and the products shown.
    """
    issues = tuple(validate(study))
    scores = tuple(score_suppliers(study.suppliers))
    if any(issue.level == "error" for issue in issues):
        return Analysis(study, issues, (), scores, ())

    results = tuple(calculate(study, product_id, scenario))
    scenario = scenario or results[0].line.scenario
    shown_products = {r.line.product_id for r in results}
    notes = [note for note in study.notes if note.product_id in shown_products]
    interpretation = tuple(interpret(notes, [r for r in results if r.line.scenario == scenario]))
    return Analysis(study, issues, results, scores, interpretation)


def report_files(analysis: Analysis) -> dict[str, bytes]:
    """Render dashboard.html, results.csv and results.xlsx and return their bytes."""
    html = render_dashboard(
        analysis.study, analysis.results, analysis.supplier_scores,
        analysis.interpretation, analysis.issues,
    )
    with TemporaryDirectory() as folder:
        folder_path = Path(folder)
        (folder_path / "dashboard.html").write_text(html, encoding="utf-8")
        write_results_csv(analysis.results, folder_path / "results.csv")
        write_results_xlsx(analysis.results, folder_path / "results.xlsx")
        return {
            name: (folder_path / name).read_bytes()
            for name in ("dashboard.html", "results.csv", "results.xlsx")
        }
