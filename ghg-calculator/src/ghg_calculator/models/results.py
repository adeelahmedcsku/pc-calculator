"""Emission calculation result models."""

from datetime import datetime

from pydantic import BaseModel, Field

from .enums import (
    DataQualityScore,
    GasType,
    GWPAssessment,
    ReportingLine,
    Scope,
    Scope1Category,
    Scope2Method,
    Scope3Category,
)
from .quality import DataQualityIndicator


class GasBreakdown(BaseModel):
    """Per-gas emission breakdown."""

    gas: GasType
    mass_kg: float = Field(description="Mass in kg of the specific gas")
    co2e_kg: float = Field(description="CO2-equivalent in kg using specified GWP")
    gwp_used: float = Field(description="GWP value used for conversion")
    gwp_assessment: GWPAssessment = GWPAssessment.AR5


class EmissionResult(BaseModel):
    """Result of a single emission calculation."""

    # Source activity
    activity_id: str | None = None
    activity_name: str | None = None

    # Classification
    scope: Scope
    scope1_category: Scope1Category | None = None
    scope2_method: Scope2Method | None = None
    scope3_category: Scope3Category | None = None

    # Total emissions
    total_co2e_kg: float = Field(description="Total CO2-equivalent emissions in kg")

    @property
    def total_co2e_tonnes(self) -> float:
        """Total CO2-equivalent emissions in metric tonnes."""
        return self.total_co2e_kg / 1000.0

    # Per-gas breakdown
    gas_breakdown: list[GasBreakdown] = Field(default_factory=list)

    # Factor used
    factor_id: str | None = None
    factor_source: str | None = None
    # Set for factor-library factors, so a result can be checked and cited without the library
    factor_name: str | None = None
    factor_value: float | None = Field(None, description="kg per factor unit, as used (after any conversion)")
    factor_unit: str | None = None
    factor_region: str | None = None
    factor_year: int | None = None
    factor_place: str | None = Field(
        None, description="Where the factor's value sits in its source file: file, sheet and row (DECISIONS.md D-008)")
    gas_basis: str | None = Field(None, description="CO2 only, CO2e, ...; 'not recorded' when unknown")

    # Where the result is reported: only emissions add up to the totals (DECISIONS.md D-004)
    reporting_line: ReportingLine = ReportingLine.EMISSIONS
    warnings: list[str] = Field(default_factory=list)

    # Input echo
    activity_quantity: float | None = None
    activity_unit: str | None = None

    # Quality
    data_quality: DataQualityIndicator | None = None
    data_quality_score: DataQualityScore | None = None

    # Metadata
    gwp_assessment: GWPAssessment = GWPAssessment.AR5
    calculated_at: datetime = Field(default_factory=datetime.now)
    notes: list[str] = Field(default_factory=list)


class ScopeResult(BaseModel):
    """Aggregated results for a single scope.

    ``results`` and ``total_co2e_kg`` hold emissions only. Removals, avoided emissions and lines that are not
    counted go to ``separate`` and never change the total (DECISIONS.md D-004).
    """

    scope: Scope
    total_co2e_kg: float = 0.0
    results: list[EmissionResult] = Field(default_factory=list)
    separate: list[EmissionResult] = Field(default_factory=list)

    @property
    def total_co2e_tonnes(self) -> float:
        return self.total_co2e_kg / 1000.0

    def separate_total_kg(self, line: ReportingLine) -> float:
        return sum(r.total_co2e_kg for r in self.separate if r.reporting_line == line)

    def add_result(self, result: EmissionResult) -> None:
        if result.reporting_line != ReportingLine.EMISSIONS:
            self.separate.append(result)
            return
        self.results.append(result)
        self.total_co2e_kg += result.total_co2e_kg


class InventoryResult(BaseModel):
    """Complete GHG inventory result across all scopes.

    Location-based and market-based Scope 2 are two results for the same electricity. They are kept in two
    buckets and never added: there is one total with each (DECISIONS.md D-009).
    """

    name: str = "GHG Inventory"
    year: int | None = None

    scope1: ScopeResult = Field(default_factory=lambda: ScopeResult(scope=Scope.SCOPE_1))
    scope2_location: ScopeResult = Field(default_factory=lambda: ScopeResult(scope=Scope.SCOPE_2))
    scope2_market: ScopeResult = Field(default_factory=lambda: ScopeResult(scope=Scope.SCOPE_2))
    scope3: ScopeResult = Field(default_factory=lambda: ScopeResult(scope=Scope.SCOPE_3))

    @property
    def total_location_co2e_kg(self) -> float:
        """Scope 1 + location-based Scope 2 + Scope 3."""
        return self.scope1.total_co2e_kg + self.scope2_location.total_co2e_kg + self.scope3.total_co2e_kg

    @property
    def total_market_co2e_kg(self) -> float:
        """Scope 1 + market-based Scope 2 + Scope 3."""
        return self.scope1.total_co2e_kg + self.scope2_market.total_co2e_kg + self.scope3.total_co2e_kg

    @property
    def total_location_co2e_tonnes(self) -> float:
        return self.total_location_co2e_kg / 1000.0

    @property
    def total_market_co2e_tonnes(self) -> float:
        return self.total_market_co2e_kg / 1000.0

    @property
    def total_co2e_kg(self) -> float:
        """Total using location-based Scope 2, the same as ``total_location_co2e_kg`` (kept for existing callers).

        ``total_market_co2e_kg`` is the other total. The two Scope 2 figures are never added (D-009).
        """
        return self.total_location_co2e_kg

    @property
    def total_co2e_tonnes(self) -> float:
        return self.total_co2e_kg / 1000.0

    def total_co2e_kg_for(self, scope2_method: Scope2Method) -> float:
        """The total built with the given Scope 2 method."""
        if scope2_method == Scope2Method.MARKET_BASED:
            return self.total_market_co2e_kg
        return self.total_location_co2e_kg

    def results_for_total(self, scope2_method: Scope2Method = Scope2Method.LOCATION_BASED) -> list[EmissionResult]:
        """The emission lines one total is made of: Scope 1, Scope 2 by one method, and Scope 3 (D-009).

        Use this, not ``all_results``, to add up lines, for example by gas or by place.
        """
        scope2 = self.scope2_market if scope2_method == Scope2Method.MARKET_BASED else self.scope2_location
        return self.scope1.results + scope2.results + self.scope3.results

    @property
    def scope2_coverage_note(self) -> str | None:
        """A note when the two Scope 2 methods do not cover the same electricity, else None (D-009).

        Every electricity use needs a location-based and a market-based line. When one method covers less,
        its total leaves part of the electricity out and the two totals cannot be compared.
        """
        location = _covered_quantities(self.scope2_location.results)
        market = _covered_quantities(self.scope2_market.results)
        if all(_close(location.get(k, 0.0), market.get(k, 0.0)) for k in set(location) | set(market)):
            return None
        return (f"Location-based Scope 2 covers {_describe_quantities(location)}, market-based Scope 2 covers "
                f"{_describe_quantities(market)}. Give every electricity use one line for each method, otherwise "
                "a total leaves part of the electricity out.")

    @property
    def all_results(self) -> list[EmissionResult]:
        """Emission lines of every scope, with both Scope 2 methods (removals and avoided emissions are in
        ``separate_results``). Do not add these up: use ``results_for_total`` (D-009)."""
        return (
            self.scope1.results
            + self.scope2_location.results
            + self.scope2_market.results
            + self.scope3.results
        )

    @property
    def separate_results(self) -> list[EmissionResult]:
        """Removals, avoided emissions and lines not counted: reported apart from the totals (D-004)."""
        return (
            self.scope1.separate
            + self.scope2_location.separate
            + self.scope2_market.separate
            + self.scope3.separate
        )

    @property
    def removals_co2e_kg(self) -> float:
        """Removals, as a negative number. Never part of ``total_co2e_kg``."""
        return sum(r.total_co2e_kg for r in self.separate_results if r.reporting_line == ReportingLine.REMOVALS)

    @property
    def avoided_co2e_kg(self) -> float:
        """Avoided emissions (credits), as a negative number. Never part of ``total_co2e_kg``."""
        return sum(r.total_co2e_kg for r in self.separate_results if r.reporting_line == ReportingLine.AVOIDED)

    def add_result(self, result: EmissionResult) -> None:
        """Route a result to the appropriate scope bucket."""
        if result.scope == Scope.SCOPE_1:
            self.scope1.add_result(result)
        elif result.scope == Scope.SCOPE_2:
            if result.scope2_method == Scope2Method.MARKET_BASED:
                self.scope2_market.add_result(result)
            else:
                self.scope2_location.add_result(result)
        elif result.scope == Scope.SCOPE_3:
            self.scope3.add_result(result)


_NO_QUANTITY = "lines without a quantity"


def _covered_quantities(results: list[EmissionResult]) -> dict[str, float]:
    """What a set of Scope 2 lines covers: the activity quantity per unit, energy converted to kWh.

    Lines without a quantity are counted as lines, so two methods with one such line each still match.
    """
    from ..units.converter import converter  # imported here: pint is only needed when this runs

    covered: dict[str, float] = {}
    for r in results:
        if r.activity_quantity is None or not r.activity_unit:
            covered[_NO_QUANTITY] = covered.get(_NO_QUANTITY, 0.0) + 1
            continue
        unit, quantity = r.activity_unit.strip(), r.activity_quantity
        try:
            quantity, unit = converter.convert(quantity, unit, "kWh"), "kWh"
        except Exception:
            pass  # not an energy unit: compared as written
        covered[unit] = covered.get(unit, 0.0) + quantity
    return covered


def _close(a: float, b: float) -> bool:
    return abs(a - b) <= 1e-6 * max(abs(a), abs(b), 1.0)


def _describe_quantities(covered: dict[str, float]) -> str:
    parts = []
    for unit, value in sorted(covered.items()):
        if not value:
            continue
        if unit == _NO_QUANTITY:
            parts.append(f"{value:,.0f} line{'' if value == 1 else 's'} without a quantity")
        else:
            parts.append(f"{value:,.3f}".rstrip("0").rstrip(".") + f" {unit}")
    return " and ".join(parts) if parts else "nothing"
