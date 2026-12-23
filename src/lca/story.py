"""Turn the laptop study into a story: one drawing that changes, scene by scene.

Every slab in the drawing is as thick as its climate impact. A scene says where each slab stands and
how thick it is; the page draws the scenes and story.js only moves the slabs from one to the next.
"""

import re

from lca.impacts import Result, calculate
from lca.scenarios import all_versions
from lca.study import LcaError, Study

# The layers of the laptop, from top to bottom. Parts that are not named here end up in the last
# layer, so the layers always add up to the whole footprint.
LAYERS = (
    ("display", "Display", "screen", ("Display", "Display cover glass"),
     ("The screen causes more than any other single part. The first spreadsheet had only its cover "
      "glass.")),
    ("keyboard", "Keyboard", "keys", ("Keyboard and small modules", "Keycaps and internal mounts"),
     "The keys, touchpad, speaker and wireless parts. Small things that add up."),
    ("chips", "Chips and boards", "chips", ("Chips", "Circuit boards"),
     ("Chips are tiny, but every square centimetre counts for a lot. Their footprint is also the "
     "least certain number in the study.")),
    ("battery", "Battery", "cells", ("Battery",),
     "A small share of the whole. The first spreadsheet made it ten times too large."),
    ("case", "Aluminium case", "case", ("Aluminium enclosure",),
     ("The case is made of new aluminium. With recycled aluminium this layer would shrink to less "
     "than a tenth.")),
    ("charging", "Charging", "plug", ("Charging the laptop",),
     "The electricity for four years of use, at Germany's average mix."),
)
REST = ("rest", "Everything else", "box",
        "The charger, assembly, packing, shipping and disposal together.")
# The life of the laptop in five blocks, and the stages of the study in each.
BLOCKS = (
    ("making", "Materials, parts", ("Raw Material", "Component"),
     "Making the materials and the parts, from aluminium to chips. This is most of the footprint."),
    ("assembly", "Assembly", ("Manufacturing",),
     "The electricity used to put the laptop together in China."),
    ("shipping", "Packing, shipping", ("Packaging", "Transport"),
     "A cardboard box, a ship from Shenzhen to Rotterdam and a truck to Berlin."),
    ("use", "Use", ("Use",),
     "Four years of charging in Germany."),
    ("disposal", "Disposal", ("End-of-Life",),
     "Shredding and treating the old laptop, and recycling its box."),
)
# The corrections in four groups. They keep the order of changes.csv: the effect of a factor is
# worked out after the quantities are corrected, so another order would show false totals.
FIXES = (
    ("freight", "A distance in the wrong place", ("Freight corrected",)),
    ("size", "A battery ten times too large", ("Battery size corrected",)),
    ("missing", "Things left out", ("Missing parts added", "Use stage added", "End-of-life added")),
    ("factors", "Better sources", ("Chip factor replaced", "Other factors replaced")),
)

SCALE = 2.2  # drawing units per kg CO2e
TOWER_SCALE = 1.3  # smaller, so that the first answer of 368 kg fits
FLOOR = 505  # where the lowest slab ends
THIN = 2.6  # a layer inside the laptop before it is taken apart
RUNS_SHOWN = 150  # test runs drawn as lines, the first ones the program made


def pieces(results: list[Result]) -> list[dict]:
    """The slabs: one for each layer, split where a layer belongs to several blocks of life."""
    kilos = {result.line.part: result for result in results}
    found = []
    for key, name, picture, parts, _ in LAYERS:
        missing = [part for part in parts if part not in kilos]
        if missing:
            raise LcaError(f"the website draws a laptop and needs the part '{missing[0]}'")
        found += split(key, name, picture, [kilos.pop(part) for part in parts])
    return found + split(*REST[:3], list(kilos.values()))


def split(key: str, name: str, picture: str, results: list[Result]) -> list[dict]:
    parts = []
    for block, _, stages, _ in BLOCKS:
        inside = [result for result in results if result.line.stage in stages]
        if inside:
            parts.append({"layer": key, "name": name, "picture": picture, "block": block,
                          "kg": sum(result.climate for result in inside)})
    return parts


def layers_of(parts: list[dict]) -> list[dict]:
    names = [(key, name) for key, name, *_ in (*LAYERS, REST)]
    return grouped(parts, "layer", names)


def blocks(parts: list[dict]) -> list[dict]:
    return grouped(parts, "block", [(key, name) for key, name, *_ in BLOCKS])


def grouped(parts: list[dict], field: str, names: list[tuple[str, str]]) -> list[dict]:
    return [
        {"id": key, "name": name, "kg": sum(part["kg"] for part in parts if part[field] == key)}
        for key, name in names
    ]


def fixes(facts: dict) -> list[dict]:
    """The four groups of corrections, with the total before and after each."""
    known = [step for _, _, steps in FIXES for step in steps]
    unknown = [step for step in facts["steps"] if step not in known]
    if unknown:
        raise LcaError(f"the website's story does not know the correction '{unknown[0]}'")
    running = facts["original_total"]
    groups = []
    for key, name, steps in FIXES:
        effect = sum(facts["steps"].get(step, 0.0) for step in steps)
        groups.append({
            "id": key, "name": name, "effect": effect, "before": running, "after": running + effect,
            "changes": [change for change in facts["changes"] if change.step in steps],
        })
        running += effect
    return groups


def scenes(study: Study, facts: dict) -> list[dict]:
    """One drawing for each part of the story, in order."""
    parts = pieces(facts["results"])
    baseline = facts["baseline"]
    low, high = facts["spread"].low, facts["spread"].high
    opened = place(parts, "layer", gap=34)
    lived = place(parts, "block", gap=34)
    drawn = [
        {"id": "meet", "slabs": closed(parts), "view": [-22, 112, 362, 350]},
        {"id": "open", "slabs": opened, "group": "layer", "total": baseline,
         "labels": labels(parts, opened, "layer")},
        {"id": "life", "slabs": lived, "group": "block", "total": baseline,
         "labels": labels(parts, lived, "block")},
        {"id": "mistakes", "slabs": opened, "total": facts["original_total"],
         "tower": tower(facts["original_total"], TOWER_SCALE), "small": True},
    ]
    for fix in fixes(facts):
        drawn.append({
            "id": fix["id"], "slabs": opened, "total": fix["after"], "small": True,
            "tower": tower(fix["after"], TOWER_SCALE),
            "marks": [mark(fix["before"], TOWER_SCALE, "before")],
            "chunk": chunk(fix["before"], fix["after"]),
        })

    options = []
    for version in all_versions(study).values():
        changed = pieces(calculate(version))
        slabs = place(changed, "layer", gap=20)
        options.append({"slabs": slabs, "labels": labels(changed, slabs, "layer")})
    top = options[0]["slabs"][0]["y"]
    drawn.append({"id": "change", "slabs": options[0]["slabs"], "total": baseline,
                  "options": options, "marks": [{"y": top, "text": "As studied", "left": True}],
                  "labels": options[0]["labels"]})
    drawn.append({
        "id": "sure", "slabs": options[0]["slabs"], "total": baseline,
        "tower": tower(baseline, SCALE),
        "runs": [round(FLOOR - run * SCALE, 1) for run in facts["spread"].runs[:RUNS_SHOWN]],
        "marks": [mark(high, SCALE, "upper end"), mark(low, SCALE, "lower end")],
    })
    return drawn


def closed(parts: list[dict]) -> list[dict]:
    """The laptop before it is taken apart: every layer equally thin, whatever its footprint.

    The display has no thickness here, because it stands upright as the laptop's lid.
    """
    slabs, y = [], 300.0
    for part in parts:
        alike = sum(other["layer"] == part["layer"] for other in parts)
        thickness = 0 if part["layer"] == "display" else THIN / alike
        slabs.append({"y": round(y, 1), "t": round(thickness, 1), "picture": part["picture"]})
        y += thickness
    return slabs


def place(parts: list[dict], field: str, gap: float) -> list[dict]:
    """Stack the slabs on the floor, with a gap wherever a new layer or block starts."""
    order = [key for key, *_ in (LAYERS + (REST,) if field == "layer" else BLOCKS)]
    slabs: list[dict] = [{} for _ in parts]
    bottom, below = float(FLOOR), None
    for index in sorted(range(len(parts)), key=lambda i: (order.index(parts[i][field]), i))[::-1]:
        part = parts[index]
        if below is not None and part[field] != below:
            bottom -= gap
        below = part[field]
        thickness = part["kg"] * SCALE
        bottom -= thickness
        slabs[index] = {"y": round(bottom, 1), "t": round(thickness, 1), "picture": part["picture"]}
    return slabs


def labels(parts: list[dict], slabs: list[dict], field: str) -> list[dict]:
    """The name and kilograms of each layer or block, at the middle of its slabs."""
    found = layers_of(parts) if field == "layer" else blocks(parts)
    for group in found:
        own = [slab for part, slab in zip(parts, slabs, strict=True) if part[field] == group["id"]]
        top = min(slab["y"] for slab in own)
        bottom = max(slab["y"] + slab["t"] for slab in own)
        group["y"] = round((top + bottom) / 2, 1)
    return found


def tower(kg: float, scale: float) -> dict:
    return {"y": round(FLOOR - kg * scale, 1), "t": round(kg * scale, 1)}


def chunk(before: float, after: float) -> dict:
    """The piece that a correction cuts from the tower or puts on top of it."""
    return {**tower(max(before, after), TOWER_SCALE),
            "t": round(abs(after - before) * TOWER_SCALE, 1), "up": after > before}


def mark(kg: float, scale: float, text: str) -> dict:
    """An outline at another height, to compare the drawing with."""
    return {"y": round(FLOOR - kg * scale, 1), "kg": kg, "text": text}


def cards(facts: dict) -> list[dict]:
    """What opens when a layer, a block of life or a correction is pressed."""
    results = facts["results"]
    sources = facts["study"].sources
    named = [part for _, _, _, parts, _ in LAYERS for part in parts]
    groups = [
        (key, name, text, [r for r in results if r.line.part in parts], "flow")
        for key, name, _, parts, text in LAYERS
    ]
    groups.append((REST[0], REST[1], REST[3], [r for r in results if r.line.part not in named], "flow"))
    groups += [
        (key, name, text, [r for r in results if r.line.stage in stages], "flow")
        for key, name, stages, text in BLOCKS
    ]
    found = [
        {
            "id": key, "name": name, "text": text, "more": more,
            "kg": sum(result.climate for result in inside),
            "rows": [
                {"result": result, "amount_from": cite(result.line.source, sources),
                 "factor_from": cite(result.factor.source, sources)}
                for result in sorted(inside, key=lambda result: -result.climate)
            ],
        }
        for key, name, text, inside, more in groups
    ]
    return found + [{**fix, "kg": fix["effect"], "more": "changes"} for fix in fixes(facts)]


def cite(source_id: str, sources: dict[str, dict]) -> dict:
    """A short name for a source, or the word estimate."""
    source = sources.get(source_id)
    if source is None or source["kind"] != "published":
        return {"name": "estimate", "url": ""}
    citation = source["citation"]
    dated = re.match(r".*?\(\d{4}\)", citation)
    return {"name": dated[0] if dated else citation.split(". ")[0], "url": source["url"]}
