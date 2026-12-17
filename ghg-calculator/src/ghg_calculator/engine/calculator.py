"""GHG Calculator orchestrator — routes activities to scope calculators."""

from pathlib import Path

from ..factors.library import FactorLibrary
from ..factors.registry import FactorRegistry
from ..models.activity import ActivityRecord
from ..models.enums import GWPAssessment, ReportingLine, Scope, Scope1Category, Scope2Method
from ..models.results import EmissionResult, InventoryResult
from .scope1.fugitive import FugitiveEmissionsCalculator
from .scope1.mobile import MobileCombustionCalculator
from .scope1.process import ProcessEmissionsCalculator
from .scope1.stationary import StationaryCombustionCalculator
from .scope2.electricity import ElectricityCalculator, to_kwh
from .library_calc import FactorPolicy, LibraryFactorCalculator
from .scope3.base import Scope3Calculator


class GHGCalculator:
    """Main orchestrator that routes activities to appropriate scope calculators."""

    def __init__(
        self,
        registry: FactorRegistry | None = None,
        gwp_assessment: GWPAssessment = GWPAssessment.AR5,
        library: FactorLibrary | str | Path | None = None,
        policy: FactorPolicy | None = None,
    ):
        """
        Args:
            registry: The built-in factors (967, shipped with the package). Loaded when not given.
            gwp_assessment: GWP set for converting gases to CO2e.
            library: The factor library (every Emission Factor Explorer factor), or the path of its file.
                Opened on first use, only when an activity names a ``factor_id``.
            policy: What to do with CO2-only, unrecorded-basis and "use with care" factors (default: warn).
        """
        self.registry = registry or FactorRegistry.load()
        self.gwp_assessment = gwp_assessment
        self.policy = policy or FactorPolicy()
        self._library = library if isinstance(library, FactorLibrary) else None
        self._library_path = None if isinstance(library, FactorLibrary) else library

        # Initialize scope calculators
        self._scope1_stationary = StationaryCombustionCalculator(self.registry, gwp_assessment)
        self._scope1_mobile = MobileCombustionCalculator(self.registry, gwp_assessment)
        self._scope1_fugitive = FugitiveEmissionsCalculator(self.registry, gwp_assessment)
        self._scope1_process = ProcessEmissionsCalculator(self.registry, gwp_assessment)
        self._scope2_electricity = ElectricityCalculator(self.registry, gwp_assessment, policy=self.policy)
        self._scope3 = Scope3Calculator(self.registry, gwp_assessment)
        self._library_calc = LibraryFactorCalculator(self.registry, gwp_assessment, self._get_library, self.policy)

    def _get_library(self) -> FactorLibrary:
        if self._library is None:
            self._library = FactorLibrary(self._library_path)
        return self._library

    @property
    def library(self) -> FactorLibrary:
        """The factor library (opened on first use)."""
        return self._get_library()

    def calculate_single(self, activity: ActivityRecord) -> list[EmissionResult]:
        """Calculate emissions for a single activity record.

        Returns a list because some activities produce multiple results.
        An activity with a ``factor_id`` uses that factor-library factor, whatever its scope.
        """
        if activity.factor_id:
            results = self._library_calc.calculate(activity)
            if activity.market_factor is not None:
                results = results + self._library_market_lines(activity, results)
            return results
        if activity.scope == Scope.SCOPE_1:
            results = self._route_scope1(activity)
        elif activity.scope == Scope.SCOPE_2:
            results = self._scope2_electricity.calculate(activity)
        elif activity.scope == Scope.SCOPE_3:
            results = self._scope3.calculate(activity)
        else:
            raise ValueError(f"Unknown scope: {activity.scope}")
        # A negative result (for example from a negative custom_factor) is never netted (DECISIONS.md D-004).
        for r in results:
            if r.total_co2e_kg < 0 and r.reporting_line == ReportingLine.EMISSIONS:
                r.reporting_line = ReportingLine.NOT_COUNTED
                r.warnings.append("Negative result: listed apart from the emissions total and not subtracted. "
                                  "Use a factor-library factor labelled as a removal or avoided emissions to "
                                  "report one (DECISIONS.md D-004).")
        return results

    def _library_market_lines(self, activity: ActivityRecord, location: list[EmissionResult]) -> list[EmissionResult]:
        """A factor-library grid factor plus the record's market factor: one record gives both Scope 2 lines (D-011)."""
        if any(r.scope2_method == Scope2Method.MARKET_BASED for r in location):
            raise ValueError(f"{activity.factor_id} gives the market-based line, and so does market_factor: with "
                             "market_factor, factor_id must be the location-based (grid average) factor.")
        return self._scope2_electricity.market_lines(activity, to_kwh(activity.quantity, activity.unit), location)

    def calculate_inventory(
        self,
        activities: list[ActivityRecord],
        name: str = "GHG Inventory",
        year: int | None = None,
    ) -> InventoryResult:
        """Calculate a complete GHG inventory from multiple activity records.

        A record without a year or dates is taken to be from the inventory's ``year``, which picks year-specific
        defaults such as the residual mix (DECISIONS.md D-010).
        """
        inventory = InventoryResult(name=name, year=year)

        for activity in activities:
            if year is not None and activity.year is None and activity.start_date is None and activity.end_date is None:
                activity = activity.model_copy(update={"year": year})
            results = self.calculate_single(activity)
            for result in results:
                inventory.add_result(result)

        return inventory

    def _route_scope1(self, activity: ActivityRecord) -> list[EmissionResult]:
        """Route Scope 1 activity to the appropriate sub-calculator."""
        category = activity.scope1_category

        if category == Scope1Category.STATIONARY_COMBUSTION:
            return self._scope1_stationary.calculate(activity)
        elif category == Scope1Category.MOBILE_COMBUSTION:
            return self._scope1_mobile.calculate(activity)
        elif category == Scope1Category.FUGITIVE_EMISSIONS:
            return self._scope1_fugitive.calculate(activity)
        elif category == Scope1Category.PROCESS_EMISSIONS:
            return self._scope1_process.calculate(activity)
        else:
            # Try to infer from activity data
            if activity.refrigerant_type:
                return self._scope1_fugitive.calculate(activity)
            if activity.fuel_type or activity.custom_fuel:
                return self._scope1_stationary.calculate(activity)
            raise ValueError(
                f"Cannot determine Scope 1 category. "
                f"Set scope1_category to one of: {[c.value for c in Scope1Category]}"
            )
