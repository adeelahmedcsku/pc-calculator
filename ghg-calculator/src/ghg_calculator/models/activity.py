"""Activity record model — universal input for all emission calculations."""

from datetime import date
from typing import Any, Literal

from pydantic import BaseModel, Field, model_validator

from .enums import (
    DataQualityScore,
    FactorSource,
    FuelType,
    GasType,
    Scope,
    Scope1Category,
    Scope2Method,
    Scope3Category,
)


class ActivityRecord(BaseModel):
    """Universal input record for emission calculations.

    Represents a single activity that generates GHG emissions.
    The required fields vary by scope and category.
    """

    # Identifiers
    id: str | None = None
    name: str | None = None
    description: str | None = None

    # Scope classification
    scope: Scope
    scope1_category: Scope1Category | None = None
    scope2_method: Scope2Method | None = None
    scope3_category: Scope3Category | None = None

    # Activity data
    quantity: float = Field(gt=0, description="Activity quantity (e.g., gallons, kWh, miles)")
    unit: str = Field(description="Unit of the quantity (e.g., 'therm', 'kWh', 'gallon')")

    # Fuel/source specification
    fuel_type: FuelType | None = None
    custom_fuel: str | None = None

    # Location (for grid electricity, regional factors)
    country: str | None = None
    region: str | None = None
    grid_subregion: str | None = None

    # Custom emission factor override
    custom_factor: float | None = Field(
        None, description="Custom emission factor (kg CO2e per unit)"
    )
    custom_factor_unit: str | None = None
    custom_factor_gas: GasType | None = None

    # Market-based Scope 2 data of this electricity: certificates, a contract or the supplier's own rate
    # (DECISIONS.md D-011). The location-based line keeps the grid average (or custom_factor, or factor_id), so
    # one record gives both lines. kWh the factor does not cover get the residual mix or the grid average.
    market_factor: float | None = Field(
        None, ge=0,
        description="kg CO2e per kWh for the market-based line: 0 for electricity covered by Guarantees of Origin "
        "or a renewable PPA, or the supplier's own emission rate",
    )
    market_quantity: float | None = Field(
        None, gt=0,
        description="How much of the quantity, in the record's unit, the market factor covers (default: all)",
    )
    market_instrument: str | None = Field(
        None, description="What the market factor is, shown in the results, e.g. 'Guarantees of Origin, hydro'",
    )
    market_gas_basis: Literal["CO2e", "CO2 only"] | None = Field(
        None, description="Gas basis of market_factor (D-002); supplier rates are often CO2 only",
    )

    # Factor source preference
    factor_source: FactorSource | None = None

    # A factor from the factor library (every factor of the Emission Factor Explorer); find ids with
    # `ghg library search`. When set, it is used instead of the built-in factor matching.
    factor_id: str | None = Field(
        None,
        description="Id of a factor-library factor, e.g. 'exiobase_3_8_2_pxp:1a2b3c4d5e6f7a8b' "
        "(Open CEDA price years: '<id>@2021')",
    )

    # Time period
    start_date: date | None = None
    end_date: date | None = None
    year: int | None = None

    # Data quality
    data_quality: DataQualityScore | None = None

    # Spend-based data (Scope 3)
    spend_amount: float | None = Field(None, gt=0)
    spend_currency: str = "USD"
    naics_code: str | None = None

    # Transport data
    distance: float | None = Field(None, gt=0)
    distance_unit: str | None = None
    weight: float | None = Field(None, gt=0)
    weight_unit: str | None = None
    vehicle_type: str | None = None
    transport_mode: str | None = None

    # Waste data
    waste_type: str | None = None
    disposal_method: str | None = None

    # Refrigerant data
    refrigerant_type: str | None = None

    # Metadata
    tags: dict[str, str] = Field(default_factory=dict)
    metadata: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _check_market_fields(self) -> "ActivityRecord":
        """The market-based fields belong to Scope 2 and need market_factor (D-011)."""
        extras = [name for name in ("market_quantity", "market_instrument", "market_gas_basis")
                  if getattr(self, name) is not None]
        if extras and self.market_factor is None:
            raise ValueError(f"{', '.join(extras)} need market_factor")
        if self.market_factor is not None:
            if self.scope != Scope.SCOPE_2:
                raise ValueError("market_factor is for Scope 2 electricity records")
            if self.market_quantity is not None and self.market_quantity > self.quantity * (1 + 1e-9):
                raise ValueError(f"market_quantity ({self.market_quantity}) is more than quantity ({self.quantity})")
            if self.custom_factor is not None and self.scope2_method == Scope2Method.MARKET_BASED:
                raise ValueError("custom_factor is already this record's market-based factor: give it once, "
                                 "as market_factor, and leave scope2_method unset")
        return self
