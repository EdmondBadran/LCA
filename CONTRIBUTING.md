# Contributing

Corrections to the data are as welcome as corrections to the code.

```
pip install -e ".[dev]"
pytest -q
ruff check .
```

- Work out expected numbers by hand; do not copy them from the program.
- A new factor needs a source, a year, a region and quality scores. If you estimated it, say so.
- If you correct a value in a study that has a `changes.csv`, explain it there.
- `studies/original` is the import of the old workbook. Do not edit it.
- Mistakes a user can make should raise `LcaError` with a message that says what to fix.

[CONTEXT.md](CONTEXT.md) describes the code and [MEMORY.md](MEMORY.md) the decisions behind it.
