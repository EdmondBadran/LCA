"""Build the website: one page that tells the laptop's story with the study's own numbers.

Every figure on the page comes from the calculation. Python draws the finished charts, so the page
also works without JavaScript; the script only replays how they came about.
"""

import zipfile
from pathlib import Path

from lca.impacts import Result, by_stage, calculate
from lca.library import library_factors
from lca.report import gather, page_environment, write_report, write_table
from lca.scenarios import all_versions
from lca.screening import BLANK_NAME, write_blank, write_workbook
from lca.study import LcaError, Study

# The layers of the opening drawing, from top to bottom. Parts that are not named here end up in
# the last layer, so the layers always add up to the whole footprint.
LAYERS = (
    ("Display", "screen", ("Display", "Display cover glass")),
    ("Keyboard", "keys", ("Keyboard and small modules", "Keycaps and internal mounts")),
    ("Chips and boards", "chips", ("Chips", "Circuit boards")),
    ("Battery", "cells", ("Battery",)),
    ("Aluminium case", "case", ("Aluminium enclosure",)),
    ("Charging", "plug", ("Charging the laptop",)),
)
SHORT_NAMES = {
    "Aluminium enclosure": "Aluminium case",
    "Keyboard and small modules": "Keyboard, modules",
    "Charging the laptop": "Charging",
    "Assembly electricity": "Assembly",
}
SMALL = 2.0  # kg CO2e; the flow chart puts anything below this together
PROGRAM = "lca-program.zip"
LAPTOP_BOOK = "lca-laptop.xlsx"
# What goes into the download, and its name there. The program is for any product, so the laptop
# study stays out and its own instructions take the place of this repository's README.
PROGRAM_FILES = {
    "docs/PROGRAM.md": "README.md", "LICENSE": "LICENSE", "pyproject.toml": "pyproject.toml",
    "start.bat": "start.bat", "start.sh": "start.sh", "src/lca": "src/lca",
}
BIN = 3  # kg CO2e per bar of the uncertainty chart


def write_site(study: Study, examples: list[Study], out: Path, runs: int = 10_000) -> Path:
    """Write index.html with the reports and tables it links to."""
    facts = gather(study, runs)
    if not facts["changes"] or not facts["scenarios"]:
        raise LcaError("the website needs a study with an original, a change log and scenarios")
    layers = stack(facts["results"])

    write_report(study, out, facts=facts)
    write_table(study, out)
    write_workbook(study, facts, out / LAPTOP_BOOK)
    write_blank(out / BLANK_NAME)
    pack_program(out / PROGRAM)
    for example in examples:
        write_report(example, out / example.folder.resolve().name, runs)

    environment = page_environment()
    environment.filters["short"] = short
    page = environment.get_template("site.html.j2").render(
        **facts,
        layers=layers,
        waterfall=waterfall(facts),
        flows=[flow(facts["results"], 900), flow(facts["results"], 360)],
        cases=cases(study, facts),
        histogram=histogram(facts["spread"]),
        examples=[(example, example.folder.resolve().name) for example in examples],
    )
    factors = library_factors()
    download = environment.get_template("download.html.j2").render(
        study=study,
        factors=len(factors),
        # The world and EU averages are not countries.
        grids=sum(key.startswith("GRID_") for key in factors) - 2,
    )
    (out / "download.html").write_text(download, encoding="utf-8")
    path = out / "index.html"
    path.write_text(page, encoding="utf-8")
    return path


def pack_program(path: Path) -> None:
    """Zip the program, ready to unpack and start."""
    root = Path(__file__).resolve().parents[2]
    if not (root / "pyproject.toml").exists():
        raise LcaError("build the website from the project folder, installed with pip install -e .")
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as pack:
        for name, packed in PROGRAM_FILES.items():
            start = root / name
            if not start.is_dir():
                pack.write(start, f"lca/{packed}")
                continue
            for file in sorted(start.rglob("*")):
                if file.is_file() and "__pycache__" not in file.parts:
                    pack.write(file, f"lca/{packed}/{file.relative_to(start).as_posix()}")


def short(kg: float) -> str:
    """Whole kilograms from 100 up, otherwise one decimal. site.js rounds the same way."""
    return f"{kg:,.0f}" if abs(kg) >= 100 else f"{kg:.1f}"


def stack(results: list[Result]) -> list[dict]:
    """The layers of the drawing. Their thickness is their climate impact."""
    kilos = {result.line.part: result.climate for result in results}
    layers = []
    for name, picture, parts in LAYERS:
        missing = [part for part in parts if part not in kilos]
        if missing:
            raise LcaError(f"the website draws a laptop and needs the part '{missing[0]}'")
        layers.append({"name": name, "picture": picture, "kg": sum(map(kilos.pop, parts))})
    layers.append({"name": "Everything else", "picture": "box", "kg": sum(kilos.values())})
    return layers


def waterfall(facts: dict) -> list[dict]:
    """From the workbook's total to the new one. Positions are percentages of the chart's width."""
    start = facts["original_total"]
    rows = [{"name": "Original workbook", "kind": "total", "from": 0.0, "to": start}]
    running = start
    for step, effect in facts["steps"].items():
        rows.append({
            "name": step, "kind": "up" if effect > 0 else "down",
            "from": running, "to": running + effect,
        })
        running += effect
    rows.append({"name": "This study", "kind": "total", "from": 0.0, "to": facts["baseline"]})
    widest = max(max(row["from"], row["to"]) for row in rows)
    for row in rows:
        row["effect"] = row["to"] - row["from"]
        row["left"] = 100 * min(row["from"], row["to"]) / widest
        row["width"] = 100 * abs(row["effect"]) / widest
    return rows


def flow(results: list[Result], width: int) -> dict:
    """Ribbons from parts to life-cycle stages. A ribbon is as wide as its impact."""
    scale = 2.6  # pixels per kg CO2e
    margin = 200 if width > 600 else 126
    links: dict[tuple[str, str], float] = {}
    for result in results:
        part = SHORT_NAMES.get(result.line.part, result.line.part)
        key = (part if result.climate >= SMALL else "Small items", result.line.stage)
        links[key] = links.get(key, 0.0) + result.climate

    stages = list(by_stage(results))
    parts = sorted({part for part, _ in links}, key=lambda part: part == "Small items")
    parts.sort(key=lambda part: (
        part == "Small items",
        min(stages.index(stage) for name, stage in links if name == part),
        -sum(kg for (name, _), kg in links.items() if name == part),
    ))
    left = column(parts, {p: sum(v for (a, _), v in links.items() if a == p) for p in parts}, scale)
    right = column(
        stages, {s: sum(v for (_, b), v in links.items() if b == s) for s in stages}, scale
    )
    height = max(left[-1]["bottom"], right[-1]["bottom"])
    for side in (left, right):
        shift = (height - side[-1]["bottom"]) / 2
        for node in side:
            node["y"] += shift

    used: dict[tuple[str, str], float] = {}
    ribbons = []
    x1, x2 = margin, width - margin
    ends = {("part", n["name"]): n["y"] for n in left} | {("stage", n["name"]): n["y"] for n in right}
    dots = whole_dots(links)
    for (part, stage), kg in sorted(
        links.items(), key=lambda link: (parts.index(link[0][0]), stages.index(link[0][1]))
    ):
        size = kg * scale
        y1 = ends["part", part] + used.get(("part", part), 0) + size / 2
        y2 = ends["stage", stage] + used.get(("stage", stage), 0) + size / 2
        used["part", part] = used.get(("part", part), 0) + size
        used["stage", stage] = used.get(("stage", stage), 0) + size
        middle = (x1 + x2) / 2
        ribbons.append({
            "part": part, "stage": stage, "kg": kg, "size": max(size, 1), "dots": dots[part, stage],
            "path": f"M{x1:.0f} {y1:.1f}C{middle:.0f} {y1:.1f} {middle:.0f} {y2:.1f} {x2:.0f} {y2:.1f}",
        })
    return {"width": width, "height": height, "x1": x1, "x2": x2, "left": left, "right": right,
            "ribbons": ribbons}


def column(names: list[str], kilos: dict[str, float], scale: float) -> list[dict]:
    """Stack the boxes of one side, leaving room for a line of text at each."""
    nodes, y = [], 8.0
    for name in names:
        size = max(kilos[name] * scale, 1)
        room = max(size, 20)
        nodes.append({"name": name, "kg": kilos[name], "y": y + (room - size) / 2, "size": size,
                      "bottom": y + room + 8})
        y += room + 10
    return nodes


def whole_dots(links: dict) -> dict:
    """One dot per kg CO2e. The largest remainders round up, so the dots add up to the total."""
    dots = {key: int(kg) for key, kg in links.items()}
    spare = round(sum(links.values())) - sum(dots.values())
    for key in sorted(links, key=lambda key: links[key] % 1, reverse=True)[:spare]:
        dots[key] += 1
    return dots


def cases(study: Study, facts: dict) -> list[dict]:
    """The baseline and each scenario, stage by stage."""
    texts = {row["id"]: row for row in facts["scenarios"]}
    rows = []
    for name, version in all_versions(study).items():
        text = texts.get(name, {})
        spread = text.get("spread", facts["spread"])
        rows.append({
            "id": name,
            "name": text.get("name", "As studied"),
            "description": text.get("description", "Four years of use, shipped by sea."),
            "climate": text.get("climate", facts["baseline"]),
            # A list, because turning a dictionary into JSON may reorder it.
            "stages": list(by_stage(calculate(version)).items()),
            "low": spread.low,
            "high": spread.high,
            "chance": spread.chance_lower,
        })
    return rows


def histogram(spread) -> dict:
    """Count the random runs in bars. `order` keeps which run landed where, for the replay."""
    first = int(min(spread.runs) // BIN)
    order = [int(run // BIN) - first for run in spread.runs]
    counts = [order.count(index) for index in range(max(order) + 1)]
    start, width = first * BIN, len(counts) * BIN

    def place(kg: float) -> float:
        return 100 * (kg - start) / width

    return {
        "counts": counts,
        "tallest": max(counts),
        "order": order,
        "low": place(spread.low),
        "high": place(spread.high),
        "inside": [spread.low <= start + (i + 0.5) * BIN <= spread.high for i in range(len(counts))],
        "ticks": [(kg, place(kg)) for kg in range(start // 20 * 20 + 20, start + width, 20)],
    }
