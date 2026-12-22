# Using the LCA Tool for your own project

This guide takes you from an empty folder to results for your own product. You supply two things:
a **library** (the impact of one unit of each material, energy source and transport mode you use)
and an **inventory** (how much of each goes into your product). The tool multiplies them, adds them
up per life-cycle stage and checks the data for common mistakes. Suppliers and interpretation notes
are optional.

This is a screening tool. It is good for finding hotspots and comparing options early; it is not
ISO 14040/44 certified. Read [Limits](#limits) before you rely on a number.

The commands below were run as shown. On macOS and Linux the paths in the output use `/` instead of
`\`. Install the tool first: see [Install](../README.md#install) in the README.

## 1. Start from the starter study

```
$ lca init my-study
Wrote a starter study (5 files) to my-study
Next: edit the files, then run: lca validate my-study

$ lca validate my-study
0 errors, 0 warnings

$ lca run my-study
P1 (Example product) [Base]: GWP 5.700 kg CO2e, energy 70.500 MJ, water 18.100 L
Wrote out\dashboard.html
Wrote out\results.csv
Wrote out\results.xlsx
```

The starter study has one product (`P1`), one scenario (`Base`), three generic processes
(`ELECTRICITY_KWH`, `STEEL_KG`, `TRUCK_TKM`), and no suppliers or notes. Its boundary is
`Cradle-to-Gate`. Every number and name in it is a placeholder, not data. It passes every check,
so a warning that appears after you edit it comes from your edit.

`lca init` stops if the folder already has files in it:

```
$ lca init my-study
error: my-study is not empty; use --force to overwrite the study files in it
```

`lca init my-study --force` rewrites the five study files and leaves any other file in the folder
alone.

## 2. Edit the study

A study is a folder of five files (the columns are listed in the sections below). Edit them in
either of two ways.

**In a spreadsheet or text editor.** Open the CSV files in Excel, LibreOffice or any editor. Save
as UTF-8 (in Excel: "CSV UTF-8"). Columns are matched by header name, so their order does not
matter. A number cell must contain a number: write `0`, not an empty cell. Blank rows are skipped.

**In the web app.**

```
$ lca app
```

The app opens in your browser. Use `--port N` if port 8501 is taken.

1. In the sidebar choose "Open study folder", type the folder's path under "Study folder" and click
   "Load". A full path is safest; a relative path is taken from the folder where you ran `lca app`.
2. Edit the tables in the Inventory, Library, Suppliers, Interpretation and Goal & Scope tabs. An
   edit that cannot be read (text in a number column, a repeated `process_id`) shows a message and
   keeps the last valid results.
3. Results and Checks update as you edit. To keep your work, type a folder under "Save study to
   folder" and click "Save study". Edits are lost when you close the tab if you do not save.

## 3. Goal and scope: `project.yaml`

All seven keys are required. They are text for the report; only `system_boundary` affects a check.

| Key | What to write |
|---|---|
| `title` | Name of the study |
| `functional_unit` | The thing every quantity refers to, for example `1 water bottle delivered to the customer`. Write your inventory quantities for exactly this amount. |
| `system_boundary` | Which life-cycle stages the study covers, for example `Cradle-to-Gate` (raw materials up to the factory gate, plus any transport you list). Text containing "grave" is read as cradle-to-grave, and the tool then warns if there are no Use or End-of-Life lines. |
| `audience` | Who will read the results |
| `review_type` | For example `Internal review` |
| `owner` | Who is responsible for the study |
| `date` | `YYYY-MM-DD` |

## 4. The library: `library.csv`

One row per process. The three factor columns are the impact of **one unit** of that process.

| Column | Meaning |
|---|---|
| `process_id` | Unique id that the inventory refers to. The example uses capitals and underscores, such as `STEEL_KG`. |
| `category` | Free text for grouping, for example Material, Energy, Transport |
| `name` | A readable name. Put the dataset or region here if it helps, for example `Electricity, grid average, Germany`. |
| `unit` | The unit the factors refer to, for example `kg`, `kWh`, `tonne-km`, `L`, `cm^2` |
| `gwp_kg_co2e` | Global warming potential: kilograms of CO2 equivalent per unit |
| `energy_mj` | Energy per unit, in megajoules (1 kWh is 3.6 MJ) |
| `water_l` | Water per unit, in litres |

Things to know:

- **Where the numbers come from.** Take them from an LCA database, a published environmental
  product declaration (EPD) or a supplier's data. The tool does not choose a method for you. For
  example, which time horizon the GWP uses, whether the energy is primary or final energy, and whether
  the water is consumption or withdrawal all depend on your source. Use the same choices for every
  row, and write them down.
- **Units must match exactly.** The `unit` of an inventory line has to equal the library `unit` of
  its process, character for character (`kWh` is not `KWH`). The tool never converts units; if your
  library is per kg, enter grams as `0.25` kg.
- **Factors may be negative.** A negative factor is a credit, for example the avoided production
  of new steel when scrap is recycled. Add a library row such as
  `RECYCLING_CREDIT_KG,Credit,Steel scrap recycling credit,kg,-0.9,-10.0,-1.0` (invented numbers,
  for illustration) and an inventory line that uses it with a positive quantity. Adding a 0.5 kg
  line with that process to the starter study changed the result from `GWP 5.700 kg CO2e` to
  `GWP 5.250 kg CO2e`. Quantities may not be negative (`NEGATIVE_QUANTITY`); credits belong in the
  factor. Two side effects: the dashboard shows a negative stage as a negative number with an
  empty bar, and the `DOMINANT_LINE` check divides by the net total, so a credit can push another
  line over 50% (in that run the steel line went from 47% to 51% and was flagged).
- **The library has no source column.** Cite factor sources on the inventory lines (next section).
- Library rows that no line uses are harmless.

## 5. The inventory: `inventory.csv`

One row per life-cycle line.

| Column | Meaning |
|---|---|
| `product_id`, `product_name` | The product the line belongs to. Repeat them on every line of that product. |
| `scenario` | A name for one version of the product, such as `Base` or `Recycled aluminium` |
| `line_id` | A whole number, unique within a product and scenario |
| `stage` | Life-cycle stage. The standard ones are Raw Material, Component, Manufacturing, Packaging, Transport, Resource Use, Use and End-of-Life. Any other name is accepted with a warning. |
| `process_id` | Must exist in the library |
| `description` | What the line is |
| `quantity_in` | Amount in `unit`. The line's impact is `quantity_in` times the library factor. |
| `quantity_out` | Output amount, used only for a per-output-unit figure in `results.csv`; it never changes the totals. Use `0` if you do not need it. |
| `unit` | Must equal the library unit of `process_id` |
| `source` | Where the quantity and the factor come from |

**Scenarios.** To compare options, give the same `product_id` a second scenario name and list its
lines again, for example with recycled instead of primary aluminium. `lca run` reports every
scenario; the interpretation table covers one (the first, or the one you pick with `--scenario`).

**Transport.** Transport is a quantity in `tonne-km`: the mass moved in tonnes times the distance in
kilometres. Typing a distance (km) where tonne-km belongs is an easy slip, and a small one in the
quantity becomes a large one in the result; the `DOMINANT_LINE` check often catches it.

### Cite a source on every line

Fill `source` on every inventory line, with enough detail that someone else could find the same
number. The factor and the quantity can come from different places, so say both when they do.

| Where it came from | Example `source` text |
|---|---|
| A database factor | `<database> <version>, "<dataset name>", <region>` |
| A published EPD | `EPD <programme> no. <number>, <product>, valid to <year>` |
| A supplier | `Supplier data sheet, <supplier>, <date>` |
| A measurement | `Meter reading, <site>, <month year>` |
| An estimate | `Estimate: <assumption>; to be checked` |
| Quantity and factor differ | `qty: bill of materials rev C; factor: <database> <version>, "<dataset>"` |

Two limits to know. The `source` text is stored in `inventory.csv` only; it is not copied into
`dashboard.html` or the results files, so keep the study folder together with the results. And
the tool does not check sources: the bundled example names ecoinvent and GaBi in its `source`
column, but its emission factors have not been verified. Copy the habit, not the numbers.

## 6. Suppliers and interpretation notes (optional)

Both files may hold only their header row, as the starter's do.

**`suppliers.csv`** scores your suppliers on a 0-100 sustainability index (ESI) and shows a risk
level. It does not change your totals. Columns: `supplier_id`, `name`, `process_id` (must exist in
the library), `material`, `region`, `supply_share_pct` (0-100), `emission_factor`, `renewable_pct`
(0-100), `certifications` (separated by `;`). The formula and its limits are in the README.

**`interpretation.csv`** attaches your own insight and recommendation to a hotspot. Columns:
`impact` (`gwp`, `energy` or `water`), `product_id`, `process_id` (must exist in the library),
`stage_label`, `insight`, `recommendation`. The dashboard shows each note next to its share of that
product's impact, with a data-quality flag: above 15% High, 5% or more Medium, otherwise Low.

## 7. Check, calculate and read the results

```
$ lca validate my-study
0 errors, 0 warnings
```

`lca validate` lists every problem at once. Fix errors first, then look at each warning. With
errors, `lca run` writes nothing:

```
$ lca run broken --out out2
error: the study has 2 validation error(s); no files were written
ERROR [UNKNOWN_PROCESS] product P1, scenario Base, line 1: process 'STEEL_KGG' is not in the library
ERROR [UNIT_MISMATCH] product P1, scenario Base, line 2 (ELECTRICITY_KWH): unit 'KWH' does not match library unit 'kWh'
WARNING [DOMINANT_LINE] product P1, scenario Base, line 2 (ELECTRICITY_KWH) is 67% of GWP; check its quantity and unit
```

(That study was the starter with a typo in one process id and `kWh` written as `KWH`.) The same
issues appear in the dashboard's Validation section and in the app's Checks tab.

### How to read the Checks

An **error** means the numbers cannot be trusted or cannot be calculated: `lca validate` exits with
code 1 and `lca run` stops. A **warning** means the numbers are calculated but one thing deserves a
second look.

| Code | Level | What it tells you | What to do |
|---|---|---|---|
| `EMPTY_INVENTORY` | error | There are no inventory lines | Add lines |
| `UNKNOWN_PROCESS` | error | A line's `process_id` is not in the library | Fix the typo or add the process |
| `UNIT_MISMATCH` | error | The line's unit differs from the library unit | Make them identical; convert the quantity yourself if needed |
| `DUPLICATE_LINE` | error | A `line_id` appears twice for one product and scenario | Renumber |
| `NEGATIVE_QUANTITY` | error | A quantity is below zero | Use a positive quantity, and a negative library factor for a credit |
| `SUPPLIER_UNKNOWN_PROCESS` | error | A supplier points at a process that is not in the library | Fix the id |
| `NOTE_UNKNOWN_PROCESS` | error | An interpretation note points at a process that is not in the library | Fix the id |
| `SHARE_RANGE` | error | A supplier percentage is outside 0-100 | Correct the value |
| `UNKNOWN_STAGE` | warning | The stage is not one of the eight standard names | Fix a typo, or keep your own stage name on purpose (it sorts last) |
| `BOUNDARY_GAP` | warning | The boundary says "grave" but there are no Use or End-of-Life lines | Add those lines, or change the boundary to what you really cover |
| `DOMINANT_LINE` | warning | One line is more than 50% of a product's GWP in a scenario (needs 2+ lines) | Re-check that line's quantity and unit; it is often a unit slip. If it is correct, leave it. |

A dominant line is not always wrong: a steel product may really be mostly steel. The check asks you
to look, not to change the number.

### The results

`lca run` prints one line per product and scenario (three decimals) and writes three files into
`--out` (default `out`):

- `dashboard.html`: one self-contained page (no scripts, no network). Open it in a browser. It shows
  the study facts, the checks, and for each product and scenario the totals, GWP by stage and the top
  contributors, then the supplier table and the interpretation table.
- `results.csv`: one row per inventory line with its GWP, energy and water. It has a byte-order mark,
  so Excel opens it with the right encoding.
- `results.xlsx`: the same rows as a workbook.

```
$ lca run my-study --out results
P1 (Example product) [Base]: GWP 5.700 kg CO2e, energy 70.500 MJ, water 18.100 L
Wrote results\dashboard.html
Wrote results\results.csv
Wrote results\results.xlsx
```

The app's Results tab shows the same numbers with a chart and download buttons for these files.

## Limits

- **Screening, not certification.** The tool is not ISO 14040/44 certified and has had no
  independent critical review. Do not use its numbers for public claims or for comparisons you
  publish.
- **Your result is only as good as your factors.** The tool checks arithmetic, units and links
  between files. It cannot tell whether a factor is right, current or suitable for your product.
- **Three impact categories.** GWP, energy and water. No other categories, no weighting, no
  uncertainty analysis.
- **No allocation, no unit conversion.** If a process serves several products, split it in the
  inventory yourself.
- **The example is a demonstration.** Its emission factors are unverified and it has three
  suspicious transport quantities; see Known limitations in the README.
- **Supplier scores are a ranking aid.** The index compares emission factors across different units
  and does not enter the totals.
- **The interpretation table covers one scenario.**

## A hosted copy of the app

If you use a copy of the app that someone else hosts, "Open study folder" and "Save study" act on the
server's files, not on your computer. For your own data, run `lca app` on your own machine so that
your study folders are the ones you see in your file manager.
