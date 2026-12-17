"""Scope 2 — Electricity calculator (location-based and market-based)."""

from ...factors.residual_mix import FULL_DISCLOSURE, ResidualMixTable, country_code
from ...models.activity import ActivityRecord
from ...models.enums import FactorSource, GWPAssessment, Scope, Scope2Method
from ...models.factors import EmissionFactor
from ...models.results import EmissionResult, GasBreakdown
from ...units.converter import converter
from ..base import BaseScopeCalculator
from ..library_calc import FactorBlocked, FactorPolicy

_CO2_ONLY = ("CO2-only factor: methane, nitrous oxide and other gases are not counted, so the result understates "
             "CO2e (DECISIONS.md D-002).")


def to_kwh(quantity: float, unit: str) -> float:
    """An electricity quantity in kWh."""
    if unit.lower() in ("kwh", "kilowatt_hour"):
        return quantity
    try:
        return converter.convert(quantity, unit, "kWh")
    except Exception:
        raise ValueError(f"Cannot convert {unit} to kWh for electricity calculation")


class ElectricityCalculator(BaseScopeCalculator):
    """Calculates Scope 2 emissions from purchased electricity.

    Always produces BOTH location-based and market-based results, which are never added (DECISIONS.md D-009).
    - Location-based: the grid average (eGRID subregion, or Ember by country), or the record's custom_factor
      when it also has a market_factor.
    - Market-based, in the GHG Protocol's order: the record's market_factor (certificates, a contract or the
      supplier's own rate) for the kWh it covers (D-011); for the rest, the factor source set on the record,
      else the country's residual mix (AIB, most of Europe; D-010), else the grid average.
    A custom factor without a market factor gives one line, with the record's ``scope2_method``
    (location-based if not set).
    """

    def __init__(
        self,
        registry,
        gwp_assessment: GWPAssessment = GWPAssessment.AR5,
        residual_mix: ResidualMixTable | None = None,
        policy: FactorPolicy | None = None,
    ) -> None:
        super().__init__(registry, gwp_assessment)
        self.residual_mix = residual_mix if residual_mix is not None else ResidualMixTable.load()
        self.policy = policy or FactorPolicy()

    def calculate(self, activity: ActivityRecord) -> list[EmissionResult]:
        quantity_kwh = to_kwh(activity.quantity, activity.unit)

        if activity.custom_factor is not None and activity.market_factor is None:
            # Custom factor — treat as single result
            method = activity.scope2_method or Scope2Method.LOCATION_BASED
            return [self._line(activity, quantity_kwh, quantity_kwh, method, quantity_kwh * activity.custom_factor,
                               notes=["Custom emission factor used"])]

        # Location-based calculation
        location_factor = None
        if activity.custom_factor is not None:  # with a market factor, the custom factor is the location-based one
            location = [self._line(activity, quantity_kwh, quantity_kwh, Scope2Method.LOCATION_BASED,
                                   quantity_kwh * activity.custom_factor, notes=["Custom emission factor used"])]
        else:
            location_factor = self._find_location_factor(activity)
            location = [] if location_factor is None else [
                self._grid_line(activity, quantity_kwh, quantity_kwh, location_factor, Scope2Method.LOCATION_BASED, [])]

        # Market-based calculation
        results = location + self.market_lines(activity, quantity_kwh, location)

        # A country without a built-in grid average gets the US one: say so on every line that uses it
        code = country_code(activity.country)
        if (location_factor and location_factor.region == "US" and code and code != "US"
                and not activity.grid_subregion):
            for r in results:
                if r.factor_id == location_factor.id:
                    r.warnings.append(f"No built-in grid average for {activity.country}, so the US national "
                                      "average stands in, which is probably wrong. Give this country's grid factor "
                                      "with a factor_id from the factor library (for example Ember's).")

        if not results:
            raise ValueError(
                f"No electricity emission factor found for region={activity.grid_subregion or activity.region or activity.country}. "
                f"Provide grid_subregion (eGRID code) or country, or use custom_factor."
            )

        return results

    def market_lines(self, activity: ActivityRecord, quantity_kwh: float,
                     location: list[EmissionResult]) -> list[EmissionResult]:
        """The market-based lines of a record: its market factor for the kWh it covers, the default for the rest.

        ``location`` holds the record's location-based lines; their grid average is the last step of the
        market-based method. The lines cover the record's kWh exactly once (D-009, D-011).
        """
        lines: list[EmissionResult] = []
        rest_kwh = quantity_kwh
        if activity.market_factor is not None:
            covered_kwh = quantity_kwh
            if activity.market_quantity is not None:
                covered_kwh = min(to_kwh(activity.market_quantity, activity.unit), quantity_kwh)
            lines.append(self._market_factor_line(activity, covered_kwh, quantity_kwh))
            rest_kwh = quantity_kwh - covered_kwh
            if rest_kwh <= quantity_kwh * 1e-9:
                return lines
        rest = self._default_market_lines(activity, rest_kwh, quantity_kwh, location)
        if lines:
            for line in rest:
                line.notes.insert(0, f"For the {_number(rest_kwh)} kWh the market factor does not cover.")
        return lines + rest

    def _line(self, activity: ActivityRecord, part_kwh: float, quantity_kwh: float, method: Scope2Method,
              total_co2e: float, breakdown: list[GasBreakdown] | None = None, notes: list[str] | None = None,
              warnings: list[str] | None = None, **factor_fields) -> EmissionResult:
        """A result for part of the record's electricity (all of it unless the market factor covers less)."""
        share = part_kwh / quantity_kwh if quantity_kwh else 1.0
        return EmissionResult(
            activity_id=activity.id,
            activity_name=activity.name,
            scope=Scope.SCOPE_2,
            scope2_method=method,
            total_co2e_kg=total_co2e,
            gas_breakdown=breakdown or [],
            activity_quantity=activity.quantity * share,
            activity_unit=activity.unit,
            gwp_assessment=self.gwp_assessment,
            notes=notes or [],
            warnings=warnings or [],
            **factor_fields,
        )

    def _grid_line(self, activity: ActivityRecord, part_kwh: float, quantity_kwh: float, factor: EmissionFactor,
                   method: Scope2Method, notes: list[str]) -> EmissionResult:
        """A line with a built-in factor (grid average, or the factor source set on the record)."""
        breakdown = self._build_gas_breakdown(part_kwh * factor.co2_factor, part_kwh * factor.ch4_factor,
                                              part_kwh * factor.n2o_factor)
        total_co2e = self._total_co2e(breakdown)
        return self._line(activity, part_kwh, quantity_kwh, method, total_co2e, breakdown, notes,
                          factor_id=factor.id, factor_source=factor.source.value, factor_name=factor.name,
                          factor_value=total_co2e / part_kwh if part_kwh else None, factor_unit="kWh",
                          factor_region=factor.region, factor_year=factor.year)

    def _market_factor_line(self, activity: ActivityRecord, covered_kwh: float, quantity_kwh: float) -> EmissionResult:
        """The record's own market factor: certificates, a contract or the supplier's rate (D-011)."""
        value = activity.market_factor
        what = activity.market_instrument or "the record's market factor"
        basis = activity.market_gas_basis
        warnings = []
        if basis == "CO2 only" and value > 0:
            if self.policy.co2_only == "block":
                raise FactorBlocked(f"The market factor of {activity.name or activity.id or 'this record'} counts "
                                    "CO2 only, and the factor policy blocks CO2-only factors (D-002).")
            warnings.append(_CO2_ONLY)
        part = "" if covered_kwh >= quantity_kwh else f" for {_number(covered_kwh)} of {_number(quantity_kwh)} kWh"
        unit = "kg CO2 per kWh" if basis == "CO2 only" else "kg CO2e per kWh"
        notes = [f"Market-based: {what}, {value:.6g} {unit}{part}. Certificates, contracts and the supplier's own "
                 "rate come first in the GHG Protocol market-based method."]
        total = covered_kwh * value
        breakdown = self._build_gas_breakdown(total, 0.0, 0.0) if basis == "CO2 only" else []
        return self._line(activity, covered_kwh, quantity_kwh, Scope2Method.MARKET_BASED, total, breakdown, notes,
                          warnings, factor_source=FactorSource.CUSTOM.value, factor_name=f"Market factor: {what}",
                          factor_value=value, factor_unit="kWh", gas_basis=basis)

    def _default_market_lines(self, activity: ActivityRecord, part_kwh: float, quantity_kwh: float,
                              location: list[EmissionResult]) -> list[EmissionResult]:
        """The market-based line where the record gives no market data (GHG Protocol Scope 2 Guidance; D-010)."""
        # 1. A factor source set on the record
        if activity.factor_source:
            factor = self.registry.find_factor(
                category="electricity",
                region=activity.grid_subregion or activity.country,
                activity_unit="kWh",
                source=activity.factor_source,
            )
            if factor:
                return [self._grid_line(activity, part_kwh, quantity_kwh, factor, Scope2Method.MARKET_BASED, [
                    f"Market-based: {factor.name} ({factor.source.value}), the factor source set on the record."])]

        # 2. The country's residual mix (the country of the grid factor when the record names none)
        notes: list[str] = []
        country = activity.country or (location[0].factor_region if location else None)
        mix, year_note = self.residual_mix.find(country, _reporting_year(activity))
        if mix and self.policy.co2_only == "block":
            notes.append(f"Market-based: the factor policy blocks CO2-only factors, so the residual mix of "
                         f"{mix.country_name} (CO2 only) is not used and the grid average stands in.")
            mix = None
        elif mix is None and year_note:
            notes.append(f"Market-based: {year_note} The grid average stands in until the supplier's mix is given.")
        if mix:
            breakdown = self._build_gas_breakdown(part_kwh * mix.kg_co2_per_kwh, 0.0, 0.0)
            notes.append(f"Market-based: AIB residual mix of {mix.country_name}, {mix.year}: "
                         f"{mix.kg_co2_per_kwh:.6g} kg CO2 per kWh. For electricity without certificates, a contract "
                         "or a supplier rate, the GHG Protocol market-based method takes the residual mix: the grid "
                         "without the electricity sold with Guarantees of Origin.")
            if year_note:
                notes.append(year_note)
            if mix.source_place:
                notes.append(f"Read from {mix.source_place}.")
            return [self._line(
                activity, part_kwh, quantity_kwh, Scope2Method.MARKET_BASED, self._total_co2e(breakdown), breakdown,
                notes, [_CO2_ONLY], factor_id=mix.id, factor_source=mix.source,
                factor_name=f"Residual mix (market-based, no certificates): {mix.country_name}",
                factor_value=mix.kg_co2_per_kwh, factor_unit="kWh", factor_region=mix.country_name,
                factor_year=mix.year, factor_place=mix.source_place or None, gas_basis=mix.gas_basis)]

        # 3. The grid average, the last step of the market-based method: the location-based line(s) again
        if not location:
            return []
        if not notes:
            code = self.residual_mix.code(country)
            if code in FULL_DISCLOSURE:
                notes.append(f"Market-based: {FULL_DISCLOSURE[code]} has no residual mix (full disclosure: suppliers "
                             "back all the electricity they sell with Guarantees of Origin), so the supplier's mix "
                             "is the market-based figure. Until it is given, the grid average stands in.")
            else:
                region = country or activity.grid_subregion or activity.region or "this record"
                notes.append(f"Market-based: there is no residual mix for {region} in the data, so the grid average "
                             "stands in (the last step of the GHG Protocol market-based method).")
        share = part_kwh / quantity_kwh if quantity_kwh else 1.0
        return [_as_market(line, share, notes) for line in location]

    def _find_location_factor(self, activity: ActivityRecord):
        """Find location-based emission factor (grid average)."""
        # Try eGRID subregion first
        if activity.grid_subregion:
            factor = self.registry.find_factor(
                category="electricity",
                region=activity.grid_subregion,
                activity_unit="kWh",
                source=FactorSource.EGRID,
            )
            if factor:
                return factor

        # Try country/region with Ember
        if activity.country:
            factor = self.registry.find_factor(
                category="electricity",
                region=country_code(activity.country),  # "UK" and "EL" are GB and GR there
                activity_unit="kWh",
                source=FactorSource.EMBER,
            )
            if factor:
                return factor

        # Fall back to US national average
        factor = self.registry.find_factor(
            category="electricity",
            region="US",
            activity_unit="kWh",
        )
        return factor


def _as_market(line: EmissionResult, share: float, notes: list[str]) -> EmissionResult:
    """A location-based line used as the market-based grid average, for a share of its electricity."""
    copy = line.model_copy(deep=True)
    copy.scope2_method = Scope2Method.MARKET_BASED
    copy.total_co2e_kg = line.total_co2e_kg * share
    if line.activity_quantity is not None:
        copy.activity_quantity = line.activity_quantity * share
    for gas in copy.gas_breakdown:
        gas.mass_kg *= share
        gas.co2e_kg *= share
    copy.notes = list(notes)
    return copy


def _number(value: float) -> str:
    return f"{value:,.3f}".rstrip("0").rstrip(".")


def _reporting_year(activity: ActivityRecord) -> int | None:
    """The year the record's electricity was used: its year, else the year of its end or start date."""
    if activity.year:
        return activity.year
    day = activity.end_date or activity.start_date
    return day.year if day else None
