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
from openpyxl.styles import Alignment, Border, Font, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation

from lca.checks import LONGEST_TRIP_KM
from lca.impacts import times_needed
from lca.scenarios import all_versions
from lca.study import STAGES, UNITS, Line, Study, load_original
from lca.uncertainty import BASIC_VARIANCE, QUALITY_VARIANCE, spread_of

FILE_NAME = "lca-screening.xlsx"
SPARE_ROWS = 20  # empty lines for the reader's own parts and factors

THIN = Side(style="thin", color="9AA5AD")
INK, INPUT, SOFT = "17222B", "0000FF", "5A6872"  # blue marks what the reader may change
KILOS, PERCENT = "#,##0.00", "0%"


class Page:
    """One sheet, plus the results of its formulas."""

    def __init__(self, book: Workbook, title: str, widths: list[float], heading: str, intro: str):
        self.sheet = book.create_sheet(title)
        self.widths = widths
        self.results: dict[str, float | str] = {}
        for index, width in enumerate(widths, start=1):
            self.sheet.column_dimensions[get_column_letter(index)].width = width
        self.sheet.sheet_view.showGridLines = False
        self.sheet.page_setup.orientation = "landscape"
        self.sheet.page_setup.paperSize = 9  # A4
        self.sheet.page_setup.fitToHeight = 0
        self.sheet.sheet_properties.pageSetUpPr.fitToPage = True
        self.put("A1", heading, size=15, bold=True)
        self.put("A2", intro, color=SOFT)

    def put(self, ref, value, form="General", *, bold=False, color=INK, size=10, wrap=False,
            right=False):
        cell = self.sheet[ref]
        cell.value = clean(value)
        if isinstance(value, str):
            cell.data_type = "s"  # text stays text, also when it starts with "="
        cell.number_format = form
        cell.font = Font(name="Arial", size=size, bold=bold, color=color)
        cell.alignment = Alignment(
            vertical="top", wrap_text=wrap, horizontal="right" if right else None
        )
        return cell

    def calc(self, ref, formula, result, form=KILOS, *, bold=False, color=INK):
        """A formula and what it should give."""
        cell = self.put(ref, None, form, bold=bold, color=color)
        cell.value = "=" + formula
        self.results[ref] = result

    def header(self, row: int, names: list[str], first: int = 1, numbers: tuple[int, ...] = ()):
        for index, name in enumerate(names):
            cell = self.put(f"{get_column_letter(first + index)}{row}", name, bold=True, wrap=True,
                            right=index in numbers)
            cell.alignment = Alignment(
                vertical="bottom", wrap_text=True, horizontal="right" if index in numbers else None
            )
            cell.border = Border(bottom=THIN)

    def fit(self, row: int, texts: dict[int, str]):
        """Make a row tall enough for its wrapped text."""
        lines = [math.ceil(len(str(text)) * 0.95 / self.widths[column - 1]) or 1
                 for column, text in texts.items()]
        self.sheet.row_dimensions[row].height = 13.5 * max(lines) + 1

    def gap(self, columns: str):
        """A little room between a number and the text to its right."""
        for column in columns:
            for cell in self.sheet[column][3:]:
                if cell.alignment.horizontal is None:
                    cell.alignment = Alignment(
                        vertical=cell.alignment.vertical, wrap_text=cell.alignment.wrap_text, indent=1
                    )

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

    pages = [Page(book, "Summary", [32, 13, 11, 4, 32, 13, 11, 50], study.name,
                  study.info.get("functional_unit", ""))]
    model = Model(study, facts)
    pages += [
        scope_page(book, model), inventory_page(book, model), factors_page(book, model),
    ]
    if study.scenarios:
        pages.append(scenarios_page(book, model))
    pages.append(uncertainty_page(book, model))
    if facts["changes"]:
        pages.append(corrections_page(book, model))
    pages.append(checks_page(book, model))
    summary_page(pages[0], model)

    path.parent.mkdir(parents=True, exist_ok=True)
    book.save(path)
    store_results(path, pages)
    return path


class Model:
    """Where things stand in the workbook, so that every sheet points at the same cells."""

    def __init__(self, study: Study, facts: dict):
        self.study, self.facts = study, facts
        self.names = factor_names(study)
        self.top = 5  # first row of the inventory, the factors and the uncertainty table
        self.last = self.top + len(study.lines) + SPARE_ROWS - 1
        self.last_factor = self.top + len(study.factors) + SPARE_ROWS - 1
        self.rows = range(self.top, self.last + 1)
        self.service, self.life, self.mass = (f"'Goal and scope'!$B${row}" for row in (5, 6, 7))
        self.weight = study.info.get("shipped_mass_kg") or sum(
            line.quantity for line in study.lines if line.unit == "kg"
        )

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


def scope_page(book: Workbook, model: Model) -> Page:
    info = model.study.info
    page = Page(book, "Goal and scope", [36, 95], "Goal and scope", "What the study answers, and for whom.")
    page.header(4, ["Setting", "Value"])
    settings = [
        ("Years of use the results cover", model.study.service_years),
        ("Years the product lasts", model.study.life_years),
        ("Shipped weight in kg, with packaging", model.weight),
    ]
    for row, (name, value) in enumerate(settings, start=5):
        page.put(f"A{row}", name)
        page.put(f"B{row}", value, color=INPUT).alignment = Alignment(horizontal="left")
    row = 9
    steps = [
        "Blue values are inputs. Change them and every sheet follows. Black values are formulas.",
        "For your own product, save a copy, replace the lines in Inventory and set the years above.",
        "Pick each factor from the list. Add missing ones at the end of the Factors sheet.",
        "Give a low and a high quantity where you are unsure, then read the range on Summary.",
        "The Check column in Inventory points out missing factors and impossible values.",
    ]
    if model.study.scenarios:
        steps.append("Describe what-if changes in the Scenarios sheet.")
    sections = [("How to use this workbook", steps)]
    sections += [
        (title, [info[key]] if isinstance(info[key], str) else info[key])
        for title, key in (
            ("Goal", "goal"), ("Functional unit", "functional_unit"), ("Boundary", "boundary"),
            ("Audience", "audience"), ("Method", "method"), ("Assumptions", "assumptions"),
            ("Limitations", "limitations"), ("Conclusions", "conclusions"),
        ) if info.get(key)
    ]
    for title, texts in sections:
        page.put(f"A{row}", title, bold=True)
        for text in texts:
            page.put(f"B{row}", str(text).strip(), wrap=True)
            page.fit(row, {2: text})
            row += 1
        row += 1
    return page


def inventory_page(book: Workbook, model: Model) -> Page:
    page = Page(
        book, "Inventory", [5, 15, 31, 46, 11, 16, 12, 10, 10, 9, 11, 11, 8, 11, 11, 23, 16, 11, 60],
        "Inventory", "Everything the product needs over its life. One line per part, material or service.",
    )
    page.header(4, [
        "No.", "Stage", "Part", "Factor", "Quantity", "Unit", "Counted", "Low", "High",
        "Times needed", "kg CO2e per unit", "kg CO2e", "Share", "Energy, MJ", "Water, L", "Check",
        "Source", "Sort key", "Note",
    ], numbers=(4, 7, 8, 9, 10, 11, 12, 13, 14, 17))
    names = model.factors("A")
    total = f"SUM($L${model.top}:$L${model.last})"
    for row in model.rows:
        line = model.line(row)
        factor = model.study.factors[line.factor_id] if line else None
        values = [
            line.id, line.stage, line.part, model.names[line.factor_id], line.quantity, None,
            "every year" if line.per_year else "once", line.low, line.high,
        ] if line else [None] * 9
        for column, value in zip("ABCDEFGHI", values, strict=True):
            page.put(f"{column}{row}", value, color=INPUT)
        times = times_needed(model.study, line) if line else ""
        kilos = model.kilos(line) if line else ""

        def when_filled(column, formula, result, form=KILOS, row=row, line=line):
            page.calc(f"{column}{row}", f'IF($C{row}="","",{formula})', result if line else "", form)

        find = f"MATCH($D{row},{names},0)"
        when_filled("F", f"INDEX({model.factors('B')},{find})", line and line.unit, "General")
        when_filled("J", f'IF($G{row}="every year",{model.service},{model.service}/{model.life})',
                    times, "0.00")
        when_filled("K", f"INDEX({model.factors('C')},{find})", factor and factor.climate, "0.0000")
        when_filled("L", f"$E{row}*$J{row}*$K{row}", kilos)
        share = kilos / model.facts["baseline"] if line and model.facts["baseline"] else 0
        when_filled("M", f"IF({total}=0,0,$L{row}/{total})", share, "0.0%")
        for column, source, name in (("N", "L", "energy"), ("O", "M", "water")):
            amount = getattr(factor, name) if factor else None
            cell = f"INDEX({model.factors(source)},{find})"
            when_filled(column, f'IF({cell}="","no data",$E{row}*$J{row}*{cell})',
                        "no data" if amount is None else line.quantity * times * amount)
            page.sheet[f"{column}{row}"].alignment = Alignment(horizontal="right", vertical="top")
        when_filled(
            "P",
            f'IF(ISNA({find}),"Factor not in the list",IF(OR(AND($H{row}<>"",$E{row}<$H{row}),'
            f'AND($I{row}<>"",$E{row}>$I{row})),"Quantity outside range",IF(AND($F{row}="tonne-km",'
            f'$E{row}*1000>{LONGEST_TRIP_KM}*{model.mass}),"Distance typed as freight?","OK")))',
            freight_check(line, model.weight), "General",
        )
        page.put(f"Q{row}", line.source if line else None, color=INPUT)
        page.put(f"S{row}", line.note if line else None, color=INPUT)
        when_filled("R", f"$L{row}-ROW()/1000000000", line and kilos - row / 1e9, "0.00")
        page.sheet[f"R{row}"].font = Font(name="Arial", size=10, color="9AA5AD")
    first, last = model.top, model.last
    page.choices(f"B{first}:B{last}", '"' + ",".join(STAGES) + '"')
    page.choices(f"D{first}:D{last}", f"={names}")
    page.choices(f"G{first}:G{last}", '"once,every year"')
    page.gap("BFPS")
    page.sheet.freeze_panes = "D5"
    page.sheet.print_title_rows = "4:4"
    return page


def freight_check(line: Line | None, weight: float) -> str:
    if line and line.unit == "tonne-km" and line.quantity * 1000 > LONGEST_TRIP_KM * weight:
        return "Distance typed as freight?"
    return "OK"


def factors_page(book: Workbook, model: Model) -> Page:
    page = Page(
        book, "Factors", [44, 13, 12, 9, 9, 8.5, 8.5, 8.5, 8.5, 8.5, 9, 10, 10, 11, 8, 15, 90],
        "Factors", "The impact of one unit. Quality scores run from 1 (best) to 5. "
        "Where a 95% range is known, it is used instead of the scores.",
    )
    page.header(4, [
        "Factor", "Unit", "kg CO2e per unit", "95% low", "95% high", "Relia- bility", "Comple- teness",
        "Time", "Place", "Tech- nology", "Spread", "Energy, MJ", "Water, L", "Region", "Year",
        "Source", "Note",
    ], numbers=(2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 14))
    known = list(model.study.factors.values())
    for index, row in enumerate(range(model.top, model.last_factor + 1)):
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
            page.put(f"{column}{row}", value, color=INPUT)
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
    page.sheet.freeze_panes = "B5"
    page.sheet.print_title_rows = "4:4"
    return page


def scenarios_page(book: Workbook, model: Model) -> Page:
    study = model.study
    versions = all_versions(study)
    width = len(versions)
    page = Page(book, "Scenarios", [24, 32, 34, *[14] * max(width, 3)], "Scenarios",
                "What-if changes to the inventory. Every scenario covers the same years of use.")
    page.header(4, ["Scenario", "Years the product lasts", "Description"])
    rows = {}
    for row, scenario in enumerate(study.scenarios, start=5):
        rows[scenario["id"]] = row
        page.put(f"A{row}", scenario["name"], color=INPUT)
        page.put(f"B{row}", versions[scenario["id"]].life_years, color=INPUT).alignment = (
            Alignment(horizontal="left"))
        page.put(f"C{row}", scenario.get("description", ""), color=INPUT)

    start = 5 + len(study.scenarios) + 1
    page.put(f"A{start}", "Changed lines", bold=True, size=12)
    page.header(start + 1, ["Scenario", "Line no. in Inventory", "New factor", "New quantity", "Key"],
                numbers=(3,))
    changes = [(scenario["name"], change) for scenario in study.scenarios
               for change in scenario.get("lines") or []]
    first, last = start + 2, start + 2 + len(changes) + 7
    for index, row in enumerate(range(first, last + 1)):
        name, change = changes[index] if index < len(changes) else (None, {})
        page.put(f"A{row}", name, color=INPUT)
        page.put(f"B{row}", change.get("line"), color=INPUT).alignment = Alignment(horizontal="left")
        page.put(f"C{row}", model.names.get(change.get("factor")), color=INPUT)
        page.put(f"D{row}", change.get("quantity"), color=INPUT)
        page.calc(f"E{row}", f'IF(A{row}="","",A{row}&"|"&B{row})',
                  f"{name}|{change['line']}" if name else "", "General", color="9AA5AD")
    page.choices(f"A{first}:A{last}", f"=$A$5:$A${4 + len(study.scenarios)}")
    page.choices(f"C{first}:C{last}", f"={model.factors('A')}")

    top = last + 2
    page.put(f"A{top}", "Result per line, kg CO2e", bold=True, size=12)
    page.header(top + 1, ["Stage", "Part", ""], numbers=())
    names = ["As studied"] + [scenario["name"] for scenario in study.scenarios]
    page.header(top + 1, names, first=4, numbers=tuple(range(width)))
    keys, quantities = f"$E${first}:$E${last}", f"$D${first}:$D${last}"
    body = top + 2
    for row, source in enumerate(model.rows, start=body):
        line = model.line(source)
        for column, take, value in (("A", "B", line and line.stage), ("B", "C", line and line.part)):
            page.calc(f"{column}{row}", f'IF(Inventory!${take}{source}="","",Inventory!${take}{source})',
                      value or "", "General")
        for index, (key, version) in enumerate(versions.items()):
            column = get_column_letter(4 + index)
            if index == 0:
                page.calc(f"{column}{row}", f"Inventory!$L{source}", model.kilos(line) if line else "")
                continue
            changed = next((item for item in version.lines if line and item.id == line.id), None)
            result = ""
            if changed:
                factor = version.factors[changed.factor_id]
                result = changed.quantity * times_needed(version, changed) * factor.climate
            look = f'$A${rows[key]}&"|"&Inventory!$A{source}'
            page.calc(
                f"{column}{row}",
                f'IF(Inventory!$C{source}="","",'
                f'IF(COUNTIFS({keys},{look},{quantities},"<>")>0,SUMIFS({quantities},{keys},{look}),'
                f"Inventory!$E{source})"
                f'*IF(Inventory!$G{source}="every year",{model.service},{model.service}/$B${rows[key]})'
                f"*IFERROR(INDEX({model.factors('C')},MATCH(INDEX($C${first}:$C${last},"
                f"MATCH({look},{keys},0)),{model.factors('A')},0)),Inventory!$K{source}))",
                result,
            )
    bottom = body + len(model.rows)
    model.scenario_totals = []
    page.put(f"A{bottom}", "Total", bold=True)
    climates = [model.facts["baseline"]] + [row["climate"] for row in model.facts["scenarios"]]
    for index, kilos in enumerate(climates):
        column = get_column_letter(4 + index)
        page.calc(f"{column}{bottom}", f"SUM({column}{body}:{column}{bottom - 1})", kilos, bold=True)
        model.scenario_totals.append((names[index], f"Scenarios!${column}${bottom}", kilos))
    for column in range(1, 4 + width):
        page.sheet.cell(bottom, column).border = Border(top=THIN)
    return page


def uncertainty_page(book: Workbook, model: Model) -> Page:
    page = Page(
        book, "Uncertainty", [32, 12, 12, 12, 12, 11, 11, 11, 3, 3, 3, 20, 10, 10, 10, 10, 10],
        "Uncertainty", "The total when one input takes its low or high value and the rest stay put.",
    )
    page.header(4, ["Part", "Quantity low", "Quantity high", "Factor low", "Factor high",
                    "Largest swing", "Mean", "Variance"], numbers=(1, 2, 3, 4, 5, 6, 7))
    total = "Summary!$B$5"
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
        for column, formula in formulas.items():
            page.calc(f"{column}{row}", f'IF({source}="","",{formula})', results[column],
                      "General" if column == "A" else "#,##0.0" if column in "BCDEF" else KILOS)

    page.put("L6", "Extra variance for each quality score", bold=True)
    page.header(7, ["Score", 1, 2, 3, 4, 5], first=12, numbers=(1, 2, 3, 4, 5))
    for row, (name, values) in enumerate(QUALITY_VARIANCE.items(), start=8):
        page.put(f"L{row}", name.capitalize())
        for column, value in zip("MNOPQ", values, strict=True):
            page.put(f"{column}{row}", value, "0.0000##", color=INPUT)
    page.put("L13", "Even for perfect data")
    page.put("M13", BASIC_VARIANCE, "0.0000##", color=INPUT)
    page.put("L14", "Source: Weidema (2011), ecoinvent data quality guideline", color=SOFT, size=9)

    page.put("L17", "Quick 95% range for the total, kg CO2e", bold=True)
    span = f"{model.top}:{{0}}{model.last}"
    sums = {column: f"SUM({column}{span.format(column)})" for column in "GH"}
    width = math.sqrt(math.log(1 + variance / mean**2)) if mean else 0.0
    centre = math.log(mean) - width**2 / 2 if mean else 0.0
    results = {
        "L18": ("Mean", sums["G"], mean, "#,##0.0"),
        "L19": ("Width on a log scale", f"IF(M18=0,0,SQRT(LN(1+{sums['H']}/M18^2)))", width, "0.000"),
        "L20": ("Low", "IF(M18=0,0,EXP(LN(M18)-M19^2/2-1.96*M19))",
                math.exp(centre - 1.96 * width) if mean else 0, "#,##0"),
        "L21": ("High", "IF(M18=0,0,EXP(LN(M18)-M19^2/2+1.96*M19))",
                math.exp(centre + 1.96 * width) if mean else 0, "#,##0"),
    }
    for ref, (name, formula, value, form) in results.items():
        page.put(ref, name)
        page.calc(f"M{ref[1:]}", formula, value, form)
    model.quick = (results["L20"][2], results["L21"][2])
    spread = model.facts["spread"]
    page.put("L23", f"From {model.facts['runs']:,} random runs in the program", bold=True)
    for row, name, value in ((24, "Low", spread.low), (25, "Median", spread.median),
                             (26, "High", spread.high)):
        page.put(f"L{row}", name)
        page.put(f"M{row}", value, "#,##0")
    page.put("L27", "These three do not change with the workbook.", color=SOFT, size=9)
    page.sheet.freeze_panes = "B5"
    return page


def corrections_page(book: Workbook, model: Model) -> Page:
    """The original workbook, line by line, and what each correction did to its total."""
    study, original = model.study, load_original(model.study)
    page = Page(book, "Corrections", [26, 34, 13, 13, 13, 13, 15, 80], "Corrections",
                "From the original workbook to this study. This sheet is a record and does not follow "
                "changes elsewhere.")
    page.put("A4", "Original workbook", bold=True, size=12)
    page.header(5, ["Stage", "Part", "Quantity", "Unit", "kg CO2e per unit", "kg CO2e"], numbers=(2, 4, 5))
    old = {}
    row = 6
    for line in original.lines:
        factor = original.factors[line.factor_id]
        old[line.id] = (row, line, factor)
        page.put(f"A{row}", line.stage)
        page.put(f"B{row}", line.part)
        page.put(f"C{row}", line.quantity)
        page.put(f"D{row}", line.unit)
        page.put(f"E{row}", factor.climate)
        page.calc(f"F{row}", f"C{row}*E{row}", line.quantity * factor.climate)
        row += 1
    start = f"F{row}"
    page.put(f"A{row}", "Total", bold=True)
    page.calc(start, f"SUM(F6:F{row - 1})", model.facts["original_total"], bold=True)

    row += 2
    page.put(f"A{row}", "Corrections", bold=True, size=12)
    page.header(row + 1, ["Step", "Part", "Quantity before", "Quantity after", "Factor before",
                          "Factor after", "Effect, kg CO2e", "Reason"], numbers=(2, 3, 4, 5, 6))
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
        page.put(f"A{row}", change.step)
        page.put(f"B{row}", change.part)
        for column, value in zip("CDEF", (before[0], after[0], before[1], after[1]), strict=True):
            page.put(f"{column}{row}", value)
        page.calc(f"G{row}", f"D{row}*F{row}-C{row}*E{row}", change.effect, "+#,##0.00;-#,##0.00;0.00")
        page.put(f"H{row}", change.reason, wrap=True)
        page.fit(row, {8: change.reason})
        row += 1
    page.put(f"A{row}", "This study", bold=True)
    page.calc(f"G{row}", f"{start}+SUM(G{first}:G{row - 1})", model.facts["baseline"], bold=True)
    for column in "ABCDEFGH":
        page.sheet[f"{column}{row}"].border = Border(top=THIN)
    page.gap("DH")
    if study.info.get("original_note"):
        page.put(f"A{row + 2}", study.info["original_note"], color=SOFT)
    return page


def checks_page(book: Workbook, model: Model) -> Page:
    info = model.study.info
    page = Page(book, "Checks and sources", [44, 20, 110], "Checks and sources",
                "What is covered, what is missing, and where the values come from.")
    row = 4
    for title, key in (("Completeness", "completeness"), ("Consistency", "consistency")):
        if not info.get(key):
            continue
        page.header(row, [title, "Status", "Comment"])
        for item in info[key]:
            row += 1
            texts = {1: item.get("item", ""), 2: item.get("status", ""), 3: item.get("comment", "")}
            for column, text in texts.items():
                page.put(f"{'ABC'[column - 1]}{row}", text, wrap=True)
            page.fit(row, texts)
        row += 2
    if model.study.sources:
        page.header(row, ["Source", "Kind", "Reference"])
        for source in model.study.sources.values():
            row += 1
            text = " ".join(filter(None, (source["citation"], source.get("url"))))
            page.put(f"A{row}", source["source_id"])
            page.put(f"B{row}", source["kind"])
            page.put(f"C{row}", text, wrap=True)
            page.fit(row, {3: text})
    return page


def summary_page(page: Page, model: Model) -> None:
    facts, baseline = model.facts, model.facts["baseline"]
    page.header(4, ["Result", ""])
    page.put("A5", "Climate change, kg CO2e", bold=True)
    page.calc("B5", f"SUM({model.inventory('L')})", baseline, "#,##0.0", bold=True)
    for row, name, cell, value in ((6, "95% range, low", "M20", model.quick[0]),
                                   (7, "95% range, high", "M21", model.quick[1])):
        page.put(f"A{row}", name)
        page.calc(f"B{row}", f"Uncertainty!${cell[0]}${cell[1:]}", value, "#,##0")
    page.put("A8", "Lines that need attention")
    filled = f'COUNTIF({model.inventory("C")},"?*")'
    trouble = sum(freight_check(line, model.weight) != "OK" for line in model.study.lines)
    page.calc("B8", f'{filled}-COUNTIF({model.inventory("P")},"OK")', trouble, "0")

    for row, name, column in ((9, "energy", "N"), (10, "water", "O")):
        page.put(f"A{row}", f"{name.capitalize()}, {UNITS[name]}, where data exists")
        page.calc(f"B{row}", f"SUM({model.inventory(column)})", facts["totals"][name], "#,##0.0")

    page.header(12, ["Life-cycle stage", "kg CO2e", "Share"], numbers=(1, 2))
    for row, stage in enumerate(STAGES, start=13):
        kilos = facts["stages"].get(stage, 0.0)
        page.put(f"A{row}", stage)
        page.calc(f"B{row}", f"SUMIFS({model.inventory('L')},{model.inventory('B')},A{row})", kilos)
        page.calc(f"C{row}", f"IF($B$5=0,0,B{row}/$B$5)", kilos / baseline if baseline else 0, PERCENT)
    bottom = 12 + len(STAGES)

    page.header(4, ["Largest parts", "kg CO2e", "Share"], first=5, numbers=(1, 2))
    order = sorted(
        ((model.kilos(line) - row / 1e9, line) for row, line in enumerate(model.study.lines, model.top)),
        key=lambda pair: -pair[0],
    )
    keys = model.inventory("R")
    for index in range(10):
        row = 5 + index
        kilos, line = order[index] if index < len(order) else ("", None)
        place = f"MATCH(LARGE({keys},{index + 1}),{keys},0)"
        page.calc(f"E{row}", f'IFERROR(INDEX({model.inventory("C")},{place}),"")',
                  line.part if line else "", "General")
        value = model.kilos(line) if line else ""
        page.calc(f"F{row}", f'IFERROR(INDEX({model.inventory("L")},{place}),"")', value)
        page.calc(f"G{row}", f'IF(OR(F{row}="",$B$5=0),"",F{row}/$B$5)',
                  value / baseline if line and baseline else "", PERCENT)

    chart = BarChart()
    chart.type, chart.legend, chart.roundedCorners = "bar", None, False
    chart.add_data(Reference(page.sheet, min_col=2, min_row=13, max_row=bottom))
    chart.set_categories(Reference(page.sheet, min_col=1, min_row=13, max_row=bottom))
    chart.title = "kg CO2e by life-cycle stage"
    chart.title.overlay = False
    chart.x_axis.scaling.orientation = "maxMin"  # first stage on top
    chart.x_axis.delete = chart.y_axis.delete = False
    chart.y_axis.number_format, chart.y_axis.majorGridlines = "0", None
    chart.series[0].graphicalProperties.solidFill = "1F5FAE"
    chart.gapWidth, chart.width, chart.height = 45, 11, 7.5
    page.sheet.add_chart(chart, f"A{bottom + 2}")

    row = 17
    if model.study.scenarios:
        page.header(row, ["What if", "kg CO2e", "Change"], first=5, numbers=(1, 2))
        for name, cell, kilos in model.scenario_totals:
            row += 1
            page.put(f"E{row}", name)
            page.calc(f"F{row}", cell, kilos, "#,##0.0")
            page.calc(f"G{row}", f"F{row}-$B$5", kilos - baseline, "+#,##0.0;-#,##0.0;0.0")
        row += 2
    if model.study.benchmarks:
        page.header(row, ["Published results", "kg CO2e", "", "What differs"], first=5, numbers=(1,))
        for item in model.study.benchmarks:
            row += 1
            page.put(f"E{row}", item["name"], wrap=True)
            page.put(f"F{row}", float(item["climate"]))
            page.put(f"H{row}", item.get("comment", ""), wrap=True)
            page.fit(row, {5: item["name"], 8: item.get("comment", "")})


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
            text = result.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
            return f'<c r="{ref}"{style} t="str">{formula}<v>{text}</v></c>'
        return f'<c r="{ref}"{style}>{formula}<v>{result!r}</v></c>'

    return re.sub(
        r'<c r="(?P<ref>[A-Z]+\d+)"(?P<style> s="\d+")?[^>]*>(?P<formula><f>[^<]*</f>)<v ?/?>(?:</v>)?</c>',
        fill, xml,
    )
