"""Turn what someone types in the program into a study, and a study back into a form.

A form is allowed to be unfinished. Lines that cannot be counted yet are named and left out, so the
result on the screen is always a real result of the lines that are complete.
"""

import csv
import datetime
import io
import json
import os
import re
import shutil
from dataclasses import replace
from pathlib import Path

import yaml

from lca.checks import find_errors, find_warnings
from lca.impacts import by_stage, calculate, largest, total
from lca.library import library_factors, library_sources
from lca.scenarios import all_versions, apply_scenario
from lca.study import (
    LcaError,
    Study,
    above_zero,
    load_study,
    number,
    read_csv,
    read_factor,
    read_line,
    read_yaml,
)
from lca.uncertainty import monte_carlo, sensitivity

TEXTS = ("goal", "audience", "functional_unit", "boundary", "owner")
LISTS = ("method", "assumptions", "limitations", "conclusions")  # one entry on each line
CHECKS = ("completeness", "consistency")
CHECK_COLUMNS = ("item", "status", "comment")
YEARS = {"service_years": "years of use", "life_years": "years the product lasts"}
NUMBERS = {**YEARS, "shipped_mass_kg": "shipped weight"}
LINE_COLUMNS = ("line_id", "original_line", "stage", "part", "factor_id", "quantity", "unit", "per",
                "low", "high", "source", "note")
FACTOR_COLUMNS = ("factor_id", "name", "unit", "climate", "climate_low", "climate_high", "energy",
                  "water", "region", "year", "source", "energy_water_source", "quality", "note")
SOURCE_COLUMNS = ("source_id", "kind", "citation", "url")
NO_SOURCE = "own estimate"
UNFINISHED = "unfinished.json"
RUNS = 1000  # steady enough for the screen, and quick enough to follow the typing


def empty_form() -> dict:
    return {
        "name": "", **dict.fromkeys(TEXTS, ""), **dict.fromkeys(LISTS, ""),
        "boundary": "Cradle-to-grave", "service_years": "1", "life_years": "1",
        "shipped_mass_kg": "",
        "method": "Climate change: greenhouse gases as kg CO2e over 100 years (GWP100), as published "
                  "by each source.\n"
                  "Recycling: cut-off approach. The product takes no credit for recovered material.",
        "limitations": "Climate change is the only impact counted.",
        "completeness": [], "consistency": [], "lines": [], "factors": [], "scenarios": [],
        "sources": {},
    }


def read_form(form: dict) -> tuple[Study, list[dict]]:
    """Return the study made of everything that is complete, and what is still to be done."""
    problems: list[dict] = []
    info = read_info(form, problems)
    factors = library_factors()
    broken: dict[str, str] = {}
    for row in rows(form, "factors"):
        try:
            factor = read_factor(tidy(row, ("climate", "climate_low", "climate_high", "energy", "water")),
                                 f"your factor {text(row, 'name') or 'without a name'}")
        except LcaError as error:
            broken[text(row, "factor_id")] = str(error)
            problems.append({"factor": text(row, "factor_id"), "text": str(error)})
            continue
        factors[factor.id] = factor

    study = Study(Path("."), info, factors, [])
    for row in rows(form, "lines"):
        try:
            if text(row, "factor_id") in broken:
                raise LcaError(broken[text(row, "factor_id")])
            line = complete_line(row, study)
            if any(line.id == other.id for other in study.lines):
                raise LcaError(f"{line.part} has the same number as another part. "
                               "Remove it and add it again")
            study.lines.append(line)
        except LcaError as error:
            problems.append({"line": row.get("line_id"), "text": str(error)})
    taken = {text(row, "id") for row in rows(form, "scenarios")} | {"baseline"}
    for index, row in enumerate(rows(form, "scenarios")):
        try:
            scenario = complete_scenario(row, study)
            if not scenario["id"]:
                scenario["id"] = next(name for count in range(1, len(taken) + 2)
                                      if (name := f"scenario-{count}") not in taken)
                taken.add(scenario["id"])
            errors = find_errors(apply_scenario(study, scenario)) if study.lines else []
            if errors:
                raise LcaError(errors[0])
            study.scenarios.append(scenario)
        except LcaError as error:
            problems.append({"scenario": index, "text": str(error)})
    study.sources.update(read_sources(form, study))
    return study, problems


def read_info(form: dict, problems: list[dict]) -> dict:
    info = {"name": text(form, "name") or "Unnamed product"}
    info |= {key: text(form, key) for key in TEXTS if text(form, key)}
    for key in LISTS:
        info[key] = [part.strip() for part in text(form, key).splitlines() if part.strip()]
    for key in CHECKS:
        info[key] = [
            {name: text(row, name) for name in CHECK_COLUMNS}
            for row in rows(form, key) if text(row, "item") or text(row, "comment")
        ]
    for key, label in NUMBERS.items():
        typed = text(form, key)
        try:
            if typed:
                info[key] = above_zero(plain_number(typed, label), label)
            elif key in YEARS:
                info[key] = 1.0
        except LcaError as error:
            problems.append({"field": key, "text": str(error)})
            if key in YEARS:
                info[key] = 1.0
    return info


def complete_line(row: dict, study: Study):
    name = text(row, "part") or "This line"
    for key, label in (("part", "a name"), ("factor_id", "a material or service"),
                       ("quantity", "a quantity"), ("stage", "a life-cycle stage")):
        if not text(row, key):
            raise LcaError(f"{name} still needs {label}")
    factor = study.factors.get(text(row, "factor_id"))
    if factor is None:
        raise LcaError(f"{name}: its material is no longer in the list")
    if text(row, "unit") and text(row, "unit") != factor.unit:
        raise LcaError(f"{name}: the saved quantity is in {text(row, 'unit')}, but {factor.name} is "
                       f"counted in {factor.unit}. Enter the quantity again in {factor.unit}")
    filled = tidy(row, ("quantity", "low", "high"))
    line = read_line({**filled, "unit": factor.unit, "source": filled["source"] or NO_SOURCE}, name)
    if line.quantity < 0:
        raise LcaError(f"{name}: the quantity is below zero")
    if not line.low <= line.quantity <= line.high:
        raise LcaError(f"{name}: the quantity must lie between the lowest and highest value")
    return line


def complete_scenario(row: dict, study: Study) -> dict:
    name = text(row, "name")
    if not name:
        raise LcaError("this scenario still needs a name")
    if name in [other["name"] for other in study.scenarios]:
        raise LcaError(f"another scenario is also called {name}. Give this one its own name")
    scenario = {"id": text(row, "id"), "name": name, "description": text(row, "description")}
    if text(row, "life_years"):
        label = f"{name}: years the product lasts"
        scenario["life_years"] = above_zero(plain_number(text(row, "life_years"), label), label)
    parts = {line.id: line for line in study.lines}
    scenario["lines"] = []
    for change in rows(row, "lines"):
        line = parts.get(change.get("line"))
        if line is None:
            raise LcaError(f"{name}: choose a finished part to change")
        if line.id in [other["line"] for other in scenario["lines"]]:
            raise LcaError(f"{name}: {line.part} is listed twice. Put both changes in one row")
        done = {"line": line.id}
        factor = study.factors.get(text(change, "factor"))
        for key in ("quantity", "low", "high"):
            if text(change, key):
                done[key] = number(plain_number(text(change, key), name), name)
        if factor:
            done |= {"factor": factor.id, "unit": factor.unit}
            if factor.unit != line.unit and "quantity" not in done:
                raise LcaError(f"{name}: {factor.name} is counted in {factor.unit}, so {line.part} "
                               "needs a new quantity")
        if len(done) > 1:
            scenario["lines"].append(done)
    if not scenario["lines"] and "life_years" not in scenario:
        raise LcaError(f"{name}: say what changes")
    return scenario


def read_sources(form: dict, study: Study) -> dict[str, dict]:
    """The sources in use. Whatever someone typed as a source becomes an entry of its own."""
    known = library_sources()
    kept = form.get("sources")
    if isinstance(kept, dict):
        known |= {str(key): {name: text(row, name) for name in SOURCE_COLUMNS}
                  for key, row in kept.items() if isinstance(row, dict)}
    known.setdefault(NO_SOURCE, {
        "source_id": NO_SOURCE, "kind": "estimate", "citation": "Own estimate, no source given.",
    })
    factors = used_factors(study)
    used = [line.source for line in study.lines] + [factor.source for factor in factors]
    used += [f.energy_water_source for f in factors if f.energy is not None or f.water is not None]
    return {
        name: known.get(name, {"source_id": name, "kind": "own data", "citation": name})
        for name in dict.fromkeys(used) if name
    }


def used_factors(study: Study) -> list:
    ids = [line.factor_id for line in study.lines]
    ids += [change["factor"] for scenario in study.scenarios
            for change in scenario.get("lines") or [] if "factor" in change]
    return [study.factors[key] for key in dict.fromkeys(ids)]


def slim_study(form: dict) -> Study:
    """The study with only the factors it uses, for the report, the workbook and the files."""
    study, problems = read_form(form)
    if not study.lines:
        raise LcaError("add at least one complete part first")
    if problems:  # whoever reads the report must know that something is missing
        study.info["limitations"].append(
            "Unfinished entries are not counted: "
            + "; ".join(dict.fromkeys(problem["text"] for problem in problems)) + "."
        )
    return with_used_factors(study)


def with_used_factors(study: Study) -> Study:
    """Leave out the rest of the library. The random runs would otherwise draw all of it."""
    return replace(study, factors={factor.id: factor for factor in used_factors(study)})


def calculate_form(form: dict) -> dict:
    """Everything the screens show, as plain numbers and text."""
    study, problems = read_form(form)
    study = with_used_factors(study)
    results = calculate(study)
    versions = all_versions(study)
    spreads = monte_carlo(versions, RUNS)
    everything = total(results)
    return {
        "total": everything,
        "low": spreads["baseline"].low,
        "high": spreads["baseline"].high,
        "stages": by_stage(results),
        "parts": [
            {"line": result.line.id, "part": result.line.part, "stage": result.line.stage,
             "kg": result.climate}
            for result in largest(results)
        ],
        "swings": [
            {"name": swing.name, "low": swing.low, "high": swing.high}
            for swing in sensitivity(study)[:8] if swing.size > 0
        ],
        "scenarios": [
            {"name": scenario["name"], "total": total(calculate(versions[scenario["id"]])),
             "chance": spreads[scenario["id"]].chance_lower}
            for scenario in study.scenarios
        ],
        "problems": problems,
        "warnings": find_warnings(study) if study.lines else [],
        "checklist": checklist(study, problems),
    }


def checklist(study: Study, problems: list[dict]) -> list[dict]:
    """What ISO 14040 and 14044 ask a study to state, and whether this one has it yet."""
    info, lines = study.info, study.lines
    unsourced = [line for line in lines if line.source == NO_SOURCE]
    ranged = [line for line in lines if line.low < line.high]
    points = (
        (1, "goal", "Why the study is done", info.get("goal")),
        (1, "audience", "Who it is for", info.get("audience")),
        (1, "functional_unit", "Functional unit: what the result is for", info.get("functional_unit")),
        (1, "boundary", "Boundary: which stages are covered", info.get("boundary")),
        (1, "assumptions", "Assumptions", info["assumptions"]),
        (1, "limitations", "Limitations", info["limitations"]),
        (2, "inventory", "At least one part, and none unfinished",
         lines and not any("line" in problem for problem in problems)),
        (2, "sources", "A source for every quantity", lines and not unsourced),
        (3, "method", "How impacts are calculated", info["method"]),
        (3, "result", "A climate result", lines),
        (4, "ranges", "A lowest and highest value for at least half of the parts",
         lines and 2 * len(ranged) >= len(lines)),
        (4, "scenarios", "At least one scenario", study.scenarios),
        (4, "completeness", "Completeness check: what is left out", info["completeness"]),
        (4, "consistency", "Consistency check: do the data fit together", info["consistency"]),
        (4, "conclusions", "Conclusions", info["conclusions"]),
    )
    return [{"phase": phase, "id": key, "text": label, "done": bool(done)}
            for phase, key, label, done in points]


def study_to_form(study: Study) -> dict:
    form = empty_form()
    info = study.info
    form["name"] = study.name
    form |= {key: str(info.get(key) or "").strip() for key in TEXTS}
    form |= {key: "\n".join(map(str, info.get(key) or [])) for key in LISTS}
    form |= {key: [dict(row) for row in info.get(key) or []] for key in CHECKS}
    form |= {"service_years": show(study.service_years), "life_years": show(study.life_years),
             "shipped_mass_kg": show(info.get("shipped_mass_kg"))}
    form["lines"] = [
        {
            "line_id": line.id, "original_line": show(line.original_line), "stage": line.stage,
            "part": line.part, "factor_id": line.factor_id, "quantity": show(line.quantity),
            "low": show(line.low) if line.low < line.quantity else "",
            "high": show(line.high) if line.high > line.quantity else "",
            "per": "year" if line.per_year else "unit", "unit": line.unit,
            "source": "" if line.source == NO_SOURCE else line.source, "note": line.note,
        }
        for line in study.lines
    ]
    library = library_factors()
    form["factors"] = [
        factor_row(factor) for factor in study.factors.values()
        if factor != library.get(factor.id)  # a study's own data wins over the library
    ]
    form["scenarios"] = [
        {
            "id": scenario["id"], "name": scenario["name"], "description": str(scenario.get("description") or ""),
            "life_years": show(scenario.get("life_years")),
            "lines": [
                {"line": change["line"], "factor": change.get("factor", ""),
                 **{key: show(change.get(key)) for key in ("quantity", "low", "high")}}
                for change in scenario.get("lines") or []
            ],
        }
        for scenario in study.scenarios
    ]
    form["sources"] = {key: dict(row) for key, row in study.sources.items()}
    return add_unfinished(form, study.folder / UNFINISHED)


def add_unfinished(form: dict, path: Path) -> dict:
    if not path.exists():
        return form
    try:
        kept = json.loads(path.read_text(encoding="utf-8"))
    except ValueError:
        raise LcaError(f"cannot read {path.name}") from None
    if isinstance(kept, dict):
        for key in ("lines", "scenarios", "factors"):
            form[key] += rows(kept, key)
        if isinstance(kept.get("fields"), dict):
            form |= {key: text(kept["fields"], key) for key in NUMBERS if key in kept["fields"]}
    return form


def factor_row(factor) -> dict:
    low, high = factor.climate_range or (None, None)
    return {
        "factor_id": factor.id, "name": factor.name, "unit": factor.unit,
        "climate": show(factor.climate), "climate_low": show(low), "climate_high": show(high),
        "energy": show(factor.energy), "water": show(factor.water), "region": factor.region,
        "year": factor.year, "source": factor.source,
        "energy_water_source": factor.energy_water_source,
        "quality": " ".join(map(str, factor.quality)), "note": factor.note,
    }


def save_form(form: dict, folder: str | None, root: Path) -> Path:
    """Write the study folder that the command line also reads. A new study gets a new folder."""
    study, problems = read_form(form)
    place = new_folder(study.name, root) if folder is None else inside(root, folder)
    left = unfinished_parts(form, problems)
    files = {
        "study.yaml": as_yaml(info_to_save(study, place)),
        "inventory.csv": as_csv(place / "inventory.csv", LINE_COLUMNS, [
            {**row, "source": line.source}
            for row, line in zip(study_to_form(study)["lines"], study.lines, strict=True)
        ]),
        "factors.csv": as_csv(place / "factors.csv", FACTOR_COLUMNS, [
            factor_row(factor) for factor in factors_to_save(form, study)
        ], keep_others=True),
        "sources.csv": as_csv(place / "sources.csv", SOURCE_COLUMNS, list(study.sources.values()),
                              keep_others=True),
        "scenarios.yaml": as_yaml(study.scenarios),
        UNFINISHED: json.dumps(left, ensure_ascii=False, indent=1) if left else "",
    }
    write_together(place, files)
    if not left:
        (place / UNFINISHED).unlink(missing_ok=True)
    return place


def info_to_save(study: Study, place: Path) -> dict:
    """The goal and scope. Entries the screens do not know, such as 'original', stay in the file."""
    known = {"name", "date", *TEXTS, *LISTS, *CHECKS, *NUMBERS}
    saved = read_yaml(place / "study.yaml") if (place / "study.yaml").exists() else {}
    info = {key: value for key, value in study.info.items() if value not in ("", [])}
    info["date"] = datetime.date.today().isoformat()
    others = saved if isinstance(saved, dict) else {}
    return info | {key: value for key, value in others.items() if key not in known}


def factors_to_save(form: dict, study: Study) -> list:
    own = {text(row, "factor_id") for row in rows(form, "factors")}
    kept = {factor.id: factor for factor in used_factors(study)}
    kept |= {key: factor for key, factor in study.factors.items() if key in own}
    return list(kept.values())


def unfinished_parts(form: dict, problems: list[dict]) -> dict:
    """What cannot be counted yet, exactly as typed, so that nothing is lost."""
    def left(kind):
        return {problem[kind] for problem in problems if kind in problem}

    parts = {
        "fields": {key: text(form, key) for key in NUMBERS if key in left("field")},
        "lines": [row for row in rows(form, "lines") if row.get("line_id") in left("line")],
        "scenarios": [row for index, row in enumerate(rows(form, "scenarios"))
                      if index in left("scenario")],
        "factors": [row for row in rows(form, "factors") if text(row, "factor_id") in left("factor")],
    }
    return parts if any(parts.values()) else {}


def saved_studies(root: Path) -> list[dict]:
    """The studies in the folder, newest first. One that cannot be read is still listed."""
    found = sorted(root.glob("*/study.yaml"), key=lambda path: -path.stat().st_mtime)
    listed = []
    for path in found:
        try:
            name = load_study(path.parent).name
        except LcaError:
            name = path.parent.name
        listed.append({"folder": path.parent.name, "name": str(name)})
    return listed


def inside(root: Path, folder: str) -> Path:
    """A study folder directly under the root, whatever name the browser sends."""
    if not isinstance(folder, str) or not re.fullmatch(r"\w[\w .-]*", folder):
        raise LcaError("this is not the name of a saved study")
    return root / folder


def new_folder(name: str, root: Path) -> Path:
    plain = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:50].strip("-") or "study"
    if re.fullmatch(r"con|prn|aux|nul|com\d|lpt\d", plain):  # names Windows keeps for itself
        plain += "-study"
    place, count = root / plain, 2
    while place.exists():
        place, count = root / f"{plain}-{count}", count + 1
    return place


def as_yaml(value) -> str:
    return yaml.safe_dump(value, allow_unicode=True, sort_keys=False, width=100)


def as_csv(path: Path, columns: tuple[str, ...], entries: list[dict], keep_others: bool = False) -> str:
    """The table as text. Columns that someone added to the saved file by hand are carried over."""
    key = columns[0]
    saved = [row for _, row in read_csv(path, (key,))] if path.exists() else []
    old = {row[key]: row for row in saved}
    extra = [name for name in (saved[0] if saved else {}) if name not in columns]
    table = [{**{name: old.get(str(row[key]), {}).get(name, "") for name in extra}, **row}
             for row in entries]
    if keep_others:  # factors and sources that are not in use at the moment
        now = {str(row[key]) for row in entries}
        table += [row for name, row in old.items() if name not in now and row.get("kind") != "own data"]
    content = io.StringIO(newline="")
    writer = csv.DictWriter(content, [*columns, *extra], extrasaction="ignore", restval="")
    writer.writeheader()
    writer.writerows(table)
    return content.getvalue()


def write_together(place: Path, files: dict[str, str]) -> None:
    """Replace all files or none: half a study would be worse than an old one."""
    is_new = not place.exists()
    place.mkdir(parents=True, exist_ok=True)
    drafts = {name: place / f"{name}.tmp" for name, content in files.items() if content}
    try:
        for name, draft in drafts.items():
            draft.write_text(files[name], encoding="utf-8", newline="")
            if (place / name).exists():
                (place / name).open("r+b").close()  # fails when another program holds the file
        for name, draft in drafts.items():
            os.replace(draft, place / name)
    except OSError as error:
        for draft in drafts.values():
            draft.unlink(missing_ok=True)
        if is_new:
            shutil.rmtree(place, ignore_errors=True)
        busy = Path(error.filename or place).name.removesuffix(".tmp")
        raise LcaError(f"cannot write {busy}. If it is open in another program such as Excel, close it "
                       "and save again") from None


def rows(form: dict, key: str) -> list[dict]:
    value = form.get(key)
    return [row for row in value if isinstance(row, dict)] if isinstance(value, list) else []


def text(row: dict, key: str) -> str:
    value = row.get(key)
    return "" if value is None else str(value).strip()


def tidy(row: dict, numbers: tuple[str, ...]) -> dict:
    """The row as trimmed text, with decimal commas turned into points."""
    clean = {key: text(row, key) for key in {*row, *LINE_COLUMNS, *FACTOR_COLUMNS}}
    for key in numbers:
        clean[key] = plain_number(clean[key], key.replace("_", " "))
    return clean


def plain_number(typed: str, label: str) -> str:
    """Accept 1,5 as 1.5. Refuse 1,000, which means one in Berlin and a thousand in London."""
    if "," not in typed:
        return typed
    if re.fullmatch(r"-?\d{1,3}(,\d{3})+\.\d+", typed):  # 1,250.5 can only be English
        return typed.replace(",", "")
    if "." in typed or typed.count(",") > 1:
        raise LcaError(f"{label}: write '{typed}' without a sign for thousands, for example 1234.5")
    point = typed.replace(",", ".")
    if re.fullmatch(r"-?[1-9]\d{0,2},\d{3}", typed):
        raise LcaError(f"{label}: write {typed.replace(',', '')} or {float(point):g}, "
                       f"because '{typed}' can mean either")
    return point


def show(value) -> str:
    """A number the way someone would type it."""
    if value is None:
        return ""
    return str(int(value)) if float(value).is_integer() else repr(float(value))
