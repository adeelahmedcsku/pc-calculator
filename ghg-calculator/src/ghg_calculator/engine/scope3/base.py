"""Scope 3 — Base calculator supporting all 15 categories."""

from ...models.activity import ActivityRecord
from ...models.enums import FactorSource, Scope, Scope3Category
from ...models.results import EmissionResult
from ...units.converter import converter
from ..base import BaseScopeCalculator


class Scope3Calculator(BaseScopeCalculator):
    """Calculates Scope 3 emissions across all 15 categories.

    Supports multiple calculation methods:
    - Spend-based: uses economic input-output factors (USEEIO/EXIOBASE)
    - Activity-based: uses physical activity factors (DEFRA/EPA)
    - Distance-based: for transport categories
    - Custom factors: user-provided emission factors
    """

    # Mapping of scope3 categories to typical factor categories in the registry
    _CATEGORY_MAP: dict[Scope3Category, str] = {
        Scope3Category.PURCHASED_GOODS_SERVICES: "purchased_goods",
        Scope3Category.CAPITAL_GOODS: "capital_goods",
        Scope3Category.FUEL_ENERGY_ACTIVITIES: "fuel_energy",
        Scope3Category.UPSTREAM_TRANSPORT: "transport",
        Scope3Category.WASTE: "waste",
        Scope3Category.BUSINESS_TRAVEL: "business_travel",
        Scope3Category.EMPLOYEE_COMMUTING: "commuting",
        Scope3Category.UPSTREAM_LEASED_ASSETS: "leased_assets",
        Scope3Category.DOWNSTREAM_TRANSPORT: "transport",
        Scope3Category.PROCESSING_SOLD_PRODUCTS: "processing",
        Scope3Category.USE_OF_SOLD_PRODUCTS: "product_use",
        Scope3Category.END_OF_LIFE_SOLD_PRODUCTS: "end_of_life",
        Scope3Category.DOWNSTREAM_LEASED_ASSETS: "leased_assets",
        Scope3Category.FRANCHISES: "franchises",
        Scope3Category.INVESTMENTS: "investments",
    }

    def calculate(self, activity: ActivityRecord) -> list[EmissionResult]:
        if activity.custom_factor is not None:
            return self._calculate_custom(activity)

        category = activity.scope3_category
        if category is None:
            raise ValueError("scope3_category is required for Scope 3 calculations")

        # Spend-based approach
        if activity.spend_amount is not None:
            return self._calculate_spend_based(activity)

        # Distance-based approach (transport, travel, commuting)
        if activity.distance is not None and category in (
            Scope3Category.UPSTREAM_TRANSPORT,
            Scope3Category.DOWNSTREAM_TRANSPORT,
            Scope3Category.BUSINESS_TRAVEL,
            Scope3Category.EMPLOYEE_COMMUTING,
        ):
            return self._calculate_distance_based(activity)

        # Waste-specific
        if category == Scope3Category.WASTE:
            return self._calculate_waste(activity)

        # Activity-based (generic)
        return self._calculate_activity_based(activity)

    def _calculate_custom(self, activity: ActivityRecord) -> list[EmissionResult]:
        total_co2e = activity.quantity * activity.custom_factor
        return [
            EmissionResult(
                activity_id=activity.id,
                activity_name=activity.name,
                scope=Scope.SCOPE_3,
                scope3_category=activity.scope3_category,
                total_co2e_kg=total_co2e,
                activity_quantity=activity.quantity,
                activity_unit=activity.unit,
                gwp_assessment=self.gwp_assessment,
                notes=["Custom emission factor used"],
            )
        ]

    def _calculate_spend_based(self, activity: ActivityRecord) -> list[EmissionResult]:
        """Use economic input-output factors (kg CO2e per dollar spent)."""
        # Search for USEEIO or EXIOBASE factor by NAICS code
        factor = None
        if activity.naics_code:
            factor = self.registry.find_factor(
                category="spend_based",
                fuel_type=activity.naics_code,
                source=FactorSource.USEEIO,
            )
            if factor is None:
                # Try searching by NAICS code in tags
                results = self.registry.search(
                    query=activity.naics_code,
                    source=FactorSource.USEEIO,
                    limit=1,
                )
                if results:
                    factor = results[0]

        if factor is None:
            # Try EXIOBASE
            results = self.registry.search(
                query=activity.naics_code or "",
                source=FactorSource.EXIOBASE,
                limit=1,
            )
            if results:
                factor = results[0]

        if factor is None:
            raise ValueError(
                f"No spend-based emission factor found for NAICS={activity.naics_code}. "
                f"Provide a custom_factor (kg CO2e per USD)."
            )

        spend = activity.spend_amount or activity.quantity
        co2e_factor = factor.co2e_factor if factor.co2e_factor is not None else factor.co2_factor
        total_co2e = spend * co2e_factor

        return [
            EmissionResult(
                activity_id=activity.id,
                activity_name=activity.name,
                scope=Scope.SCOPE_3,
                scope3_category=activity.scope3_category,
                total_co2e_kg=total_co2e,
                factor_id=factor.id,
                factor_source=factor.source.value,
                activity_quantity=spend,
                activity_unit="USD",
                gwp_assessment=self.gwp_assessment,
                notes=[f"Spend-based: {co2e_factor:.4f} kg CO2e/USD"],
            )
        ]

    def _pick_by_mode(
        self, activity: ActivityRecord, candidates: list
    ):
        """Choose the factor the activity's mode names (e.g. "flight_long_haul",
        "rail_national", "rigid_hgv_large"). Raises instead of silently taking
        the first factor in the category, which used to give every flight the
        domestic-flight factor."""
        mode = activity.transport_mode or activity.vehicle_type or activity.custom_fuel
        if mode:
            factor = self.registry.match_variant(candidates, mode)
            if factor is None:
                raise ValueError(
                    f"transport_mode={mode!r} matches no single factor. "
                    f"Options: {self.registry.variant_names(candidates)}"
                )
            return factor
        if len(candidates) == 1:
            return candidates[0]
        factor = self.registry.match_variant(candidates, "average")
        if factor is None:
            raise ValueError(
                "transport_mode is required: this category has several factors. "
                f"Options: {self.registry.variant_names(candidates)}"
            )
        return factor

    def _calculate_distance_based(self, activity: ActivityRecord) -> list[EmissionResult]:
        """Calculate transport/travel emissions from distance."""
        cat_name = self._CATEGORY_MAP.get(activity.scope3_category, "transport")
        candidates = self.registry.search(
            category=cat_name, source=activity.factor_source, limit=10_000
        )
        if not candidates:
            raise ValueError(
                f"No distance-based factor found for {cat_name}. Provide a custom_factor."
            )
        factor = self._pick_by_mode(activity, candidates)
        mode = activity.transport_mode or activity.vehicle_type or activity.custom_fuel or "average"

        # Factor units look like "km", "passenger_km" or "tonne_km": convert the
        # distance into the plain distance part ("km").
        factor_unit = factor.activity_unit.lower()
        base_unit = factor_unit.removeprefix("passenger_").removeprefix("tonne_")
        distance_unit = activity.distance_unit or "km"
        distance = activity.distance
        if distance_unit.lower() != base_unit:
            try:
                distance = converter.convert(distance, distance_unit, base_unit)
            except Exception:
                raise ValueError(f"Cannot convert distance from {distance_unit} to {base_unit}")

        # Freight factors are per tonne-km, so they need the weight carried.
        if factor_unit.startswith("tonne_"):
            if not activity.weight:
                raise ValueError(f"{factor.id} is per tonne-km: provide weight (and weight_unit)")
            weight_tonnes = activity.weight
            if activity.weight_unit and activity.weight_unit.lower() not in ("tonne", "t", "metric_ton"):
                try:
                    weight_tonnes = converter.convert(activity.weight, activity.weight_unit, "metric_ton")
                except Exception:
                    raise ValueError(f"Cannot convert weight from {activity.weight_unit} to tonnes")
            quantity = distance * weight_tonnes
        else:
            quantity = distance

        co2e_factor = factor.co2e_factor if factor.co2e_factor is not None else factor.co2_factor
        total_co2e = quantity * co2e_factor

        return [
            EmissionResult(
                activity_id=activity.id,
                activity_name=activity.name,
                scope=Scope.SCOPE_3,
                scope3_category=activity.scope3_category,
                total_co2e_kg=total_co2e,
                factor_id=factor.id,
                factor_source=factor.source.value,
                activity_quantity=quantity,
                activity_unit=factor.activity_unit,
                gwp_assessment=self.gwp_assessment,
                notes=[f"Distance-based: mode={mode}"],
            )
        ]

    def _calculate_waste(self, activity: ActivityRecord) -> list[EmissionResult]:
        """Calculate waste disposal emissions."""
        waste_type = activity.waste_type or "mixed"
        disposal = activity.disposal_method or "landfill"

        factor = self.registry.find_factor(
            category="waste",
            fuel_type=f"{waste_type}_{disposal}",
        )

        if factor is None:
            results = self.registry.search(
                query=f"waste {waste_type} {disposal}",
                limit=1,
            )
            if results:
                factor = results[0]

        if factor is None:
            raise ValueError(
                f"No waste emission factor found for type={waste_type}, "
                f"disposal={disposal}. Provide a custom_factor."
            )

        quantity = activity.quantity
        co2e_factor = factor.co2e_factor if factor.co2e_factor is not None else factor.co2_factor
        total_co2e = quantity * co2e_factor

        return [
            EmissionResult(
                activity_id=activity.id,
                activity_name=activity.name,
                scope=Scope.SCOPE_3,
                scope3_category=Scope3Category.WASTE,
                total_co2e_kg=total_co2e,
                factor_id=factor.id,
                factor_source=factor.source.value,
                activity_quantity=quantity,
                activity_unit=activity.unit,
                gwp_assessment=self.gwp_assessment,
                notes=[f"Waste: {waste_type}/{disposal}"],
            )
        ]

    def _calculate_activity_based(self, activity: ActivityRecord) -> list[EmissionResult]:
        """Generic activity-based calculation for any Scope 3 category."""
        cat = activity.scope3_category
        cat_name = self._CATEGORY_MAP.get(cat, "")

        candidates = self.registry.search(
            category=cat_name,
            activity_unit=activity.unit,
            source=activity.factor_source,
            limit=10_000,
        )
        factor = self._pick_by_mode(activity, candidates) if candidates else None

        if factor is None:
            results = self.registry.search(
                query=cat_name,
                activity_unit=activity.unit,
                limit=1,
            )
            if results:
                factor = results[0]

        if factor is None:
            raise ValueError(
                f"No emission factor found for Scope 3 category {cat.value} ({cat.name}). "
                f"Provide a custom_factor (kg CO2e per {activity.unit})."
            )

        co2_kg = activity.quantity * factor.co2_factor
        ch4_kg = activity.quantity * factor.ch4_factor
        n2o_kg = activity.quantity * factor.n2o_factor

        breakdown = self._build_gas_breakdown(co2_kg, ch4_kg, n2o_kg)
        total_co2e = self._total_co2e(breakdown)

        # Use co2e_factor if provided
        if factor.co2e_factor is not None:
            total_co2e = activity.quantity * factor.co2e_factor

        return [
            EmissionResult(
                activity_id=activity.id,
                activity_name=activity.name,
                scope=Scope.SCOPE_3,
                scope3_category=cat,
                total_co2e_kg=total_co2e,
                gas_breakdown=breakdown,
                factor_id=factor.id,
                factor_source=factor.source.value,
                activity_quantity=activity.quantity,
                activity_unit=activity.unit,
                gwp_assessment=self.gwp_assessment,
            )
        ]
