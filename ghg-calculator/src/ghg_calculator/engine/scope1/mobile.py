"""Scope 1 — Mobile Combustion calculator."""

from ...models.activity import ActivityRecord
from ...models.enums import Scope, Scope1Category
from ...models.results import EmissionResult
from ...units.converter import converter
from ..base import BaseScopeCalculator


class MobileCombustionCalculator(BaseScopeCalculator):
    """Calculates emissions from mobile combustion (company-owned vehicles)."""

    def calculate(self, activity: ActivityRecord) -> list[EmissionResult]:
        if activity.custom_factor is not None:
            total_co2e = activity.quantity * activity.custom_factor
            return [
                EmissionResult(
                    activity_id=activity.id,
                    activity_name=activity.name,
                    scope=Scope.SCOPE_1,
                    scope1_category=Scope1Category.MOBILE_COMBUSTION,
                    total_co2e_kg=total_co2e,
                    activity_quantity=activity.quantity,
                    activity_unit=activity.unit,
                    gwp_assessment=self.gwp_assessment,
                    notes=["Custom emission factor used"],
                )
            ]

        fuel_type = activity.fuel_type.value if activity.fuel_type else activity.custom_fuel
        vehicle = activity.vehicle_type
        notes: list[str] = []

        candidates = (
            self.registry.search(
                category="mobile_combustion",
                fuel_type=fuel_type,
                source=activity.factor_source,
                limit=10_000,
            )
            if fuel_type
            else []
        )

        # Keep factors whose unit matches the activity, or can be converted to
        # it (e.g. litre -> gallon, km -> mile). Exact unit matches come first.
        unit = activity.unit.lower()
        usable = [f for f in candidates if f.activity_unit.lower() == unit]
        usable += [
            f for f in candidates
            if f.activity_unit.lower() != unit
            and converter.is_compatible(activity.unit, f.activity_unit)
        ]
        if not usable:
            units = sorted({f.activity_unit for f in candidates}) or ["none"]
            raise ValueError(
                f"No emission factor found for mobile combustion: fuel={fuel_type}, "
                f"unit={activity.unit}. Units available for this fuel: {', '.join(units)}"
            )

        if vehicle:
            factor = self.registry.match_variant(usable, vehicle)
            if factor is None:
                raise ValueError(
                    f"vehicle_type={vehicle!r} matches no single {fuel_type} factor in "
                    f"{activity.unit}. Options: {self.registry.variant_names(usable)}"
                )
        elif len({f.co2_factor for f in usable}) == 1:
            # Fuel-based factors (per gallon/litre) share the same CO2 value
            # whatever the vehicle, so the first one is a fair default.
            factor = usable[0]
            notes.append(f"No vehicle_type given; used {factor.id}")
        else:
            # Distance-based factors differ a lot by vehicle (a heavy-duty
            # truck emits ~5x a car per mile), so don't guess.
            raise ValueError(
                f"vehicle_type is required for {fuel_type} in {activity.unit}: "
                f"factors differ by vehicle. Options: {self.registry.variant_names(usable)}"
            )

        quantity = activity.quantity
        if activity.unit.lower() != factor.activity_unit.lower():
            quantity = converter.convert(activity.quantity, activity.unit, factor.activity_unit)
            notes.append(
                f"Converted {activity.quantity:g} {activity.unit} to "
                f"{quantity:g} {factor.activity_unit}"
            )

        co2_kg = quantity * factor.co2_factor
        ch4_kg = quantity * factor.ch4_factor
        n2o_kg = quantity * factor.n2o_factor

        breakdown = self._build_gas_breakdown(co2_kg, ch4_kg, n2o_kg)
        total_co2e = self._total_co2e(breakdown)

        return [
            EmissionResult(
                activity_id=activity.id,
                activity_name=activity.name,
                scope=Scope.SCOPE_1,
                scope1_category=Scope1Category.MOBILE_COMBUSTION,
                total_co2e_kg=total_co2e,
                gas_breakdown=breakdown,
                factor_id=factor.id,
                factor_source=factor.source.value,
                activity_quantity=activity.quantity,
                activity_unit=activity.unit,
                gwp_assessment=self.gwp_assessment,
                notes=notes,
            )
        ]
