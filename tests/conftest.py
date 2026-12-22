from pathlib import Path

import pytest

from lca.study import Factor, Line, Study

ROOT = Path(__file__).parent.parent


@pytest.fixture
def small_study() -> Study:
    """A lamp that is easy to check by hand.

    2 kg of steel at 3 = 6, and 10 kWh a year at 0.5 for 4 years = 20. Total 26 kg CO2e.
    """
    return Study(
        folder=Path("."),
        info={"name": "Lamp", "service_years": 4, "life_years": 4},
        factors={
            "STEEL": Factor("STEEL", "Steel", "kg", 3.0, energy=25.0, quality=(2, 2, 2, 2, 2)),
            "GREEN_STEEL": Factor("GREEN_STEEL", "Green steel", "kg", 1.0),
            "POWER": Factor("POWER", "Electricity", "kWh", 0.5),
        },
        lines=[
            Line(1, "Raw Material", "Body", "STEEL", 2.0, 1.0, 3.0, "kg"),
            Line(2, "Use", "Light", "POWER", 10.0, 10.0, 10.0, "kWh", per_year=True),
        ],
    )


@pytest.fixture
def write_study(tmp_path):
    """Write a minimal study folder and return it. Files can be replaced by keyword."""

    def write(**files) -> Path:
        content = {
            "study.yaml": "name: Lamp\n",
            "factors.csv": "factor_id,unit,climate\nSTEEL,kg,3\n",
            "inventory.csv": (
                "line_id,stage,part,factor_id,quantity,unit\n1,Raw Material,Body,STEEL,2,kg\n"
            ),
        }
        for name, text in files.items():
            stem, _, suffix = name.rpartition("_")
            content[f"{stem}.{suffix}"] = text
        folder = tmp_path / "lamp"
        folder.mkdir(exist_ok=True)
        for name, text in content.items():
            (folder / name).write_text(text, encoding="utf-8")
        return folder

    return write
