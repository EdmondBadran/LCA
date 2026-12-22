# What the system is

Present tense, no history. Reasons are in [MEMORY.md](MEMORY.md); the plan and its open phases are in
[docs/PLAN.md](docs/PLAN.md); user instructions are in [README.md](README.md).

## Stack

Python 3.10+, `openpyxl`, `PyYAML`, `Jinja2`. Tests use `pytest`, style uses `ruff` (100 columns).
GitHub Actions runs both on Python 3.10 to 3.12. Nothing is hosted; there is no database or login.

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
  report.py        CSV, Excel and HTML report (templates/report.html.j2)
  cli.py           run, report, import, suppliers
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
  uncertainty. The seed is fixed at 14044, so results repeat.
- **Scenario quantities** keep the old low/high range in proportion unless the scenario gives its own.
- **Change log.** Compares each line with its `original_line`. Quantity effect uses the old factor,
  then the factor effect uses the new quantity. A changed unit counts wholly as a factor change. A
  difference missing from `changes.csv`, or listed there but not real, is an error.
- **Checks.** Errors stop the calculation, also for scenarios. Freight warns when the implied distance
  passes 30,000 km, using `shipped_mass_kg` or else the sum of the lines in kg.
- **Exports.** Text starting with `=`, `+`, `-` or `@` gets a leading apostrophe.
- **Errors** a user can cause are `LcaError`: one `error:` line, exit code 1.

## Results now

Laptop 135.34 kg CO2e (95% range 118 to 163), bottle 0.166, tire 30.13. Originals: 368.465, 0.6285,
34.395.

## Not done

The animated website and `lca site`, the plain-English walkthrough, publishing. No independent
critical review. Nobody has checked the study against the text of the ISO standards themselves.
