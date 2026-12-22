# LCA Tool: decisions and roads not taken

Why the system is the way it is, and what was deliberately rejected. It stops the same argument being
had four times and makes reversing a call cheap when it turns out wrong. All decisions below were
taken on 2026-12-12 unless stated. What the system does now is in [CONTEXT.md](CONTEXT.md); the
defects that led to several of these calls were logged locally in `ERRORS.md`, which is gitignored
because the repo is public.

Not the same thing as Claude's own memory directory: that one is about the work and the person, this
one is about the product.

## The tool fixes the workbook's errors instead of reproducing its numbers

**Decision.** Calculation, checks and scoring follow what the workbook meant, not what its formulas
did. The laptop's Base GWP is 368.465 kg CO2e, not the workbook's 371.465.

**Why.** The workbook counted every Manufacturing line twice, left two stages off its Dashboard,
could not fail its unit check, and scaled supplier scores on four suppliers. This is a showcase of
sustainability work published on GitHub, so its numbers have to be defensible.

**Rejected:** A faithful port that matches the workbook figure for figure. It would carry the defects
into a public repo, and the regression tests would pin wrong numbers.

**Whose call.** Edmond chose the fix-the-bugs option.

**To reverse this:** Add the output-quantity term back in `calculator._calculate_line` and change the
pinned totals in `tests/test_example_study.py`. Not recommended.

## Command line first, then a local web app; static HTML stays as the report

**Decision.** The first version is a CLI over CSV/YAML study folders that writes a self-contained HTML
dashboard. After that Edmond asked for an interactive app, and the app was added on top as an optional
extra. The CLI and the HTML report remain.

**Why.** The static dashboard reads as a website showing results, not a tool you open and use.

**Rejected:** Streamlit or another web dashboard as the first version: nicer to click, but heavier,
harder to test and with open hosting questions. A Jupyter notebook: good for exploring, poor as a
reusable tool. A desktop window instead of a web app: Edmond preferred the web app; the reason was
not written down.

**Whose call.** Edmond chose the CLI first, and later the web app over a desktop window.

**To reverse this:** Delete `app.py`, `streamlit_app.py`, `requirements.txt`, the `app` extra and the
`lca app` command. The core never imports them.

## The web app is Streamlit, not Flask

**Decision.** Streamlit 1.40 or newer, in the optional extra `app`, with `streamlit_app.py` and
`requirements.txt` at the repo root so a demo can later be hosted on Streamlit Community Cloud.

**Why.** `st.data_editor` gives editable tables with dropdown columns without front-end code;
`streamlit.testing.v1.AppTest` tests the UI without a browser; hosting needs no extra work.

**Rejected:** Flask (or another hand-written web backend): editable tables and dropdowns would need
hand-built JavaScript, and the UI would need a separate test setup. These reasons are reconstructed
from the design spec, which records the choice and not the discussion.

**Whose call.** A call in the spec, approved by Edmond with it. Hosting is his step and untested.

**To reverse this:** Replace `app.py`. `analysis.py` and the row conversion in `io.py` do not depend on
the UI.

## The app draws widgets only; the CLI and the app share one analysis

**Decision.** `analysis.analyze` and `report_files` produce every number and file; the CLI and the app
both call them. The table editors are fed the rows captured when a study was loaded, never their own
edited output, and a load counter is part of every widget key.

**Why.** Two code paths for totals would eventually disagree, and the CLI tests then stop covering
the app. Feeding an editor its own output makes Streamlit reset the edit it just received.

**Rejected:** Computing totals inside the UI. Letting each editor feed itself, which loops.

**To reverse this:** Not advised; the shared analysis is what keeps the app testable.

## Study inputs are CSV and YAML files, not an Excel workbook

**Decision.** A study is a folder: `project.yaml` plus CSV files. `lca import-xlsx` reads the original
workbook so nothing is retyped.

**Why.** Text files diff in git, read on GitHub, work offline and need no Excel. The workbook's
defects lived in hidden formulas, which a data file cannot contain.

**Rejected:** Keeping the workbook as the input format: logic hidden in cells, nothing to diff, harder
to test.

**To reverse this:** Write another reader that returns a `Study`; `xlsx_import.py` is the model for it.

## `argparse` and three dependencies

**Decision.** The CLI uses the standard-library `argparse`. Core dependencies are `openpyxl`,
`PyYAML` and `Jinja2`.

**Why.** Heavyweight dependencies were an explicit anti-goal, and the CLI is a few small commands.

**Rejected:** Typer: another dependency for a handful of commands. pandas for the tables: heavy for
CSV files of a few dozen rows. (pandas still arrives with Streamlit, but only in the `app` extra.)

**Whose call.** Claude's call, listed in the spec for Edmond to reverse.

**To reverse this:** `cli.build_parser` is the only place that touches `argparse`.

## Supplier emission-factor overrides stay out of the calculation

**Decision.** Supplier factors feed supplier scoring only. Impacts always use the library factor.

**Why.** The workbook never used them in its calculation. Supply shares are per product and do not sum
to 100% per process, so a weighted factor would be undefined.

**Rejected:** Replacing the library factor with a supplier-weighted factor: the shares cannot support
it (`ELEC_EU_KWH` is 100% for two suppliers that serve two products), and it would give totals the
workbook never produced.

**Whose call.** A non-goal in the spec, approved by Edmond.

**To reverse this:** Needs a share-per-product model first, then an override rule in
`calculator._calculate_line`.

## A 0-100 range check replaced the "shares sum to 100%" check

**Decision.** `SHARE_RANGE` rejects `supply_share_pct` and `renewable_pct` outside 0-100. There is no
per-process sum check.

**Why.** Shares are per product. A sum check would warn on 8 of the example's 15 supplied processes
(for example Hydro is 40% for aluminium and `ELEC_EU_KWH` adds to 200%) although nothing is wrong.

**Rejected:** The per-process sum-to-100 check, for those false warnings.

**To reverse this:** Add it in `validation._check_suppliers` once shares are modelled per product.

## The supplier emission-factor score uses all suppliers on one scale

**Decision.** The factor score is min-max scaled across every supplier, as the workbook did (but over
all rows, not four). Units are mixed on that one scale, which the README states as a limitation.

**Why.** Scoring within each process would give 50 to the 13 example suppliers that are the only
supplier of their process, so the 20% factor component would say nothing for most of them. Edmond's
own reason was not written down.

**Rejected:** Per-process scoring.

**Whose call.** Edmond chose the all-suppliers scale over per-process.

**To reverse this:** Group by `process_id` in `suppliers.score_suppliers` and change the three
hand-calculated ESI tests.

## Interpretation shares are per product and scenario; stages come from the data

**Decision.** `interpretation.csv` carries a `product_id`, and a share is the process impact divided by
that product's total in one scenario. Stage names are trimmed and the stage list is open-ended: eight
standard names in order, anything else warns (`UNKNOWN_STAGE`) and sorts after them.

**Why.** The workbook divided by the total of all products and listed a fixed set of stages, which
dropped Component and Resource Use. Study data should be able to hold stages the workbook did not
anticipate, such as Use and End-of-Life.

**Rejected:** Working out the product from the stage-label text on every run (the importer does it once
and saves the result in the column). A fixed stage list that rejects unknown stages as errors.

**To reverse this:** Not advised.

## The three suspicious transport quantities stay as entered

**Decision.** Laptop ocean freight 20,000 tonne-km, bottle truck leg 5 tonne-km and tire truck leg 50
tonne-km are kept. The validator warns about the first two (`DOMINANT_LINE`) and the README documents
all three.

**Why.** They look like distances typed as tonne-km, but the author's intent cannot be known. Changing
data silently would also break comparison with the original workbook.

**Rejected:** Correcting them to estimated values (a guess presented as data). Making the warning an
error (the values are unlikely, not impossible).

**Whose call.** Set in the spec, approved by Edmond.

**To reverse this:** Edit `quantity_in` on laptop line 9, bottle line 6 and tire line 7 in
`examples/laptop-bottle-tire/inventory.csv` and update the pinned totals.

## The dashboard is one self-contained HTML file

**Decision.** Inline CSS and SVG bars; no scripts, no links, no CDN; all text escaped.

**Why.** It opens offline and from an email attachment, and a supplier name such as `AT&S; Austria`
cannot break the page.

**Rejected:** A charting library loaded from a CDN: needs a network and runs third-party script.

**To reverse this:** Change `templates/dashboard.html.j2` and the `<script>` and `<link>` assertions in
`tests/test_report.py`.

## MIT licence; the original workbook is a test fixture

**Decision.** MIT licence. `LCA Tool.xlsx` is copied to `tests/fixtures/` for the importer tests, and
the example data keeps the owner and date from Goal & Scope. The fixture's hidden metadata (the
Microsoft account name and id, the comment authors, the last-modified-by name and the local save
path) was replaced with generic values by rewriting the zip member by member; no cell value changed.

**Why.** MIT is short and permissive, and the aim is that others can reuse the tool. The real
workbook carries quirks the importer must handle (cached lookups, trailing spaces, a data-validation
extension).

**Rejected:** No licence: nobody could legally reuse it. A copyleft licence: discourages the reuse
that is the point. A synthetic fixture workbook: would not exercise the real file's quirks.
Cleaning the fixture by opening and re-saving it with openpyxl: that drops the cached formula values
the importer reads. Blanking the visible Owner cell: it is data, and the owner name is already public
in `LICENSE` and the example.

**Whose call.** Claude's calls, listed in the spec for Edmond to reverse. The fixture still holds the
visible Owner cell (Edmond's name) and the study date.

**To reverse this:** Replace `LICENSE`; remove or replace the fixture and the importer tests.

## `ERRORS.md` and `CLAUDE.md` are gitignored because the repo is public

**Decision.** Both stay in `.gitignore`. `CONTEXT.md` and `MEMORY.md` are committed.

**Why.** Edmond's rule: `ERRORS.md` is a written record of how the system was broken and is committed
only while the repo is private; `CLAUDE.md` is private working notes in every project. The README's
"Differences from the Excel workbook" is the public version of the workbook defects.

**Rejected:** Committing `ERRORS.md` anyway. Deleting it: the lessons are the useful part.

**Whose call.** Edmond's standing rule, applied here.

**To reverse this:** Make the repo private, then remove the `ERRORS.md` line from `.gitignore`. Take
the file out first, before any change that makes the repo public again.

## No per-task commits

**Decision.** Workers do not commit or push; the manager offers one commit at the end. The repository
has no commits yet.

**Why.** Several workers edit one shared working tree at the same time, so a commit made by one would
capture another's half-written files.

**Rejected:** A commit after each task: it would record mixed, unfinished states.

**Whose call.** Edmond's working agreement for this project: no commit or push unless he asks.

**To reverse this:** Give each task its own branch or worktree first.
