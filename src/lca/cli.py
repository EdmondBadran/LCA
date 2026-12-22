"""Command-line interface: `lca validate`, `lca run`, `lca import-xlsx`, `lca init` and `lca app`.

Every error meant for the user (LcaError, or a file that cannot be written) becomes one
`error: ...` line on stderr and exit code 1. Strings here stay ASCII on purpose.
"""

import argparse
import importlib.util
import subprocess
import sys
from collections.abc import Sequence
from pathlib import Path

from lca.analysis import analyze, report_files
from lca.calculator import total
from lca.errors import DataError, LcaError
from lca.io import load_study, save_study
from lca.models import Issue, LineResult
from lca.starter import starter_study
from lca.validation import validate
from lca.xlsx_import import import_workbook

DEFAULT_OUT = "out"
DEFAULT_PORT = 8501


def main(argv: Sequence[str] | None = None) -> int:
    """Run the command line and return the exit code (0 ok, 1 error, 2 usage error)."""
    # Windows pipes default to cp1252, which cannot print characters such as arrows.
    sys.stdout.reconfigure(errors="replace")
    sys.stderr.reconfigure(errors="replace")
    args = build_parser().parse_args(argv)
    try:
        return args.handler(args)
    except (LcaError, OSError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1


def build_parser() -> argparse.ArgumentParser:
    """Build the argument parser with its subcommands."""
    parser = argparse.ArgumentParser(
        prog="lca", description="Life-cycle assessment: GWP, energy and water per product."
    )
    commands = parser.add_subparsers(dest="command", required=True)

    check = commands.add_parser("validate", help="check a study folder for data problems")
    check.add_argument("study", help="study folder (project.yaml and CSV files)")
    check.set_defaults(handler=cmd_validate)

    run = commands.add_parser("run", help="calculate impacts and write the dashboard and results")
    run.add_argument("study", help="study folder (project.yaml and CSV files)")
    run.add_argument("--product", help="product id (default: every product)")
    run.add_argument(
        "--scenario",
        help="scenario name (default: every scenario; the interpretation uses the first)",
    )
    run.add_argument("--out", default=DEFAULT_OUT, help="output folder (default: %(default)s)")
    run.set_defaults(handler=cmd_run)

    convert = commands.add_parser("import-xlsx", help="convert the Excel workbook to a study folder")
    convert.add_argument("workbook", help="path to the .xlsx workbook")
    convert.add_argument("--out", required=True, help="study folder to create")
    convert.set_defaults(handler=cmd_import_xlsx)

    start = commands.add_parser("init", help="write a small valid starter study to edit")
    start.add_argument("folder", metavar="DIR", help="study folder to create")
    start.add_argument(
        "--force", action="store_true", help="overwrite the study files in a non-empty folder"
    )
    start.set_defaults(handler=cmd_init)

    app = commands.add_parser("app", help="open the interactive web app (needs Streamlit)")
    app.add_argument(
        "--port", type=int, default=DEFAULT_PORT, help="port to serve on (default: %(default)s)"
    )
    app.set_defaults(handler=cmd_app)

    return parser


def cmd_validate(args: argparse.Namespace) -> int:
    """Print every validation issue and a summary; return 1 if any issue is an error."""
    issues = validate(load_study(Path(args.study)))
    _print_issues(issues)
    errors = _count_errors(issues)
    print(f"{errors} errors, {len(issues) - errors} warnings")
    return 1 if errors else 0


def cmd_run(args: argparse.Namespace) -> int:
    """Calculate a study and write dashboard.html, results.csv and results.xlsx."""
    study = load_study(Path(args.study))
    # Print the issues before analyze can fail on an unknown product or scenario.
    _print_issues(validate(study))
    analysis = analyze(study, args.product, args.scenario)
    errors = _count_errors(analysis.issues)
    if errors:
        raise DataError(f"the study has {errors} validation error(s); no files were written")

    files = report_files(analysis)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    for name, data in files.items():
        (out / name).write_bytes(data)

    _print_totals(analysis.results)
    for name in files:
        print(f"Wrote {out / name}")
    return 0


def cmd_import_xlsx(args: argparse.Namespace) -> int:
    """Convert the Excel workbook into a study folder."""
    study = import_workbook(Path(args.workbook))
    save_study(study, Path(args.out))
    print(
        f"Imported {len(study.processes)} processes, {len(study.inventory)} inventory lines, "
        f"{len(study.suppliers)} suppliers and {len(study.notes)} notes into {args.out}"
    )
    return 0


def cmd_init(args: argparse.Namespace) -> int:
    """Write the starter study into a folder; a non-empty folder needs --force."""
    folder = Path(args.folder)
    if folder.exists() and not folder.is_dir():
        raise DataError(f"{folder} exists and is not a folder")
    if folder.is_dir() and any(folder.iterdir()) and not args.force:
        raise DataError(f"{folder} is not empty; use --force to overwrite the study files in it")
    save_study(starter_study(), folder)
    shown = f'"{folder}"' if " " in str(folder) else str(folder)  # paste-able into a shell
    print(f"Wrote a starter study (5 files) to {folder}")
    print(f"Next: edit the files, then run: lca validate {shown}")
    return 0


def cmd_app(args: argparse.Namespace) -> int:
    """Run the Streamlit web app until it is stopped; return its exit code."""
    if importlib.util.find_spec("streamlit") is None:
        raise DataError('the web app needs Streamlit: pip install -e ".[app]"')
    command = [
        sys.executable, "-m", "streamlit", "run", str(Path(__file__).with_name("app.py")),
        "--server.port", str(args.port), "--browser.gatherUsageStats", "false",
        "--server.showEmailPrompt", "false",
    ]
    try:
        return subprocess.run(command, check=False).returncode
    except KeyboardInterrupt:  # Ctrl+C is the normal way to stop the server
        return 0


def _count_errors(issues: Sequence[Issue]) -> int:
    return sum(1 for issue in issues if issue.level == "error")


def _print_issues(issues: Sequence[Issue]) -> None:
    for issue in issues:
        print(f"{issue.level.upper()} [{issue.code}] {issue.message}")


def _print_totals(results: Sequence[LineResult]) -> None:
    """Print one line of totals per product and scenario."""
    groups: dict[tuple[str, str], list[LineResult]] = {}
    for result in results:
        groups.setdefault((result.line.product_id, result.line.scenario), []).append(result)
    for (product_id, scenario), group in groups.items():
        t = total(group)
        print(
            f"{product_id} ({group[0].line.product_name}) [{scenario}]: GWP {t.gwp:.3f} kg CO2e, "
            f"energy {t.energy:.3f} MJ, water {t.water:.3f} L"
        )
