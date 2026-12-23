# A laptop's footprint, from spreadsheet to full study

I started with an Excel workbook that put a 13-inch laptop at 368 kg CO2e, once a double count in its
formulas was fixed (it showed 371). This project is what happened when I took that number seriously. The corrected answer is **135 kg CO2e over four years of
use**, with a 95% range of 117 to 167.

**[See the two-minute story](https://edmondbadran.github.io/LCA/)**, or
[assess your own product](https://edmondbadran.github.io/LCA/download.html). New to life-cycle
assessment? Read the [walkthrough](docs/WALKTHROUGH.md), ten minutes in plain English.

The study is structured following ISO 14040 and ISO 14044. It is a screening study, nobody independent
has reviewed it, and it makes no claim to meet every requirement of the standards.

## What was wrong with 368

| Step | Effect (kg CO2e) |
|---|---:|
| Original workbook, with its double counting fixed | 368.46 |
| Sea freight was a distance typed as tonne-km | -239.29 |
| The battery was ten times too large | -43.20 |
| Display, charger, keyboard and small modules were missing | +46.40 |
| Use was missing | +20.58 |
| End-of-life was missing | +1.71 |
| Chip factor replaced | -26.40 |
| Other factors replaced with published ones | +7.07 |
| **This study** | **135.34** |

The steps add up apart from rounding. The report calculates this table from the two sets of data, and stops with an error if a change is not
explained.

## What the study found

- Making the laptop is about 83% of the footprint. Use is 15%, freight 1% and end-of-life 1%.
- The display and the chips are about half of the total.
- Keeping the laptop six years instead of four saves 35 kg, even with a new battery. That beats
  recycled aluminium (17 kg) and low-carbon assembly (2.5 kg).
- Flying it to Europe adds 17 kg.

Published results for similar laptops are 161 kg (Apple, 2020) and 200 kg (Fraunhofer IZM for
Framework, 2022). The report explains the gaps. Both flew their laptop, Framework counted five years on
the US grid, and I leave out small electronic parts, cooling and soldering, so my figure is more likely
low than high. About three quarters of it uses data from the Framework study, so that comparison is not
an independent check.

## Run it

Python 3.10 or newer.

```
git clone https://github.com/EdmondBadran/LCA.git
cd LCA
python -m venv .venv
.venv\Scripts\activate          # macOS and Linux: source .venv/bin/activate
pip install -e .

lca run studies/laptop          # check, calculate, save results.csv
lca excel studies/laptop        # write the screening workbook, out/laptop/lca-screening.xlsx
lca report studies/laptop       # write the full report to out/laptop/report.html
```

| Command | What it does |
|---|---|
| `lca app` | Opens the program for any product in your browser |
| `lca run STUDY` | Checks the data, prints the result and saves a CSV table |
| `lca excel STUDY` | Writes an Excel workbook that calculates by itself |
| `lca report STUDY` | Writes the report: goal, inventory, impacts, interpretation, change log |
| `lca site STUDY` | Builds the animated website for the laptop study |
| `lca import WORKBOOK --out DIR` | Turns the original Excel workbook into study folders |
| `lca suppliers FILE` | Scores suppliers, as the workbook did |

To build the website and open it from `site/index.html`:

```
lca site studies/laptop --examples studies/bottle studies/tire
```

## Assess your own product

There are two ways, and the website's download page explains both step by step.

**The program.** `lca app` opens it in your browser; without the command line, double-click `start.bat`
(Windows) or run `sh start.sh` (macOS, Linux). It leads through the four phases of ISO 14040, brings 86
factors with their sources, recalculates while you type, and writes the report and an Excel workbook. It
runs only on your computer and sends nothing anywhere. Press "Open the kettle example" to look around.

**The Excel workbook.** `lca-blank.xlsx` has the same factors and three example lines to overwrite. Yellow
cells are yours to fill in; everything else is a formula. `lca-laptop.xlsx` is the laptop study in the
same form. Its 95% range is a quick estimate (116 to 166 kg); the program's random runs give 117 to 167.
`lca site` writes both workbooks.

The program saves each study as a folder of text files, which the commands above also read:

| File | Holds |
|---|---|
| `study.yaml` | Goal, scope, assumptions, years of service |
| `factors.csv` | Impact of one unit of each material or service, with source and quality scores |
| `inventory.csv` | How much of each factor the product needs, with a low and high value |
| `scenarios.yaml` | What-if changes |
| `sources.csv` | Citations |
| `changes.csv` | Explanations of corrections to an earlier version (written by hand) |
| `benchmarks.csv` | Published results to compare with (written by hand) |

The checks catch wrong units, missing stages and impossible freight. The last one exists because of
the mistake that made up two thirds of the original result.

## How it works

One rule does most of the work: impact = quantity x factor. On top of that:

- **Functional unit.** Results are for four years of use. A laptop that lasts six years counts for
  four sixths of its production.
- **Uncertainty.** Quantities vary between their low and high value. Factors vary according to five
  data-quality scores (the ecoinvent pedigree matrix) or a known range. 10,000 random runs give the range.
- **Fair scenarios.** Every scenario uses the same random draws as the baseline.
- **Missing data stays missing.** A blank is reported as a gap, never counted as zero.

## Limits

- Climate change is the only category with full coverage. Energy and water are partial, and most of
  those values are unverified estimates from the workbook.
- Known gaps, such as small electronic parts and metal lost in milling, are listed in the report.
- Free data on chips, circuit boards and displays is thin. The chip factor is my own estimate from a
  published range.
- The supplier scores use unverified figures and do not judge the companies named.

## Credits

Contains public sector information licensed under the [Open Government Licence
v3.0](https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/) (UK Government GHG
Conversion Factors 2026). Electricity data from [Ember](https://ember-energy.org/data/yearly-electricity-data/)
and battery data from [Dai et al. (2019)](https://www.mdpi.com/2313-0105/5/2/48), both under
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/); units and totals were adapted. All sources
are listed in `studies/laptop/sources.csv` and `src/lca/library/sources.csv`.

MIT licence. Edmond Badran.
