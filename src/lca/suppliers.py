"""Supplier environmental sustainability index (ESI) and risk category.

Known limitation: emission factors of suppliers of different process units are compared
on one min-max scale, as the workbook's author did.
"""

from collections.abc import Sequence
from decimal import ROUND_HALF_UP, Decimal

from lca.models import EsiWeights, Supplier, SupplierScore

POINTS_PER_CERTIFICATION = 50.0  # two certifications give the full 100 points
MAX_CERTIFICATION_SCORE = 100.0
NEUTRAL_FACTOR_SCORE = 50.0  # used when every supplier has the same emission factor
HIGH_RISK_BELOW = 40.0
MEDIUM_RISK_BELOW = 70.0
DEFAULT_WEIGHTS = EsiWeights()


def round_half_up(x: float, ndigits: int = 1) -> float:
    """Round like Excel's ROUND: halves go away from zero, not to the even digit.

    The value is first read at 15 significant digits, as Excel does, so float noise such
    as 2.675 (stored as 2.67499...) still rounds to 2.68.
    """
    exact = Decimal(f"{x:.15g}")
    return float(exact.quantize(Decimal(1).scaleb(-ndigits), rounding=ROUND_HALF_UP))


def certification_score(certifications: Sequence[str]) -> float:
    """Score certifications: 50 points per non-blank entry, capped at 100."""
    count = sum(1 for certification in certifications if certification.strip())
    return min(MAX_CERTIFICATION_SCORE, count * POINTS_PER_CERTIFICATION)


def risk_category(esi: float) -> str:
    """Map an ESI value to "High" (below 40), "Medium" (below 70) or "Low" risk."""
    if esi < HIGH_RISK_BELOW:
        return "High"
    if esi < MEDIUM_RISK_BELOW:
        return "Medium"
    return "Low"


def score_suppliers(
    suppliers: Sequence[Supplier], weights: EsiWeights = DEFAULT_WEIGHTS
) -> list[SupplierScore]:
    """Score every supplier, keeping the input order.

    The emission-factor score is min-max scaled across all given suppliers (lowest factor
    scores 100, highest 0; 50 for everyone when all factors are equal).
    """
    if not suppliers:
        return []
    factors = [supplier.emission_factor for supplier in suppliers]
    lowest, highest = min(factors), max(factors)

    scores = []
    for supplier in suppliers:
        if highest == lowest:
            factor_score = NEUTRAL_FACTOR_SCORE
        else:
            factor_score = (1 - (supplier.emission_factor - lowest) / (highest - lowest)) * 100
        cert_score = certification_score(supplier.certifications)
        esi = round_half_up(
            weights.renewable * supplier.renewable_pct
            + weights.certification * cert_score
            + weights.emission_factor * factor_score,
            1,
        )
        scores.append(SupplierScore(supplier, cert_score, factor_score, esi, risk_category(esi)))
    return scores
