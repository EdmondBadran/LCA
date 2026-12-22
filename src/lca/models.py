"""Immutable data classes shared by every module."""

from dataclasses import dataclass

from lca.errors import DataError

IMPACT_NAMES = ("gwp", "energy", "water")  # kg CO2e, MJ, L
IMPACT_LABELS = {"gwp": "GWP (kg CO2e)", "energy": "Energy (MJ)", "water": "Water (L)"}


@dataclass(frozen=True)
class Impacts:
    """The three impact categories: GWP (kg CO2e), energy (MJ) and water (L)."""

    gwp: float = 0.0
    energy: float = 0.0
    water: float = 0.0

    def __add__(self, other: "Impacts") -> "Impacts":
        return Impacts(self.gwp + other.gwp, self.energy + other.energy, self.water + other.water)

    def scaled(self, k: float) -> "Impacts":
        """Return these impacts multiplied by k."""
        return Impacts(self.gwp * k, self.energy * k, self.water * k)

    def get(self, name: str) -> float:
        """Return one category by name ("gwp", "energy" or "water")."""
        if name not in IMPACT_NAMES:
            raise ValueError(f"unknown impact: {name!r}")
        return getattr(self, name)


@dataclass(frozen=True)
class Process:
    """A library entry: impact factors per one unit of the process.

    `not_covered` lists the impacts ("energy", "water", in IMPACT_NAMES order) that the factor's
    source does not publish. Such an impact is stored as 0.0 and must never be read as a real zero.
    `source` is the citation text, blank for a hand-entered factor.
    """

    process_id: str
    category: str
    name: str
    unit: str
    gwp: float
    energy: float
    water: float
    not_covered: tuple[str, ...] = ()
    source: str = ""

    def __post_init__(self) -> None:
        allowed = tuple(name for name in IMPACT_NAMES if name != "gwp")
        expected = tuple(name for name in allowed if name in self.not_covered)
        if tuple(self.not_covered) != expected:
            raise ValueError(
                f"not_covered may hold only 'energy' and 'water', once each and in that order, "
                f"got {self.not_covered!r}"
            )
        for name in self.not_covered:
            if getattr(self, name) != 0.0:
                raise ValueError(f"{name} is not covered, so its value must be 0.0")


@dataclass(frozen=True)
class InventoryLine:
    """One row of the life-cycle inventory."""

    product_id: str
    product_name: str
    scenario: str
    line_id: int
    stage: str
    process_id: str
    description: str
    quantity_in: float
    quantity_out: float
    unit: str
    source: str


@dataclass(frozen=True)
class Supplier:
    """A supplier of one process, used for supplier scoring only."""

    supplier_id: str
    name: str
    process_id: str
    material: str
    region: str
    supply_share_pct: float
    emission_factor: float
    renewable_pct: float
    certifications: tuple[str, ...]


@dataclass(frozen=True)
class InterpretationNote:
    """An analyst's insight and recommendation about one process of one product."""

    impact: str  # "gwp", "energy" or "water"
    product_id: str
    process_id: str
    stage_label: str
    insight: str
    recommendation: str


@dataclass(frozen=True)
class Project:
    """Goal and scope of the study."""

    title: str
    functional_unit: str
    system_boundary: str
    audience: str
    review_type: str
    owner: str
    date: str


@dataclass(frozen=True)
class Study:
    """Everything loaded from a study folder."""

    project: Project
    processes: dict[str, Process]
    inventory: tuple[InventoryLine, ...]
    suppliers: tuple[Supplier, ...]
    notes: tuple[InterpretationNote, ...]

    def product_ids(self) -> tuple[str, ...]:
        """Product ids in the order they first appear in the inventory."""
        return tuple(dict.fromkeys(line.product_id for line in self.inventory))

    def scenarios(self) -> tuple[str, ...]:
        """Scenario names in the order they first appear in the inventory."""
        return tuple(dict.fromkeys(line.scenario for line in self.inventory))

    def product_name(self, product_id: str) -> str:
        """Return the display name of a product."""
        for line in self.inventory:
            if line.product_id == product_id:
                return line.product_name
        raise DataError(f"unknown product: {product_id}")


@dataclass(frozen=True)
class LineResult:
    """The calculated impacts of one inventory line."""

    line: InventoryLine
    impacts: Impacts
    per_output_unit: Impacts | None
    unit_ok: bool
    not_covered: tuple[str, ...] = ()  # impacts the line's process does not cover (impacts hold 0.0)


@dataclass(frozen=True)
class Issue:
    """A validation finding."""

    level: str  # "error" or "warning"
    code: str
    message: str


@dataclass(frozen=True)
class EsiWeights:
    """Weights of the supplier environmental sustainability index."""

    renewable: float = 0.5
    certification: float = 0.3
    emission_factor: float = 0.2


@dataclass(frozen=True)
class SupplierScore:
    """A supplier with its index components and risk category."""

    supplier: Supplier
    certification_score: float
    factor_score: float
    esi: float
    risk: str


@dataclass(frozen=True)
class InterpretationRow:
    """An interpretation note with its contribution share and data-quality flag."""

    note: InterpretationNote
    share: float
    data_quality: str
