"""Summary tables for GHG emissions reports."""

import pandas as pd

from ..models.enums import Scope2Method, Scope3Category
from ..models.results import InventoryResult


def scope_summary_table(inventory: InventoryResult) -> pd.DataFrame:
    """Table 1: Scope summary with both totals.

    Location-based and market-based Scope 2 are two results for the same electricity. Each total uses one of
    them, never both (DECISIONS.md D-009), so a row's share is given only against a total it is part of.
    """
    location_total = inventory.total_location_co2e_tonnes
    market_total = inventory.total_market_co2e_tonnes

    def share(tonnes: float, total: float) -> float:
        return round(tonnes / total * 100, 1) if total > 0 else 0.0

    # (label, tonnes, part of the location-based total, part of the market-based total)
    rows = [
        ("Scope 1 - Direct", inventory.scope1.total_co2e_tonnes, True, True),
        ("Scope 2 - Indirect (Location-based)", inventory.scope2_location.total_co2e_tonnes, True, False),
        ("Scope 2 - Indirect (Market-based)", inventory.scope2_market.total_co2e_tonnes, False, True),
        ("Scope 3 - Value Chain", inventory.scope3.total_co2e_tonnes, True, True),
        ("TOTAL (Location-based)", location_total, True, False),
        ("TOTAL (Market-based)", market_total, False, True),
    ]
    return pd.DataFrame([{
        "Scope": label,
        "CO2e (tonnes)": tonnes,
        "% of location-based total": share(tonnes, location_total) if in_location else None,
        "% of market-based total": share(tonnes, market_total) if in_market else None,
    } for label, tonnes, in_location, in_market in rows])


def scope3_breakdown_table(inventory: InventoryResult) -> pd.DataFrame:
    """Table 2: Scope 3 category breakdown."""
    by_cat: dict[int, float] = {}
    for r in inventory.scope3.results:
        cat_val = r.scope3_category.value if r.scope3_category else 0
        by_cat[cat_val] = by_cat.get(cat_val, 0) + r.total_co2e_tonnes

    rows = []
    total = inventory.scope3.total_co2e_tonnes
    for cat in Scope3Category:
        tonnes = by_cat.get(cat.value, 0.0)
        rows.append({
            "Category": f"{cat.value}. {cat.name.replace('_', ' ').title()}",
            "CO2e (tonnes)": round(tonnes, 2),
            "% of Scope 3": round(tonnes / total * 100, 1) if total > 0 else 0.0,
        })

    return pd.DataFrame(rows)


def gas_breakdown_table(inventory: InventoryResult) -> pd.DataFrame:
    """Table 3: Breakdown by greenhouse gas, for the location-based total.

    The market-based Scope 2 lines are the same electricity again, so they are left out (D-009).
    """
    gas_totals: dict[str, float] = {}
    for r in inventory.results_for_total(Scope2Method.LOCATION_BASED):
        for gb in r.gas_breakdown:
            gas_name = gb.gas.value.upper()
            gas_totals[gas_name] = gas_totals.get(gas_name, 0) + gb.co2e_kg

    rows = []
    total = sum(gas_totals.values())
    for gas, co2e_kg in sorted(gas_totals.items(), key=lambda x: -x[1]):
        rows.append({
            "Gas": gas,
            "CO2e (kg)": round(co2e_kg, 2),
            "CO2e (tonnes)": round(co2e_kg / 1000, 4),
            "% of Total": round(co2e_kg / total * 100, 1) if total > 0 else 0.0,
        })

    return pd.DataFrame(rows) if rows else pd.DataFrame(columns=["Gas", "CO2e (kg)", "CO2e (tonnes)", "% of Total"])


def separate_lines_table(inventory: InventoryResult) -> pd.DataFrame:
    """Removals, avoided emissions and lines not counted: shown apart from the totals (DECISIONS.md D-004)."""
    labels = {"removals": "Removal", "avoided_emissions": "Avoided emissions", "not_counted": "Not counted"}
    rows = [{
        "Activity": r.activity_name or r.activity_id or r.factor_name or "",
        "Scope": r.scope.value.replace("_", " ").title(),
        "Reported as": labels.get(r.reporting_line.value, r.reporting_line.value),
        "CO2e (tonnes)": round(r.total_co2e_tonnes, 4),
        "Factor": r.factor_id or "",
    } for r in inventory.separate_results]
    return pd.DataFrame(rows)


def factor_warnings_table(inventory: InventoryResult) -> pd.DataFrame:
    """Lines whose factor needs care: CO2 only, gas basis not recorded, "use with care" (D-002, D-004)."""
    rows = [{
        "Activity": r.activity_name or r.activity_id or r.factor_name or "",
        "CO2e (tonnes)": round(r.total_co2e_tonnes, 4),
        "Gas basis": r.gas_basis or "",
        "Warning": " ".join(r.warnings),
    } for r in inventory.all_results + inventory.separate_results if r.warnings]
    return pd.DataFrame(rows)


def multi_year_trend_table(inventories: list[InventoryResult]) -> pd.DataFrame:
    """Table 4: Multi-year comparison, with both Scope 2 methods and both totals (D-009)."""
    rows = []
    for inv in inventories:
        rows.append({
            "Year": inv.year or "N/A",
            "Scope 1 (tonnes)": inv.scope1.total_co2e_tonnes,
            "Scope 2 Location (tonnes)": inv.scope2_location.total_co2e_tonnes,
            "Scope 2 Market (tonnes)": inv.scope2_market.total_co2e_tonnes,
            "Scope 3 (tonnes)": inv.scope3.total_co2e_tonnes,
            "Total Location-based (tonnes)": inv.total_location_co2e_tonnes,
            "Total Market-based (tonnes)": inv.total_market_co2e_tonnes,
        })
    return pd.DataFrame(rows)


def targets_table(
    inventory: InventoryResult,
    base_year_total: float,
    target_year: int,
    target_reduction_pct: float,
    scope2_method: Scope2Method = Scope2Method.LOCATION_BASED,
) -> pd.DataFrame:
    """Table 5: Progress toward reduction targets.

    A target states which Scope 2 method it uses, and the base year total must use the same one (D-009).
    """
    target_total = base_year_total * (1 - target_reduction_pct / 100)
    current_total = inventory.total_co2e_kg_for(scope2_method) / 1000.0
    reduction_achieved = (1 - current_total / base_year_total) * 100 if base_year_total > 0 else 0

    return pd.DataFrame([
        {"Metric": "Scope 2 method", "Value": scope2_method.value.replace("_", "-")},
        {"Metric": "Base Year Total (tonnes)", "Value": round(base_year_total, 2)},
        {"Metric": f"Target ({target_reduction_pct}% reduction)", "Value": round(target_total, 2)},
        {"Metric": "Current Year Total (tonnes)", "Value": round(current_total, 2)},
        {"Metric": "Reduction Achieved (%)", "Value": round(reduction_achieved, 1)},
        {"Metric": "Target Year", "Value": target_year},
        {"Metric": "On Track", "Value": "Yes" if reduction_achieved >= target_reduction_pct else "No"},
    ])
