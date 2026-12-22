"""Write the study as an Excel workbook that calculates by itself.

The workbook is for screening: change a quantity or a factor in Excel and every total follows. The
formulas repeat what the program does, and a test has Excel recalculate them. Excel shows saved
results until the reader allows editing, so each formula is stored together with its result.
"""

import math
import re
import zipfile
from pathlib import Path

from openpyxl import Workbook
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from openpyxl.chart import BarChart, Reference
from openpyxl.chart.label import DataLabelList
from openpyxl.chart.shapes import GraphicalProperties
from openpyxl.formatting.rule import DataBarRule, FormulaRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation

from lca.checks import LONGEST_TRIP_KM
from lca.impacts import times_needed
from lca.library import blank_study
from lca.report import gather
from lca.scenarios import all_versions
from lca.study import STAGES, UNITS, Line, Study, load_original
from lca.uncertainty import BASIC_VARIANCE, QUALITY_VARIANCE, spread_of

FILE_NAME = "lca-screening.xlsx"
BLANK_NAME = "lca-blank.xlsx"
SPARE_ROWS = 20  # empty lines for the reader's own parts and factors
BLANK_ROWS = 60  # the same in the blank workbook
HEAD, TOP = 5, 6  # the table header and the first row under it, the same on every table sheet

NAVY, BLUE, WHITE, INK, SOFT = "17324D", "1F5FAE", "FFFFFF", "17222B", "5A6872"
HEADER, ENTRY, RESULT = (PatternFill("solid", fgColor=c) for c in ("DCE6F1", "FFF8E1", "F1F5F9"))
BAND = PatternFill("solid", fgColor=NAVY)
HAIR, RULE = Side(style="thin", color="DDE4EA"), Side(style="medium", color=BLUE)
PERCENT = "0.0%"


class Page:
    """One sheet, plus the results of its formulas."""

    def __init__(self, book: Workbook, title: str, widths: list[float], heading: str, intro: str,
                 tab: str = NAVY):
        self.sheet = book.create_sheet(title)
        self.widths = widths
        self.results: dict[str, float | str] = {}
        for index, width in enumerate(widths, start=1):
            self.sheet.column_dimensions[get_column_letter(index)].width = width
        self.sheet.sheet_view.showGridLines = False
        self.sheet.sheet_properties.tabColor = tab
        self.sheet.page_setup.orientation = "landscape"
        self.sheet.page_setup.paperSize = 9  # A4
        self.sheet.page_setup.fitToHeight = 0
        self.sheet.sheet_properties.pageSetUpPr.fitToPage = True
        for row, height in ((1, 34), (2, 21), (3, 9)):
            self.sheet.row_dimensions[row].height = height
        for column in range(1, len(widths) + 1):
            for row in (1, 2):
                self.sheet.cell(row, column).fill = BAND
        self.put("A1", heading, size=18, bold=True, color=WHITE)
        self.put("A2", intro, color="C9D8E8").alignment = Alignment(vertical="top", indent=1)
        self.sheet["A1"].alignment = Alignment(vertical="center", indent=1)

    def put(self, ref, value, form="General", *, bold=False, color=INK, size=10, wrap=False,
            right=False):
        cell = self.sheet[ref]
        cell.value = clean(value)
        if isinstance(value, str):
            cell.data_type = "s"  # text stays text, also when it starts with "="
        cell.number_format = form
        cell.font = Font(name="Arial", size=size, bold=bold, color=color)
        cell.alignment = Alignment(
            vertical="center", wrap_text=wrap, horizontal="right" if right else None
        )
        return cell

    def entry(self, ref, value, form="General", *, wrap=False, left=False):
        """A cell the reader may change."""
        cell = self.put(ref, value, form, wrap=wrap)
        cell.fill = ENTRY
        cell.border = Border(top=HAIR, bottom=HAIR, left=HAIR, right=HAIR)
        if left:
            cell.alignment = Alignment(horizontal="left", vertical="center")
        return cell

    def calc(self, ref, formula, result, form="General", *, bold=False, color=INK, size=10,
             right=False):
        """A formula and what it should give."""
        cell = self.put(ref, None, form, bold=bold, color=color, size=size, right=right)
        cell.value = "=" + formula
        cell.border = Border(bottom=HAIR)
        self.results[ref] = result
        return cell

    def section(self, ref: str, title: str, columns: int):
        """A heading with a line under it."""
        cell = self.put(ref, title, bold=True, size=12, color=NAVY)
        if cell.column == 1:  # beside a table, its rows set the height
            self.sheet.row_dimensions[cell.row].height = 22
        for offset in range(columns):
            self.sheet.cell(cell.row, cell.column + offset).border = Border(bottom=RULE)

    def header(self, row: int, names: list, first: int = 1, numbers: tuple[int, ...] = ()):
        for index, name in enumerate(names):
            cell = self.put(f"{get_column_letter(first + index)}{row}", name, bold=True)
            cell.fill = HEADER
            cell.alignment = Alignment(
                vertical="center", wrap_text=True, horizontal="right" if index in numbers else None
            )

    def groups(self, row: int, spans: list[tuple[str, int, int]]):
        """Titles above the header that say what a block of columns is for."""
        for title, first, last in spans:
            self.section(f"{get_column_letter(first)}{row}", title, last - first + 1)

    def total(self, row: int, columns: str):
        for column in columns:
            cell = self.sheet[f"{column}{row}"]
            cell.fill = RESULT
            cell.border = Border(top=Side(style="thin", color=NAVY))

    def fit(self, row: int, texts: dict[int, tuple[str, float]] | dict[int, str]):
        """Make a row tall enough for its wrapped text."""
        lines = [1]
        for column, text in texts.items():
            text, width = text if isinstance(text, tuple) else (text, self.widths[column - 1])
            lines.append(math.ceil(len(str(text)) / (1.12 * width)))
        self.sheet.row_dimensions[row].height = 13 * max(lines) + 5

    def gap(self, columns: str):
        """A little room between a number and the text to its right."""
        for column in columns:
            for cell in self.sheet[column][HEAD - 1:]:
                if cell.alignment.horizontal is None:
                    cell.alignment = Alignment(
                        vertical="center", wrap_text=cell.alignment.wrap_text, indent=1
                    )

    def hide(self, *columns: str):
        for column in columns:
            self.sheet.column_dimensions[column].hidden = True

    def choices(self, cells: str, source: str):
        rule = DataValidation(type="list", formula1=source, allow_blank=True)
        rule.errorTitle, rule.error = "Not in the list", "Pick a value from the list."
        self.sheet.add_data_validation(rule)
        rule.add(cells)


def clean(value):
    return ILLEGAL_CHARACTERS_RE.sub("", value) if isinstance(value, str) else value


def write_workbook(study: Study, facts: dict, path: Path) -> Path:
    book = Workbook()
    book.remove(book.active)
    book.calculation.fullCalcOnLoad = True
    book.properties.creator = study.info.get("owner", "")
    book.properties.title = f"{study.name}: LCA screening"

    model = Model(study, facts)
    start = Page(book, "Start", [5, 26, 84], study.name,
                 "Life-cycle assessment workbook, structured following ISO 14040 and ISO 14044")
    results = Page(book, "Results", [31, 13, 13, 3, 35, 13, 13], "Results",
                   study.info.get("functional_unit", ""), BLUE)
    pages = [start, results, scope_page(book, model), inventory_page(book, model),
             factors_page(book, model)]
    if study.scenarios:
        pages.append(scenarios_page(book, model))
    pages.append(uncertainty_page(book, model))
    pages.append(checks_page(book, model))
    if facts["changes"]:
        pages.append(corrections_page(book, model))
    results_page(results, model)
    start_page(start, model, [page.sheet.title for page in pages])

    path.parent.mkdir(parents=True, exist_ok=True)
    book.save(path)
    store_results(path, pages)
    return path


class Model:
    """Where things stand in the workbook, so that every sheet points at the same cells."""

    def __init__(self, study: Study, facts: dict):
        self.study, self.facts = study, facts
        self.names = factor_names(study)
        self.top = TOP
        # Small products need more decimals, or their columns would be full of zeros.
        size = 0 if facts["baseline"] >= 10 else 1 if facts["baseline"] >= 1 else 2
        self.fine, self.rough = "#,##0.00" + "0" * size, "#,##0.0" + "0" * size
        spare = BLANK_ROWS if facts.get("blank") else SPARE_ROWS
        self.last = self.top + len(study.lines) + spare - 1
        self.last_factor = self.top + len(study.factors) + SPARE_ROWS - 1
        self.rows = range(self.top, self.last + 1)
        self.service, self.life, self.mass = (f"'Goal and scope'!$B${row}" for row in (6, 7, 8))
        # New lines continue the numbering, also when the study's own numbers have gaps.
        self.skipped = max((line.id for line in study.lines), default=0) - len(study.lines)
        self.weight = study.info.get("shipped_mass_kg") or sum(
            line.quantity for line in study.lines if line.unit == "kg"
        )
        kilos = f'SUMIFS({self.inventory("E")},{self.inventory("F")},"kg")'
        self.mass = f'IF({self.mass}="",{kilos},{self.mass})'

    def line(self, row: int) -> Line | None:
        index = row - self.top
        return self.study.lines[index] if index < len(self.study.lines) else None

    def inventory(self, column: str) -> str:
        return f"Inventory!${column}${self.top}:${column}${self.last}"

    def factors(self, column: str) -> str:
        return f"Factors!${column}${self.top}:${column}${self.last_factor}"

    def kilos(self, line: Line) -> float:
        times = times_needed(self.study, line)
        return line.quantity * times * self.study.factors[line.factor_id].climate


def factor_names(study: Study) -> dict[str, str]:
    """Readable names for the drop-down list. Two factors with one name get their id added."""
    names = [factor.name for factor in study.factors.values()]
    return {
        key: factor.name if names.count(factor.name) == 1 else f"{factor.name} ({key})"
        for key, factor in study.factors.items()
    }


def write_blank(path: Path) -> Path:
    """The workbook for someone's own product: every factor in the library and three example lines."""
    study = blank_study()
    return write_workbook(study, {**gather(study, 1), "blank": True}, path)


def start_page(page: Page, model: Model, titles: list[str]) -> None:
    about = {
        "Results": "The total, its range, the largest parts and the what-if results. Nothing to fill in.",
        "Goal and scope": "Why the study is done, what it covers and for how many years of use.",
        "Inventory": "Every part, material and service, with its quantity. Start here for a new product.",
        "Factors": "The climate impact of one unit of each material or service, with its source.",
        "Scenarios": "What-if changes: another material, another quantity or a longer life.",
        "Uncertainty": "What moves the result most, and the range it falls in.",
        "Checks and sources": "What is covered, what is left out and where the values come from.",
        "Corrections": "The original workbook line by line, and the effect of every correction.",
    }
    steps = [
        "Save a copy under your product's name.",
        "Goal and scope: say what you study, and set the years of use.",
        "Inventory: overwrite the parts with your own and clear the rest. Choose stage and factor from the lists.",
        "Factors: if a material is missing, add it in the empty rows, with its source.",
        "Give a low and a high quantity where you are unsure. The range on Results uses them.",
        "Inventory, column Check: fix every line that does not say OK.",
        "Read Results. Then note in Checks and sources what you left out.",
    ]
    follow(page, "A1", model.product, model.study.name)
    page.section("A4", "Use it for your own product", 3)
    row = 5
    for number, text in enumerate(steps, start=1):
        page.put(f"A{row}", number, bold=True, color=BLUE).alignment = Alignment(
            horizontal="center", vertical="center"
        )
        page.put(f"B{row}", text)
        page.sheet.row_dimensions[row].height = 19
        row += 1
    row += 1
    page.section(f"A{row}", "Colours", 3)
    for fill, name, text in (
        (ENTRY, "You fill this in", "Every other sheet follows when you change it."),
        (None, "Calculated", "A formula. Leave it as it is."),
    ):
        row += 1
        cell = page.put(f"B{row}", name)
        cell.border = Border(top=HAIR, bottom=HAIR, left=HAIR, right=HAIR)
        if fill:
            cell.fill = fill
        page.put(f"C{row}", text)
        page.sheet.row_dimensions[row].height = 19
    row += 2
    page.section(f"A{row}", "Sheets", 3)
    for title in titles[1:]:
        row += 1
        link = page.put(f"B{row}", title, bold=True, color=BLUE)
        link.hyperlink = f"#'{title}'!A1"
        page.put(f"C{row}", about[title])
        page.sheet.row_dimensions[row].height = 19
    row += 2
    page.put(f"A{row}", "This is a screening tool. It makes no claim to meet every requirement of the "
             "standards. Helper columns are hidden; use Unhide to see them.", color=SOFT, size=9)
    owner = " ".join(str(model.study.info[key]) for key in ("owner", "date") if model.study.info.get(key))
    page.put(f"A{row + 1}", owner, color=SOFT, size=9)


def follow(page: Page, ref: str, source: str, text: str) -> None:
    """Let a heading follow what the reader types elsewhere, without changing how it looks."""
    page.sheet[ref].value = f'=IF({source}="","",{source})'
    page.sheet[ref].data_type = "f"
    page.results[ref] = clean(" ".join(str(text).split()))


def scope_page(book: Workbook, model: Model) -> Page:
    info = model.study.info
    page = Page(book, "Goal and scope", [38, 104], "Goal and scope",
                "Phase 1 of 4. What the study answers, for whom, and what it covers.")
    page.header(HEAD, ["Setting", "Value"])
    settings = [
        ("Years of use the results cover", model.study.service_years),
        ("Years the product lasts", model.study.life_years),
        ("Shipped weight in kg (empty: all kg lines)", info.get("shipped_mass_kg")),
    ]
    for row, (name, value) in enumerate(settings, start=TOP):
        page.put(f"A{row}", name)
        page.entry(f"B{row}", value, left=True)
        page.sheet.row_dimensions[row].height = 19
    row = TOP + len(settings)
    page.put(f"A{row}", "Product")
    page.entry(f"B{row}", model.study.name, left=True)
    page.sheet.row_dimensions[row].height = 19
    model.product = f"'Goal and scope'!$B${row}"
    row += 2
    for heading, key in (
        ("Goal", "goal"), ("Functional unit", "functional_unit"), ("Boundary", "boundary"),
        ("Audience", "audience"), ("Method", "method"), ("Assumptions", "assumptions"),
        ("Limitations", "limitations"), ("Conclusions", "conclusions"),
    ):
        texts = info.get(key) or [""]
        texts = [texts] if isinstance(texts, str) else texts
        page.put(f"A{row}", heading, bold=True, color=NAVY)
        if key == "functional_unit":
            model.unit = f"'Goal and scope'!$B${row}"
        for text in texts:
            text = " ".join(str(text).split())
            page.entry(f"B{row}", text, wrap=True)
            page.fit(row, {2: text})
            row += 1
        page.sheet.row_dimensions[row].height = 8
        row += 1
    return page


def inventory_page(book: Workbook, model: Model) -> Page:
    page = Page(
        book, "Inventory", [5, 15, 32, 46, 11, 15, 12, 10, 10, 9, 12, 12, 9, 12, 12, 26, 20, 11, 60],
        "Inventory", "Phase 2 of 4. Everything the product needs over its life, one line for each part, "
        "material or service.",
    )
    page.groups(4, [("What you enter", 1, 9), ("What the workbook calculates", 10, 16),
                    ("Where it comes from", 17, 19)])
    page.header(HEAD, [
        "No.", "Stage", "Part", "Factor", "Quantity", "Unit", "Counted", "Low", "High",
        "Times needed", "kg CO2e per unit", "kg CO2e", "Share", "Energy, MJ", "Water, L", "Check",
        "Source", "Sort key", "Note",
    ], numbers=(4, 7, 8, 9, 10, 11, 12, 13, 14, 17))
    page.sheet.row_dimensions[HEAD].height = 30
    names = model.factors("A")
    total = f"SUM($L${model.top}:$L${model.last})"
    for row in model.rows:
        page.sheet.row_dimensions[row].height = 17
        line = model.line(row)
        factor = model.study.factors[line.factor_id] if line else None
        values = [
            line.id, line.stage, line.part, model.names[line.factor_id], line.quantity, None,
            "every year" if line.per_year else "once", line.low, line.high,
        ] if line else [row - model.top + 1 + model.skipped] + [None] * 8
        for column, value in zip("ABCDEFGHI", values, strict=True):
            if column != "F":
                page.entry(f"{column}{row}", value)
        times = times_needed(model.study, line) if line else ""
        kilos = model.kilos(line) if line else ""

        def when_filled(column, formula, result, form="General", row=row, line=line):
            return page.calc(f"{column}{row}", f'IF($C{row}="","",{formula})',
                             result if line else "", form)

        find = f"MATCH($D{row},{names},0)"
        when_filled("F", f"INDEX({model.factors('B')},{find})", line and line.unit)
        when_filled("J", f'IF($G{row}="every year",{model.service},{model.service}/{model.life})',
                    times, "0.00")
        price = f"INDEX({model.factors('C')},{find})"
        when_filled("K", price, factor and factor.climate, "0.0000")
        when_filled("L", f"$E{row}*$J{row}*$K{row}", kilos, model.fine).font = Font(
            name="Arial", size=10, bold=True, color=INK)
        share = kilos / model.facts["baseline"] if line and model.facts["baseline"] else 0
        when_filled("M", f"IF({total}=0,0,$L{row}/{total})", share, PERCENT)
        for column, source, name in (("N", "L", "energy"), ("O", "M", "water")):
            amount = getattr(factor, name) if factor else None
            cell = f"INDEX({model.factors(source)},{find})"
            when_filled(column, f'IF({cell}="","no data",$E{row}*$J{row}*{cell})',
                        "no data" if amount is None else line.quantity * times * amount, "#,##0.00")
            page.sheet[f"{column}{row}"].alignment = Alignment(horizontal="right", vertical="center")
        when_filled(
            "P",
            f'IF($B{row}="","Stage missing",IF(ISNA({find}),"Factor not in the list",'
            f'IF({price}="","Factor has no value",IF($E{row}="","Quantity missing",'
            f'IF(OR(AND($H{row}<>"",$E{row}<$H{row}),AND($I{row}<>"",$E{row}>$I{row})),'
            f'"Quantity outside range",IF(AND($F{row}="tonne-km",'
            f'$E{row}*1000>{LONGEST_TRIP_KM}*{model.mass},{model.mass}>0),'
            f'"Distance typed as freight?","OK"))))))',
            line_check(line, model.weight),
        )
        page.entry(f"Q{row}", line.source if line else None)
        page.entry(f"S{row}", line.note if line else None)
        when_filled("R", f"$L{row}-ROW()/1000000000", line and kilos - row / 1e9, "0.00")
    first, last = model.top, model.last
    page.choices(f"B{first}:B{last}", '"' + ",".join(STAGES) + '"')
    page.choices(f"D{first}:D{last}", f"={names}")
    page.choices(f"G{first}:G{last}", '"once,every year"')
    page.sheet.conditional_formatting.add(f"P{first}:P{last}", FormulaRule(
        formula=[f'AND($P{first}<>"",$P{first}<>"OK")'],
        font=Font(bold=True, color="9C1C1C"), fill=PatternFill("solid", bgColor="FBE3E3")))
    page.sheet.conditional_formatting.add(f"M{first}:M{last}", DataBarRule(
        start_type="num", start_value=0, end_type="num", end_value=1, color="8FB4DE"))
    page.gap("BCFPQS")
    page.hide("R")
    page.sheet.freeze_panes = f"D{TOP}"
    page.sheet.print_title_rows = f"{HEAD}:{HEAD}"
    return page


def line_check(line: Line | None, weight: float) -> str:
    if line and not line.stage:
        return "Stage missing"
    if weight and line and line.unit == "tonne-km" and line.quantity * 1000 > LONGEST_TRIP_KM * weight:
        return "Distance typed as freight?"
    return "OK"


def factors_page(book: Workbook, model: Model) -> Page:
    page = Page(
        book, "Factors", [46, 14, 12, 9, 9, 9, 9, 9, 9, 9, 9, 11, 10, 14, 8, 18, 92],
        "Factors", "The impact of one unit. Quality scores run from 1 (best) to 5. "
        "Where a 95% range is known, it is used instead of the scores.",
    )
    page.groups(4, [("Climate impact", 1, 5), ("Data quality", 6, 11), ("Other impacts", 12, 13),
                    ("Where it comes from", 14, 17)])
    page.header(HEAD, [
        "Factor", "Unit", "kg CO2e per unit", "95% low", "95% high", "Reliable", "Com- plete",
        "Time", "Place", "Tech- nology", "Spread", "Energy, MJ", "Water, L", "Region", "Year",
        "Source", "Note",
    ], numbers=(2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 14))
    page.sheet.row_dimensions[HEAD].height = 30
    known = list(model.study.factors.values())
    for index, row in enumerate(range(model.top, model.last_factor + 1)):
        page.sheet.row_dimensions[row].height = 17
        factor = known[index] if index < len(known) else None
        if factor:
            low, high = factor.climate_range or (None, None)
            scores = factor.quality or (None,) * 5
            year = int(factor.year) if factor.year.isdigit() else factor.year
            values = [model.names[factor.id], factor.unit, factor.climate, low, high, *scores, None,
                      factor.energy, factor.water, factor.region, year, factor.source, factor.note]
        else:
            values = [None] * 17
        for column, value in zip("ABCDEFGHIJKLMNOPQ", values, strict=True):
            if column != "K":
                page.entry(f"{column}{row}", value)
        scored = "+".join(
            f"INDEX(Uncertainty!$M${8 + place}:$Q${8 + place},{column}{row})"
            for place, column in enumerate("FGHIJ")
        )
        page.calc(
            f"K{row}",
            f'IF($A{row}="","",IF(COUNT(D{row}:E{row})=2,LN(E{row}/D{row})/(2*1.96),'
            f"IF(COUNT(F{row}:J{row})<5,0,SQRT(Uncertainty!$M$13+{scored}))))",
            spread_of(factor) if factor else "", "0.000",
        )
    page.gap("NPQ")
    page.sheet.freeze_panes = f"B{TOP}"
    page.sheet.print_title_rows = f"{HEAD}:{HEAD}"
    return page


def scenarios_page(book: Workbook, model: Model) -> Page:
    study = model.study
    versions = all_versions(study)
    width = len(versions)
    key_column = get_column_letter(4 + max(width, 3))
    page = Page(book, "Scenarios", [30, 32, 44, *[15] * max(width, 3), 11], "Scenarios",
                "What if something changes? Every scenario covers the same years of use, so the results "
                "can be compared.")
    page.section("A4", "Scenarios", 6)
    page.header(HEAD, ["Scenario", "Years the product lasts", "Description", "", "", ""])
    rows = {}
    for row, scenario in enumerate(study.scenarios, start=TOP):
        rows[scenario["id"]] = row
        text = scenario.get("description", "")
        page.entry(f"A{row}", scenario["name"])
        page.entry(f"B{row}", versions[scenario["id"]].life_years, left=True)
        page.entry(f"C{row}", text, wrap=True)
        for column in "DEF":
            page.entry(f"{column}{row}", None)
        page.sheet.merge_cells(f"C{row}:F{row}")
        page.fit(row, {3: (text, 86)})

    start = TOP + len(study.scenarios) + 1
    page.section(f"A{start}", "What each scenario changes", 4)
    page.header(start + 1, ["Scenario", "Line no. in Inventory", "New factor, if any",
                            "New quantity"], numbers=(3,))
    changes = [(scenario["name"], change) for scenario in study.scenarios
               for change in scenario.get("lines") or []]
    first, last = start + 2, start + 2 + len(changes) + 4
    for index, row in enumerate(range(first, last + 1)):
        page.sheet.row_dimensions[row].height = 17
        name, change = changes[index] if index < len(changes) else (None, {})
        page.entry(f"A{row}", name)
        page.entry(f"B{row}", change.get("line"), left=True)
        page.entry(f"C{row}", model.names.get(change.get("factor")))
        page.entry(f"D{row}", change.get("quantity"))
        page.calc(f"{key_column}{row}", f'IF(A{row}="","",A{row}&"|"&B{row})',
                  f"{name}|{change['line']}" if name else "")
    page.choices(f"A{first}:A{last}", f"=$A${TOP}:$A${TOP - 1 + len(study.scenarios)}")
    page.choices(f"C{first}:C{last}", f"={model.factors('A')}")

    top = last + 2
    page.section(f"A{top}", "Result for each line, kg CO2e", 3 + width)
    names = ["As studied"] + [scenario["name"] for scenario in study.scenarios]
    page.header(top + 1, ["Stage", "Part", "", *names], numbers=tuple(range(3, 3 + width)))
    page.sheet.row_dimensions[top + 1].height = 30
    # The names above come from the list of scenarios, so that a new name shows up here too.
    for index, key in enumerate(list(versions)[1:], start=5):
        cell = page.sheet.cell(top + 1, index)
        cell.value = f"=$A${rows[key]}"
        page.results[cell.coordinate] = names[index - 4]
    keys, quantities = f"${key_column}${first}:${key_column}${last}", f"$D${first}:$D${last}"
    body = top + 2
    for row, source in enumerate(model.rows, start=body):
        line = model.line(source)
        for column, take, value in (("A", "B", line and line.stage), ("B", "C", line and line.part)):
            page.calc(f"{column}{row}", f'IF(Inventory!${take}{source}="","",Inventory!${take}{source})',
                      value or "")
        page.sheet[f"C{row}"].border = Border(bottom=HAIR)
        for index, (key, version) in enumerate(versions.items()):
            column = get_column_letter(4 + index)
            if index == 0:
                page.calc(f"{column}{row}", f"Inventory!$L{source}", model.kilos(line) if line else "",
                          model.fine)
                continue
            changed = next((item for item in version.lines if line and item.id == line.id), None)
            result = ""
            if changed:
                factor = version.factors[changed.factor_id]
                result = changed.quantity * times_needed(version, changed) * factor.climate
            look = f'$A${rows[key]}&"|"&Inventory!$A{source}'
            found = f"INDEX({quantities},MATCH({look},{keys},0))"
            page.calc(
                f"{column}{row}",
                f'IF(Inventory!$C{source}="","",'
                f'IFERROR(IF({found}="",Inventory!$E{source},{found}),Inventory!$E{source})'
                f'*IF(Inventory!$G{source}="every year",{model.service},{model.service}/$B${rows[key]})'
                f"*IFERROR(INDEX({model.factors('C')},MATCH(INDEX($C${first}:$C${last},"
                f"MATCH({look},{keys},0)),{model.factors('A')},0)),Inventory!$K{source}))",
                result, model.fine,
            )
    bottom = body + len(model.rows)
    model.scenario_totals = []
    page.put(f"A{bottom}", "Total", bold=True)
    climates = [model.facts["baseline"]] + [row["climate"] for row in model.facts["scenarios"]]
    for index, kilos in enumerate(climates):
        column = get_column_letter(4 + index)
        page.calc(f"{column}{bottom}", f"SUM({column}{body}:{column}{bottom - 1})", kilos, model.fine,
                  bold=True)
        name = f"Scenarios!$A${TOP - 1 + index}" if index else None
        model.scenario_totals.append((names[index], name, f"Scenarios!${column}${bottom}", kilos))
    page.total(bottom, "".join(get_column_letter(column) for column in range(1, 4 + width)))
    page.hide(key_column)
    page.sheet.freeze_panes = f"A{TOP}"
    return page


def uncertainty_page(book: Workbook, model: Model) -> Page:
    page = Page(
        book, "Uncertainty", [34, 13, 13, 13, 13, 13, 11, 11, 3, 3, 3, 34, 11, 11, 11, 11, 11],
        "Uncertainty", "Part of phase 4. The total when one input takes its low or high value and the "
        "rest stay put.",
    )
    page.groups(4, [("What moves the result, kg CO2e", 1, 6)])
    page.header(HEAD, ["Part", "Quantity low", "Quantity high", "Factor low", "Factor high",
                       "Largest swing", "Mean", "Variance"], numbers=(1, 2, 3, 4, 5, 6, 7))
    total = "Results!$A$6"
    baseline = model.facts["baseline"]
    mean = variance = 0.0
    for row in model.rows:
        line = model.line(row)
        results = dict.fromkeys("ABCDEFGH", "")
        if line:
            factor, kilos = model.study.factors[line.factor_id], model.kilos(line)
            times, reach = times_needed(model.study, line), math.exp(1.96 * spread_of(factor))
            a, b, c, unit = line.low, line.quantity, line.high, times * factor.climate
            low, high = baseline + (a - b) * unit, baseline + (c - b) * unit
            less, more = baseline - kilos + kilos / reach, baseline - kilos + kilos * reach
            middle = (a + b + c) / 3
            grown = math.exp(spread_of(factor) ** 2)
            square = (a * a + b * b + c * c - a * b - a * c - b * c) / 18 + middle**2
            line_mean = middle * unit * math.sqrt(grown)
            line_variance = square * unit**2 * grown**2 - line_mean**2
            mean, variance = mean + line_mean, variance + line_variance
            results = dict(zip("ABCDEFGH", (
                line.part, low, high, less, more, max(high - low, more - less), line_mean, line_variance,
            ), strict=True))
        source = f"Inventory!$C{row}"
        q, k = f"Inventory!$E{row}", f"Inventory!$J{row}*Inventory!$K{row}"
        a = f"IF(Inventory!$H{row}=\"\",{q},Inventory!$H{row})"
        c = f"IF(Inventory!$I{row}=\"\",{q},Inventory!$I{row})"
        spread = f"INDEX({model.factors('K')},MATCH(Inventory!$D{row},{model.factors('A')},0))"
        middle = f"(({a}+{q}+{c})/3)"
        square = f"(({a}^2+{q}^2+{c}^2-{a}*{q}-{a}*{c}-{q}*{c})/18+{middle}^2)"
        formulas = {
            "A": source,
            "B": f"{total}+({a}-{q})*{k}",
            "C": f"{total}+({c}-{q})*{k}",
            "D": f"{total}+Inventory!$L{row}*(EXP(-1.96*{spread})-1)",
            "E": f"{total}+Inventory!$L{row}*(EXP(1.96*{spread})-1)",
            "F": f"MAX(C{row}-B{row},E{row}-D{row})",
            "G": f"{middle}*{k}*EXP({spread}^2/2)",
            "H": f"{square}*({k})^2*EXP(2*{spread}^2)-G{row}^2",
        }
        page.sheet.row_dimensions[row].height = 17
        for column, formula in formulas.items():
            page.calc(f"{column}{row}", f'IF({source}="","",{formula})', results[column],
                      "General" if column == "A" else model.rough)
    page.sheet.conditional_formatting.add(f"F{model.top}:F{model.last}", DataBarRule(
        start_type="num", start_value=0, end_type="max", color="8FB4DE"))

    page.section("L6", "Extra variance for each quality score", 6)
    page.header(7, ["Score", 1, 2, 3, 4, 5], first=12, numbers=(1, 2, 3, 4, 5))
    for row, (name, values) in enumerate(QUALITY_VARIANCE.items(), start=8):
        page.put(f"L{row}", name.capitalize())
        for column, value in zip("MNOPQ", values, strict=True):
            page.entry(f"{column}{row}", value, "0.0000##")
    page.put("L13", "Even for perfect data")
    page.entry("M13", BASIC_VARIANCE, "0.0000##")
    page.put("L14", "Source: Weidema (2011), slides on uncertainty reduction in LCA models", color=SOFT, size=9)

    page.section("L17", "Quick 95% range for the total, kg CO2e", 6)
    span = f"{model.top}:{{0}}{model.last}"
    sums = {column: f"SUM({column}{span.format(column)})" for column in "GH"}
    width = math.sqrt(math.log(1 + variance / mean**2)) if mean > 0 else 0.0
    centre = math.log(mean) - width**2 / 2 if mean > 0 else 0.0
    results = {
        "L18": ("Mean", sums["G"], mean, model.rough),
        "L19": ("Width on a log scale", f"IF(M18<=0,0,SQRT(LN(1+{sums['H']}/M18^2)))", width, "0.000"),
        "L20": ("Low", "IF(M18<=0,0,EXP(LN(M18)-M19^2/2-1.96*M19))",
                math.exp(centre - 1.96 * width) if mean > 0 else 0, model.rough),
        "L21": ("High", "IF(M18<=0,0,EXP(LN(M18)-M19^2/2+1.96*M19))",
                math.exp(centre + 1.96 * width) if mean > 0 else 0, model.rough),
    }
    for ref, (name, formula, value, form) in results.items():
        page.put(ref, name)
        page.calc(f"M{ref[1:]}", formula, value, form)
    model.quick = (results["L20"][2], results["L21"][2])
    if not model.facts.get("blank"):
        spread = model.facts["spread"]
        page.section("L23", f"From {model.facts['runs']:,} random runs in the program", 6)
        for row, name, value in ((24, "Low", spread.low), (25, "Median", spread.median),
                                 (26, "High", spread.high)):
            page.put(f"L{row}", name)
            page.put(f"M{row}", value, model.rough)
        page.put("L27", "These three do not change with the workbook.", color=SOFT, size=9)
    page.hide("G", "H")
    page.sheet.freeze_panes = f"B{TOP}"
    return page


def corrections_page(book: Workbook, model: Model) -> Page:
    """The original workbook, line by line, and what each correction did to its total."""
    study, original = model.study, load_original(model.study)
    page = Page(book, "Corrections", [26, 36, 13, 15, 13, 13, 13, 92], "Corrections",
                "From the original workbook to this study. A record: it does not follow changes on other "
                "sheets.", "8A97A3")
    page.section("A4", "Original workbook", 6)
    page.header(5, ["Stage", "Part", "Quantity", "Unit", "kg CO2e per unit", "kg CO2e"], numbers=(2, 4, 5))
    page.sheet.row_dimensions[5].height = 30
    old = {}
    row = 6
    for line in original.lines:
        factor = original.factors[line.factor_id]
        old[line.id] = (row, line, factor)
        for column, value in zip("ABCDE", (line.stage, line.part, line.quantity, line.unit,
                                           factor.climate), strict=True):
            page.put(f"{column}{row}", value).border = Border(bottom=HAIR)
        page.calc(f"F{row}", f"C{row}*E{row}", line.quantity * factor.climate, model.fine)
        row += 1
    start = f"F{row}"
    page.put(f"A{row}", "Total", bold=True)
    page.calc(start, f"SUM(F6:F{row - 1})", model.facts["original_total"], model.fine, bold=True)
    page.total(row, "ABCDEF")

    row += 2
    page.section(f"A{row}", "Corrections", 8)
    page.header(row + 1, ["Step", "Part", "Quantity before", "Quantity after", "Factor before",
                          "Factor after", "Effect, kg CO2e", "Reason"], numbers=(2, 3, 4, 5, 6))
    page.sheet.row_dimensions[row + 1].height = 30
    first = row = row + 2
    lines = {line.id: line for line in study.lines}
    for entry, change in zip(study.changes, model.facts["changes"], strict=True):
        line = lines[int(entry["line_id"])]
        times = times_needed(study, line)
        new_quantity, new_factor = line.quantity * times, study.factors[line.factor_id].climate
        source = old.get(line.original_line)
        before = (0, 0) if source is None else (source[1].quantity, source[2].climate)
        after = (new_quantity, new_factor)
        # The quantity is corrected first, so a factor is judged at the corrected quantity. After a
        # change of unit the two quantities cannot be compared and the line is replaced as a whole.
        if entry["kind"] == "quantity":
            after = (new_quantity, before[1])
        elif source and source[1].unit.replace("^", "").lower() == line.unit.lower():
            before = (new_quantity, before[1])
        values = (change.step, change.part, before[0], after[0], before[1], after[1])
        for column, value in zip("ABCDEF", values, strict=True):
            page.put(f"{column}{row}", value).border = Border(bottom=HAIR)
        page.calc(f"G{row}", f"D{row}*F{row}-C{row}*E{row}", change.effect,
                  f"+{model.fine};-{model.fine};0.00")
        page.put(f"H{row}", change.reason, wrap=True).border = Border(bottom=HAIR)
        page.fit(row, {8: change.reason})
        row += 1
    page.put(f"A{row}", "This study", bold=True)
    page.calc(f"G{row}", f"{start}+SUM(G{first}:G{row - 1})", model.facts["baseline"], model.fine,
              bold=True)
    page.total(row, "ABCDEFGH")
    page.gap("DH")
    if study.info.get("original_note"):
        page.put(f"A{row + 2}", study.info["original_note"], color=SOFT)
    return page


def checks_page(book: Workbook, model: Model) -> Page:
    info = model.study.info
    page = Page(book, "Checks and sources", [46, 20, 112], "Checks and sources",
                "Part of phase 4. What is covered, what is missing, and where the values come from.")
    row = 4
    for title, key in (("Completeness: is anything missing?", "completeness"),
                       ("Consistency: do the data fit together?", "consistency")):
        page.section(f"A{row}", title, 3)
        page.header(row + 1, ["Item", "Status", "Comment"])
        row += 2
        for item in info.get(key) or [{}] * 4:
            texts = {1: item.get("item", ""), 2: item.get("status", ""), 3: item.get("comment", "")}
            for column, text in texts.items():
                page.entry(f"{'ABC'[column - 1]}{row}", text, wrap=True)
            page.fit(row, texts)
            row += 1
        row += 1
    if model.study.sources:
        page.section(f"A{row}", "Sources", 3)
        page.header(row + 1, ["Name", "Kind", "Reference"])
        row += 2
        for source in [*model.study.sources.values(), *[{}] * 5]:
            text = " ".join(filter(None, (source.get("citation"), source.get("url"))))
            page.entry(f"A{row}", source.get("source_id"))
            page.entry(f"B{row}", source.get("kind"))
            page.entry(f"C{row}", text, wrap=True)
            page.fit(row, {3: text})
            row += 1
    return page


def results_page(page: Page, model: Model) -> None:
    facts, baseline = model.facts, model.facts["baseline"]
    sheet = page.sheet
    follow(page, "A2", model.unit, model.study.info.get("functional_unit", ""))
    # Four figures at the top, each in its own box.
    for row, height in ((4, 6), (5, 18), (6, 34), (7, 18), (8, 12)):
        sheet.row_dimensions[row].height = height
    for column in "ABCEFG":
        for row in (5, 6, 7):
            sheet[f"{column}{row}"].fill = RESULT
        sheet[f"{column}5"].border = Border(top=RULE)
    order = sorted(
        ((model.kilos(line) - row / 1e9, line) for row, line in enumerate(model.study.lines, model.top)),
        key=lambda pair: -pair[0],
    )
    keys = model.inventory("R")
    filled = f'COUNTIF({model.inventory("C")},"?*")'
    trouble = sum(line_check(line, model.weight) != "OK" for line in model.study.lines)
    digits = 0 if baseline >= 10 else 1 if baseline >= 1 else 3
    rounding = "IF($A$6>=10,0,IF($A$6>=1,1,3))"
    low, high = (f"{round(value, digits):g}" for value in model.quick)
    boxes = (
        ("A", "Climate footprint", f"SUM({model.inventory('L')})", baseline, model.rough, "kg CO2e", 20),
        ("B", "95% range", f'ROUND(Uncertainty!$M$20,{rounding})&" to "&ROUND(Uncertainty!$M$21,{rounding})',
         f"{low} to {high}", "General", "kg CO2e, quick estimate", 16),
        ("E", "Largest part", "E12", order[0][1].part if order else "", "General", "see below", 13),
        ("F", "Lines to check", f'{filled}-COUNTIF({model.inventory("P")},"OK")', trouble, "0",
         "should be 0", 20),
    )
    for column, title, formula, value, form, unit, size in boxes:
        page.put(f"{column}5", title, color=SOFT).fill = RESULT
        sheet[f"{column}5"].border = Border(top=RULE)
        cell = page.calc(f"{column}6", formula, value, form, bold=True, size=size, color=NAVY)
        cell.fill, cell.border = RESULT, Border()
        cell.alignment = Alignment(horizontal="left", vertical="center")
        page.put(f"{column}7", unit, color=SOFT, size=9).fill = RESULT
    sheet.conditional_formatting.add("F6", FormulaRule(formula=["$F$6>0"], font=Font(color="B3261E")))
    for row in (5, 6, 7):
        for pair in ("B{0}:C{0}", "F{0}:G{0}"):
            sheet.merge_cells(pair.format(row))

    page.section("A10", "Life-cycle stages", 3)
    page.header(11, ["Stage", "kg CO2e", "Share"], numbers=(1, 2))
    for row, stage in enumerate(STAGES, start=12):
        kilos = facts["stages"].get(stage, 0.0)
        page.put(f"A{row}", stage).border = Border(bottom=HAIR)
        page.calc(f"B{row}", f"SUMIFS({model.inventory('L')},{model.inventory('B')},A{row})", kilos,
                  model.fine)
        page.calc(f"C{row}", f"IF($A$6=0,0,B{row}/$A$6)", kilos / baseline if baseline else 0, PERCENT)
    bottom = 12 + len(STAGES)
    page.put(f"A{bottom}", "Total", bold=True)
    page.calc(f"B{bottom}", f"SUM(B12:B{bottom - 1})", baseline, model.fine, bold=True)
    page.calc(f"C{bottom}", f"SUM(C12:C{bottom - 1})", 1 if baseline else 0, PERCENT, bold=True)
    page.total(bottom, "ABC")

    page.section("E10", "Largest parts", 3)
    page.header(11, ["Part", "kg CO2e", "Share"], first=5, numbers=(1, 2))
    for index in range(9):
        row = 12 + index
        kilos, line = order[index] if index < len(order) else ("", None)
        place = f"MATCH(LARGE({keys},{index + 1}),{keys},0)"
        page.calc(f"E{row}", f'IFERROR(INDEX({model.inventory("C")},{place}),"")',
                  line.part if line else "")
        value = model.kilos(line) if line else ""
        page.calc(f"F{row}", f'IFERROR(INDEX({model.inventory("L")},{place}),"")', value, model.fine)
        page.calc(f"G{row}", f'IF(OR(F{row}="",$A$6=0),"",F{row}/$A$6)',
                  value / baseline if line and baseline else "", PERCENT)
    for row in range(10, 60):
        sheet.row_dimensions[row].height = sheet.row_dimensions[row].height or 18

    top = bottom + 2
    page.section(f"A{top}", "Stages compared, kg CO2e", 3)
    add_chart(page, f"A{top + 1}", 1, 2, 12, bottom - 1)
    row = top
    if model.study.scenarios:
        page.section(f"E{row}", "What if", 3)
        page.header(row + 1, ["Scenario", "kg CO2e", "Change"], first=5, numbers=(1, 2))
        row += 2
        for name, source, cell, kilos in model.scenario_totals:
            if source:
                page.calc(f"E{row}", source, name)
            else:
                page.put(f"E{row}", name).border = Border(bottom=HAIR)
            page.calc(f"F{row}", cell, kilos, model.fine)
            page.calc(f"G{row}", f"F{row}-$A$6", kilos - baseline,
                      f"+{model.rough};-{model.rough};0.0")
            row += 1
    row = max(row, top + 15) + 1

    page.section(f"A{row}", "Energy and water", 7)
    page.header(row + 1, ["Category", "Total", "Unit", "", "Comment", "", ""], numbers=(1,))
    row += 2
    for name, column in (("energy", "N"), ("water", "O")):
        page.put(f"A{row}", name.capitalize()).border = Border(bottom=HAIR)
        page.calc(f"B{row}", f"SUM({model.inventory(column)})", facts["totals"][name], "#,##0.0")
        page.put(f"C{row}", UNITS[name])
        page.put(f"E{row}", "Incomplete: lines without data are left out, not counted as zero.",
                 color=SOFT)
        row += 1
    if model.study.benchmarks:
        row += 1
        page.section(f"A{row}", "Compared with published results", 7)
        page.header(row + 1, ["Study", "kg CO2e", "What differs", "", "", "", ""], numbers=(1,))
        row += 2
        for item in model.study.benchmarks:
            comment = item.get("comment", "")
            page.put(f"A{row}", item["name"], wrap=True)
            page.put(f"B{row}", float(item["climate"]))
            page.put(f"C{row}", comment, wrap=True).alignment = Alignment(
                vertical="center", wrap_text=True, indent=1)
            sheet.merge_cells(f"C{row}:G{row}")
            page.fit(row, {1: item["name"], 3: (comment, 74)})
            row += 1


def add_chart(page: Page, place: str, names: int, values: int, first: int, last: int) -> None:
    """Bars with their value at the end, so the chart needs no scale."""
    chart = BarChart()
    chart.type, chart.legend, chart.title, chart.roundedCorners = "bar", None, None, False
    chart.add_data(Reference(page.sheet, min_col=values, min_row=first, max_row=last))
    chart.set_categories(Reference(page.sheet, min_col=names, min_row=first, max_row=last))
    chart.x_axis.scaling.orientation = "maxMin"  # first stage on top
    chart.x_axis.delete, chart.y_axis.delete = False, True
    chart.y_axis.majorGridlines = None
    chart.y_axis.scaling.min = 0
    series = chart.series[0]
    series.graphicalProperties.solidFill = BLUE
    series.dLbls = DataLabelList()
    series.dLbls.showVal = True
    series.dLbls.showSerName = series.dLbls.showCatName = series.dLbls.showLegendKey = False
    chart.graphical_properties = GraphicalProperties(noFill=True)
    chart.graphical_properties.line.noFill = True
    chart.gapWidth, chart.width, chart.height = 40, 11.3, 8.6
    page.sheet.add_chart(chart, place)


def store_results(path: Path, pages: list[Page]) -> None:
    """Put each formula's result next to it in the file. openpyxl writes formulas only."""
    with zipfile.ZipFile(path) as book:
        parts = {item: book.read(item) for item in book.infolist()}
    sheets = {f"xl/worksheets/sheet{number}.xml": page for number, page in enumerate(pages, start=1)}
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as book:
        for item, content in parts.items():
            if item.filename in sheets:
                content = with_results(content.decode("utf-8"), sheets[item.filename].results)
            book.writestr(item.filename, content)


def with_results(xml: str, results: dict[str, float | str]) -> str:
    def fill(match: re.Match) -> str:
        ref, style, formula = match["ref"], match["style"] or "", match["formula"]
        result = results[ref]
        if isinstance(result, str):
            text = clean(result).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
            return f'<c r="{ref}"{style} t="str">{formula}<v>{text}</v></c>'
        return f'<c r="{ref}"{style}>{formula}<v>{result!r}</v></c>'

    return re.sub(
        r'<c r="(?P<ref>[A-Z]+\d+)"(?P<style> s="\d+")?[^>]*>(?P<formula><f>[^<]*</f>)<v ?/?>(?:</v>)?</c>',
        fill, xml,
    )
