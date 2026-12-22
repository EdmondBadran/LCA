import pytest

from lca.study import LcaError, load_study


def test_loads_a_minimal_study(write_study):
    study = load_study(write_study())
    assert study.name == "Lamp"
    assert study.factors["STEEL"].climate == 3
    assert (study.lines[0].low, study.lines[0].high) == (2, 2)
    assert study.service_years == study.life_years == 1


def test_a_blank_energy_cell_is_unknown_not_zero(write_study):
    folder = write_study(factors_csv="factor_id,unit,climate,energy,water\nSTEEL,kg,3,,0\n")
    steel = load_study(folder).factors["STEEL"]
    assert steel.energy is None
    assert steel.water == 0


def test_reads_files_saved_by_excel(write_study):
    folder = write_study(factors_csv="\ufefffactor_id , unit,climate\r\nSTEEL, kg ,3\r\n,,\r\n")
    assert load_study(folder).factors["STEEL"].unit == "kg"


@pytest.mark.parametrize(
    ("files", "message"),
    [
        ({"study_yaml": "owner: me\n"}, "'name' is missing"),
        ({"study_yaml": "name: [\n"}, "cannot read study.yaml"),
        ({"study_yaml": "name: Lamp\nlife_years: 0\n"}, "more than zero"),
        ({"factors_csv": "factor_id,unit\nSTEEL,kg\n"}, "missing column climate"),
        ({"factors_csv": "factor_id,unit,climate\nSTEEL,kg,abc\n"}, "factors.csv line 2: climate"),
        ({"factors_csv": "factor_id,unit,climate\nSTEEL,kg,nan\n"}, "must be a number"),
        ({"factors_csv": "factor_id,unit,climate\nA,kg,1\nA,kg,2\n"}, "listed twice"),
        ({"factors_csv": "factor_id,unit,climate,quality\nA,kg,1,1 2 9\n"}, "five scores"),
        ({"factors_csv": "factor_id,unit,climate\nSTEEL,kg,3,4\n"}, "too many cells"),
        (
            {"factors_csv": "factor_id,unit,climate,climate_low,climate_high\nA,kg,9,1,3\n"},
            "between climate_low and climate_high",
        ),
        ({"study_yaml": "name: Lamp\ndate: 2026-02-30\n"}, "cannot read study.yaml"),
        ({"scenarios_yaml": "id: x\n"}, "expected a list"),
        ({"scenarios_yaml": "- name: x\n"}, "needs an id"),
        ({"scenarios_yaml": "- {id: a, name: A}\n- {id: a, name: B}\n"}, "already taken"),
        ({"scenarios_yaml": "- {id: [1], name: A}\n"}, "id must be text"),
        ({"scenarios_yaml": "- {id: a, name: A, life_year: 6}\n"}, "does not know 'life_year'"),
        ({"scenarios_yaml": "- {id: a, name: A, lines: hello}\n"}, "list of changes"),
        ({"scenarios_yaml": "- {id: a, name: A, lines: {line: 1}}\n"}, "list of changes"),
        (
            {"scenarios_yaml": "- {id: a, name: A, lines: [{line: 1, quantitty: 9}]}\n"},
            "does not know 'quantitty'",
        ),
        (
            {"scenarios_yaml": "- {id: a, name: A, lines: [{line: 1, factor: [1]}]}\n"},
            "factor must be text",
        ),
        ({"study_yaml": "name: Lamp\nshipped_mass_kg: heavy\n"}, "shipped_mass_kg must be"),
        ({"study_yaml": "name: Lamp\nshipped_mass_kg: 0\n"}, "more than zero"),
        ({"study_yaml": "name: Lamp\noriginal: 5\n"}, "original must be"),
        ({"study_yaml": "name: Lamp\nconclusions: hello\n"}, "conclusions must be a list"),
        ({"study_yaml": "name: Lamp\ncompleteness: [a]\n"}, "completeness"),
    ],
)
def test_explains_what_is_wrong(write_study, files, message):
    with pytest.raises(LcaError, match=message):
        load_study(write_study(**files))


def test_a_misspelled_per_is_refused(write_study):
    folder = write_study(
        inventory_csv="line_id,stage,part,factor_id,quantity,unit,per\n1,Use,Light,STEEL,2,kg,yr\n"
    )
    with pytest.raises(LcaError, match="per must be"):
        load_study(folder)


def test_missing_folder(tmp_path):
    with pytest.raises(LcaError, match="study folder not found"):
        load_study(tmp_path / "nope")


def test_years_in_quotes_still_count(write_study):
    study = load_study(write_study(study_yaml='name: Lamp\nservice_years: "4"\nlife_years: "8"\n'))
    assert (study.service_years, study.life_years) == (4, 8)


def test_a_published_result_must_be_a_number(write_study):
    folder = write_study(benchmarks_csv="name,climate\nOther lamp,161 kg\n")
    with pytest.raises(LcaError, match="climate of Other lamp must be a number, got '161 kg'"):
        load_study(folder)
