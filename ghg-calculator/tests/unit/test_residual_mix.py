"""The residual mix is the default market-based Scope 2 factor in Europe (DECISIONS.md D-010)."""

import json
import sqlite3
from datetime import date

import pytest

from ghg_calculator.engine.calculator import GHGCalculator
from ghg_calculator.engine.library_calc import FactorPolicy
from ghg_calculator.factors.library import library_path
from ghg_calculator.factors.residual_mix import DATA_FILE, ResidualMix, ResidualMixTable
from ghg_calculator.models.activity import ActivityRecord

KWH = 40_000
ACTIVITY = "Residual mix (market-based, no certificates)"


def _mix(country: str, year: int, value: float, name: str) -> ResidualMix:
    return ResidualMix(id=f"aib_{year}:{country}", source=f"aib_{year}", country=country, country_name=name,
                       year=year, kg_co2_per_kwh=value, source_place=f'x.xlsx, sheet "CO2", row {year - 2000}')


@pytest.fixture
def table() -> ResidualMixTable:
    # Germany in every year; the Netherlands without 2025, as in AIB's 2025 results ("NA")
    return ResidualMixTable([
        _mix("DE", 2023, 0.72, "Germany"), _mix("DE", 2024, 0.725, "Germany"), _mix("DE", 2025, 0.70147, "Germany"),
        _mix("NL", 2023, 0.40, "Netherlands"), _mix("NL", 2024, 0.38, "Netherlands"),
    ])


class TestTable:
    def test_reporting_year(self, table):
        mix, note = table.find("DE", 2024)
        assert (mix.year, mix.kg_co2_per_kwh, note) == (2024, 0.725, None)

    def test_no_year_takes_the_latest(self, table):
        mix, note = table.find("de")
        assert mix.year == 2025
        assert "latest" in note

    def test_year_not_out_yet(self, table):
        mix, note = table.find("DE", 2026)
        assert mix.year == 2025
        assert "not out yet" in note

    def test_year_before_the_data(self, table):
        mix, note = table.find("DE", 2020)
        assert mix.year == 2023
        assert "start in 2023" in note

    def test_published_year_without_a_value_has_none(self, table):
        mix, note = table.find("NL", 2025)
        assert mix is None
        assert "no residual mix for Netherlands" in note
        assert table.find("NL", 2026)[0] is None  # no older year stands in

    def test_unknown_country(self, table):
        assert table.find("US", 2025) == (None, None)
        assert table.find(None, 2025) == (None, None)

    def test_other_codes(self):
        t = ResidualMixTable([_mix("GB", 2025, 0.28, "United Kingdom"), _mix("GR", 2025, 0.5, "Greece")])
        assert t.find("UK", 2025)[0].country == "GB"
        assert t.find("EL", 2025)[0].country == "GR"

    def test_missing_file_gives_an_empty_table(self, tmp_path):
        t = ResidualMixTable.load(tmp_path / "none.json")
        assert len(t) == 0
        assert t.find("DE", 2025) == (None, None)


class TestShippedTable:
    def test_loads(self):
        t = ResidualMixTable.load()
        assert len(t) >= 120
        assert {"DE", "FR", "PL", "GB", "IT", "ES"} <= set(t.countries)
        assert {2022, 2023, 2024, 2025} <= set(t.years)

    def test_the_guides_value_with_its_row(self):
        mix, note = ResidualMixTable.load().find("DE", 2025)
        assert note is None
        assert mix.kg_co2_per_kwh == 0.70147
        assert mix.gas_basis == "CO2 only"
        assert mix.id.startswith("aib_european_residual_mix_2025:")
        assert mix.source_place.endswith('sheet "CO2", row 9')

    def test_countries_without_a_residual_mix(self):
        t = ResidualMixTable.load()
        assert "AT" not in t.countries and "CH" not in t.countries  # full disclosure
        assert t.find("NL", 2025)[0] is None  # "NA" in AIB's 2025 results
        assert t.find("NL", 2024)[0] is not None

    @pytest.mark.skipif(not library_path().exists(), reason="no factor library on this machine")
    def test_same_values_as_the_library(self):
        """The table is made from the library; a new AIB year or a parser fix needs the script to run again."""
        raw = json.loads(DATA_FILE.read_text(encoding="utf-8"))
        db = sqlite3.connect(f"file:{library_path()}?mode=ro", uri=True)
        rows = dict(db.execute(
            "SELECT id, kg_per_unit FROM factor_list WHERE source LIKE 'aib_european_residual_mix_%' AND activity = ?",
            (ACTIVITY,)).fetchall())
        db.close()
        assert {f["id"]: f["kg_co2_per_kwh"] for f in raw["factors"]} == rows, (
            "Run: uv run python scripts/build_residual_mix_defaults.py")


@pytest.fixture(scope="module")
def calc() -> GHGCalculator:
    return GHGCalculator()


class TestCalculator:
    @staticmethod
    def _lines(calc, inventory_year=2025, **record):
        inv = calc.calculate_inventory([ActivityRecord(scope="scope_2", quantity=KWH, unit="kWh", **record)],
                                       year=inventory_year)
        return inv.scope2_location.results[0], inv.scope2_market.results[0], inv

    def test_germany_uses_the_residual_mix(self, calc):
        location, market, inv = self._lines(calc, country="DE")
        assert location.factor_id == "ember_de"
        assert market.factor_id.startswith("aib_european_residual_mix_2025:")
        assert market.total_co2e_kg == pytest.approx(KWH * 0.70147)
        assert market.gas_basis == "CO2 only"
        assert any("CO2-only" in w for w in market.warnings)
        assert 'sheet "CO2", row 9' in market.factor_place
        assert inv.scope2_coverage_note is None  # one record, both lines

    def test_inventory_year_picks_the_mix(self, calc):
        _, market, _ = self._lines(calc, inventory_year=2023, country="DE")
        assert market.factor_year == 2023

    def test_record_year_comes_first(self, calc):
        _, market, _ = self._lines(calc, inventory_year=2025, country="DE", year=2024)
        assert market.factor_year == 2024

    def test_end_date_gives_the_year(self, calc):
        _, market, _ = self._lines(calc, inventory_year=None, country="DE", end_date=date(2022, 12, 31))
        assert market.factor_year == 2022

    def test_no_residual_mix_keeps_the_grid_average(self, calc):
        location, market, _ = self._lines(calc, grid_subregion="CAMX")
        assert market.factor_id == location.factor_id
        assert any("no residual mix for CAMX" in n for n in market.notes)

    def test_full_disclosure_country(self, calc):
        location, market, _ = self._lines(calc, country="AT")
        assert market.factor_id == location.factor_id == "ember_at"
        assert any("full disclosure" in n for n in market.notes)

    def test_published_year_without_a_mix(self, calc):
        location, market, _ = self._lines(calc, country="NL")
        assert market.factor_id == location.factor_id
        assert any("no residual mix for Netherlands" in n for n in market.notes)

    def test_factor_source_comes_first(self, calc):
        _, market, _ = self._lines(calc, country="DE", factor_source="ember")
        assert market.factor_id == "ember_de"

    def test_policy_that_blocks_co2_only_factors(self):
        location, market, _ = self._lines(GHGCalculator(policy=FactorPolicy(co2_only="block")), country="DE")
        assert market.factor_id == location.factor_id == "ember_de"
        assert any("blocks CO2-only" in n for n in market.notes)

    def test_uk_code(self, calc):
        location, market, _ = self._lines(calc, country="UK")
        assert location.factor_id == "ember_gb"
        assert market.factor_id.startswith("aib_european_residual_mix_2025:")

    def test_us_average_stand_in_is_flagged(self, calc):
        location, market, _ = self._lines(calc, country="MT")  # no built-in grid average for Malta
        assert any("US national average stands in" in w for w in location.warnings)
        assert market.factor_id.startswith("aib_european_residual_mix_2025:")
