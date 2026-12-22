"""Shared fixtures: a tiny hand-checkable study and a LineResult factory."""

from collections.abc import Callable

import pytest

from lca.models import (
    Impacts,
    InventoryLine,
    LineResult,
    Process,
    Project,
    Study,
)


@pytest.fixture
def tiny_study() -> Study:
    """One product, two scenarios.

    P1/Base: gwp 9.0, energy 86.0, water 24.2. P1/Alt: gwp 2.0, energy 25.0, water 12.0.
    """
    processes = {
        "STEEL": Process("STEEL", "Material", "Steel", "kg", 2.0, 25.0, 12.0),
        "ELEC": Process("ELEC", "Energy", "Electricity", "kWh", 0.5, 3.6, 0.02),
    }
    inventory = (
        InventoryLine(
            "P1", "Product One", "Base", 1, "Raw Material", "STEEL", "Steel body",
            2.0, 0.0, "kg", "Test",
        ),
        InventoryLine(
            "P1", "Product One", "Base", 2, "Manufacturing", "ELEC", "Assembly",
            10.0, 1.0, "kWh", "Test",
        ),
        InventoryLine(
            "P1", "Product One", "Alt", 1, "Raw Material", "STEEL", "Steel body",
            1.0, 0.0, "kg", "Test",
        ),
    )
    project = Project(
        "Tiny", "1 unit", "Cradle-to-Gate", "Internal", "Internal review", "Tester", "2026-01-01"
    )
    return Study(project, processes, inventory, suppliers=(), notes=())


@pytest.fixture
def make_result() -> Callable[..., LineResult]:
    """Return a factory that builds a LineResult without any calculation."""

    def factory(
        product_id: str = "P1",
        product_name: str = "Product One",
        process_id: str = "STEEL",
        gwp: float = 0.0,
        energy: float = 0.0,
        water: float = 0.0,
        stage: str = "Raw Material",
        scenario: str = "Base",
        line_id: int = 1,
        description: str = "",
        unit: str = "kg",
        not_covered: tuple[str, ...] = (),
    ) -> LineResult:
        line = InventoryLine(
            product_id, product_name, scenario, line_id, stage, process_id, description,
            1.0, 0.0, unit, "Test",
        )
        return LineResult(line, Impacts(gwp, energy, water), None, True, not_covered)

    return factory
