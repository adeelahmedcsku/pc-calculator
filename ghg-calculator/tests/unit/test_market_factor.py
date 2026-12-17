"""One electricity record carries its own market-based data next to the grid average (DECISIONS.md D-011)."""

import pytest
from pydantic import ValidationError

from ghg_calculator.engine.calculator import GHGCalculator
from ghg_calculator.engine.library_calc import FactorBlocked, FactorPolicy
from ghg_calculator.factors.library import library_path
from ghg_calculator.models.activity import ActivityRecord
from ghg_calculator.models.enums import Scope2Method

KWH = 40_000
RESIDUAL_DE_2025 = 0.70147
EMBER_LIBRARY_DE_2025 = "ember_yearly_electricity:65a407c6a5be22bb"
AIB_LIBRARY_DE_2025 = "aib_european_residual_mix_2025:f8e184cb8810a195"


@pytest.fixture(scope="module")
def calc() -> GHGCalculator:
    return GHGCalculator()


def _inventory(calc, **fields):
    record = {"scope": "scope_2", "quantity": KWH, "unit": "kWh", "country": "DE", "name": "Office", **fields}
    return calc.calculate_inventory([ActivityRecord(**record)], year=2025)


class TestRecord:
    def test_market_fields_need_market_factor(self):
        with pytest.raises(ValidationError, match="need market_factor"):
            ActivityRecord(scope="scope_2", quantity=KWH, unit="kWh", market_quantity=10)

    def test_only_for_scope_2(self):
        with pytest.raises(ValidationError, match="Scope 2"):
            ActivityRecord(scope="scope_1", quantity=KWH, unit="kWh", market_factor=0)

    def test_cannot_cover_more_than_the_quantity(self):
        with pytest.raises(ValidationError, match="more than quantity"):
            ActivityRecord(scope="scope_2", quantity=KWH, unit="kWh", market_factor=0, market_quantity=KWH + 1)

    def test_not_negative(self):
        with pytest.raises(ValidationError):
            ActivityRecord(scope="scope_2", quantity=KWH, unit="kWh", market_factor=-0.1)

    def test_market_factor_given_once(self):
        with pytest.raises(ValidationError, match="give it once"):
            ActivityRecord(scope="scope_2", quantity=KWH, unit="kWh", custom_factor=0.1, scope2_method="market_based",
                           market_factor=0)


class TestBuiltInGrid:
    def test_guarantees_of_origin_for_all(self, calc):
        inv = _inventory(calc, market_factor=0, market_instrument="Guarantees of Origin, Norwegian hydro")
        (location,), (market,) = inv.scope2_location.results, inv.scope2_market.results
        assert location.factor_id == "ember_de"  # the grid average stays
        assert market.total_co2e_kg == 0
        assert "Guarantees of Origin, Norwegian hydro" in market.notes[0]
        assert inv.scope2_coverage_note is None

    def test_part_covered_rest_gets_the_residual_mix(self, calc):
        inv = _inventory(calc, market_factor=0, market_quantity=30_000, market_instrument="Guarantees of Origin")
        certificates, rest = inv.scope2_market.results
        assert (certificates.activity_quantity, certificates.total_co2e_kg) == (30_000, 0)
        assert rest.activity_quantity == pytest.approx(10_000)
        assert rest.factor_id == AIB_LIBRARY_DE_2025
        assert rest.total_co2e_kg == pytest.approx(10_000 * RESIDUAL_DE_2025)
        assert rest.notes[0] == "For the 10,000 kWh the market factor does not cover."
        assert inv.total_market_co2e_kg == pytest.approx(10_000 * RESIDUAL_DE_2025)
        assert inv.scope2_coverage_note is None  # 30,000 + 10,000 = 40,000 kWh on both sides

    def test_supplier_rate_co2_only_in_mwh(self, calc):
        inv = _inventory(calc, quantity=40, unit="MWh", market_factor=0.4, market_gas_basis="CO2 only",
                         market_instrument="Supplier rate 2025")
        (market,) = inv.scope2_market.results
        assert market.total_co2e_kg == pytest.approx(KWH * 0.4)
        assert market.gas_basis == "CO2 only"
        assert any("CO2-only" in w for w in market.warnings)
        assert [g.gas.value for g in market.gas_breakdown] == ["co2"]

    def test_part_in_mwh(self, calc):
        inv = _inventory(calc, quantity=40, unit="MWh", market_factor=0, market_quantity=30)
        certificates, rest = inv.scope2_market.results
        assert certificates.activity_quantity == pytest.approx(30)
        assert rest.activity_quantity == pytest.approx(10)
        assert rest.total_co2e_kg == pytest.approx(10_000 * RESIDUAL_DE_2025)

    def test_rest_without_residual_mix_gets_the_grid_average(self, calc):
        inv = _inventory(calc, country=None, grid_subregion="CAMX", market_factor=0, market_quantity=10_000)
        (location,) = inv.scope2_location.results
        certificates, rest = inv.scope2_market.results
        assert rest.factor_id == location.factor_id == "egrid_camx"
        assert rest.total_co2e_kg == pytest.approx(location.total_co2e_kg * 0.75)
        assert sum(g.co2e_kg for g in rest.gas_breakdown) == pytest.approx(rest.total_co2e_kg)
        assert any("grid average stands in" in n for n in rest.notes)

    def test_custom_factor_is_the_location_based_one(self, calc):
        inv = _inventory(calc, custom_factor=0.3, market_factor=0.1)
        (location,), (market,) = inv.scope2_location.results, inv.scope2_market.results
        assert location.scope2_method == Scope2Method.LOCATION_BASED
        assert location.total_co2e_kg == pytest.approx(KWH * 0.3)
        assert market.total_co2e_kg == pytest.approx(KWH * 0.1)

    def test_custom_factor_alone_is_unchanged(self, calc):
        inv = _inventory(calc, custom_factor=0.3)
        assert len(inv.scope2_location.results) == 1
        assert inv.scope2_market.results == []

    def test_policy_blocks_a_co2_only_market_factor(self):
        calc = GHGCalculator(policy=FactorPolicy(co2_only="block"))
        with pytest.raises(FactorBlocked):
            _inventory(calc, market_factor=0.4, market_gas_basis="CO2 only")
        inv = _inventory(calc, market_factor=0, market_gas_basis="CO2 only")  # zero has no gas to leave out
        assert inv.total_market_co2e_kg == 0


@pytest.mark.skipif(not library_path().exists(), reason="no factor library on this machine")
class TestLibraryGrid:
    def test_library_grid_factor_with_market_factor(self, calc):
        inv = _inventory(calc, factor_id=EMBER_LIBRARY_DE_2025, market_factor=0, market_quantity=10_000)
        (location,) = inv.scope2_location.results
        certificates, rest = inv.scope2_market.results
        assert location.factor_id == EMBER_LIBRARY_DE_2025
        assert location.total_co2e_kg == pytest.approx(KWH * 0.334117)
        assert certificates.total_co2e_kg == 0
        assert rest.factor_id == AIB_LIBRARY_DE_2025
        assert inv.total_market_co2e_kg == pytest.approx(30_000 * RESIDUAL_DE_2025)
        assert inv.scope2_coverage_note is None

    def test_country_comes_from_the_grid_factor(self, calc):
        inv = _inventory(calc, country=None, factor_id=EMBER_LIBRARY_DE_2025, market_factor=0, market_quantity=10_000)
        assert inv.scope2_market.results[1].factor_id == AIB_LIBRARY_DE_2025  # Ember's "Germany"

    def test_market_based_library_factor_is_refused(self, calc):
        with pytest.raises(ValueError, match="must be the location-based"):
            _inventory(calc, factor_id=AIB_LIBRARY_DE_2025, market_factor=0)

    def test_library_record_without_market_factor_is_unchanged(self, calc):
        inv = _inventory(calc, factor_id=EMBER_LIBRARY_DE_2025)
        assert len(inv.scope2_location.results) == 1
        assert inv.scope2_market.results == []
