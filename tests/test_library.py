import math

from pytest import approx

from conftest import ROOT
from lca.checks import check_study
from lca.impacts import by_stage, calculate, total
from lca.library import blank_study, example_study, library_factors, library_sources
from lca.scenarios import all_versions
from lca.study import load_study


def test_every_library_factor_is_sourced_and_scored():
    sources = library_sources()
    for factor in library_factors().values():
        assert factor.source in sources, factor.id
        assert len(factor.quality) == 5, factor.id
        assert factor.unit and factor.region and factor.year, factor.id
        assert math.isfinite(factor.climate) and factor.climate > 0, factor.id


def test_the_library_agrees_with_the_studies():
    library = library_factors()
    for folder in (ROOT / "studies" / "laptop", ROOT / "src" / "lca" / "library" / "kettle"):
        for factor in load_study(folder).factors.values():
            if factor.id in library:
                assert factor.climate == library[factor.id].climate, factor.id
                assert factor.unit == library[factor.id].unit


def test_published_values_were_converted_correctly():
    library = library_factors()
    # UK government 2026: steel cans 2861.58251 kg CO2e per tonne; grid from Ember in g per kWh.
    assert library["STEEL"].climate == approx(2.86158251)
    assert library["GRID_US"].climate == approx(0.384403)
    # Freight train: 0.02583 for running it plus 0.00691 for producing its energy
    assert library["RAIL"].climate == approx(0.03274)


def test_the_kettle_by_hand():
    kettle = example_study()
    assert not [issue for issue in check_study(kettle) if issue.level == "error"]
    results = calculate(kettle)
    # 127 kWh x 5 years x 0.334117
    assert by_stage(results)["Use"] == approx(212.164295)
    # 0.6 x 2.86158251 + 0.5 x 3.35196455
    assert by_stage(results)["Raw Material"] == approx(3.392931781)
    totals = {name: total(calculate(study)) for name, study in all_versions(kettle).items()}
    # The two conclusions in its study.yaml
    assert by_stage(results)["Use"] > 10 * (total(results) - by_stage(results)["Use"])
    saved = {name: totals["baseline"] - value for name, value in totals.items()}
    assert max(saved, key=saved.get) == "less-water"


def test_the_blank_study_is_valid():
    assert not [issue for issue in check_study(blank_study()) if issue.level == "error"]
