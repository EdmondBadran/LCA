"""Contribution shares and data-quality flags for interpretation notes."""

from collections.abc import Sequence

from lca.models import InterpretationNote, InterpretationRow, LineResult

_HIGH_ABOVE = 0.15
_MEDIUM_FROM = 0.05


def data_quality(share: float) -> str:
    """Flag a contribution share: above 15% is High, 5% or more is Medium, else Low."""
    if share > _HIGH_ABOVE:
        return "High"
    if share >= _MEDIUM_FROM:
        return "Medium"
    return "Low"


def interpret(
    notes: Sequence[InterpretationNote], results: Sequence[LineResult]
) -> list[InterpretationRow]:
    """Attach a contribution share and data-quality flag to each note, in note order.

    The share is the note's process impact divided by its product's total impact, both in
    the note's impact category. ``results`` must hold ONE scenario; passing several would
    mix scenarios in the totals. The share is 0.0 when the total is 0 or the product has
    no lines.
    """
    rows = []
    for note in notes:
        product_lines = [r for r in results if r.line.product_id == note.product_id]
        product_total = sum(r.impacts.get(note.impact) for r in product_lines)
        process_total = sum(
            r.impacts.get(note.impact) for r in product_lines if r.line.process_id == note.process_id
        )
        share = process_total / product_total if product_total else 0.0
        rows.append(InterpretationRow(note, share, data_quality(share)))
    return rows
