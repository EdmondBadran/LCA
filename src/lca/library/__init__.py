"""Published factors for common materials and services, ready for any product."""

from pathlib import Path

from lca.study import Factor, Line, Study, load_study, optional_rows, read_csv, read_factor

HERE = Path(__file__).parent


def library_rows() -> list[dict]:
    """The factors as text, with the group each belongs to."""
    return [row for _, row in read_csv(HERE / "factors.csv", ("factor_id", "group", "climate"))]


def library_factors() -> dict[str, Factor]:
    return {row["factor_id"]: read_factor(row, "library") for row in library_rows()}


def library_sources() -> dict[str, dict]:
    rows = optional_rows(HERE / "sources.csv", ("source_id", "kind", "citation"))
    return {row["source_id"]: row for row in rows}


def example_study() -> Study:
    """The kettle, a finished example that uses library factors only."""
    return load_study(HERE / "kettle")


def blank_study() -> Study:
    """The start of a new workbook: all factors, and three lines to show how it is filled in."""
    note = "Example. Replace it with your own part."
    lines = [
        Line(1, "Raw Material", "Steel body", "STEEL", 1.0, 0.8, 1.2, "kg", note=note),
        Line(2, "Transport", "Truck, 1 kg over 500 km", "TRUCK", 0.5, 0.4, 0.8, "tonne-km",
             note="Example. Freight is weight in tonnes x distance in km: 0.001 x 500 = 0.5."),
        Line(3, "Use", "Electricity", "GRID_EU", 5.0, 4.0, 7.0, "kWh", per_year=True,
             note="Example. 'every year' counts it once for each year of use."),
    ]
    info = {
        "name": "Your product",
        "functional_unit": "Say what the product does, how much and for how long",
        "service_years": 3,
        "life_years": 3,
        "method": [
            "Climate change: greenhouse gases as kg CO2e over 100 years (GWP100).",
            "Recycling: cut-off approach. The product takes no credit for recovered material.",
        ],
        "assumptions": [""] * 3,
        "limitations": ["Climate change is the only impact counted.", "", ""],
        "conclusions": [""] * 3,
    }
    scenarios = [{"id": f"what-if-{n}", "name": f"What if {n}", "description": ""} for n in (1, 2, 3)]
    return Study(HERE, info, library_factors(), lines, scenarios, sources=library_sources())
