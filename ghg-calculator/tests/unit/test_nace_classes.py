"""Links from factors to NACE Rev. 2.1 classes (DECISIONS.md D-014)."""

import sys
from pathlib import Path

import pytest

from ghg_calculator.factors.library import FactorLibrary
from ghg_calculator.factors.library_build import build
from ghg_calculator.factors.library_export import class_coverage

from .test_library import _payload

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))


@pytest.fixture(scope="module")
def linker():
    import nace_classes

    try:
        return nace_classes.ClassLinker(ROOT / "data" / "raw")
    except (FileNotFoundError, ImportError) as exc:
        pytest.skip(f"official tables not here: {exc}")


def _classes(linker, src, category, activity, division, topic=""):
    hit = linker.link(src, category, activity, division, topic)
    return " ".join(hit[0]) if hit else None


@pytest.mark.parametrize(("src", "category", "activity", "division", "topic", "expected"), [
    # codes
    ("us_supply_chain_ef_v1_4", "", "Cement Manufacturing (NAICS 327310)", "23", "", "23.51"),
    ("open_ceda_2025", "", "Ball and roller bearing manufacturing (332991)", "25", "", "28.15"),
    ("open_ceda_2025", "", "Other support activities for mining (21311A)", "09", "", "09.10 09.90"),
    ("open_ceda_2025", "", "Scrap (S00401)", "38", "", None),
    ("eu_cbam_default_values_definitive", "", "Cement clinkers (CN 2523 10 00)", "23", "", "23.51"),
    # category trees
    ("climate_trace_manufacturing", "Climate TRACE lime plants", "X Cement Co (lime plant)", "23", "", "23.52"),
    ("climate_trace", "Climate TRACE power plant emission intensity (coal, gas)", "Hydro City (coal, gas)", "35",
     "Electricity", "35.11"),
    ("climate_trace", "Climate TRACE power plant emission intensity (biomass, coal)", "Y", "35", "Electricity",
     "35.11 35.12"),
    # names, and the look-alikes that went wrong while the rules were written
    ("exiobase_3_8_2_pxp", "", "Paddy rice (EXIOBASE product)", "01", "", "01.12"),
    ("faostat_x", "", "Cereals excluding rice, farm-gate emissions intensity", "01", "", "01.11"),
    ("agribalyse_3_2_synthese", "légumes", "Eggplant, raw", "01", "", "01.13"),
    ("agribalyse_3_2_synthese", "fruits", "Grapefruit, raw", "01", "", "01.23"),
    ("agribalyse_3_2_synthese", "fruits", "Strawberry, raw", "01", "", "01.25"),
    ("agribalyse_3_2_synthese", "légumes", "Carrot, frozen, raw", "01", "", None),
    ("agribalyse_3_2_synthese", "x > charcuteries", "Morteaux sausage, boiled/cooked in water", "10", "", "10.13"),
    ("rivm_food_lca_2024", "RIVM food database > Alcoholic beverages",
     "Whisky | Ambient (long) | Still wine bottle", "11", "", "11.01"),
    ("us_fueleconomy_vehicles", "", "1991 Geo Metro (1.0 L, Manual 5-spd)", "49", "", None),
    ("cullen_chemicals_process_efs", "", "Ethylene, average production in Taiwan", "20", "", "20.14"),
    ("cullen_chemicals_process_efs", "", "Ethylene-propylene copolymer, route: x", "20", "", None),
    # a division with one class
    ("any", "", "Sewage treatment", "37", "", "37.00"),
])
def test_link(linker, src, category, activity, division, topic, expected):
    assert _classes(linker, src, category, activity, division, topic) == expected


def test_names_never_leave_the_division(linker):
    assert _classes(linker, "exiobase_3_8_2_pxp", "", "Paddy rice (EXIOBASE product)", "10") is None


def test_codes_correct_the_division(linker):
    f = "Ball and roller bearing manufacturing (332991)"
    assert linker.division("open_ceda_2025", "", f, "25") == ("28", "28")
    assert linker.division("open_ceda_2025", "", f, "28") is None  # nothing to change the second time


def test_every_naics_code_is_reviewed(linker):
    assert not [n for n in linker.chain if n not in linker.naics]
    assert {c for _, c in linker.outside} == {"01.24", "01.25", "24.20", "27.40", "65.30", "70.20", "81.23"}


@pytest.fixture(scope="module")
def linked(tmp_path_factory):
    """A small library: EXIOBASE gets one class, Open CEDA two."""
    path = tmp_path_factory.mktemp("lib") / "factors.sqlite"
    nodes = [("C", "section", "Manufacturing", None), ("23", "division", "Other minerals", "C"),
             ("23.5", "group", "Cement, lime", "23"), ("23.51", "class", "Cement", "23.5"),
             ("23.52", "class", "Lime", "23.5"), ("23.70", "class", "Stone", "23.7")]
    sets = {"exio": (("23.51",), "reviewed name"), "open_ceda_2025": (("23.51", "23.52"), "official tables")}
    build(_payload(), path, nace21={"nodes": nodes, "map": {"23": [("23", "same", 9)]}},
          class_linker=lambda src, *_: sets.get(src), log=lambda m: None)
    lib = FactorLibrary(path)
    yield lib
    lib._con.close()


def test_search_by_class_and_group(linked):
    assert {h.source for h in linked.search(nace="23.51")} == {"exio", "open_ceda_2025"}
    assert linked.search(nace="23.51")[0].source == "exio"  # linked to this class alone, so first
    assert {h.source for h in linked.search(nace="C23.52")} == {"open_ceda_2025"}
    assert {h.source for h in linked.search(nace="23.5")} == {"exio", "open_ceda_2025"}
    assert linked.search(nace="23.70") == []


def test_factor_says_its_classes(linked):
    f = linked.search(source="open_ceda")[0]
    assert f.nace == "23" and f.nace_classes == ["23.51", "23.52"] and f.nace_classes_basis == "official tables"
    assert linked.search(source="aib")[0].nace_classes == []


def test_heading_counts_and_coverage(linked):
    h = linked.nace_heading("23.51")
    assert h["factors"] > h["factors_only_here"] > 0
    cover = {r["code"]: r["coverage"] for r in class_coverage(linked)}
    assert cover == {"23.51": "own factors", "23.52": "shared factors", "23.70": "division only"}
