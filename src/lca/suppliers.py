"""Score suppliers on renewable energy, certifications and emission factor.

This comes from the original workbook. The input figures are unverified, so use it to learn how
a scorecard works, not to judge the companies in it.
"""

from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

from lca.study import LcaError, number, read_csv

RENEWABLE_WEIGHT = 0.5
CERTIFICATION_WEIGHT = 0.3
EMISSION_WEIGHT = 0.2


@dataclass(frozen=True)
class Score:
    name: str
    score: float
    risk: str


def score_suppliers(path: Path) -> list[Score]:
    needed = ("name", "emission_factor", "renewable_percent", "certifications")
    suppliers = []
    for where, row in read_csv(path, needed):
        renewable = number(row["renewable_percent"], f"{where}: renewable_percent")
        if not 0 <= renewable <= 100:
            raise LcaError(f"{where}: renewable_percent must be between 0 and 100")
        suppliers.append((
            row["name"],
            number(row["emission_factor"], f"{where}: emission_factor"),
            renewable,
            len([name for name in row["certifications"].split(";") if name.strip()]),
        ))
    if not suppliers:
        return []

    # The workbook compares all suppliers on one scale, even when their units differ.
    emissions = [supplier[1] for supplier in suppliers]
    best, worst = min(emissions), max(emissions)
    scores = []
    for name, emission, renewable, certificates in suppliers:
        emission_score = 50 if best == worst else 100 * (worst - emission) / (worst - best)
        certificate_score = min(100, 50 * certificates)
        score = round_half_up(
            RENEWABLE_WEIGHT * renewable
            + CERTIFICATION_WEIGHT * certificate_score
            + EMISSION_WEIGHT * emission_score
        )
        scores.append(Score(name, score, risk(score)))
    return scores


def risk(score: float) -> str:
    if score < 40:
        return "High"
    return "Medium" if score < 70 else "Low"


def round_half_up(value: float) -> float:
    """Round to one decimal the way Excel does: 60.25 becomes 60.3."""
    return float(Decimal(f"{value:.12g}").quantize(Decimal("0.1"), rounding=ROUND_HALF_UP))
