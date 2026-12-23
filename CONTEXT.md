# What the system is

Present tense, no history. Reasons are in [MEMORY.md](MEMORY.md); the plan and its open phases are in
[docs/PLAN.md](docs/PLAN.md); user instructions are in [README.md](README.md), and
[docs/WALKTHROUGH.md](docs/WALKTHROUGH.md) explains the study in plain English (a test checks its numbers).

## Stack

Python 3.10+, `openpyxl`, `PyYAML`, `Jinja2`. Tests use `pytest`, style uses `ruff` (100 columns).
GitHub Actions runs both on Python 3.10 to 3.12, and builds the website from `main` for GitHub Pages
(https://edmondbadran.github.io/LCA/). There is no database or login.

## Layout

```
src/lca/
  study.py         data classes, file loading, LcaError
  impacts.py       quantity x factor, totals, coverage
  scenarios.py     apply a scenario to the baseline
  uncertainty.py   Monte Carlo, sensitivity
  changelog.py     effect of each correction to the original
  checks.py        errors and warnings
  workbook.py      Excel import
  suppliers.py     supplier scorecard
  report.py        CSV and HTML report (templates/report.html.j2)
  screening.py     the Excel workbook with formulas
  library/         86 sourced factors for any product, and the kettle example
  form.py          the program's form: to a study, to files, and back
  app.py           the program's local web server (templates/app.html.j2, app.css, app.js)
  site.py          the website: story, full study and download page (templates/site.*, download.*)
  story.py         the story's scenes and cards (templates/story.*, pictures.html.j2)
  cli.py           app, run, excel, report, site, import, suppliers
studies/laptop     the main study
studies/bottle, studies/tire     smaller examples
studies/original   exact output of `lca import` on the workbook; never edited by hand
tests/             one file per module, plus test_studies.py for the published numbers
```

## Behaviour worth knowing

- **Scaling.** A line with `per = year` counts `service_years` times. Every other line counts
  `service_years / life_years` times.
- **Blank energy or water** loads as `None`, is left out of totals and lowers the coverage figure.
  Coverage is measured as a share of climate impact.
- **Uncertainty.** Quantities are triangular (low, quantity, high). Factors are lognormal with the
  published value as median; variance is 0.0006 plus the pedigree variances. Energy and water have no
  uncertainty. A factor with `climate_low` and `climate_high` uses that as its 95% range instead of the
  scores. The seed is fixed at 14044, so results repeat.
- **Scenario quantities** keep the old low/high range in proportion unless the scenario gives its own.
- **Change log.** Compares each line with its `original_line`. Quantity effect uses the old factor,
  then the factor effect uses the new quantity. A changed unit counts wholly as a factor change; spelling
  (`cm^2`, `cm2`) does not count as one. A
  difference missing from `changes.csv`, or listed there but not real, is an error.
- **Checks.** Errors stop the calculation, also for scenarios. Freight warns when the implied distance
  passes 30,000 km, using `shipped_mass_kg` or else the sum of the lines in kg.
- **ISO sentence.** The report prints it only when the study has a goal, method, completeness check,
  consistency check and conclusions. The bottle and tire do not.
- **Output** goes to `out/<study>` unless `--out` is given.
- **Excel workbooks.** `lca excel` writes a study as `lca-screening.xlsx`; `lca site` writes
  `lca-laptop.xlsx` and `lca-blank.xlsx`. Every result is a formula, and the program's result is stored
  with it, so previews and protected view show numbers. The formulas avoid functions newer than Excel
  2007. Yellow cells are inputs; helper columns are hidden. On a computer with Excel, a test recalculates
  the file and compares. The Corrections sheet and the figures from the random runs are fixed records.
- **Program.** `lca app` serves one page on 127.0.0.1, port 14044 or a free one. It refuses other host
  names and requests without the token in its page. The page sends the whole form after each change;
  `form.py` leaves out incomplete lines and names them. All calculation is in Python. The live range uses
  1,000 runs, the report 5,000. A decimal comma is read as a point; `1,000`
  and `1.000,5` are refused as ambiguous. `1.000` is read as one.
- **Saved studies** are normal study folders under `my-studies` (change it with `--folder`). Whatever
  cannot be counted yet goes to `unfinished.json` as typed; the command line only warns about it, and the
  report lists it under limitations. All files are replaced together or not at all. A new study never overwrites
  an existing folder. Files, columns and `study.yaml` entries that
  the program does not know are kept. Its own report leaves out the change log and benchmarks.
- **Factor library.** `library/factors.csv` has a `group` column for the picker. A test keeps shared
  factors equal to the laptop's. A study's own value wins over the library's when they differ.
- **Program download.** `lca site` packs `lca-program.zip` from a fixed list, without the studies.
  `docs/PROGRAM.md` becomes its README. `start.bat` and `start.sh` install it in its own folder and run
  the code of that folder, so a newer version can be unzipped over an older one.
- **Moving around the pages.** The story and the full study each have a bar of links that marks the part
  being read. In the program, a
  removed part, scenario or check can be put back with Undo, the browser's Back button returns to the
  previous phase, and the plate of the part being edited lights up.
- **Website.** `lca site` writes `index.html` (the story), `study.html` (every chart, the method and the
  sources), the reports and the tables to `site/`. Python draws every chart finished; `site.js` only
  replays them and runs the scenario chooser.
- **Story.** One drawing stays in view, and each text waits beside it until the next pushes it away.
  On a phone the drawing fills the space above the text and grows between two texts; the two never overlap. Each part of the text has a scene, worked
  out in Python: where every slab stands and how thick it is. `story.js` moves the slabs to the scene of
  the text being read: the laptop opens when the page loads, comes apart into layers that keep their own
  colour, and a correction is a block that slides off or lands. The lines in the last scene are the first
  150 test runs the program made. In two parts
  the scroll also goes through the layers one by one, and a guide under the text names the one it has
  reached. Pressing a slab, a coloured word, the guide or a correction opens a card with the sum and its sources. The
  corrections are drawn at a smaller scale, and only in the order of `changes.csv`. With reduced motion the
  drawing changes without moving; without JavaScript each part shows its own drawing and the cards are
  text at the end. The drawing needs the laptop's part names and correction steps, so other products get
  an error. Supplier scores are not on it.
- **Scenarios** need different names and may change each line once, because Excel looks both up by name.
- **Unknown keys** in `scenarios.yaml` are errors, so a typo cannot pass as "no change".
- **Exports.** Text starting with `=`, `+`, `-` or `@` gets a leading apostrophe.
- **Errors** a user can cause are `LcaError`: one `error:` line, exit code 1.

## Results now

Laptop 135.34 kg CO2e (95% range 117 to 167), bottle 0.166, tire 30.13, kettle example 217. Originals: 368.465, 0.6285,
34.395.

## Not done

Energy and water corrections are not itemised in the change log. No independent critical review. The program has not run on macOS or Linux. Energy and water
cannot be entered in it. Nobody has checked the study against the text of the ISO standards themselves.
