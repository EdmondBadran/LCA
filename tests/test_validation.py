"""Tests for lca.validation, built on the tiny hand-checkable study."""

from dataclasses import replace

import pytest

from lca.models import InterpretationNote, Process, Study, Supplier
from lca.validation import validate


def codes(study: Study) -> set[tuple[str, str]]:
    """Return the (level, code) pairs reported for a study."""
    return {(issue.level, issue.code) for issue in validate(study)}


def edit_line(study: Study, index: int, **changes: object) -> Study:
    """Return a copy of the study with one inventory line changed."""
    inventory = list(study.inventory)
    inventory[index] = replace(inventory[index], **changes)
    return replace(study, inventory=tuple(inventory))


def add_line(study: Study, **changes: object) -> Study:
    """Return a copy of the study with an extra P1/Base line (a copy of the first line)."""
    return replace(study, inventory=study.inventory + (replace(study.inventory[0], **changes),))


def with_supplier(study: Study, **changes: object) -> Study:
    """Return a copy of the study with one valid supplier, then the given changes applied."""
    supplier = Supplier("S1", "Acme", "STEEL", "Steel", "EU", 50.0, 1.0, 50.0, ("ISO14001",))
    return replace(study, suppliers=(replace(supplier, **changes),))


def with_note(study: Study, **changes: object) -> Study:
    """Return a copy of the study with one valid interpretation note, then changes applied."""
    note = InterpretationNote("gwp", "P1", "ELEC", "Manufacturing", "insight", "recommendation")
    return replace(study, notes=(replace(note, **changes),))


def with_boundary(study: Study, boundary: str) -> Study:
    """Return a copy of the study with another system boundary."""
    return replace(study, project=replace(study.project, system_boundary=boundary))


def test_clean_study_only_expected_warnings(tiny_study):
    # ELEC 5.0 of 9.0 = 55.6% > 50%
    assert codes(tiny_study) == {("warning", "DOMINANT_LINE")}


def test_dominant_threshold_configurable(tiny_study):
    assert not any(i.code == "DOMINANT_LINE" for i in validate(tiny_study, dominant_share=0.6))


def test_dominant_line_names_the_line_and_skips_single_line_groups(tiny_study):
    # P1/Alt has one line (100% of its GWP) and must not be flagged.
    dominant = [i for i in validate(tiny_study) if i.code == "DOMINANT_LINE"]
    assert len(dominant) == 1
    assert all(word in dominant[0].message for word in ("P1", "Base", "ELEC", "56%"))


def test_dominant_line_skipped_when_group_gwp_is_zero(tiny_study):
    processes = {
        pid: replace(process, gwp=0.0) for pid, process in tiny_study.processes.items()
    }
    assert codes(replace(tiny_study, processes=processes)) == set()


def test_boundary_gap(tiny_study):
    study = with_boundary(tiny_study, "Cradle-to-Grave")
    assert ("warning", "BOUNDARY_GAP") in codes(study)


@pytest.mark.parametrize("stage", ["Use", "End-of-Life"])
def test_boundary_gap_closed_by_use_or_end_of_life_line(tiny_study, stage):
    study = add_line(with_boundary(tiny_study, "Cradle-to-Grave"), line_id=9, stage=stage)
    assert ("warning", "BOUNDARY_GAP") not in codes(study)


def test_boundary_gap_ignores_other_boundaries(tiny_study):
    assert ("warning", "BOUNDARY_GAP") not in codes(with_boundary(tiny_study, "Gate-to-Gate"))


@pytest.mark.parametrize(
    ("mutate", "level", "code"),
    [
        pytest.param(lambda s: replace(s, inventory=()), "error", "EMPTY_INVENTORY", id="empty"),
        pytest.param(
            lambda s: edit_line(s, 0, process_id="NOPE"),
            "error", "UNKNOWN_PROCESS", id="unknown-process",
        ),
        pytest.param(
            lambda s: edit_line(s, 0, unit="lb"), "error", "UNIT_MISMATCH", id="unit-mismatch"
        ),
        pytest.param(
            lambda s: add_line(s), "error", "DUPLICATE_LINE", id="duplicate-line"
        ),
        pytest.param(
            lambda s: edit_line(s, 0, quantity_in=-1.0),
            "error", "NEGATIVE_QUANTITY", id="negative-quantity-in",
        ),
        pytest.param(
            lambda s: edit_line(s, 0, quantity_out=-1.0),
            "error", "NEGATIVE_QUANTITY", id="negative-quantity-out",
        ),
        pytest.param(
            lambda s: with_supplier(s, process_id="NOPE"),
            "error", "SUPPLIER_UNKNOWN_PROCESS", id="supplier-unknown-process",
        ),
        pytest.param(
            lambda s: with_note(s, process_id="NOPE"),
            "error", "NOTE_UNKNOWN_PROCESS", id="note-unknown-process",
        ),
        pytest.param(
            lambda s: with_supplier(s, supply_share_pct=101.0),
            "error", "SHARE_RANGE", id="supply-share-above-100",
        ),
        pytest.param(
            lambda s: with_supplier(s, supply_share_pct=-1.0),
            "error", "SHARE_RANGE", id="supply-share-below-0",
        ),
        pytest.param(
            lambda s: with_supplier(s, renewable_pct=100.5),
            "error", "SHARE_RANGE", id="renewable-above-100",
        ),
        pytest.param(
            lambda s: with_supplier(s, renewable_pct=-0.1),
            "error", "SHARE_RANGE", id="renewable-below-0",
        ),
        pytest.param(
            lambda s: edit_line(s, 0, stage="Zeta"), "warning", "UNKNOWN_STAGE", id="unknown-stage"
        ),
    ],
)
def test_each_problem_is_reported(tiny_study, mutate, level, code):
    assert (level, code) in codes(mutate(tiny_study))


def test_valid_edge_values_are_accepted(tiny_study):
    study = with_supplier(tiny_study, supply_share_pct=100.0, renewable_pct=0.0)
    study = edit_line(study, 0, quantity_in=0.0, quantity_out=0.0)
    assert codes(study) == {("warning", "DOMINANT_LINE")}


def test_same_line_id_in_another_scenario_is_not_a_duplicate(tiny_study):
    # P1 has line_id 1 in both Base and Alt.
    assert ("error", "DUPLICATE_LINE") not in codes(tiny_study)


def test_known_suppliers_and_notes_are_clean(tiny_study):
    study = with_note(with_supplier(tiny_study))
    assert codes(study) == {("warning", "DOMINANT_LINE")}


def test_messages_name_product_line_and_process(tiny_study):
    issues = validate(edit_line(tiny_study, 1, process_id="NOPE"))
    unknown = next(i for i in issues if i.code == "UNKNOWN_PROCESS")
    assert all(word in unknown.message for word in ("P1", "Base", "2", "NOPE"))


def test_unknown_process_does_not_crash_dominant_calc(tiny_study):
    # Every process missing: no GWP can be computed, validate still returns issues.
    issues = validate(replace(tiny_study, processes={}))
    assert {i.code for i in issues} == {"UNKNOWN_PROCESS"}
    assert len(issues) == len(tiny_study.inventory)


def test_one_unknown_process_does_not_hide_other_findings(tiny_study):
    study = edit_line(tiny_study, 0, process_id="NOPE", unit="lb")
    study = edit_line(study, 1, stage="Zeta")
    assert {("error", "UNKNOWN_PROCESS"), ("warning", "UNKNOWN_STAGE")} <= codes(study)


def test_every_problem_in_a_broken_study_is_reported_together(tiny_study):
    study = edit_line(tiny_study, 0, process_id="NOPE")
    study = edit_line(study, 1, unit="lb", quantity_in=-1.0)
    study = with_supplier(study, process_id="NOPE", renewable_pct=120.0)
    study = with_note(study, process_id="NOPE")
    assert {
        ("error", "UNKNOWN_PROCESS"),
        ("error", "UNIT_MISMATCH"),
        ("error", "NEGATIVE_QUANTITY"),
        ("error", "SUPPLIER_UNKNOWN_PROCESS"),
        ("error", "SHARE_RANGE"),
        ("error", "NOTE_UNKNOWN_PROCESS"),
    } <= codes(study)


def with_grid(study: Study, *, used: bool = True, not_covered=("energy", "water")) -> Study:
    """Add GRID to the library and, when used, one line on P1/Base and one on P1/Alt."""
    flags = {name: 0.0 for name in not_covered}
    grid = Process(
        "GRID", "Energy", "Grid", "kWh", 0.13096, flags.get("energy", 3.6),
        flags.get("water", 0.02), tuple(not_covered),
    )
    study = replace(study, processes={**study.processes, "GRID": grid})
    if not used:
        return study
    for scenario, line_id in (("Base", 3), ("Alt", 2)):
        study = add_line(
            study, process_id="GRID", unit="kWh", scenario=scenario, line_id=line_id,
            quantity_in=1.0,
        )
    return study


def not_covered_issues(study: Study):
    return [i for i in validate(study) if i.code == "NOT_COVERED"]


def test_not_covered_warns_once_per_used_process(tiny_study):
    issues = not_covered_issues(with_grid(tiny_study))
    assert len(issues) == 1
    assert issues[0].level == "warning"
    for text in ("'GRID'", "energy or water", "2 inventory line(s)"):
        assert text in issues[0].message


def test_unused_uncovered_process_does_not_warn(tiny_study):
    assert not_covered_issues(with_grid(tiny_study, used=False)) == []


def test_only_water_uncovered_message(tiny_study):
    issues = not_covered_issues(with_grid(tiny_study, not_covered=("water",)))
    assert len(issues) == 1
    assert "no water factor" in issues[0].message
    assert "energy" not in issues[0].message
