"""The LCA Tool web app (Streamlit). Start it with `lca app`.

This file only draws widgets: every number comes from `lca.analysis.analyze`. Streamlit runs
`main()` again after each click or edit, so each run rebuilds the study from the editors.

Editor pattern (it avoids Streamlit's edit-reset loop): the tables are fed the rows captured when
the study was loaded, never their own edited output, and a `load_id` that is part of every editor
key makes a new load start from clean editors. Edited tables go through `study_from_rows`; if that
fails the message is shown and the last valid study stays in `st.session_state["study"]`.
"""

import os
import tempfile
from collections.abc import Callable, Iterable, Mapping, Sequence
from pathlib import Path
from typing import Any

import pandas as pd
import streamlit as st

# Every import is absolute: `streamlit run` puts this folder, not its parent, on sys.path.
from lca.analysis import Analysis, analyze, report_files
from lca.calculator import STAGE_ORDER, by_stage, top_contributors, total
from lca.errors import DataError, LcaError
from lca.io import (
    INTERPRETATION_COLUMNS,
    INVENTORY_COLUMNS,
    LIBRARY_COLUMNS,
    PROJECT_FILE,
    PROJECT_KEYS,
    SUPPLIER_COLUMNS,
    StudyRows,
    load_study,
    save_study,
    study_from_rows,
    study_to_rows,
)
from lca.models import IMPACT_LABELS, IMPACT_NAMES, Study
from lca.xlsx_import import import_workbook

EXAMPLE_DIR = Path(__file__).resolve().parents[2] / "examples" / "laptop-bottle-tire"
SOURCE_EXAMPLE = "Bundled example"
SOURCE_UPLOAD = "Upload Excel workbook"
SOURCE_FOLDER = "Open study folder"
HOSTED_ENV = "LCA_HOSTED"

RESULTS, INVENTORY, LIBRARY, SUPPLIERS, INTERPRETATION, SCOPE, CHECKS = TAB_NAMES = (
    "Results", "Inventory", "Library", "Suppliers", "Interpretation", "Goal & Scope", "Checks",
)
PROJECT_LABELS = {
    "title": "Project title", "functional_unit": "Functional unit",
    "system_boundary": "System boundary", "audience": "Audience", "review_type": "Review type",
    "owner": "Owner", "date": "Date",
}
LIBRARY_NUMBERS = ("gwp_kg_co2e", "energy_mj", "water_l")
INVENTORY_NUMBERS = ("line_id", "quantity_in", "quantity_out")
SUPPLIER_NUMBERS = ("supply_share_pct", "emission_factor", "renewable_pct")
XLSX_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
DOWNLOADS = (
    ("dashboard.html", "text/html"), ("results.csv", "text/csv"), ("results.xlsx", XLSX_MIME),
)

Tabs = Mapping[str, Any]  # tab name -> the container st.tabs returned for it


def main() -> None:
    """Draw the whole app."""
    st.set_page_config(page_title="LCA Tool", layout="wide")
    st.title("LCA Tool")
    _sidebar_source()
    rows: StudyRows | None = st.session_state.get("rows")
    if rows is None:
        st.info("Pick a study in the sidebar to begin.")
        return

    banner = st.container()  # filled once the editors have run, but shown above the tabs
    tabs = dict(zip(TAB_NAMES, st.tabs(TAB_NAMES)))
    study, edit_error = _apply_edits(_edit_tables(tabs, rows, st.session_state["load_id"]))
    if edit_error:
        banner.error(f"Your last edit was not applied, so the results are from the study "
                     f"before it: {edit_error}")
    product, scenario = _sidebar_choice(study)
    _show_outputs(tabs, study, product, scenario)
    _sidebar_save(study, edit_error)


# ----- helpers the tests use ------------------------------------------------------------------


def editor_frame(
    rows: Sequence[Mapping[str, Any]], columns: Sequence[str], number_columns: Sequence[str]
) -> pd.DataFrame:
    """A typed frame for st.data_editor: number columns are float, the rest nullable text.

    Building it from `columns` keeps an empty table's columns, so rows can still be added.
    """
    frame = pd.DataFrame(list(rows), columns=list(columns))
    for column in columns:
        frame[column] = frame[column].astype(float if column in number_columns else "string")
    return frame


def rows_from_frame(frame: pd.DataFrame) -> list[dict[str, Any]]:
    """Edited table to plain rows; pd.NA, NaN and None all become None (never the text "<NA>")."""
    return frame.astype(object).where(frame.notna(), None).to_dict("records")


def load_uploaded_workbook(data: bytes, filename: str) -> Study:
    """Import an uploaded Excel workbook. Errors name the file as the user knew it.

    The bytes are written under the original file name in a temporary folder (a
    NamedTemporaryFile cannot be reopened on Windows) and removed afterwards.
    """
    name = Path(filename).name or "workbook.xlsx"
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        path = Path(folder) / name
        try:
            path.write_bytes(data)
        except OSError:
            raise DataError(f"{name}: cannot open an upload with this file name") from None
        try:
            return import_workbook(path)
        except DataError as error:
            message = str(error)
            raise DataError(message if name in message else f"{name}: {message}") from None


# ----- sidebar: study source, product and scenario, save --------------------------------------


def _hosted() -> bool:
    """True when LCA_HOSTED is set to anything non-empty (a public demo).

    Open study folder and Save study read and write the server's disk, which is wrong for a
    public demo, so a hosted app hides them. It is read at call time, not at import.
    """
    return bool(os.environ.get(HOSTED_ENV))


def _sidebar_source() -> None:
    """Pick where the study comes from; a new choice (or a click on Load) loads it."""
    sources = ([SOURCE_EXAMPLE] if EXAMPLE_DIR.is_dir() else []) + [SOURCE_UPLOAD]
    if not _hosted():
        sources.append(SOURCE_FOLDER)
    with st.sidebar:
        source = st.radio("Study source", sources, key="source")
        if source == SOURCE_EXAMPLE:
            _load_once("example", lambda: load_study(EXAMPLE_DIR))
        elif source == SOURCE_UPLOAD:
            upload = st.file_uploader("Excel workbook (.xlsx)", type="xlsx", key="upload")
            if upload is not None:
                _load_once(
                    ("upload", upload.file_id),
                    lambda: load_uploaded_workbook(upload.getvalue(), upload.name),
                )
        else:
            folder = st.text_input("Study folder", key="folder_path")
            if st.button("Load", key="load_folder"):
                _load(("folder", folder), lambda: load_study(_folder_path(folder)))
        if st.session_state.get("load_error"):
            st.error(st.session_state["load_error"])


def _load_once(token: object, loader: Callable[[], Study]) -> None:
    """Load unless this very source was already tried (edits survive every rerun)."""
    if st.session_state.get("attempted") != token:
        _load(token, loader)


def _load(token: object, loader: Callable[[], Study]) -> None:
    """Replace the study with what `loader` returns; on failure show why and keep the old one."""
    state = st.session_state
    state["attempted"] = token
    try:
        study = loader()
    except (LcaError, OSError) as error:
        state["load_error"] = str(error)
        return
    state["load_error"] = None
    state["study"] = study
    state["rows"] = study_to_rows(study)
    state["load_id"] = state.get("load_id", 0) + 1


def _folder_path(text: str) -> Path:
    """A typed or pasted folder path (Windows 'Copy as path' adds quotes)."""
    text = text.strip().strip('"')
    if not text:
        raise DataError("type a folder path first")
    return Path(text)


def _sidebar_choice(study: Study) -> tuple[str | None, str | None]:
    """Product and scenario pickers; the scenarios offered follow the chosen product."""
    with st.sidebar:
        st.divider()
        products = study.product_ids()
        if not products:
            st.info("The inventory has no lines yet.")
            return None, None
        product = _pick("Product", "product", products)
        st.caption(study.product_name(product))
        lines = (line for line in study.inventory if line.product_id == product)
        scenario = _pick("Scenario", "scenario", tuple(dict.fromkeys(ln.scenario for ln in lines)))
    return product, scenario


def _pick(label: str, key: str, options: Sequence[str]) -> str:
    """A selectbox that falls back to the first option when its old choice has disappeared."""
    if st.session_state.get(key) not in options:
        st.session_state.pop(key, None)
    return st.selectbox(label, options, key=key)


def _sidebar_save(study: Study, edit_error: str | None) -> None:
    """Text input and button that write the current study to a folder (not shown when hosted)."""
    if _hosted():
        return
    with st.sidebar:
        st.divider()
        text = st.text_input("Save study to folder", key="save_path")
        target = text.strip().strip('"')
        confirmed = True
        if target and (Path(target) / PROJECT_FILE).exists():
            st.warning("That folder already holds a study. Saving replaces its files.")
            confirmed = st.checkbox("Replace the existing study", key=f"replace_{target}")
        if edit_error:
            st.caption("Fix the edit shown above before saving.")
        if st.button("Save study", key="save_study", disabled=bool(edit_error)):
            _save(study, text, confirmed)


def _save(study: Study, text: str, confirmed: bool) -> None:
    """Write the study, or say why not."""
    try:
        if not confirmed:
            raise DataError("tick the box to replace the existing study")
        folder = _folder_path(text)
        save_study(study, folder)
    except (LcaError, OSError) as error:
        st.error(f"Not saved: {error}")
    else:
        st.success(f"Saved to {folder}")


# ----- editing: one function per tab ----------------------------------------------------------


def _edit_tables(tabs: Tabs, rows: StudyRows, load_id: int) -> StudyRows:
    """Draw the editors and return the tables as they are now."""
    return StudyRows(
        project=_scope_tab(tabs[SCOPE], rows.project, load_id),
        library=_library_tab(tabs[LIBRARY], rows, load_id),
        inventory=_inventory_tab(tabs[INVENTORY], rows, load_id),
        suppliers=_suppliers_tab(tabs[SUPPLIERS], rows, load_id),
        notes=_notes_tab(tabs[INTERPRETATION], rows, load_id),
    )


def _apply_edits(edited: StudyRows) -> tuple[Study, str | None]:
    """Build the study from the edited tables; a bad edit keeps the last valid study."""
    try:
        study = study_from_rows(edited)
    except LcaError as error:
        return st.session_state["study"], str(error)
    st.session_state["study"] = study
    return study, None


def _table(
    tab: Any, key: str, rows: Sequence[Mapping[str, Any]], columns: Sequence[str],
    numbers: Sequence[str], config: Mapping[str, Any],
) -> list[dict[str, Any]]:
    """One editable table in a tab; returns its rows after the user's edits."""
    with tab:
        edited = st.data_editor(
            editor_frame(rows, columns, numbers), key=key, num_rows="dynamic", hide_index=True,
            column_config=dict(config),
        )
    return rows_from_frame(edited)


def _options(*groups: Iterable[Any]) -> list[str]:
    """The distinct non-blank values of all groups, first seen first."""
    return list(dict.fromkeys(value for group in groups for value in group if value))


def _number(**options: Any) -> Any:
    """A number column that cannot go below zero."""
    return st.column_config.NumberColumn(min_value=0, **options)


def _library_tab(tab: Any, rows: StudyRows, load_id: int) -> list[dict[str, Any]]:
    """Process library: impact factors per one unit of each process."""
    config = {column: st.column_config.NumberColumn() for column in LIBRARY_NUMBERS}  # credits may be < 0
    return _table(
        tab, f"library_{load_id}", rows.library, LIBRARY_COLUMNS, LIBRARY_NUMBERS, config
    )


def _inventory_tab(tab: Any, rows: StudyRows, load_id: int) -> list[dict[str, Any]]:
    """Inventory lines; the stage is picked from a list, the process id is typed.

    Streamlit resets a table whose column options change, so the process id is free text (a
    process added in Library can be used at once) and the Checks tab flags any unknown id.
    """
    config = {
        "process_id": st.column_config.TextColumn(
            help="Must match a process_id in Library; the Checks tab flags unknown ids."
        ),
        "stage": st.column_config.SelectboxColumn(
            options=_options(STAGE_ORDER, (r["stage"] for r in rows.inventory))
        ),
        "line_id": _number(step=1, format="%d"),
        "quantity_in": _number(),
        "quantity_out": _number(),
    }
    return _table(
        tab, f"inventory_{load_id}", rows.inventory, INVENTORY_COLUMNS, INVENTORY_NUMBERS, config
    )


def _suppliers_tab(tab: Any, rows: StudyRows, load_id: int) -> list[dict[str, Any]]:
    """Suppliers; percentages stay between 0 and 100."""
    config = {
        "supply_share_pct": _number(max_value=100), "renewable_pct": _number(max_value=100),
        "emission_factor": _number(),
    }
    return _table(
        tab, f"suppliers_{load_id}", rows.suppliers, SUPPLIER_COLUMNS, SUPPLIER_NUMBERS, config
    )


def _notes_tab(tab: Any, rows: StudyRows, load_id: int) -> list[dict[str, Any]]:
    """Interpretation notes; the impact is picked from a list."""
    config = {"impact": st.column_config.SelectboxColumn(options=list(IMPACT_NAMES))}
    return _table(
        tab, f"notes_{load_id}", rows.notes, INTERPRETATION_COLUMNS, (), config
    )


def _scope_tab(tab: Any, project: Mapping[str, str], load_id: int) -> dict[str, str]:
    """Goal and scope: one text field per project key."""
    with tab:
        return {
            key: st.text_input(PROJECT_LABELS[key], value=project[key], key=f"project_{key}_{load_id}")
            for key in PROJECT_KEYS
        }


# ----- output: one function per tab -----------------------------------------------------------


def _show_outputs(tabs: Tabs, study: Study, product: str | None, scenario: str | None) -> None:
    """Analyze the chosen product and scenario and fill the read-only parts of the tabs."""
    try:
        analysis = analyze(study, product, scenario)
    except LcaError as error:
        with tabs[RESULTS]:
            st.error(str(error))
        return
    _results_tab(tabs[RESULTS], analysis)
    _scores_table(tabs[SUPPLIERS], analysis)
    _shares_table(tabs[INTERPRETATION], analysis)
    _checks_tab(tabs[CHECKS], analysis)


def _results_tab(tab: Any, analysis: Analysis) -> None:
    """Totals, GWP by stage, top contributors and the downloads."""
    with tab:
        if analysis.has_errors:
            st.error("The study has validation errors, so nothing was calculated. "
                     "See the Checks tab for the list.")
            return
        _metrics(analysis)
        _stage_chart(analysis)
        _top_table(analysis)
        _downloads(analysis)


def _fmt(value: float) -> str:
    """A number for a metric card: 368.5, 0.6285 and 12,345.6; never in e-notation."""
    if abs(value) >= 100:
        return f"{value:,.1f}"
    text = f"{value:.4g}"
    return f"{value:.6f}" if "e" in text else text


def _metrics(analysis: Analysis) -> None:
    """Three cards: GWP, energy and water of the chosen product and scenario."""
    totals = total(analysis.results)
    for column, name in zip(st.columns(3), IMPACT_NAMES):
        label, _, unit = IMPACT_LABELS[name].partition(" (")
        column.metric(label, f"{_fmt(totals.get(name))} {unit.rstrip(')')}")


def _stage_chart(analysis: Analysis) -> None:
    """Bar chart of GWP per life-cycle stage, in STAGE_ORDER."""
    st.subheader("GWP by life-cycle stage")
    stages = by_stage(analysis.results)
    frame = pd.DataFrame(
        {"Stage": list(stages), IMPACT_LABELS["gwp"]: [impacts.gwp for impacts in stages.values()]}
    ).set_index("Stage")
    try:
        st.bar_chart(frame, sort=False)  # keep the stages in life-cycle order
    except TypeError:  # an older Streamlit without the sort option
        st.bar_chart(frame)


def _top_table(analysis: Analysis) -> None:
    """The ten lines with the largest GWP."""
    st.subheader("Top contributors (GWP)")
    st.dataframe(
        pd.DataFrame([
            {
                "Line": r.line.line_id, "Stage": r.line.stage, "Process": r.line.process_id,
                "Description": r.line.description, IMPACT_LABELS["gwp"]: r.impacts.gwp,
                IMPACT_LABELS["energy"]: r.impacts.energy, IMPACT_LABELS["water"]: r.impacts.water,
            }
            for r in top_contributors(analysis.results, "gwp", 10)
        ]),
        hide_index=True,
    )


def _downloads(analysis: Analysis) -> None:
    """One download button per report file."""
    try:
        files = report_files(analysis)
    except (LcaError, OSError) as error:
        st.error(f"Could not prepare the downloads: {error}")
        return
    for column, (name, mime) in zip(st.columns(len(DOWNLOADS)), DOWNLOADS):
        column.download_button(f"Download {name}", files[name], file_name=name, mime=mime,
                               key=f"download_{name}")


def _scores_table(tab: Any, analysis: Analysis) -> None:
    """Supplier ESI scores, below the suppliers editor."""
    with tab:
        st.subheader("Supplier scores (ESI)")
        if not analysis.supplier_scores:
            st.caption("No suppliers yet.")
            return
        st.dataframe(
            pd.DataFrame([
                {
                    "Supplier": s.supplier.supplier_id, "Name": s.supplier.name,
                    "Process": s.supplier.process_id, "Certification score": s.certification_score,
                    "Emission-factor score": s.factor_score, "ESI": s.esi, "Risk": s.risk,
                }
                for s in analysis.supplier_scores
            ]),
            hide_index=True,
        )


def _shares_table(tab: Any, analysis: Analysis) -> None:
    """Contribution share and data-quality flag of each note, below the notes editor."""
    with tab:
        st.subheader("Contribution of each noted process")
        if analysis.has_errors:
            st.caption("Shown once the study has no validation errors.")
        elif not analysis.interpretation:
            st.caption("No notes for the selected product.")
        else:
            st.dataframe(
                pd.DataFrame([
                    {
                        "Impact": row.note.impact, "Process": row.note.process_id,
                        "Stage": row.note.stage_label, "Share (%)": round(row.share * 100, 1),
                        "Data quality": row.data_quality,
                    }
                    for row in analysis.interpretation
                ]),
                hide_index=True,
            )


def _checks_tab(tab: Any, analysis: Analysis) -> None:
    """Every validation issue: errors in red, warnings in yellow."""
    with tab:
        for issue in analysis.issues:
            show = st.error if issue.level == "error" else st.warning
            show(f"[{issue.code}] {issue.message}")
        if not analysis.issues:
            st.success("No issues found.")


if __name__ == "__main__":
    main()
