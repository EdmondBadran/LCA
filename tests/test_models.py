import pytest

from lca.errors import DataError
from lca.models import Impacts, Process


def test_impacts_add_scale_get():
    total = (Impacts(1, 2, 3) + Impacts(1, 1, 1)).scaled(2)
    assert total == Impacts(4, 6, 8)
    assert Impacts(1, 2, 3).get("energy") == 2


def test_impacts_get_rejects_unknown_name():
    with pytest.raises(ValueError, match="unknown impact"):
        Impacts().get("scaled")


def test_study_helpers(tiny_study):
    assert tiny_study.product_ids() == ("P1",)
    assert tiny_study.scenarios() == ("Base", "Alt")
    assert tiny_study.product_name("P1") == "Product One"


def test_product_name_unknown_product(tiny_study):
    with pytest.raises(DataError, match="unknown product: ZZZ"):
        tiny_study.product_name("ZZZ")


def test_process_defaults_keep_positional_calls():
    p = Process("S", "Material", "Steel", "kg", 2.0, 25.0, 12.0)
    assert p.not_covered == () and p.source == ""


def test_process_uncovered_must_be_zero():
    with pytest.raises(ValueError):
        Process("G", "Energy", "Grid", "kWh", 0.5, 3.6, 0.0, not_covered=("energy",))


@pytest.mark.parametrize("bad", [("gwp",), ("water", "energy"), ("energy", "energy"), ("land",)])
def test_process_not_covered_names_checked(bad):
    with pytest.raises(ValueError):
        Process("G", "Energy", "Grid", "kWh", 0.5, 0.0, 0.0, not_covered=bad)
