import itertools
from dataclasses import replace

import pytest
from pytest import approx

from conftest import ROOT
from lca.impacts import by_stage, calculate, largest, total
from lca.report import gather
from lca.scenarios import all_versions
from lca.story import blocks, cards, fixes, layers_of, pieces, scenes
from lca.study import LcaError, load_study
from lca.uncertainty import sensitivity


@pytest.fixture(scope="module")
def laptop():
    return load_study(ROOT / "studies" / "laptop")


@pytest.fixture(scope="module")
def facts(laptop):
    return gather(laptop, 200)


def test_pieces_add_up_in_every_scenario(laptop):
    for version in all_versions(laptop).values():
        results = calculate(version)
        parts = pieces(results)
        assert sum(piece["kg"] for piece in parts) == approx(total(results))
        assert sum(layer["kg"] for layer in layers_of(parts)) == approx(total(results))
        assert sum(block["kg"] for block in blocks(parts)) == approx(total(results))


def test_the_life_blocks_match_the_stages(facts):
    kilos = {block["name"]: block["kg"] for block in blocks(pieces(facts["results"]))}
    # Raw material 18.78 + components 89.74; packaging 0.60 + transport 1.28.
    assert kilos == {
        "Materials, parts": approx(108.52, abs=0.01),
        "Assembly": approx(2.64, abs=0.01),
        "Packing, shipping": approx(1.88, abs=0.01),
        "Use": approx(20.58, abs=0.01),
        "Disposal": approx(1.71, abs=0.01),
    }


def test_the_fixes_lead_from_the_first_answer_to_this_one(facts):
    groups = fixes(facts)
    # 20000 -> 54.618 tonne-km by sea, 0.6 -> 0.06 kWh of battery, 46.40 + 20.58 + 1.71 added.
    running = [group["after"] for group in groups]
    assert running == [approx(kg, abs=0.01) for kg in (129.17, 85.97, 154.67, 135.34)]
    assert groups[0]["before"] == approx(368.465)
    assert sum(len(group["changes"]) for group in groups) == len(facts["changes"])


def test_an_unknown_correction_is_refused(facts):
    with pytest.raises(LcaError, match="Paint removed"):
        fixes({**facts, "steps": {**facts["steps"], "Paint removed": -1.0}})


def test_slabs_are_as_thick_as_their_impact(laptop, facts):
    drawn = {scene["id"]: scene for scene in scenes(laptop, facts)}
    for name in ("open", "life"):
        thickness = [slab["t"] for slab in drawn[name]["slabs"]]
        assert sum(thickness) == approx(facts["baseline"] * 2.2, abs=1)
    change = drawn["change"]
    assert len(change["options"]) == 6
    for option, version in zip(change["options"], all_versions(laptop).values(), strict=True):
        assert sum(slab["t"] for slab in option["slabs"]) == approx(
            total(calculate(version)) * 2.2, abs=1
        )
    towers = [drawn[name]["tower"]["t"] for name in ("mistakes", "freight", "factors")]
    assert towers == [approx(kg * 1.3, abs=0.1) for kg in (368.465, 129.17, 135.34)]


def test_slabs_never_overlap(laptop, facts):
    for scene in scenes(laptop, facts):
        for drawing in [scene, *scene.get("options", [])]:
            slabs = sorted(drawing["slabs"], key=lambda slab: slab["y"])
            for above, below in itertools.pairwise(slabs):
                assert below["y"] >= above["y"] + above["t"] - 0.11  # rounding


def test_every_card_adds_up_and_names_its_source(facts):
    found = {card["id"]: card for card in cards(facts)}
    assert len(found) == 7 + 5 + 4
    for card in found.values():
        if "rows" in card:
            assert sum(row["result"].climate for row in card["rows"]) == approx(card["kg"])
            assert all(row["amount_from"] and row["factor_from"] for row in card["rows"])
    display = found["display"]["rows"][0]
    assert display["factor_from"]["name"] == "Fraunhofer IZM"
    chips = next(row for row in found["chips"]["rows"] if row["result"].line.part == "Chips")
    assert chips["factor_from"]["name"] == "estimate"


def test_the_story_tells_the_truth(laptop, facts):
    """Every claim made in words on the page, checked against the numbers."""
    results = facts["results"]
    baseline = facts["baseline"]
    layers = {layer["name"]: layer["kg"] for layer in layers_of(pieces(results))}
    assert (layers["Display"] + layers["Chips and boards"]) / baseline > 0.5  # "more than half"
    assert largest(results, 1)[0].line.part == "Display"  # "more than any other single part"
    assert sensitivity(laptop)[0].name.startswith("Chips")  # "the least certain number"
    assert 2.6 < facts["original_total"] / baseline < 3  # "almost three times too high"
    stages = by_stage(results)
    before = baseline - stages["Use"] - stages["End-of-Life"]
    assert 0.8 < before / baseline < 0.87  # "most of it"

    totals = {name: total(calculate(version)) for name, version in all_versions(laptop).items()}
    assert totals["longer_life"] < totals["recycled"] < baseline  # "beats a cleaner material"
    recycled = calculate(all_versions(laptop)["recycled"])
    case = next(result for result in recycled if result.line.part == "Aluminium enclosure")
    assert case.climate < 0.1 * layers["Aluminium case"]  # "less than a tenth"


def test_the_drawing_needs_the_laptop_parts(laptop):
    lines = [line for line in laptop.lines if line.part != "Battery"]
    with pytest.raises(LcaError, match="needs the part 'Battery'"):
        pieces(calculate(replace(laptop, lines=lines)))
