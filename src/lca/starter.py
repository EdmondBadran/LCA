"""The starter study that `lca init` writes: a small, valid study to edit.

Every number and name here is a placeholder to be replaced with your own data.
"""

from datetime import date

from lca.models import InventoryLine, Process, Project, Study

PLACEHOLDER_SOURCE = "Placeholder: replace with your own source (database, dataset, version)"


def starter_study() -> Study:
    """Return a study with three generic processes and one product that passes every check.

    The boundary is Cradle-to-Gate (a boundary containing "grave" would warn about missing Use
    and End-of-Life lines), library and inventory units agree, and no line carries more than half
    of the product's GWP (steel 2.7, electricity 2.0, transport 1.0 kg CO2e).
    """
    project = Project(
        title="My first LCA study",
        functional_unit="1 example product delivered to the customer",
        system_boundary="Cradle-to-Gate",
        audience="Internal",
        review_type="Internal review",
        owner="Your name",
        date=date.today().isoformat(),
    )
    processes = {
        process.process_id: process
        for process in (
            Process(
                "ELECTRICITY_KWH", "Energy", "Electricity, grid average (placeholder)", "kWh",
                0.4, 3.6, 0.02,
            ),
            Process(
                "STEEL_KG", "Material", "Steel (placeholder)", "kg", 1.8, 25.0, 12.0,
            ),
            Process(
                "TRUCK_TKM", "Transport", "Road freight, truck (placeholder)", "tonne-km",
                0.1, 1.5, 0.0,
            ),
        )
    }
    inventory = (
        _line(1, "Raw Material", "STEEL_KG", "Steel body", 1.5, "kg"),
        _line(2, "Manufacturing", "ELECTRICITY_KWH", "Machining and assembly", 5.0, "kWh"),
        _line(3, "Transport", "TRUCK_TKM", "Delivery (tonnes x km)", 10.0, "tonne-km"),
    )
    return Study(project, processes, inventory, suppliers=(), notes=())


def _line(
    line_id: int, stage: str, process_id: str, description: str, quantity: float, unit: str
) -> InventoryLine:
    """One starter inventory line for product P1, scenario Base, with no output quantity."""
    return InventoryLine(
        "P1", "Example product", "Base", line_id, stage, process_id, description,
        quantity, 0.0, unit, PLACEHOLDER_SOURCE,
    )
