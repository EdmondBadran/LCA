# LCA Tool: what the system is

Present tense. What is true right now. No history, no justification: reasoning lives in
[MEMORY.md](MEMORY.md). Incidents are kept in `ERRORS.md`, which is gitignored (the repo is public)
and exists only in the local working copy. User-facing description, CSV columns and example numbers
are in [README.md](README.md); this file does not repeat them.

## Stack

- **Language:** Python 3.10+ (3.12 on the development machine, Windows 11). Package `lca-tool`
  0.1.0 (`lca.__version__`), src layout, built with setuptools. Licence MIT.
- **Runtime dependencies:** `openpyxl`, `PyYAML`, `Jinja2`; standard-library `argparse`, `csv`,
  `dataclasses`. No pandas in the core.
- **Optional extra `app`:** Streamlit >= 1.40 (pulls in pandas). Imported only by `src/lca/app.py`
  and `streamlit_app.py`.
- **Dev extra:** `pytest`, `ruff` (line length 100), Streamlit (for `streamlit.testing.v1.AppTest`).
- **CI:** GitHub Actions (`.github/workflows/ci.yml`), on every push and pull request: Python
  3.10, 3.11 and 3.12 on ubuntu-latest, `pip install -e ".[dev]"`, then `ruff check .` and
  `pytest -q`.
- **Package metadata:** `pyproject.toml` carries the readme, author (Edmond Badran), keywords,
  classifiers (no `License ::` classifier; `license` is the text "MIT") and project URLs (Homepage,
  Source, Issues on `github.com/EdmondBadran/LCA`).
- **Hosting / auth / database:** none. Everything runs locally on files.

## Folder structure

```
src/lca/
  errors.py          LcaError, DataError, UnknownProcessError
  models.py          frozen dataclasses; IMPACT_NAMES, IMPACT_LABELS
  io.py              load_study, save_study; study_to_rows, study_from_rows (editor rows)
  calculator.py      calculate, total, by_stage, by_process, top_contributors, STAGE_ORDER
  validation.py      validate
  suppliers.py       score_suppliers (ESI), round_half_up
  interpretation.py  interpret
  analysis.py        analyze, report_files (shared by the CLI and the app)
  report.py          render_dashboard, write_results_csv, write_results_xlsx
  xlsx_import.py     import_workbook
  starter.py         starter_study (used by lca init)
  cli.py             argparse CLI: validate, run, import-xlsx, init, app
  app.py             Streamlit UI; draws widgets only
  templates/dashboard.html.j2
streamlit_app.py     `from lca.app import main; main()`, entry point for hosting
requirements.txt     `-e .[app]`
tests/               one module per source module, test_example_study.py, test_init.py (the
                     starter study and `lca init`), fixtures/LCA Tool.xlsx
examples/laptop-bottle-tire/   project.yaml + four CSV files
docs/                USING_YOUR_OWN_DATA.md (user guide), superpowers/specs, superpowers/plans,
                     app.png
.github/workflows/ci.yml
CONTRIBUTING.md      dev setup, conventions, pull-request checklist
```

## Data model

```
Study            project: Project; processes: dict[process_id, Process]
                 inventory, suppliers, notes: tuples (so Study == Study works)
Process          process_id, category, name, unit, gwp, energy, water   (per one unit)
InventoryLine    product_id, product_name, scenario, line_id (int), stage, process_id,
                 description, quantity_in, quantity_out, unit, source
Supplier         supplier_id, name, process_id, material, region, supply_share_pct,
                 emission_factor, renewable_pct, certifications (tuple of str)
InterpretationNote  impact ("gwp" | "energy" | "water"), product_id, process_id, stage_label,
                 insight, recommendation
Project          title, functional_unit, system_boundary, audience, review_type, owner, date
Impacts          gwp (kg CO2e), energy (MJ), water (L); supports +, scaled(k), get(name)
LineResult       line, impacts, per_output_unit (Impacts | None), unit_ok
Issue            level ("error" | "warning"), code, message
SupplierScore    supplier, certification_score, factor_score, esi, risk
InterpretationRow  note, share (0-1), data_quality
StudyRows        project (dict), library, inventory, suppliers, notes (lists of dicts)
Analysis         study, issues, results, supplier_scores, interpretation; has_errors
```

`Study.product_ids()` and `Study.scenarios()` return first-seen order. Every model is immutable.

## Subsystem behaviour

**Loading (`io.py`).** `load_study` needs the folder, `project.yaml`, `library.csv` and
`inventory.csv`; `suppliers.csv` and `interpretation.csv` may be absent (empty tuples). CSV is read as
UTF-8 with the BOM tolerated; headers and cells are stripped, columns are matched by header name,
extra columns are ignored, a missing column raises `DataError` naming the file, rows with all cells
empty are skipped and short rows are padded. A cell that does not parse as a number, a blank
number cell included, raises `DataError("<file> line N: ...")` with N the physical line (header is
line 1). A duplicate `process_id` raises `DataError`. `project.yaml` is read with `yaml.safe_load`;
each value becomes a stripped string and a date becomes `YYYY-MM-DD`; a missing key raises
`DataError` naming the file. `save_study` writes the same five files (CSV with LF line endings) and
`certifications` joined by `;`; loading its output returns an equal `Study`.

**Row conversion (`io.py`).** `study_to_rows` returns typed rows (floats, integer `line_id`,
certifications as `A;B`). `study_from_rows` accepts any cell type: `None`, NaN and `""` become `""`,
an integral float in `line_id` becomes `"1"`, everything else is `str(value)` stripped, all-empty rows
are skipped. It reuses the CSV row builders, so a bad value raises
`DataError("<table> row N: ...")` with table one of `library`, `inventory`, `suppliers`,
`interpretation` and N the 1-based position; duplicate `process_id` and a missing project key raise
`DataError`.

**Calculation (`calculator.py`).** `calculate(study, product_id=None, scenario=None)` returns one
`LineResult` per inventory line, in file order, filtered by product and scenario. Line impact is
`quantity_in x factor` per category. `per_output_unit` is the line impact divided by `quantity_out`
when `quantity_out > 0`, else `None`. `unit_ok` is `line.unit == process.unit`. An unknown process
raises `UnknownProcessError` naming product, scenario and line; an unknown product or scenario
raises `DataError("unknown product: ...")` / `"unknown scenario: ..."`. `by_stage` orders stages by
`STAGE_ORDER` (Raw Material, Component, Manufacturing, Packaging, Transport, Resource Use, Use,
End-of-Life), then any other stage alphabetically; `by_process` keeps first-seen order;
`top_contributors` sorts descending by one impact.

**Validation (`validation.py`).** `validate(study, dominant_share=0.5)` returns every issue at once and
never raises on bad data. The codes and their meaning are the table in [README.md](README.md). A
`DOMINANT_LINE` needs a group of 2+ lines with a positive total; lines whose process is unknown are
left out of that sum. `BOUNDARY_GAP` fires when the boundary text contains "grave". The validator
keeps its own copy of the eight standard stage names so it does not import the calculator.

**Supplier scoring (`suppliers.py`).** Formula and thresholds as in the README. Weights are an
`EsiWeights` value (0.5 / 0.3 / 0.2 by default). The factor score is 50 for every supplier when all
factors are equal, including a single supplier. ESI is rounded half-up to one decimal after reading
the value at 15 significant digits (Excel `ROUND`). Output keeps the input order.

**Interpretation (`interpretation.py`).** `interpret(notes, results)` expects results of ONE scenario.
The share is taken within the note's product only and is 0.0 when that total is 0 or the product has
no lines. Note order is preserved.

**Analysis (`analysis.py`).** `analyze(study, product_id=None, scenario=None)` runs `validate`. With
an error issue it returns empty `results` and `interpretation` (supplier scores are still computed);
otherwise it runs `calculate` and interprets one scenario (the given one, else the first in the
results) using only notes for products present in the results. `report_files(analysis)` returns the
bytes of `dashboard.html`, `results.csv` and `results.xlsx`.

**Reports (`report.py`).** The dashboard is one UTF-8 HTML file: inline CSS, inline SVG bars, no
`<script>`, no `<link>`, all text auto-escaped. It shows the project facts, the issues, and per
product-and-scenario: key totals, GWP by stage, top ten GWP contributors; then the supplier table and
the interpretation table. `results.csv` has the 16 `RESULT_COLUMNS`, UTF-8 with BOM, per-output
columns blank when `None`; text is written as is, so a cell starting with `=` is not neutralised.
`results.xlsx` has one sheet `Results` with a bold, frozen header row, column widths capped at 40,
and text starting with `=` stored as text.

**Workbook import (`xlsx_import.py`).** `import_workbook` reads cached cell values
(`data_only=True`), so the workbook must have been saved by Excel. Sheets are found ignoring case and
surrounding spaces: Goal & Scope, Library, Inventory, Supplier Sheet, Interperation Sheet (the
corrected spelling is also accepted). A missing sheet, a missing file, or a file that is not a valid
`.xlsx` raises `DataError`. Strings are stripped; nothing else is changed, typos included.
Inventory `unit` is the workbook's cached unit lookup, else the library unit. Each note's
`product_id` comes from the last parenthesis of its stage label, else from the single product whose
inventory uses the process, else `DataError`.

**CLI (`cli.py`).** `main(argv)` returns 0 (ok), 1 (any `LcaError` or `OSError`, printed as
`error: <message>` on stderr) or 2 (usage error, from argparse). It reconfigures stdout and stderr
with `errors="replace"` first, and its own strings are ASCII. `validate` prints
`LEVEL [CODE] message` per issue and `N errors, M warnings`. `run` prints warnings, stops with exit 1
and writes nothing if any error exists, otherwise writes the three files into `--out` (default `out`)
and prints one totals line per product and scenario (three decimals) and the three paths.
`init DIR [--force]` writes `starter_study()` with `save_study` (five files, missing parent folders
created), then prints `Wrote a starter study (5 files) to DIR` and a `Next:` line with the
`lca validate` command (the path is double-quoted when it contains a space). It raises `DataError`
(exit 1) when `DIR` exists and is not a folder, or is a folder with any entry in it and `--force` is
absent; an existing empty folder is accepted. `--force` rewrites the five study files and leaves
other files in `DIR` alone.
`app [--port N]` runs `python -m streamlit run src/lca/app.py --server.port N
--browser.gatherUsageStats false` (default port 8501); without Streamlit installed it raises
`DataError` with the install command.

**Starter study (`starter.py`).** `starter_study()` returns a `Study` that `validate` reports with
no issues at all (0 errors, 0 warnings) and that `lca run` calculates. Project: title "My first LCA
study", boundary `Cradle-to-Gate` (a boundary containing "grave" would trigger `BOUNDARY_GAP`),
owner "Your name", date today (ISO). Library: `ELECTRICITY_KWH` (kWh, 0.4 kg CO2e), `STEEL_KG` (kg,
1.8), `TRUCK_TKM` (tonne-km, 0.1), each with placeholder energy and water factors. Inventory: one
product `P1` ("Example product"), scenario `Base`, three lines using each process once (steel 1.5
kg, electricity 5 kWh, truck 10 tonne-km), `quantity_out` 0, every `source` the text "Placeholder:
replace with your own source ...". GWP is 5.7 kg CO2e, with the lines at 47%, 35% and 18%, so no
line passes the 50% `DOMINANT_LINE` threshold. No suppliers, no notes.

**User guide (`docs/USING_YOUR_OWN_DATA.md`).** Walks a newcomer from `lca init` to results:
editing the files or using the app, what each file and column means, library factors and units,
negative factors as credits, citing a source on every inventory line, how to read each check code,
the limits of a screening tool, and the hosted-app note (Open study folder and Save act on the
server's filesystem). The commands and outputs it quotes were run against the code. The `source`
text is kept in `inventory.csv` only; it is not copied into the dashboard or the results files.

**Web app (`app.py`).** Wide layout, title "LCA Tool". The sidebar offers the bundled example (only
when `examples/laptop-bottle-tire` exists next to the source tree), an uploaded `.xlsx` (written to a
temporary folder under its original filename and imported), or a study-folder path with a Load
button; selectboxes "Product" and "Scenario" (scenarios follow the product; always a concrete pair);
a Save field that asks for confirmation when the folder already holds `project.yaml`. Tabs: Results
(three metric cards, GWP-by-stage bar chart, top ten contributors, three download buttons), Inventory,
Library, Suppliers (with ESI scores), Interpretation (with contribution shares), Goal & Scope, Checks.
Table editors are fed the rows captured at load time, never their own output; a load counter is part
of each widget key. Edited rows go through `study_from_rows`; a failing edit shows the message and
keeps the last valid study. A study with errors shows no metrics and points to Checks. Every
`LcaError` or `OSError` is shown with `st.error`. All imports in `app.py` are absolute.

## Status

- **Done:** the core (loading, calculation, validation, supplier scoring, interpretation, reports,
  workbook import, `validate` / `run` / `import-xlsx`); the example study with hand-computed
  regression totals; README, licence, these docs.
- **Done, reuse and presentation:** `lca init` and `starter.py` (the starter study has 0 errors and
  0 warnings and runs), the CI workflow, `CONTRIBUTING.md`, `docs/USING_YOUR_OWN_DATA.md`, package
  metadata, README badges and the "Use it for your own project" section. These were checked against
  the code: `lca init` then `lca validate` prints `0 errors, 0 warnings`, and `lca app` answers its
  health check.
- **Built by the web-app plan (Tasks 10, 11):** row conversion and `analysis.py`; `app.py`,
  `streamlit_app.py` and `lca app`. Those sections were written from the plan while the tasks were
  still in progress; check them against the code before trusting them.
- **Not done:** Use and End-of-Life data for the example; verification of the example's emission
  factors; `results.csv` neutralisation of text starting with `=`; carrying each inventory line's
  `source` into the dashboard and results files; the screenshot `docs/app.png` (added after the app
  is run in a browser); a hosted demo; uncertainty analysis and further impact categories. The CI
  workflow has not run on GitHub yet because the repository has not been pushed.
- **Waiting on Edmond:** go-ahead for the first commit and for creating and pushing
  `github.com/EdmondBadran/LCA`; whether to correct the three suspicious transport quantities (needs
  his source data); a source check of the emission factors; a Streamlit Community Cloud account if
  he wants a hosted demo.
