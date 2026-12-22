"""Study validation: report every data problem at once instead of failing on the first."""

from collections import Counter, defaultdict

from lca.models import InventoryLine, Issue, Study

# Same canonical stages as the calculator; kept private so validation stays independent of it.
_KNOWN_STAGES = (
    "Raw Material",
    "Component",
    "Manufacturing",
    "Packaging",
    "Transport",
    "Resource Use",
    "Use",
    "End-of-Life",
)
_USE_PHASE_STAGES = ("Use", "End-of-Life")


def validate(study: Study, dominant_share: float = 0.5) -> list[Issue]:
    """Return every problem found in a study; never raises on bad data.

    Errors make the study unfit to calculate. Warnings flag results worth a second look, such as
    one line carrying more than `dominant_share` of a product's GWP in a scenario.
    """
    issues: list[Issue] = []
    if not study.inventory:
        issues.append(Issue("error", "EMPTY_INVENTORY", "the inventory has no lines"))
    issues += _check_lines(study)
    issues += _check_duplicates(study.inventory)
    issues += _check_boundary(study)
    issues += _check_dominant_lines(study, dominant_share)
    issues += _check_not_covered(study)
    issues += _check_suppliers(study)
    issues += _check_notes(study)
    return issues


def _where(line: InventoryLine) -> str:
    """Describe where an inventory line sits, for use in messages."""
    return f"product {line.product_id}, scenario {line.scenario}, line {line.line_id}"


def _check_lines(study: Study) -> list[Issue]:
    """Check process, unit, quantities and stage of every inventory line."""
    issues: list[Issue] = []
    for line in study.inventory:
        where = _where(line)
        process = study.processes.get(line.process_id)
        if process is None:
            issues.append(Issue(
                "error", "UNKNOWN_PROCESS",
                f"{where}: process {line.process_id!r} is not in the library",
            ))
        elif line.unit != process.unit:
            issues.append(Issue(
                "error", "UNIT_MISMATCH",
                f"{where} ({line.process_id}): unit {line.unit!r} does not match "
                f"library unit {process.unit!r}",
            ))
        for field in ("quantity_in", "quantity_out"):
            if getattr(line, field) < 0:
                issues.append(Issue(
                    "error", "NEGATIVE_QUANTITY",
                    f"{where} ({line.process_id}): {field} is negative",
                ))
        if line.stage not in _KNOWN_STAGES:
            issues.append(Issue(
                "warning", "UNKNOWN_STAGE",
                f"{where} ({line.process_id}): stage {line.stage!r} is not a standard "
                f"life-cycle stage",
            ))
    return issues


def _check_duplicates(inventory: tuple[InventoryLine, ...]) -> list[Issue]:
    """Flag line ids used more than once within one product and scenario."""
    counts = Counter((line.product_id, line.scenario, line.line_id) for line in inventory)
    return [
        Issue(
            "error", "DUPLICATE_LINE",
            f"product {product}, scenario {scenario}: line {line_id} appears {n} times",
        )
        for (product, scenario, line_id), n in counts.items()
        if n > 1
    ]


def _check_boundary(study: Study) -> list[Issue]:
    """Warn when a cradle-to-grave study has no Use or End-of-Life data."""
    boundary = study.project.system_boundary
    if "grave" not in boundary.lower():
        return []
    if any(line.stage in _USE_PHASE_STAGES for line in study.inventory):
        return []
    return [Issue(
        "warning", "BOUNDARY_GAP",
        f"system boundary is {boundary!r} but the inventory has no Use or End-of-Life lines",
    )]


def _check_dominant_lines(study: Study, dominant_share: float) -> list[Issue]:
    """Warn about lines that carry more than `dominant_share` of a product-scenario's GWP."""
    groups: defaultdict[tuple[str, str], list[InventoryLine]] = defaultdict(list)
    for line in study.inventory:
        groups[(line.product_id, line.scenario)].append(line)

    issues: list[Issue] = []
    for (product, scenario), lines in groups.items():
        if len(lines) < 2:
            continue
        line_gwp = [
            (line, line.quantity_in * study.processes[line.process_id].gwp)
            for line in lines
            if line.process_id in study.processes
        ]
        total = sum(gwp for _, gwp in line_gwp)
        if total <= 0:
            continue
        for line, gwp in line_gwp:
            if gwp > dominant_share * total:
                issues.append(Issue(
                    "warning", "DOMINANT_LINE",
                    f"product {product}, scenario {scenario}, line {line.line_id} "
                    f"({line.process_id}) is {gwp / total:.0%} of GWP; check its quantity "
                    f"and unit",
                ))
    return issues


def _check_not_covered(study: Study) -> list[Issue]:
    """Warn once per library process that has a blank impact factor and is used by a line."""
    used = Counter(line.process_id for line in study.inventory)
    issues: list[Issue] = []
    for process in study.processes.values():
        lines = used[process.process_id]
        if process.not_covered and lines:
            issues.append(Issue(
                "warning", "NOT_COVERED",
                f"process {process.process_id!r} has no {' or '.join(process.not_covered)} "
                f"factor (not covered by its source); {' and '.join(process.not_covered)} "
                f"totals leave out the {lines} inventory line(s) that use it",
            ))
    return issues


def _check_suppliers(study: Study) -> list[Issue]:
    """Check each supplier's process link and percentage fields."""
    issues: list[Issue] = []
    for supplier in study.suppliers:
        if supplier.process_id not in study.processes:
            issues.append(Issue(
                "error", "SUPPLIER_UNKNOWN_PROCESS",
                f"supplier {supplier.supplier_id}: process {supplier.process_id!r} "
                f"is not in the library",
            ))
        for field in ("supply_share_pct", "renewable_pct"):
            value = getattr(supplier, field)
            if not 0 <= value <= 100:
                issues.append(Issue(
                    "error", "SHARE_RANGE",
                    f"supplier {supplier.supplier_id}: {field} is {value:g}, outside 0-100",
                ))
    return issues


def _check_notes(study: Study) -> list[Issue]:
    """Check that every interpretation note points at a library process."""
    return [
        Issue(
            "error", "NOTE_UNKNOWN_PROCESS",
            f"interpretation note for product {note.product_id}: process "
            f"{note.process_id!r} is not in the library",
        )
        for note in study.notes
        if note.process_id not in study.processes
    ]
