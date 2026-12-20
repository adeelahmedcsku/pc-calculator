"""Scope 2 is reported both ways and never added: one total per method (DECISIONS.md D-009)."""

import math

import pytest

from ghg_calculator.models.activity import ActivityRecord
from ghg_calculator.models.enums import GasType, Scope, Scope2Method
from ghg_calculator.models.report import ReportConfig
from ghg_calculator.models.results import EmissionResult, GasBreakdown, InventoryResult
from ghg_calculator.reporting import charts, tables
from ghg_calculator.reporting.formats.ghg_protocol import format_ghg_protocol
from ghg_calculator.reporting.generator import ReportGenerator

# The guide's office: 40,000 kWh in Germany (glossary entry "Location-based / market-based")
KWH = 40_000
LOCATION_KG = KWH * 0.334117  # Ember 2025 grid average
MARKET_KG = KWH * 0.70147  # AIB residual mix 2025, no certificates


def _co2(kg: float) -> list[GasBreakdown]:
    return [GasBreakdown(gas=GasType.CO2, mass_kg=kg, co2e_kg=kg, gwp_used=1.0)]


def _office(method: Scope2Method, kg: float, quantity: float = KWH, unit: str = "kWh") -> EmissionResult:
    return EmissionResult(activity_id="office", activity_name="Office electricity", scope=Scope.SCOPE_2,
                          scope2_method=method, total_co2e_kg=kg, gas_breakdown=_co2(kg),
                          activity_quantity=quantity, activity_unit=unit)


@pytest.fixture
def inventory() -> InventoryResult:
    inv = InventoryResult(name="Office", year=2025)
    inv.add_result(EmissionResult(activity_id="gas", scope=Scope.SCOPE_1, total_co2e_kg=10_000,
                                  gas_breakdown=_co2(10_000)))
    inv.add_result(_office(Scope2Method.LOCATION_BASED, LOCATION_KG))
    inv.add_result(_office(Scope2Method.MARKET_BASED, MARKET_KG))
    inv.add_result(EmissionResult(activity_id="flour", scope=Scope.SCOPE_3, total_co2e_kg=50_000,
                                  gas_breakdown=_co2(50_000)))
    return inv


class TestTwoTotals:
    def test_each_total_uses_one_scope2_figure(self, inventory):
        assert inventory.total_location_co2e_kg == pytest.approx(10_000 + LOCATION_KG + 50_000)
        assert inventory.total_market_co2e_kg == pytest.approx(10_000 + MARKET_KG + 50_000)
        assert inventory.total_market_co2e_tonnes == pytest.approx(inventory.total_market_co2e_kg / 1000)

    def test_existing_total_stays_location_based(self, inventory):
        assert inventory.total_co2e_kg == inventory.total_location_co2e_kg
        assert inventory.total_co2e_tonnes == inventory.total_location_co2e_tonnes

    def test_total_for_method(self, inventory):
        assert inventory.total_co2e_kg_for(Scope2Method.MARKET_BASED) == inventory.total_market_co2e_kg
        assert inventory.total_co2e_kg_for(Scope2Method.LOCATION_BASED) == inventory.total_location_co2e_kg

    def test_results_for_total(self, inventory):
        location = inventory.results_for_total()
        market = inventory.results_for_total(Scope2Method.MARKET_BASED)
        assert sum(r.total_co2e_kg for r in location) == pytest.approx(inventory.total_location_co2e_kg)
        assert sum(r.total_co2e_kg for r in market) == pytest.approx(inventory.total_market_co2e_kg)
        assert len(inventory.all_results) == 4  # both Scope 2 lines are still listed


class TestCoverageNote:
    def test_same_electricity_in_both(self, inventory):
        assert inventory.scope2_coverage_note is None

    def test_same_energy_in_another_unit(self):
        inv = InventoryResult()
        inv.add_result(_office(Scope2Method.LOCATION_BASED, LOCATION_KG))
        inv.add_result(_office(Scope2Method.MARKET_BASED, MARKET_KG, quantity=40, unit="MWh"))
        assert inv.scope2_coverage_note is None

    def test_market_based_line_missing(self):
        inv = InventoryResult()
        inv.add_result(_office(Scope2Method.LOCATION_BASED, LOCATION_KG))
        note = inv.scope2_coverage_note
        assert "covers 40,000 kWh" in note
        assert "market-based Scope 2 covers nothing" in note

    def test_part_covered(self):
        # Guarantees of Origin for 30,000 kWh only: the market-based lines leave 10,000 kWh out
        inv = InventoryResult()
        inv.add_result(_office(Scope2Method.LOCATION_BASED, LOCATION_KG))
        inv.add_result(_office(Scope2Method.MARKET_BASED, 0.0, quantity=30_000))
        assert "market-based Scope 2 covers 30,000 kWh" in inv.scope2_coverage_note

    def test_lines_without_quantity_are_counted(self):
        inv = InventoryResult()
        inv.add_result(EmissionResult(scope=Scope.SCOPE_2, scope2_method=Scope2Method.LOCATION_BASED,
                                      total_co2e_kg=2000))
        inv.add_result(EmissionResult(scope=Scope.SCOPE_2, scope2_method=Scope2Method.MARKET_BASED,
                                      total_co2e_kg=1800))
        assert inv.scope2_coverage_note is None
        inv.add_result(EmissionResult(scope=Scope.SCOPE_2, scope2_method=Scope2Method.LOCATION_BASED,
                                      total_co2e_kg=100))
        assert "2 lines without a quantity" in inv.scope2_coverage_note
        assert "covers 1 line without a quantity" in inv.scope2_coverage_note

    def test_no_scope2(self):
        inv = InventoryResult()
        inv.add_result(EmissionResult(scope=Scope.SCOPE_1, total_co2e_kg=1))
        assert inv.scope2_coverage_note is None
        assert inv.total_market_co2e_kg == inv.total_location_co2e_kg

    def test_calculator_makes_both_lines(self):
        """The built-in electricity calculator gives one record both lines, so they cover the same kWh."""
        from ghg_calculator.engine.calculator import GHGCalculator

        record = ActivityRecord(id="office", scope="scope_2", quantity=KWH, unit="kWh", grid_subregion="CAMX")
        inv = GHGCalculator().calculate_inventory([record])
        assert inv.scope2_location.results and inv.scope2_market.results
        assert inv.scope2_coverage_note is None


class TestTables:
    def test_summary_has_both_totals(self, inventory):
        df = tables.scope_summary_table(inventory).set_index("Scope")
        assert df.loc["TOTAL (Location-based)", "CO2e (tonnes)"] == pytest.approx(inventory.total_location_co2e_tonnes)
        assert df.loc["TOTAL (Market-based)", "CO2e (tonnes)"] == pytest.approx(inventory.total_market_co2e_tonnes)

    def test_summary_shares_against_own_total(self, inventory):
        df = tables.scope_summary_table(inventory).set_index("Scope")
        market_row = df.loc["Scope 2 - Indirect (Market-based)"]
        assert market_row["% of market-based total"] == round(MARKET_KG / inventory.total_market_co2e_kg * 100, 1)
        assert math.isnan(market_row["% of location-based total"])
        assert math.isnan(df.loc["Scope 2 - Indirect (Location-based)", "% of market-based total"])
        scopes = df.iloc[:4]  # Scope 1, both Scope 2 rows, Scope 3; NaN is skipped by sum()
        assert scopes["% of location-based total"].sum() == pytest.approx(100, abs=0.2)
        assert scopes["% of market-based total"].sum() == pytest.approx(100, abs=0.2)

    def test_gas_table_counts_electricity_once(self, inventory):
        df = tables.gas_breakdown_table(inventory)
        assert df["CO2e (kg)"].sum() == pytest.approx(inventory.total_location_co2e_kg, rel=1e-6)

    def test_trend_table_has_both_totals(self, inventory):
        row = tables.multi_year_trend_table([inventory]).iloc[0]
        assert row["Total Location-based (tonnes)"] == pytest.approx(inventory.total_location_co2e_tonnes)
        assert row["Total Market-based (tonnes)"] == pytest.approx(inventory.total_market_co2e_tonnes)

    def test_targets_table_uses_the_chosen_method(self, inventory):
        df = tables.targets_table(inventory, base_year_total=100, target_year=2030, target_reduction_pct=42,
                                  scope2_method=Scope2Method.MARKET_BASED).set_index("Metric")
        assert df.loc["Scope 2 method", "Value"] == "market-based"
        assert df.loc["Current Year Total (tonnes)", "Value"] == round(inventory.total_market_co2e_tonnes, 2)


class TestOutputs:
    def test_ghg_protocol_format(self, inventory):
        out = format_ghg_protocol(inventory)
        assert out["total_tco2e_location"] == round(inventory.total_location_co2e_tonnes, 2)
        assert out["total_tco2e_market"] == round(inventory.total_market_co2e_tonnes, 2)
        assert out["scope_2"]["coverage_note"] is None

    def test_map_counts_electricity_once(self, inventory):
        office = ActivityRecord(id="office", name="Office electricity", scope="scope_2", quantity=KWH, unit="kWh",
                                country="DE")
        fig = charts.emissions_map([office], inventory)
        assert list(fig.data[0].text) == [f"{LOCATION_KG / 1000:,.0f}"]  # 13 t, not 13 + 28

    def test_html_report_shows_both_totals(self, inventory, tmp_path):
        html = ReportGenerator().generate(inventory, ReportConfig(title="Office"), tmp_path / "r.html").read_text(encoding="utf-8")
        assert "Total, location-based" in html
        assert "Total, market-based" in html
        assert "TOTAL (Market-based)" in html
        assert "never added" in html
        assert 'class="cards-note warning"' not in html

    def test_html_report_warns_when_coverage_differs(self, tmp_path):
        inv = InventoryResult()
        inv.add_result(_office(Scope2Method.LOCATION_BASED, LOCATION_KG))
        html = ReportGenerator().generate(inv, ReportConfig(title="Office"), tmp_path / "r.html").read_text(encoding="utf-8")
        assert 'class="cards-note warning"' in html
        assert "market-based Scope 2 covers nothing" in html
