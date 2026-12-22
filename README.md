# LCA Tool

[![CI](https://github.com/EdmondBadran/LCA/actions/workflows/ci.yml/badge.svg)](https://github.com/EdmondBadran/LCA/actions/workflows/ci.yml)
[![Licence: MIT](https://img.shields.io/badge/licence-MIT-blue.svg)](LICENSE)

A life-cycle assessment (LCA) calculator in Python. You give it an inventory of materials, energy and
transport for one or more products, plus a library of impact factors. It returns global warming
potential (kg CO2e), energy (MJ) and water (L) per product, scenario and life-cycle stage. It also
checks the data for common mistakes, scores suppliers on a sustainability index, attaches
contribution shares to your interpretation notes, and writes a self-contained HTML dashboard, a CSV
file and an Excel file. It runs from the command line or as a local web app with editable tables.

The tool started as an Excel workbook. This is a tested port that fixes the workbook's calculation
errors (see [Differences from the Excel workbook](#differences-from-the-excel-workbook)) and ships
that workbook's laptop / water bottle / car tire study as a worked example.

It is a screening tool, not a certified method. The emission factors in the example come from the
original workbook and have not been verified (see [Known limitations](#known-limitations)).

![The LCA Tool web app showing results for the laptop](docs/app.png)

## Install

Python 3.10 or newer.

```
git clone https://github.com/EdmondBadran/LCA.git
cd LCA
python -m venv .venv
.venv\Scripts\activate          # macOS / Linux: source .venv/bin/activate
pip install -e .                # command line only
pip install -e ".[app]"         # adds the web app (Streamlit)
```

## Quickstart: command line

Check the bundled example, then calculate it:

```
$ lca validate examples/laptop-bottle-tire
WARNING [BOUNDARY_GAP] system boundary is 'Cradle-to-Grave' but the inventory has no Use or End-of-Life lines
WARNING [DOMINANT_LINE] product LAP-13-ALU, scenario Base, line 9 (SHIP_TKM_OCEAN) is 65% of GWP; check its quantity and unit
WARNING [DOMINANT_LINE] product PET-1.5L, scenario Base, line 6 (TRUCK_TKM_EUO06) is 72% of GWP; check its quantity and unit
0 errors, 3 warnings

$ lca run examples/laptop-bottle-tire
(the same three warnings as above)
LAP-13-ALU (13-inch Laptop (aluminum unibody)) [Base]: GWP 368.465 kg CO2e, energy 5801.800 MJ, water 184.500 L
PET-1.5L (1.5 L PET Water Bottle) [Base]: GWP 0.628 kg CO2e, energy 10.632 MJ, water 0.428 L
TIRE-205-55R16 (Passenger Car Tire 205/55R16) [Base]: GWP 34.395 kg CO2e, energy 707.000 MJ, water 229.050 L
Wrote out\dashboard.html
Wrote out\results.csv
Wrote out\results.xlsx
```

Open `out/dashboard.html` in any browser. It is one file with inline CSS and SVG, no scripts and no
network access. The command line prints three decimals, so the bottle's 0.6285 kg CO2e shows as
0.628; the CSV and the app carry the full value.

| Command | What it does |
|---|---|
| `lca validate STUDY` | Lists every data problem at once. Exit code 1 if any is an error. |
| `lca run STUDY [--product ID] [--scenario NAME] [--out DIR]` | Calculates and writes `dashboard.html`, `results.csv` and `results.xlsx` (default `--out out`). Without `--product` it covers every product. Writes nothing if validation finds an error. |
| `lca import-xlsx WORKBOOK --out DIR` | Converts a workbook laid out like the original (sheets Goal & Scope, Library, Inventory, Supplier Sheet, Interperation Sheet) into a study folder. |
| `lca init DIR [--force]` | Writes a small valid starter study to edit. Refuses a non-empty `DIR` unless `--force`, which rewrites the five study files and leaves other files alone. |
| `lca app [--port N]` | Starts the web app (default port 8501). Needs the `app` extra. |

Errors are one line on stderr, for example `error: study folder not found: nope`, with exit code 1.
A usage mistake exits with 2.

### Importing the original workbook

```
$ lca import-xlsx "LCA Tool.xlsx" --out my-study
Imported 26 processes, 23 inventory lines, 17 suppliers and 10 notes into my-study
```

The importer copies the data as found, typos included. Running `lca validate my-study` on the
imported original reports one error, a process-id typo in the workbook that broke the supplier link:

```
ERROR [SUPPLIER_UNKNOWN_PROCESS] supplier S-BEKAERT: process 'STEEL_WIRE_KG' is not in the library
1 errors, 3 warnings
```

The bundled example in `examples/laptop-bottle-tire` is that workbook with three typos corrected
(listed below).

## Quickstart: web app

```
pip install -e ".[app]"
lca app
```

The app opens in your browser (Streamlit, default http://localhost:8501).

- **Sidebar.** Choose the study: the bundled example, an uploaded Excel workbook (read by the same
  importer as `import-xlsx`), or a study-folder path. Pick a product and a scenario. "Save study"
  writes the current state to a folder; it asks for confirmation before overwriting an existing study.
- **Results.** GWP, energy and water cards, a GWP-by-stage chart, the top contributors, and
  downloads of `dashboard.html`, `results.csv` and `results.xlsx`.
- **Inventory, Library, Suppliers, Interpretation.** Editable tables. Add and delete rows. In
  Inventory the stage is picked from a list, while `process_id` is typed as free text (so a process
  added in Library can be used at once) and the Checks tab flags any unknown id. Suppliers also
  shows ESI scores, Interpretation shows contribution shares.
- **Goal & Scope.** The project fields.
- **Checks.** Validation errors and warnings.

Every edit is rebuilt through the same row builders the CSV loader uses, so an invalid edit shows a
message and the last valid results stay on screen. Edits live in the session until you save. If the
study has validation errors, Results says so and points to Checks; nothing is calculated until they
are fixed. The numbers come from the same code as the command line.

The bundled example is found relative to the repository, so a non-editable install shows only the
upload and folder options. `streamlit_app.py` at the repository root is the entry point for hosting on
Streamlit Community Cloud; no demo is hosted yet.

### Hosting a public demo

Set the environment variable `LCA_HOSTED=1` before starting the app. The "Open study folder" and
"Save study" controls are then hidden, because they read and write the server's own filesystem.
Visitors still upload workbooks and download the results.

## Use it for your own project

```
lca init my-study         # a small valid study with placeholder data
lca validate my-study     # 0 errors, 0 warnings until you change something
lca run my-study          # dashboard.html, results.csv and results.xlsx in out/
lca app                   # edit the study in the browser (or edit its CSV files directly)
```

Replace the placeholder processes and inventory lines with your own, citing a source on every line.
[docs/USING_YOUR_OWN_DATA.md](docs/USING_YOUR_OWN_DATA.md) is the full guide: what each column
means, units, how to cite sources, negative factors for credits, how to read the checks, and the
limits of a screening tool.

## The worked example

`examples/laptop-bottle-tire` holds three products, one scenario (`Base`), 23 inventory lines, 26
library processes and 17 suppliers. Totals, worked out by hand and pinned by the regression tests:

| Product | GWP (kg CO2e) | Energy (MJ) | Water (L) |
|---|---:|---:|---:|
| 13-inch laptop, aluminium unibody (`LAP-13-ALU`) | 368.465 | 5,801.8 | 184.5 |
| 1.5 L PET water bottle (`PET-1.5L`) | 0.6285 | 10.632 | 0.42765 |
| Passenger car tire 205/55R16 (`TIRE-205-55R16`) | 34.395 | 707.0 | 229.05 |

Laptop GWP by stage: Raw Material 11.88, Component 113.1, Manufacturing 3.0, Packaging 0.35,
Transport 240.135.

## Study folder layout

A study is a folder. Columns are matched by header name, so their order does not matter. Files are
UTF-8, with or without the byte-order mark Excel adds ("CSV UTF-8"). Surrounding spaces are trimmed
and blank rows are skipped. A number cell must contain a number: write `0`, not an empty cell.

```
my-study/
  project.yaml        required
  library.csv         required
  inventory.csv       required
  suppliers.csv       optional
  interpretation.csv  optional
```

**`project.yaml`**: `title`, `functional_unit`, `system_boundary`, `audience`, `review_type`,
`owner`, `date` (all required).

**`library.csv`**: one row per process, factors per one unit.

| Column | Meaning |
|---|---|
| `process_id` | Unique id, referenced by the other files |
| `category` | Free text, for example Material, Energy, Transport |
| `name` | Human-readable name |
| `unit` | Unit the factors refer to, for example `kg`, `kWh`, `tonne-km` |
| `gwp_kg_co2e`, `energy_mj`, `water_l` | Impact per one unit |

**`inventory.csv`**: one row per life-cycle line.

| Column | Meaning |
|---|---|
| `product_id`, `product_name` | The product this line belongs to |
| `scenario` | Scenario name, for example `Base` |
| `line_id` | Whole number, unique within a product and scenario |
| `stage` | Life-cycle stage (see below) |
| `process_id` | Must exist in the library |
| `description` | What the line is |
| `quantity_in` | Amount in `unit`; the line's impact is `quantity_in x factor` |
| `quantity_out` | Output amount, used only for the per-output-unit figure; `0` for none |
| `unit` | Must equal the library unit of `process_id` |
| `source` | Where the quantity or factor comes from |

Stages are open-ended. The standard ones, in report order, are Raw Material, Component,
Manufacturing, Packaging, Transport, Resource Use, Use and End-of-Life. Any other name is accepted
with a warning and sorts after them.

**`suppliers.csv`**: `supplier_id`, `name`, `process_id`, `material`, `region`, `supply_share_pct`
(0-100), `emission_factor`, `renewable_pct` (0-100), `certifications` (separated by `;`).

**`interpretation.csv`**: `impact` (`gwp`, `energy` or `water`), `product_id`, `process_id`,
`stage_label`, `insight`, `recommendation`.

## How the numbers are computed

- **Line impact** = `quantity_in x factor`, for each of GWP, energy and water. Stage and product
  totals are sums of line impacts, so the stages always add up to the product total.
- **Supplier ESI** (0-100) = 0.5 x renewable % + 0.3 x certification score + 0.2 x emission-factor
  score. Certification score is 50 per certification, capped at 100. The emission-factor score is
  min-max scaled across all suppliers: the lowest factor scores 100, the highest 0, and everyone gets
  50 if all factors are equal. Result rounded half-up to one decimal. Risk: below 40 High, below 70
  Medium, otherwise Low.
- **Interpretation share** = the note's process impact divided by that product's total impact in
  one scenario. Data-quality flag: above 15% High, 5% or more Medium, otherwise Low.

`lca validate` and `lca run` report these checks:

| Code | Level | Raised when |
|---|---|---|
| `EMPTY_INVENTORY` | error | The inventory has no lines |
| `UNKNOWN_PROCESS` | error | A line's `process_id` is not in the library |
| `UNIT_MISMATCH` | error | A line's `unit` differs from the library unit |
| `DUPLICATE_LINE` | error | The same product, scenario and `line_id` appears twice |
| `NEGATIVE_QUANTITY` | error | `quantity_in` or `quantity_out` is below zero |
| `SUPPLIER_UNKNOWN_PROCESS` | error | A supplier's `process_id` is not in the library |
| `NOTE_UNKNOWN_PROCESS` | error | An interpretation note's `process_id` is not in the library |
| `SHARE_RANGE` | error | `supply_share_pct` or `renewable_pct` is outside 0-100 |
| `UNKNOWN_STAGE` | warning | A stage is not one of the standard eight |
| `BOUNDARY_GAP` | warning | The boundary says "grave" but there are no Use or End-of-Life lines |
| `DOMINANT_LINE` | warning | One line is more than 50% of a product's GWP in a scenario (2+ lines) |

## Differences from the Excel workbook

The port does not reproduce the workbook's numbers; it fixes the errors found when the workbook was
read cell by cell. Each one changed a result or hid a problem.

1. **Output quantity was counted twice.** The workbook's line total was `quantity x factor` plus a
   second term (output quantity x the per-output-unit impact) that equals the first, so every line
   with an output quantity (all Manufacturing lines) counted double. Now a line is
   `quantity_in x factor`; the output quantity only feeds the per-output-unit figure.
2. **Stages were cut off.** The Dashboard listed a fixed set of stages without Component and
   Resource Use, so the stages shown did not add up to the total (laptop: 258.365 shown against a
   total of 371.465). Stage names are now trimmed and the list comes from the data.
3. **The unit check could never fail.** The inventory's unit column was a lookup of the library unit,
   so it always matched. The check now compares the line's own unit with the library unit. A line
   with an unknown process was silently left out of the totals; it is now a validation error.
4. **Interpretation shares mixed products and the quality flag was wrong.** Shares were divided by
   the total of all products; they are now per product and scenario. The flag compared the share to
   `5` instead of `5%`, so nothing could ever be Medium. The laptop battery (11.8% in the workbook,
   13.0% of the laptop's GWP per product) was flagged Low and is now Medium.
5. **Supplier ESI scaled on four suppliers.** The emission-factor score used the minimum and maximum
   of the first four supplier rows only, so a supplier with a lower factor scored above 100 on that
   component. It now uses all suppliers (S-Hydro: 96.2 in the workbook, 95.7 here).
6. **Resulting totals.** The workbook's figures against this tool's; the gap is fix 1, because the
   Manufacturing lines are the only ones with an output quantity:

| Product | Workbook GWP | This tool |
|---|---:|---:|
| Laptop | 371.465 | 368.465 |
| Water bottle | 0.6705 | 0.6285 |
| Car tire | 35.27 | 34.395 |

Typos corrected in the shipped example data: `STEER_WIRE_KG` to `STEEL_WIRE_KG` in the library and
inventory (the supplier sheet already said STEEL, so the supplier link had never matched),
`ELEC_NO_KWG` to `ELEC_NO_KWH` (unused), and the certification `IS014001` to `ISO14001`. Every other
value is as entered, including the three transport quantities discussed below.

## Known limitations

- **The ESI emission-factor score compares different units.** Suppliers of kg, kWh and cm^2
  processes are ranked on one scale. The workbook's author marked the ESI as work in progress; treat
  it as a ranking aid, not a measurement.
- **Three transport quantities look like distances typed as tonne-km.** They are kept as entered and
  documented here, not corrected:
  - laptop ocean freight, 20,000 tonne-km (about 40 expected); 65% of the laptop's GWP;
  - bottle truck leg, 5 tonne-km for a bottle of about 50 g (that would be about 100,000 km); 72% of
    the bottle's GWP;
  - tire truck leg, 50 tonne-km for a tire of about 12 kg (about 4,200 km); 13% of the tire's GWP.

  The validator flags the first two as `DOMINANT_LINE`. The third is not flagged.
- **The example has no Use or End-of-Life data.** The project says Cradle-to-Grave, so the results
  cover raw materials to delivery only, and `BOUNDARY_GAP` warns about it.
- **Supplier emission-factor overrides are not part of the calculation.** The workbook never used
  them and supply shares do not sum to 100% per process. They feed supplier scoring only.
- **The example's emission factors are unverified.** They come from the original workbook, where the
  `source` column names ecoinvent and GaBi; no dataset or version was checked here.
- **Scope.** GWP, energy and water only; no uncertainty analysis; not ISO 14040/44 certified.
- **`results.csv` is written as plain text.** Excel can evaluate a cell that starts with `=` when it
  opens a CSV; `results.xlsx` stores such text as text.
- **The interpretation table covers one scenario** (the one selected, or the first).

## Project layout

```
src/lca/          the package (calculation, validation, scoring, I/O, reports, CLI, web app)
  templates/      dashboard.html.j2, the HTML dashboard template
tests/            one test module per source module, plus fixtures (the original workbook)
examples/         laptop-bottle-tire, the worked example study
docs/             USING_YOUR_OWN_DATA.md (user guide), the design spec (docs/superpowers/specs),
                  app screenshot
.github/          workflows/ci.yml, the CI workflow
streamlit_app.py  entry point for hosting the web app
pyproject.toml    package metadata; extras: app (Streamlit), dev (pytest, ruff, Streamlit)
```

More: [docs/USING_YOUR_OWN_DATA.md](docs/USING_YOUR_OWN_DATA.md) is the guide for your own data,
[CONTEXT.md](CONTEXT.md) describes how the system works now, [MEMORY.md](MEMORY.md) records
why it was built this way and which options were rejected, and the design spec is in
[docs/superpowers/specs/2026-12-12-lca-tool-design.md](docs/superpowers/specs/2026-12-12-lca-tool-design.md).

## Development

```
pip install -e ".[dev]"
pytest -q
ruff check .
```

GitHub Actions runs both on Python 3.10, 3.11 and 3.12 for every push and pull request.
[CONTRIBUTING.md](CONTRIBUTING.md) has the conventions and the pull-request checklist.

## Licence

MIT. See [LICENSE](LICENSE).
