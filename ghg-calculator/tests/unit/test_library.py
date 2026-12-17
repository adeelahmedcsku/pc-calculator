"""Factor library: build from an explorer payload, read, calculate, export (DECISIONS.md D-001 to D-005, D-008)."""

import csv
import json

import pytest
from typer.testing import CliRunner

from ghg_calculator.cli.app import app
from ghg_calculator.engine.calculator import GHGCalculator
from ghg_calculator.engine.library_calc import FactorBlocked, FactorPolicy
from ghg_calculator.factors.library import FactorLibrary, LibraryNotFoundError, place_text
from ghg_calculator.factors.library_build import build, split_gases
from ghg_calculator.factors.library_export import COLUMNS, export_csv
from ghg_calculator.factors.library_units import UnitMismatch, parse_unit, to_factor_units
from ghg_calculator.models.activity import ActivityRecord
from ghg_calculator.models.enums import GWPAssessment, ReportingLine

REMOVAL_TEXT = "Report removals separately from emissions and never subtract them from your total (GHG Protocol)."


def _payload() -> dict:
    """A small explorer payload: one row per case the library must handle."""
    d = {
        "src": ["exio", "aib", "nz", "egrid", "open_ceda_2025", "desnz"],
        "nace": ["23", "35", "02", "–"],
        "category": ["Products", "Residual mix", "Forest", "Plants", "Cement", "Fuels"],
        "activity": ["Cement products", "Residual mix", "Native forest removals", "Odd plant", "Cement (327310)",
                     "Diesel"],
        "region": ["Germany", "United Kingdom", "New Zealand", "United States (FL)"],
        "unit": ["EUR (basic price)", "kWh", "ha", "USD (producer price)", "litres"],
        "scope": ["3", "2 (market-based)", "1", "2", ""],
        "method": ["Spend-based", "Grid intensity", "Activity-based"],
        "topic": ["Materials & products", "Electricity", "Food & agriculture", "Fuels (combustion)"],
    }
    ds = [
        [["CO2, supply chain (kg CO2/EUR, unweighted)", 0], ["CH4, supply chain (kg CH4/EUR, unweighted)", 0],
         ["N2O, supply chain (kg N2O/EUR, unweighted)", 0], ["GWP basis of the total", 1]],
        [["Gases", 1]],
        [["Negative value", 1], ["Reporting", 1]],
        [["Use with care", 1]],
        [["Note", 1]],
    ]
    dd = ["AR5 (CH4 28, N2O 265)", "CO2 only", "Carbon taken up by forest.", REMOVAL_TEXT, "Too high for a plant.",
          "a second listing"]
    rows = [
        # src, nace, category, activity, region, year, unit, value, scope, method, detail, topic
        [0, 0, 0, 0, 0, 2022, 0, 1.545, 0, 0, json.dumps([0, 1.0, 0.01, 0.001, 0]), 0],
        [1, 1, 1, 1, 1, 2024, 1, 0.4, 1, 1, json.dumps([1, 1]), 1],
        [2, 2, 2, 2, 2, 2023, 2, -2.0, 2, 2, json.dumps([2, 2, 3]), 2],
        [3, 1, 3, 3, 3, 2018, 1, 5.0, 3, 1, json.dumps([3, 4]), 1],
        [4, 0, 4, 4, 0, 2023, 3, 2.0, 0, 0, 0, 0],
        [0, 0, 0, 0, 0, 2022, 0, 1.6, 0, 0, json.dumps([4, 5]), 0],  # same identity as row 0, other detail
        [5, 3, 5, 5, 1, 2025, 4, 2.5, 4, 2, 0, 3],
    ]
    variants = {"open_ceda_2025": {
        "base_year": 2023, "years": [2021, 2022, 2023], "fx_years": [2021, 2022, 2023],
        "pi": {"327310": [80.0, 90.0, 100.0]},
        "fx": {"Euro": [0.85, 0.95, 0.92], "1000 Yen": [0.11, 0.13, 0.14]},
        "ranges": [[4, 5]], "act": [[4, "327310"]], "rows": 2}}
    sources = [{"id": k, "name": k.upper(), "publisher": "P", "license": "CC BY 4.0", "factors": 1}
               for k in d["src"]]
    nace = [{"code": "C", "title": "manufacturing", "divisions": [{"code": "23", "title": "other minerals"}]},
            {"code": "D", "title": "energy", "divisions": [{"code": "35", "title": "electricity, gas"}]},
            {"code": "A", "title": "agriculture", "divisions": [{"code": "02", "title": "forestry"}]}]
    return {"dicts": d, "rows": rows, "ds": ds, "dd": dd, "sources": sources, "nace": nace, "variants": variants}


@pytest.fixture(scope="module")
def lib_path(tmp_path_factory):
    path = tmp_path_factory.mktemp("lib") / "factors.sqlite"
    build(_payload(), path, source_gas_basis={"open_ceda_2025": ("CO2e", "kg CO2e/USD"), "desnz": ("CO2e", "")},
          report_kinds={REMOVAL_TEXT: "removal"}, region_codes={"DE": "Germany", "GB": "United Kingdom"},
          nace21={"nodes": [("C", "section", "Manufacturing", None), ("23", "division", "Other minerals", "C")],
                  "map": {"23": [("23", "1:1", 9)]},
                  "rev2_nodes": [("C", "section", "Manufacturing", None), ("23", "division", "Other minerals", "C"),
                                 ("D", "section", "Electricity", None), ("35", "division", "Electricity", "D")],
                  "titles": [("C", "en", "MANUFACTURING"), ("C", "de", "VERARBEITENDES GEWERBE"),
                             ("23", "en", "Other minerals"), ("23", "de", "Glas, Keramik, Steine und Erden")],
                  "notes": [("23", "", "This division includes glass and cement.", "", "Excludes nothing.")],
                  "correspondence": [(2, "23", "Other minerals", "23", "Other minerals", None, 1, "23 to 23", "24:24")]},
          log=lambda m: None)
    return path


@pytest.fixture(scope="module")
def lib(lib_path):
    return FactorLibrary(lib_path)


def _id(lib, source, **kw):
    hits = lib.search(source=source, **kw)
    assert hits, f"no factor for {source}"
    return hits[0].id


class TestBuild:
    def test_counts(self, lib):
        st = lib.stats()
        assert st["published"] == 7
        assert st["price_year_conversions"] == 2  # 2021 and 2022; 2023 is the published year
        assert st["total"] == 9

    def test_ids_are_stable_and_unique(self, lib_path, tmp_path):
        again = tmp_path / "again.sqlite"
        build(_payload(), again, log=lambda m: None)
        a = [r.id for r in FactorLibrary(lib_path).search(limit=100)]
        b = [r.id for r in FactorLibrary(again).search(limit=100)]
        assert sorted(a) == sorted(b)
        assert len(set(a)) == len(a) == 7

    def test_gas_split_and_basis(self, lib):
        f = lib.get(_id(lib, "exio", year=2022, query="cement", limit=1))
        assert f.gas_basis == "CO2e"
        assert f.nace == "23" and f.nace_rev2 == "23" and f.nace_section == "C"
        exio = [h for h in lib.search(source="exio", limit=5) if h.gases]
        assert exio and exio[0].gases["fit"] == "AR5"

    def test_split_gases_rejects_unexplained_total(self):
        detail = {"CO2 (kg/kWh)": 1.0, "CH4 (kg/kWh)": 0.01}
        assert split_gases(detail, 1.28)["fit"] == "AR5"
        assert split_gases(detail, 2.0) is None  # the parts do not explain the total

    def test_row_nace21_from_the_page_wins(self, tmp_path):
        # pages built since 2026-12-08 carry each row's NACE Rev. 2.1 division; the library must use it
        payload = _payload()
        payload["dicts"]["nace21"] = ["33", "35", "02", "–"]
        for r in payload["rows"]:
            r.append(r[1])  # same index layout as dicts["nace"], but "23" becomes "33"
        path = tmp_path / "p.sqlite"
        build(payload, path, nace21={"nodes": [], "map": {"23": [("23", "same", 9)]}}, log=lambda m: None)
        lib = FactorLibrary(path)
        assert {h.nace for h in lib.search(source="exio")} == {"33"}
        assert {h.nace_rev2 for h in lib.search(source="exio")} == {"23"}
        assert lib.search(source="desnz")[0].nace is None  # "–" stays not mapped

    def test_negative_and_care(self, lib):
        nz = lib.get(_id(lib, "nz"))
        assert nz.negative == "removal" and nz.reporting_note == REMOVAL_TEXT
        eg = lib.get(_id(lib, "egrid"))
        assert eg.use_with_care == "Too high for a plant."


class TestSearch:
    def test_region_code_and_type_prefix(self, lib):
        hits = lib.search(region="DE", type="spend")
        assert {h.source for h in hits} == {"exio", "open_ceda_2025"}

    def test_price_year(self, lib):
        hits = lib.search(source="open_ceda", year=2021)
        assert len(hits) == 1
        f = hits[0]
        assert f.id.endswith("@2021") and f.based_on
        assert f.value == pytest.approx(2.0 * 100 / 80)

    def test_nace_section(self, lib):
        assert {h.source for h in lib.search(nace="C")} == {"exio", "open_ceda_2025"}  # Rev. 2.1
        assert {h.source for h in lib.search(nace_rev2="D")} == {"aib", "egrid"}  # Rev. 2
        assert lib.search(nace="C23")

    def test_official_nace_heading(self, lib):
        h = lib.nace_heading("C23")
        assert h["level"] == "division" and h["parent"] == "C"
        assert h["titles"]["de"] == "Glas, Keramik, Steine und Erden"
        assert h["notes"]["includes"].startswith("This division includes")
        assert h["correspondence"][0]["rev2_code"] == "23"
        assert h["factors"] == 3
        assert lib.nace_heading("C")["children"] == [{"code": "23", "title": "Other minerals"}]

    def test_missing_library(self, tmp_path):
        with pytest.raises(LibraryNotFoundError):
            FactorLibrary(tmp_path / "none.sqlite")


class TestCalculate:
    def test_reweighting_follows_gwp_set(self, lib):
        fid = next(h.id for h in lib.search(source="exio") if h.gases)
        act = ActivityRecord(scope="scope_3", scope3_category=1, quantity=1000, unit="EUR", factor_id=fid)
        r5 = GHGCalculator(library=lib).calculate_single(act)[0]
        r6 = GHGCalculator(library=lib, gwp_assessment=GWPAssessment.AR6).calculate_single(act)[0]
        assert r5.total_co2e_kg == pytest.approx(1545.0)
        assert r6.total_co2e_kg == pytest.approx(1000 * (1.0 + 0.01 * 27.9 + 0.001 * 273))
        assert {g.gas.value for g in r6.gas_breakdown} == {"co2", "ch4", "n2o"}

    def test_open_ceda_currency(self, lib):
        fid = lib.search(source="open_ceda", year=2021)[0].id
        act = ActivityRecord(scope="scope_3", scope3_category=1, quantity=850, unit="EUR", factor_id=fid)
        r = GHGCalculator(library=lib).calculate_single(act)[0]
        assert r.total_co2e_kg == pytest.approx(1000 * 2.5)  # 850 EUR = 1,000 USD at 0.85
        assert any("0.85 EUR per USD" in n for n in r.notes)

    def test_other_currency_without_rates_fails(self, lib):
        fid = next(h.id for h in lib.search(source="exio") if h.gases)
        act = ActivityRecord(scope="scope_3", scope3_category=1, quantity=10, unit="USD", factor_id=fid)
        with pytest.raises(ValueError, match="EUR"):
            GHGCalculator(library=lib).calculate_single(act)

    def test_co2_only_warns_or_blocks(self, lib):
        act = ActivityRecord(scope="scope_2", quantity=1, unit="MWh", factor_id=_id(lib, "aib"))
        r = GHGCalculator(library=lib).calculate_single(act)[0]
        assert r.total_co2e_kg == pytest.approx(400.0)
        assert r.gas_basis == "CO2 only" and r.warnings
        assert r.scope2_method.value == "market_based"
        with pytest.raises(FactorBlocked):
            GHGCalculator(library=lib, policy=FactorPolicy(co2_only="block")).calculate_single(act)

    def test_removal_is_never_netted(self, lib):
        calc = GHGCalculator(library=lib)
        inv = calc.calculate_inventory([
            ActivityRecord(scope="scope_1", quantity=3, unit="ha", factor_id=_id(lib, "nz")),
            ActivityRecord(scope="scope_3", scope3_category=1, quantity=100, unit="USD", custom_factor=1.0),
        ])
        assert inv.total_co2e_kg == pytest.approx(100.0)
        assert inv.removals_co2e_kg == pytest.approx(-6.0)
        assert [r.reporting_line for r in inv.separate_results] == [ReportingLine.REMOVALS]

    def test_use_with_care(self, lib):
        act = ActivityRecord(scope="scope_2", quantity=10, unit="kWh", factor_id=_id(lib, "egrid"))
        r = GHGCalculator(library=lib).calculate_single(act)[0]
        assert any("Use with care" in w for w in r.warnings)
        with pytest.raises(FactorBlocked):
            GHGCalculator(library=lib, policy=FactorPolicy(use_with_care="block")).calculate_single(act)

    def test_unit_conversion(self, lib):
        act = ActivityRecord(scope="scope_1", quantity=10, unit="gallon", factor_id=_id(lib, "desnz"))
        r = GHGCalculator(library=lib).calculate_single(act)[0]
        assert r.total_co2e_kg == pytest.approx(10 * 3.785411784 * 2.5)

    def test_unknown_factor(self, lib):
        act = ActivityRecord(scope="scope_1", quantity=1, unit="kWh", factor_id="nope:0")
        with pytest.raises(ValueError, match="Unknown factor_id"):
            GHGCalculator(library=lib).calculate_single(act)


class TestUnits:
    @pytest.mark.parametrize("label,kind,base,scale,year", [
        ("keuro (2019) HT", "currency", "EUR", 1000.0, 2019),
        ("2022 USD, purchaser price", "currency", "USD", 1.0, 2022),
        ("1,000 JPY (producer price, 2005)", "currency", "JPY", 1000.0, 2005),
        ("36 kg", "physical", "kg", 36.0, None),
        ("tonne.km", "physical", "metric_ton*km", 1.0, None),
        ("kWh (GCV)", "physical", "kWh", 1.0, None),
        ("head of livestock per year", "other", "head of livestock per year", 1.0, None),
    ])
    def test_parse(self, label, kind, base, scale, year):
        u = parse_unit(label)
        assert (u.kind, u.base, u.scale, u.price_year) == (kind, base, scale, year)

    def test_families_do_not_mix(self):
        with pytest.raises(UnitMismatch):
            to_factor_units(10, "km", parse_unit("passenger.km"))
        amount, _ = to_factor_units(10, "passenger-mile", parse_unit("passenger.km"))
        assert amount == pytest.approx(16.09344)

    def test_scaled_unit(self):
        amount, _ = to_factor_units(72, "kg", parse_unit("36 kg"))
        assert amount == pytest.approx(2.0)


class TestExport:
    def test_csv_groups(self, lib, tmp_path):
        summary = export_csv(lib, tmp_path, log=lambda m: None)
        assert summary["factors"] == 9
        spend = tmp_path / "spend_based" / "materials_and_products.csv"
        with spend.open(encoding="utf-8-sig") as fh:
            rows = list(csv.DictReader(fh))
        assert list(rows[0]) == COLUMNS
        assert sum(1 for r in rows if r["based_on"]) == 2
        assert {r["nace_rev2_1_section"] + r["nace_rev2_1_division"] for r in rows} == {"C23"}
        assert (tmp_path / "README.md").exists() and (tmp_path / "index.csv").exists()
        with (tmp_path / "nace" / "nace_rev2_1.csv").open(encoding="utf-8-sig") as fh:
            nace = list(csv.DictReader(fh))
        assert [(r["code"], r["section"], r["title_de"]) for r in nace] == [
            ("C", "C", "VERARBEITENDES GEWERBE"), ("23", "C", "Glas, Keramik, Steine und Erden")]
        assert (tmp_path / "nace" / "nace_rev2_to_rev2_1.csv").exists()


DESNZ_FILE = "data/raw/uk_desnz_ghg_conversion_factors_2025/ghg-conversion-factors-2025-flat-format.xlsx"


def _placed_payload() -> dict:
    """The test payload as pages built since 2026-12-08 write it: columns 13-15 say where each value sits (D-008)."""
    payload = _payload()
    payload["dicts"]["nace21"] = list(payload["dicts"]["nace"])
    payload["dicts"]["file"] = ["", DESNZ_FILE, "data/raw/aib/mix.zip!residual_mix.csv"]
    payload["dicts"]["table"] = ["", "Factors by Category"]
    places = {6: [1, 1, 41], 1: [2, 0, 8]}  # DESNZ diesel: sheet "Factors by Category", row 41; AIB: CSV line 8
    for i, r in enumerate(payload["rows"]):
        r.append(r[1])  # column 12: NACE Rev. 2.1 (same codes here)
        r.extend(places.get(i, [0, 0, 0]))
    return payload


@pytest.fixture(scope="module")
def placed(tmp_path_factory):
    path = tmp_path_factory.mktemp("placed") / "factors.sqlite"
    summary = build(_placed_payload(), path, file_facts={
        DESNZ_FILE: {"sha256": "ab" * 32, "bytes": 1234, "modified": "2025-06-10T09:00:00"}}, log=lambda m: None)
    return summary, FactorLibrary(path)


class TestSourcePlace:
    def test_stored_and_read(self, placed):
        summary, lib = placed
        assert summary["located"] == 2 and summary["source_files"] == 2 and summary["source_files_hashed"] == 1
        f = lib.search(source="desnz")[0]
        assert (f.source_file, f.source_table, f.source_row) == (DESNZ_FILE, "Factors by Category", 41)
        assert f.source_file_sha256 == "ab" * 32
        assert f.source_place == f'{DESNZ_FILE}, sheet "Factors by Category", row 41'
        aib = lib.get(lib.search(source="aib")[0].id)
        assert aib.source_place == "data/raw/aib/mix.zip!residual_mix.csv, line 8" and aib.source_table is None
        assert aib.source_file_sha256 is None  # no file facts given for it
        exio = lib.search(source="exio")[0]
        assert exio.source_file is None and exio.source_row is None and exio.source_place == ""

    def test_place_text(self):
        assert place_text("a/b.json", "value", 17) == "a/b.json, value, record 17"
        assert place_text("a/plants", "PLNT23", 5) == 'a/plants, sheet "PLNT23", row 5'  # a workbook without extension
        assert place_text("a/x.xml", "ILCD exchanges", None) == "a/x.xml, ILCD exchanges"
        assert place_text(None, "Sheet1", 3) == ""

    def test_calculator_cites_the_row(self, placed):
        _, lib = placed
        act = ActivityRecord(scope="scope_1", quantity=10, unit="litres", factor_id=lib.search(source="desnz")[0].id)
        r = GHGCalculator(library=lib).calculate_single(act)[0]
        assert r.factor_place == f'{DESNZ_FILE}, sheet "Factors by Category", row 41'
        assert any(n.startswith(f"Read from {DESNZ_FILE}") for n in r.notes)

    def test_csv_columns_and_file_list(self, placed, tmp_path):
        _, lib = placed
        export_csv(lib, tmp_path, log=lambda m: None)
        with (tmp_path / "activity_based" / "fuels_combustion.csv").open(encoding="utf-8-sig") as fh:
            row = next(csv.DictReader(fh))
        assert (row["source_file"], row["source_table"], row["source_row"]) == (DESNZ_FILE, "Factors by Category", "41")
        with (tmp_path / "source_files.csv").open(encoding="utf-8-sig") as fh:
            files = {r["file"]: r for r in csv.DictReader(fh)}
        assert files[DESNZ_FILE]["sha256"] == "ab" * 32 and files[DESNZ_FILE]["factors"] == "1"

    def test_view_lists_the_place(self, placed):
        _, lib = placed
        rows = lib._q("SELECT source_file, source_table, source_row FROM factor_list WHERE source = 'desnz'")
        assert [tuple(r) for r in rows] == [(DESNZ_FILE, "Factors by Category", 41)]

    def test_page_without_places(self, lib):
        # a page built before 2026-12-08 has no columns 13-15: the factors simply have no place
        f = lib.search(source="desnz")[0]
        assert f.source_file is None and f.source_place == ""


class TestCli:
    def test_library_search_and_show(self, lib_path, lib, monkeypatch):
        monkeypatch.setenv("GHG_FACTOR_LIBRARY", str(lib_path))
        runner = CliRunner()
        res = runner.invoke(app, ["library", "search", "--source", "aib", "--json"])
        assert res.exit_code == 0, res.output
        fid = json.loads(res.output)[0]["id"]
        res = runner.invoke(app, ["library", "show", fid])
        assert res.exit_code == 0 and "CO2 only" in res.output
        res = runner.invoke(app, ["calculate", "--scope", "2", "--factor-id", fid, "--quantity", "5",
                                  "--unit", "kWh", "--co2-only", "block"])
        assert res.exit_code == 1 and "blocked" in res.output
