# Contributing

Thanks for taking the time. Bug reports, corrections to the example data and small improvements are
all welcome. For a larger change, open an issue first so we can agree on the approach.

## Set up

Python 3.10 or newer.

```
git clone https://github.com/EdmondBadran/LCA.git
cd LCA
python -m venv .venv
.venv\Scripts\activate          # macOS / Linux: source .venv/bin/activate
pip install -e ".[dev]"
```

The `dev` extra installs pytest, ruff and Streamlit (the web-app tests need it).

## Check your work

```
pytest -q
ruff check .
```

Both must pass; GitHub Actions runs them on Python 3.10, 3.11 and 3.12 for every push and pull
request. To try the tool by hand: `lca init try-me`, then `lca validate try-me` and `lca run try-me`.

## How the code is organised

Read [CONTEXT.md](CONTEXT.md) for the layout and how each part behaves, and [MEMORY.md](MEMORY.md)
for the decisions behind it and the options that were rejected. Please do not reopen a rejected
option without a new reason.

Conventions that tests and reviews rely on:

- **Errors for the user are `LcaError`s.** The CLI turns one into a single `error: ...` line and
  exit code 1; the app shows it without a traceback. Do not let a traceback reach the user for bad
  input.
- **CLI output is ASCII.** Windows consoles cannot print every character. Files are written as
  UTF-8 with an explicit `encoding="utf-8"`.
- **Streamlit is imported only in `src/lca/app.py` and `streamlit_app.py`**, so the command line
  works without it. The app has no calculation logic of its own; it calls the same `analyze` the CLI
  uses.
- **Immutable models.** The data classes in `models.py` are frozen; build a new value instead of
  changing one.
- **Style.** Line length is 100 (set in `pyproject.toml`); `ruff check .` must be clean. Public
  functions have a short docstring.

## Tests

- Write the test first, watch it fail, then make it pass. Tests live in `tests/`, roughly one
  module per source module (the starter study and `lca init` are in `tests/test_init.py`).
- Hand-check numbers: `tests/test_example_study.py` pins the example study's totals to values worked
  out by hand, not to the program's own output.
- Use the `tiny_study` fixture (in `tests/conftest.py`) for small cases. Use `tmp_path` for files; a
  test must not write into the repository.

## Changing calculations or data

A change that moves a result needs three things: a test that pins the new number with the reasoning
in a comment, a line in the README's "Differences from the Excel workbook" or "Known limitations" if
users would notice, and a note in `MEMORY.md` if it was a decision between options. Changes to the
example data should say where the new value came from.

## Pull request checklist

- [ ] `pytest -q` and `ruff check .` pass locally.
- [ ] New behaviour has a test; a bug fix has a test that failed before the fix.
- [ ] User-facing text is ASCII in the CLI and plain English everywhere.
- [ ] `README.md` and `CONTEXT.md` still say what is true (commands, columns, checks, behaviour).
- [ ] No generated files (`out/`, `.venv/`, caches) and no secrets in the diff.
- [ ] The description says what changed and why, and how you checked it.

## Reporting a problem

Open an issue at https://github.com/EdmondBadran/LCA/issues. Include the command you ran, the full
output, your Python version and operating system, and, if you can, a small study folder that shows the
problem (please do not include data you are not allowed to share).
