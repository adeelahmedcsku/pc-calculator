"""Calculations with factor-library factors: activity records that name a factor by ``factor_id``.

The library holds every factor of the Emission Factor Explorer (see ``ghg_calculator.factors.library``).
This calculator applies the project's decisions to them:

* D-001: where a factor keeps its gases unweighted and they explain the published total, CO2e is recomputed
  with the GWP set the calculator runs with. Otherwise the published total is used and its GWP set is named.
* D-002: CO2-only factors, and factors whose gas basis is not recorded, give a warning, or are refused when
  the policy says "block".
* D-003: Open CEDA factors take an amount in any of the workbook's 107 currencies, converted with Watershed's
  own exchange rate for the factor's price year, and price-year factors say how they were converted.
* D-004: a negative factor never lowers the emissions total. Removals and avoided emissions are reported on
  their own lines; a single life-cycle stage or a negative "use with care" factor is listed but not counted.
  Factors marked "use with care" give a warning, or are refused under "block".
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Literal

from pydantic import BaseModel, Field

from ..factors.gwp import get_gwp
from ..factors.library import FactorLibrary, LibraryFactor
from ..factors.library_units import UnitMismatch, parse_unit, to_factor_units
from ..factors.registry import FactorRegistry
from ..models.activity import ActivityRecord
from ..models.enums import GasType, GWPAssessment, ReportingLine, Scope, Scope2Method
from ..models.results import EmissionResult, GasBreakdown
from .base import BaseScopeCalculator

Action = Literal["warn", "block"]


class FactorPolicy(BaseModel):
    """What the calculator does with factors that need care.

    The defaults warn. Whether inventory reporting should block such factors instead is still open
    (DECISIONS.md D-002 open point 1 and D-004 open point 2), so both are offered.
    """

    co2_only: Action = Field("warn", description="Factors that count CO2 only, or CH4 and N2O only (D-002)")
    use_with_care: Action = Field("warn", description="Factors marked 'use with care' (D-004)")
    basis_not_recorded: Action = Field("warn", description="Factors whose gas basis is not recorded (D-002)")


class FactorBlocked(ValueError):
    """The factor policy refuses this factor."""


_NEGATIVE_LINES = {
    "removal": ReportingLine.REMOVALS,
    "avoided": ReportingLine.AVOIDED,
    "stage": ReportingLine.NOT_COUNTED,
    "use with care": ReportingLine.NOT_COUNTED,
    "unexplained": ReportingLine.NOT_COUNTED,
}
_GASES = (("co2", GasType.CO2), ("ch4", GasType.CH4), ("n2o", GasType.N2O), ("sf6", GasType.SF6),
          ("nf3", GasType.NF3))


class LibraryFactorCalculator(BaseScopeCalculator):
    """Applies one factor-library factor to an activity record."""

    def __init__(
        self,
        registry: FactorRegistry,
        gwp_assessment: GWPAssessment,
        library: Callable[[], FactorLibrary],
        policy: FactorPolicy,
    ) -> None:
        super().__init__(registry, gwp_assessment)
        self._library = library
        self.policy = policy

    def _apply(self, action: Action, message: str, warnings: list[str], factor_id: str) -> None:
        if action == "block":
            raise FactorBlocked(f"{factor_id}: {message} (blocked by the factor policy)")
        warnings.append(message)

    def calculate(self, activity: ActivityRecord) -> list[EmissionResult]:
        lib = self._library()
        factor_id = (activity.factor_id or "").strip()
        f = lib.get(factor_id)
        if f is None:
            raise ValueError(f"Unknown factor_id {factor_id!r}. Find factors with `ghg library search`.")
        notes: list[str] = []
        warnings: list[str] = []

        # 1. The amount, in the factor's unit
        fu = parse_unit(f.unit)
        amount, unit = activity.quantity, activity.unit
        if fu.kind == "currency" and activity.spend_amount is not None:
            amount, unit = activity.spend_amount, activity.spend_currency
        if fu.kind == "currency":
            au = parse_unit(unit)
            if au.kind == "currency" and au.base != fu.base and fu.base == "USD":
                rate = lib.exchange_rate(f.source, au.base, f.year or 0)
                if rate is None:
                    raise ValueError(
                        f"{f.id} is per {fu.base} and the amount is in {au.base}. Only Open CEDA factors carry "
                        "exchange rates (DECISIONS.md D-003): convert the amount yourself, or use an Open CEDA "
                        "factor.")
                per_usd, name = rate
                usd = amount * au.scale / per_usd
                notes.append(f"{amount:,.2f} {unit} = {usd:,.2f} USD at {per_usd:.6g} {au.base} per USD, the "
                             f"{f.year} average in Watershed's workbook ({name}).")
                amount, unit = usd, "USD"
        try:
            qty, unit_notes = to_factor_units(amount, unit, fu)
        except UnitMismatch as exc:
            raise ValueError(f"{f.id}: {exc}") from None
        notes += unit_notes
        if fu.kind == "currency" and fu.price_year is None and f.year:
            notes.append(f"Spend-based factor: the amount must be in {f.year} {fu.base} ({f.unit}).")

        # 2. Emissions, re-weighted from the gases when they are kept (D-001)
        breakdown: list[GasBreakdown] = []
        if f.gases:
            total, breakdown = self._reweighted(f, qty)
            notes.append(f"CO2e recomputed with {self.gwp_assessment.value.upper()} from the source's unweighted "
                         f"gases. Published value: {f.value:.6g} kg CO2e per {f.unit} "
                         f"(GWP: {f.gwp_set or f.gases.get('fit')}).")
        else:
            total = qty * f.value
            if f.gwp_set:
                notes.append(f"Published CO2e total used as it is (GWP set of the source: {f.gwp_set}).")

        # 3. Gas basis and "use with care" (D-002, D-004)
        basis = f.gas_basis or "not recorded"
        if basis.startswith("CO2 only"):
            self._apply(self.policy.co2_only, "CO2-only factor: methane, nitrous oxide and other gases are not "
                        "counted, so the result understates CO2e (DECISIONS.md D-002).", warnings, f.id)
        elif basis.startswith("CH4 and N2O only"):
            self._apply(self.policy.co2_only, "This factor counts CH4 and N2O only: add the CO2 from a fuel-based "
                        "factor.", warnings, f.id)
        elif not f.gas_basis:
            self._apply(self.policy.basis_not_recorded, "The gas basis of this factor is not recorded, so it is "
                        "not known whether it counts all greenhouse gases (DECISIONS.md D-002).", warnings, f.id)
        if f.use_with_care:
            self._apply(self.policy.use_with_care, f"Use with care: {f.use_with_care}", warnings, f.id)

        # 4. Negative factors are never netted (D-004)
        line = ReportingLine.EMISSIONS
        if f.negative == "rounding" or (total < 0 and abs(f.value) < 1e-9):
            notes.append("The factor is a rounding remainder below zero in the source; counted as zero.")
            total, breakdown = 0.0, []
        elif f.negative or total < 0:
            line = _NEGATIVE_LINES.get(f.negative or "unexplained", ReportingLine.NOT_COUNTED)
            for text in (f.negative_note, f.reporting_note):
                if text:
                    notes.append(text)
            label = {ReportingLine.REMOVALS: "a removal", ReportingLine.AVOIDED: "avoided emissions",
                     ReportingLine.NOT_COUNTED: "not counted"}[line]
            notes.append(f"Reported on its own line as {label}, apart from the emissions total (DECISIONS.md D-004).")

        # 5. Open CEDA price-year conversion (D-003) and the source
        if f.based_on and f.price_index:
            pi = f.price_index
            notes.append(f"Open CEDA factor converted to {f.year} prices: published {f.published_value:.6g} kg CO2e "
                         f"per USD at {f.published_year} prices x price index {pi.get(str(f.published_year))} / "
                         f"{pi.get(str(f.year))} (U.S. BEA, Watershed's workbook).")
        notes.append(f"Factor: {f.category} | {f.activity} | {f.region} | {f.year} ({f.source_name or f.source}; "
                     f"licence: {f.license or 'see source'}).")
        if f.source_place:  # where the published value sits, so the number can be found again (D-008)
            notes.append(f"Read from {f.source_place}" + (" (the published factor converted above)" if f.based_on else "")
                         + ".")

        scope2_method = None
        if activity.scope == Scope.SCOPE_2:
            scope2_method = activity.scope2_method or (
                Scope2Method.MARKET_BASED
                if "market" in f.scope.lower() or "residual" in f"{f.category} {f.activity}".lower()
                else Scope2Method.LOCATION_BASED)

        return [
            EmissionResult(
                activity_id=activity.id,
                activity_name=activity.name,
                scope=activity.scope,
                scope1_category=activity.scope1_category,
                scope2_method=scope2_method,
                scope3_category=activity.scope3_category,
                total_co2e_kg=total,
                gas_breakdown=breakdown,
                factor_id=f.id,
                factor_source=f.source,
                factor_name=f"{f.category}: {f.activity}",
                factor_value=total / qty if qty else f.value,
                factor_unit=f.unit,
                factor_region=f.region,
                factor_year=f.year,
                factor_place=f.source_place or None,
                gas_basis=basis,
                reporting_line=line,
                warnings=warnings,
                activity_quantity=qty,
                activity_unit=f.unit,
                data_quality_score=activity.data_quality,
                gwp_assessment=self.gwp_assessment,
                notes=notes,
            )
        ]

    def _reweighted(self, f: LibraryFactor, qty: float) -> tuple[float, list[GasBreakdown]]:
        g = f.gases or {}
        breakdown: list[GasBreakdown] = []
        total = 0.0
        for key, gas in _GASES:
            per_unit = g.get(key)
            if not per_unit:
                continue
            gwp = get_gwp(gas, self.gwp_assessment)
            mass = qty * per_unit
            breakdown.append(GasBreakdown(gas=gas, mass_kg=mass, co2e_kg=mass * gwp, gwp_used=gwp,
                                          gwp_assessment=self.gwp_assessment))
            total += mass * gwp
        # Parts that stay as published: biogenic CO2 counted in the total (weight 1), HFCs and PFCs given in
        # CO2e, and whatever the gases do not explain.
        fixed = qty * sum(g.get(k, 0.0) or 0.0 for k in ("co2_biogenic", "other_co2e", "residual_co2e"))
        if fixed:
            breakdown.append(GasBreakdown(gas=GasType.CO2E, mass_kg=fixed, co2e_kg=fixed, gwp_used=1.0,
                                          gwp_assessment=self.gwp_assessment))
            total += fixed
        return total, breakdown
