"""Tests for the command-line interface."""

import csv
import importlib.util
import os
import subprocess
import sys
from dataclasses import replace
from pathlib import Path

import pytest

from lca.cli import main
from lca.io import load_study, save_study
from lca.models import InterpretationNote, Study

OUTPUT_FILES = {"dashboard.html", "results.csv", "results.xlsx"}
WORKBOOK = Path(__file__).parent / "fixtures" / "LCA Tool.xlsx"


@pytest.fixture
def folder(tiny_study: Study, tmp_path: Path) -> Path:
    """A saved study folder; the space in its name is deliberate."""
    path = tmp_path / "my study"
    save_study(tiny_study, path)
    return path


@pytest.fixture
def noted_folder(tiny_study: Study, tmp_path: Path) -> Path:
    """tiny_study plus a second product (Base only) and one note for each product.

    P1/Base: ELEC is 5 of 9 GWP. Counting P1/Alt too would make it 5 of 11.
    """
    product_two = replace(tiny_study.inventory[0], product_id="P2", product_name="Product Two")
    notes = (
        InterpretationNote(
            "gwp", "P1", "ELEC", "Manufacturing (Product One)", "Electricity matters", "Go green"
        ),
        InterpretationNote(
            "gwp", "P2", "STEEL", "Raw Material (Product Two)", "Steel for two", "Recycle it"
        ),
    )
    study = replace(tiny_study, inventory=(*tiny_study.inventory, product_two), notes=notes)
    path = tmp_path / "noted"
    save_study(study, path)
    return path


def dashboard(out: Path) -> str:
    return (out / "dashboard.html").read_text(encoding="utf-8")


def test_run_writes_outputs(folder, tmp_path, capsys):
    out = tmp_path / "out"
    assert main(["run", str(folder), "--out", str(out)]) == 0
    assert {p.name for p in out.iterdir()} == OUTPUT_FILES
    printed = capsys.readouterr().out
    assert "P1 (Product One) [Base]: GWP 9.000 kg CO2e, energy 86.000 MJ, water 24.200 L" in printed
    assert "P1 (Product One) [Alt]: GWP 2.000 kg CO2e" in printed
    assert "WARNING [DOMINANT_LINE]" in printed
    assert all(str(out / name) in printed for name in OUTPUT_FILES)
    assert "Product One" in dashboard(out)


def test_run_default_out_folder(folder, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    assert main(["run", str(folder)]) == 0
    assert {p.name for p in (tmp_path / "out").iterdir()} == OUTPUT_FILES


def test_run_filters_product_and_scenario(folder, tmp_path, capsys):
    out = tmp_path / "out"
    assert main(["run", str(folder), "--product", "P1", "--scenario", "Alt", "--out", str(out)]) == 0
    with (out / "results.csv").open(encoding="utf-8-sig", newline="") as f:
        assert [row["scenario"] for row in csv.DictReader(f)] == ["Alt"]
    printed = capsys.readouterr().out
    assert "[Alt]" in printed and "[Base]" not in printed


def test_run_unknown_product_clean_error(folder, tmp_path, capsys):
    out = tmp_path / "out"
    assert main(["run", str(folder), "--product", "ZZZ", "--out", str(out)]) == 1
    err = capsys.readouterr().err
    assert err.startswith("error:") and "unknown product" in err
    assert len(err.splitlines()) == 1
    assert not out.exists()


def test_unknown_scenario_clean_error(folder, tmp_path, capsys):
    out = tmp_path / "out"
    assert main(["run", str(folder), "--scenario", "Nope", "--out", str(out)]) == 1
    err = capsys.readouterr().err
    assert err.startswith("error:") and "unknown scenario" in err
    assert not out.exists()


def test_missing_folder(tmp_path, capsys):
    assert main(["validate", str(tmp_path / "nope")]) == 1
    err = capsys.readouterr().err
    assert err.startswith("error:") and "not found" in err
    assert len(err.splitlines()) == 1


def test_unwritable_output_clean_error(folder, tmp_path, capsys):
    blocker = tmp_path / "blocker"  # a file where the output folder should go
    blocker.write_text("not a folder", encoding="utf-8")
    assert main(["run", str(folder), "--out", str(blocker)]) == 1
    err = capsys.readouterr().err
    assert err.startswith("error:") and "Traceback" not in err


def test_validate_error_exit_1(tiny_study, tmp_path, capsys):
    first = replace(tiny_study.inventory[0], process_id="NOPE")
    bad = replace(tiny_study, inventory=(first, *tiny_study.inventory[1:]))
    folder = tmp_path / "bad"
    save_study(bad, folder)

    assert main(["validate", str(folder)]) == 1
    printed = capsys.readouterr().out
    assert "ERROR [UNKNOWN_PROCESS]" in printed and "1 errors" in printed

    out = tmp_path / "out"
    assert main(["run", str(folder), "--out", str(out)]) == 1
    captured = capsys.readouterr()
    assert "UNKNOWN_PROCESS" in captured.out
    assert captured.err.startswith("error:") and len(captured.err.splitlines()) == 1
    assert not out.exists()


def test_validate_warnings_exit_0(folder, capsys):
    assert main(["validate", str(folder)]) == 0
    printed = capsys.readouterr().out
    assert "WARNING [DOMINANT_LINE]" in printed
    assert "0 errors, 1 warnings" in printed


def test_interpretation_uses_first_scenario(noted_folder, tmp_path):
    out = tmp_path / "out"
    assert main(["run", str(noted_folder), "--out", str(out)]) == 0
    html = dashboard(out)
    assert "Electricity matters" in html and "Steel for two" in html
    assert "45.5%" not in html  # 5 of 11 would mean Alt was mixed into Base


def test_interpretation_skips_other_products(noted_folder, tmp_path):
    out = tmp_path / "out"
    assert main(["run", str(noted_folder), "--product", "P1", "--out", str(out)]) == 0
    html = dashboard(out)
    assert "Electricity matters" in html and "Steel for two" not in html


def test_interpretation_follows_scenario(noted_folder, tmp_path):
    out = tmp_path / "out"
    assert main(["run", str(noted_folder), "--scenario", "Alt", "--out", str(out)]) == 0
    html = dashboard(out)
    assert "Electricity matters" in html and "Steel for two" not in html  # P2 has no Alt lines
    assert "55.6%" not in html  # ELEC is not part of P1/Alt


def test_import_xlsx(tmp_path, capsys):
    target = tmp_path / "imported"
    assert main(["import-xlsx", str(WORKBOOK), "--out", str(target)]) == 0
    study = load_study(target)
    assert study.inventory and study.processes
    printed = capsys.readouterr().out
    assert f"{len(study.processes)} processes" in printed
    assert f"{len(study.inventory)} inventory lines" in printed


def test_import_xlsx_missing_file(tmp_path, capsys):
    target = tmp_path / "imported"
    assert main(["import-xlsx", str(tmp_path / "nope.xlsx"), "--out", str(target)]) == 1
    assert capsys.readouterr().err.startswith("error:")
    assert not target.exists()


def test_cp1252_console_no_traceback(tiny_study, tmp_path):
    """An arrow in the data must not crash a console that cannot print it."""
    lines = tuple(
        replace(line, product_name="Product → One", description="Steel → body")
        for line in tiny_study.inventory
    )
    folder = tmp_path / "arrows"
    save_study(replace(tiny_study, inventory=lines), folder)
    out = tmp_path / "out"

    done = subprocess.run(
        [sys.executable, "-m", "lca", "run", str(folder), "--out", str(out)],
        env={**os.environ, "PYTHONIOENCODING": "cp1252"},
        capture_output=True, text=True, encoding="cp1252", errors="replace", timeout=120,
        check=False,
    )
    assert done.returncode == 0, done.stderr
    assert "Traceback" not in done.stderr
    assert "→" in dashboard(out)  # files are UTF-8 whatever the console is


def test_no_command_is_usage_error():
    with pytest.raises(SystemExit) as error:
        main([])
    assert error.value.code == 2


@pytest.mark.parametrize("argv", [[], ["validate"], ["run"], ["import-xlsx"]])
def test_help_is_ascii_and_lists_commands(argv, capsys):
    with pytest.raises(SystemExit) as error:
        main([*argv, "--help"])
    assert error.value.code == 0
    text = capsys.readouterr().out
    assert text.isascii()
    if not argv:
        assert all(command in text for command in ("validate", "run", "import-xlsx"))


def test_app_without_streamlit(monkeypatch, capsys):
    monkeypatch.setattr(importlib.util, "find_spec", lambda name: None)
    assert main(["app"]) == 1
    err = capsys.readouterr().err
    assert err.startswith("error:") and "pip install" in err
    assert len(err.splitlines()) == 1


def test_app_launches_streamlit(monkeypatch):
    calls = []

    def fake_run(argv, **kwargs):
        calls.append(argv)
        return subprocess.CompletedProcess(argv, 0)

    monkeypatch.setattr(subprocess, "run", fake_run)
    assert main(["app"]) == 0
    (argv,) = calls
    assert argv[:5] == [sys.executable, "-m", "streamlit", "run", argv[4]]
    assert argv[4].endswith("app.py") and Path(argv[4]).is_file()
    assert argv[argv.index("--server.port") + 1] == "8501"
    assert argv[argv.index("--browser.gatherUsageStats") + 1] == "false"
    assert argv[argv.index("--server.showEmailPrompt") + 1] == "false"


def test_app_port_and_exit_code(monkeypatch):
    seen = []
    monkeypatch.setattr(
        subprocess, "run", lambda argv, **kw: seen.append(argv) or subprocess.CompletedProcess(argv, 3)
    )
    assert main(["app", "--port", "9000"]) == 3
    assert seen[0][seen[0].index("--server.port") + 1] == "9000"


def test_app_ctrl_c_is_a_quiet_exit(monkeypatch, capsys):
    def interrupted(argv, **kwargs):
        raise KeyboardInterrupt

    monkeypatch.setattr(subprocess, "run", interrupted)
    assert main(["app"]) == 0
    assert capsys.readouterr().err == ""


def test_app_help_is_ascii(capsys):
    with pytest.raises(SystemExit):
        main(["app", "--help"])
    assert capsys.readouterr().out.isascii()


def test_importing_the_cli_does_not_import_streamlit():
    done = subprocess.run(
        [sys.executable, "-c", "import sys, lca.cli; sys.exit('streamlit' in sys.modules)"],
        check=False, timeout=120,
    )
    assert done.returncode == 0
