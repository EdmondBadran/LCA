"""The `lca` command."""

import argparse
import sys
from pathlib import Path

from lca import __version__
from lca.app import run_app
from lca.checks import check_study
from lca.impacts import by_stage, calculate, summary, total
from lca.report import gather, write_report, write_table
from lca.screening import FILE_NAME, write_workbook
from lca.site import write_site
from lca.study import UNITS, LcaError, Study, load_study
from lca.suppliers import score_suppliers
from lca.workbook import import_workbook


def main(argv: list[str] | None = None) -> int:
    # A Windows console cannot print every character that may appear in a data file.
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")
    args = build_parser().parse_args(argv)
    try:
        args.command(args)
    except LcaError as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    except OSError as error:
        print(f"error: {error.strerror or error}: {error.filename or ''}", file=sys.stderr)
        return 1
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="lca", description="Life-cycle assessment calculator.")
    parser.add_argument("--version", action="version", version=f"lca {__version__}")
    commands = parser.add_subparsers(required=True, metavar="COMMAND")

    app = commands.add_parser("app", help="open the program in your browser")
    app.add_argument("--folder", type=Path, default=Path("my-studies"), help="where studies are saved")
    app.add_argument("--port", type=int, help="fixed port number (14044, or any free one)")
    app.add_argument("--no-browser", action="store_true", help="only print the address")
    app.set_defaults(command=lambda args: run_app(args.folder, args.port, not args.no_browser))

    run = commands.add_parser("run", help="check a study, calculate it and save the results")
    run.add_argument("study", type=Path)
    run.add_argument("--out", type=Path, help="folder for the results (out/<study>)")
    run.set_defaults(command=run_study)

    report = commands.add_parser("report", help="write the full study report as a web page")
    report.add_argument("study", type=Path)
    report.add_argument("--out", type=Path, help="folder for the results (out/<study>)")
    report.add_argument("--runs", type=positive, default=10_000, help="Monte Carlo runs")
    report.set_defaults(command=report_study)

    excel = commands.add_parser("excel", help="write an Excel workbook that calculates by itself")
    excel.add_argument("study", type=Path)
    excel.add_argument("--out", type=Path, help="folder for the results (out/<study>)")
    excel.add_argument("--runs", type=positive, default=10_000, help="Monte Carlo runs")
    excel.set_defaults(command=excel_study)

    site = commands.add_parser("site", help="build the website for the laptop study")
    site.add_argument("study", type=Path)
    site.add_argument("--examples", type=Path, nargs="*", default=[], help="smaller studies to link")
    site.add_argument("--out", type=Path, default=Path("site"))
    site.add_argument("--runs", type=positive, default=10_000, help="Monte Carlo runs")
    site.set_defaults(command=build_site)

    importer = commands.add_parser("import", help="turn the original workbook into study folders")
    importer.add_argument("workbook", type=Path)
    importer.add_argument("--out", type=Path, required=True)
    importer.set_defaults(command=import_studies)

    suppliers = commands.add_parser("suppliers", help="score the suppliers in a suppliers.csv")
    suppliers.add_argument("file", type=Path)
    suppliers.set_defaults(command=show_suppliers)
    return parser


def positive(value: str) -> int:
    try:
        count = int(value)
    except ValueError:
        count = 0
    if count < 1:
        raise argparse.ArgumentTypeError("must be a whole number above zero")
    return count


def checked_study(folder: Path) -> Study:
    """Load a study, print what the checks found and stop if anything is wrong."""
    study = load_study(folder)
    issues = check_study(study)
    for issue in issues:
        print(f"{issue.level.upper()}: {issue.message}")
    if any(issue.level == "error" for issue in issues):
        raise LcaError("fix the errors above first")
    return study


def default_out(study: Study) -> Path:
    """A folder per study, so that one result does not overwrite another."""
    return Path("out") / study.folder.resolve().name


def run_study(args) -> None:
    study = checked_study(args.study)
    results = calculate(study)
    print(f"\n{study.name}: {study.info.get('functional_unit', '')}")
    for category, value in summary(results).items():
        print(f"  {category:<8} {value:>10,.2f} {UNITS[category]}")
    print("\nClimate by stage")
    everything = total(results)
    for stage, value in by_stage(results).items():
        share = value / everything if everything else 0
        print(f"  {stage:<14} {value:>8.2f}  {share:>4.0%}")
    print()
    print(f"Wrote {write_table(study, args.out or default_out(study))}")


def report_study(args) -> None:
    study = checked_study(args.study)
    out = args.out or default_out(study)
    print(f"Wrote {write_report(study, out, args.runs)}")


def excel_study(args) -> None:
    study = checked_study(args.study)
    path = (args.out or default_out(study)) / FILE_NAME
    print(f"Wrote {write_workbook(study, gather(study, args.runs), path)}")


def build_site(args) -> None:
    study = checked_study(args.study)
    examples = [checked_study(folder) for folder in args.examples]
    print(f"Wrote {write_site(study, examples, args.out, args.runs)}")


def import_studies(args) -> None:
    for folder in import_workbook(args.workbook, args.out):
        print(f"Wrote {folder}")


def show_suppliers(args) -> None:
    for supplier in score_suppliers(args.file):
        print(f"{supplier.score:>6.1f}  {supplier.risk:<7} {supplier.name}")
