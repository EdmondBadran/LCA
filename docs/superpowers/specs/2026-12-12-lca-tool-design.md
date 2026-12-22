# LCA Tool: design

Date: 2026-12-12 · Status: approved by Edmond (fix-the-bugs option chosen) · Source: `LCA Tool.xlsx` (8 sheets)

## Intent

Turn the Excel life-cycle-assessment workbook into a Python project fit for a public GitHub repo: clean package, tests, docs, runnable by a stranger in two commands. It is a showcase of sustainability/ESG work, so the numbers must be defensible, not just copied.

## Goals

- Compute GWP (kg CO2e), energy (MJ) and water (L) per product, scenario and life-cycle stage from an inventory and a process library.
- Reproduce every sheet's job: Goal & Scope, Library, Inventory, Calc, Supplier scoring, Interpretation, Dashboard.
- Validate inputs (unit mismatch, unknown ProcessID, supply shares, system-boundary coverage) instead of the workbook's green/red cell.
- Ship the laptop / water bottle / car tire study as the worked example.
- Read the existing workbook (`import-xlsx`) so nothing is retyped.

## Non-goals

- No web app, database, or GUI. No new impact-assessment methods (still GWP, energy, water only).
- Supplier emission-factor overrides do NOT feed the calculation (the workbook never did, and shares do not sum to 100% per process). They stay in supplier scoring only.
- No silent edits to the user's data values (see "Data flags").

## Anti-goals

A faithful port that carries the workbook's bugs; a tool that only works on the example data; heavyweight dependencies.

## Approaches considered

| Option | Trade-off | Verdict |
|---|---|---|
| A. CLI + CSV/YAML inputs + self-contained HTML report | Small, testable, easy to clone and run, works offline | **Chosen** |
| B. Streamlit/web dashboard | Nicer to click, but heavier, harder to test, hosting questions | Rejected for now |
| C. Jupyter notebook | Good for exploration, poor as a reusable tool | Rejected |

Dependencies kept to `openpyxl`, `PyYAML`, `Jinja2` (+ `pytest`, `ruff` for dev). Standard-library `argparse` and `dataclasses`. Python 3.10+.

## Behaviour

### Calculation (bug fixes, decided with Edmond)

1. Line impact = `quantity_input x factor` per category. The workbook added the output-quantity term on top (`W = H*J + P*Q`, where `P*Q = H*J`), so every line with an output quantity (all Manufacturing lines) counted twice. Fixed. Output quantity is used only for "impact per output unit" (`line impact / output qty`, shown when output qty > 0).
2. Stage names are trimmed and the stage list comes from the data, so "Component " and "Resource Use " are no longer dropped. Stage totals always sum to the product total.
3. Unit check compares the inventory line's own unit with the library unit. (In the workbook the inventory unit was an XLOOKUP of the library unit, so the check could never fail.)
4. Interpretation contribution % is scoped to one product and scenario (workbook summed across all products). Data-quality flag uses `>15%` High, `>=5%` Medium, else Low (workbook compared the share to `5`, not `5%`).
5. Supplier ESI score: weights 0.5 renewable %, 0.3 certification, 0.2 emission-factor score (configurable). Factor score is min-max over ALL suppliers (workbook used rows 2-5 only). Certification score = 15 per certification, scaled so 2 certifications = 100, capped at 100. Risk: `<40` High, `<70` Medium, else Low. Known limitation, documented: factors across different process units are compared on one scale (workbook author marked ESI "work in progress").
6. Expected regression value: laptop Base GWP = **368.465 kg CO2e** (workbook showed 371.465 because assembly electricity counted 3.0 twice). Energy and water totals change by the same mechanism; tests pin hand-verified numbers.

### Data flags (reported, not silently changed)

- `SHIP_TKM_OCEAN` 20,000 tonne-km on the laptop is probably km entered as tonne-km (about 40 tonne-km expected). It is 65% of the laptop's GWP. Kept as entered; the validator warns when one line exceeds 50% of a product's total. Two more look like the same slip: bottle truck leg 5 tonne-km for a ~50 g bottle (about 100,000 km; 72% of bottle GWP) and tire truck leg 50 tonne-km for a ~12 kg tire (about 4,200 km). All three are kept and flagged in the README.
- Goal & Scope says cradle-to-grave but the inventory has no Use / End-of-Life lines; validator warns. Stage list is open-ended so those can be added.
- Typos fixed in shipped example data: `IS014001` to `ISO14001`; `ELEC_NO_KWG` (unused) to `ELEC_NO_KWH`; `STEER_WIRE_KG` to `STEEL_WIRE_KG` in library and inventory (the supplier sheet already says STEEL, so the supplier link never matched). `TRUCK_TKM_EUO06` kept as-is because every sheet is consistent with it. Process IDs, trailing spaces ("kWh capacity ") are trimmed on load.
- Supplier `supply_share_pct` and `renewable_pct` outside 0-100 are errors. A per-process "shares sum to 100%" check was dropped: shares are per product (`ELEC_EU_KWH` is 100% for two suppliers serving two products), so it would raise false warnings on the example.

### Interface

```
lca run examples/laptop-bottle-tire --product LAP-13-ALU --scenario Base --out out/
lca validate examples/laptop-bottle-tire
lca import-xlsx "LCA Tool.xlsx" --out examples/laptop-bottle-tire
```

`run` writes `dashboard.html` (self-contained, inline SVG, no CDN), `results.csv` (one row per line) and `results.xlsx`. Without `--product` it covers every product. Dashboard shows key totals, GWP by stage, top contributors (rank, line, GWP), supplier risk table, interpretation table.

### Data layout (a "study" folder)

`project.yaml` (title, functional unit, boundary, audience, review type, owner, date), `library.csv`, `inventory.csv`, `suppliers.csv`, `interpretation.csv` (adds a `product_id` column so contributions are product-scoped).

### Code layout

```
src/lca/  models.py  io.py  library.py  calculator.py  validation.py
          suppliers.py  interpretation.py  report.py  xlsx_import.py  cli.py
          templates/dashboard.html.j2
tests/    one test module per source module + fixtures
examples/laptop-bottle-tire/   docs/   pyproject.toml  README.md  .gitignore
```

Pure functions in `calculator`, `suppliers`, `interpretation` (no file I/O) so they are unit-testable. Frozen dataclasses for models. Errors raise `LcaError` subclasses with row context.

## Constraints

Windows dev machine, Python 3.12 present. Per the author's standing convention: four docs files at the root (the author's private working notes and `ERRORS.md` gitignored before the first commit, `ERRORS.md` becoming committed only if the repo is private, per his rule; `CONTEXT.md`, `MEMORY.md` committed); workbook bugs go in `ERRORS.md`, the decisions above in `MEMORY.md`.

## Calls I made (Edmond can reverse)

MIT licence; `argparse` over Typer; `LCA Tool.xlsx` copied to `tests/fixtures/` as importer fixture (contains owner name and date from Goal & Scope); example data keeps the owner field.

## Left to the builder

Exact HTML styling, CLI help text wording, test fixture details, report column order.

## Web app (added 2026-12-12, approved by Edmond)

**Why.** The static HTML dashboard reads as a website showing results, not a tool you open and use. Edmond chose an interactive local web app (over a desktop window).

**Behaviour.** `lca app` opens a Streamlit app in the browser.
- Sidebar: study source (bundled example, uploaded Excel workbook, or a study-folder path), product and scenario pickers, "Save study to folder".
- Tabs: **Results** (GWP / energy / water metric cards, GWP-by-stage chart, top contributors, downloads of `dashboard.html`, `results.csv`, `results.xlsx`), **Inventory**, **Library**, **Suppliers** (editable table + ESI scores), **Interpretation** (editable notes + contribution shares), **Goal & Scope** (text fields), **Checks** (validation errors and warnings).
- Tables are editable (add/delete rows; process and stage chosen from dropdowns). Every edit rebuilds the study through the same row builders the CSV loader uses. An invalid edit shows a message and the last valid results stay on screen. Edits live in the session until "Save".
- If the study has validation errors, Results says so and points to Checks (nothing is calculated).

**Architecture.** `io.study_to_rows` / `io.study_from_rows` (typed rows for the editors, same validation as CSV), `analysis.analyze` / `analysis.report_files` (shared by the CLI and the app), `app.py` only draws widgets. New CLI command `lca app [--port N]` runs `python -m streamlit run src/lca/app.py`, with a clear message when Streamlit is not installed.

**Calls.** Streamlit pinned `>=1.40` in an optional extra `app`; `streamlit_app.py` and `requirements.txt` (`-e .[app]`) at the repo root so a live demo can later be hosted on Streamlit Community Cloud (Edmond's step, untested here). The bundled example is found relative to the repo, so a non-editable wheel install shows only upload and folder options.

**Non-goals.** Accounts, databases, multi-user editing, hosting, a desktop window.
