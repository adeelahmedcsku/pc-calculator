#!/usr/bin/env python3
"""Build the calculator's factor library from the Emission Factor Explorer.

Reads the data embedded in data/free_sources/factor_explorer.html (written by build_factor_explorer.py), and
writes data/factor_library/factors.sqlite with every factor of the explorer: the published rows and the Open
CEDA price-year conversions the page makes. The calculator uses it for activity records that name a factor
by its id (see ghg_calculator.factors.library and DECISIONS.md D-005).

Run after build_factor_explorer.py (standard library only):
    uv run python scripts/build_factor_library.py

NACE Rev. 2.1 codes are added when the Eurostat correspondence table is in data/raw/nace_rev2_1/
(see nace_rev2_1.py).

Every source file the factors were read from is listed with its SHA-256, size and date (DECISIONS.md D-008),
so anyone can check that they open the same file before looking up a factor's sheet and row. Hashes are kept
in data/factor_library/source_file_hashes.json and only computed again for files whose size or date changed.
"""

from __future__ import annotations

import base64
import gzip
import hashlib
import json
import re
import sys
import time
from pathlib import Path

import negative_values as nv

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from ghg_calculator.factors.library_build import build  # noqa: E402

PAGE = ROOT / "data" / "free_sources" / "factor_explorer.html"
OUT = ROOT / "data" / "factor_library" / "factors.sqlite"
HASHES = ROOT / "data" / "factor_library" / "source_file_hashes.json"

# Gas basis of sources whose rows carry no "Gases" or "GWP" note (DECISIONS.md D-002). Evidence is the unit the
# publisher states, as recorded in catalog.json or the source's documentation. Sources not listed here and
# without row-level notes stay "not recorded" (D-002, open point 2).
SOURCE_GAS_BASIS: dict[str, tuple[str, str]] = {
    # CO2 only (D-002 current state)
    **{f"aib_european_residual_mix_{y}": ("CO2 only", "AIB publishes residual mixes in g CO2/kWh")
       for y in (2022, 2023, 2024, 2025)},
    # CO2e, stated in the publisher's unit
    "open_ceda_2025": ("CO2e", "Watershed: kg CO2e per USD"),
    "open_ceda_2024": ("CO2e", "Watershed: kg CO2e per USD"),
    "eurostat_env_ac_aeint_r2": ("CO2e", "Eurostat: greenhouse gases in CO2 equivalent per EUR of gross value added"),
    "us_epa_supply_chain_ef_v1_2_co2e": ("CO2e", "EPA: kg CO2e per 2021 USD"),
    "us_epa_supply_chain_ef_v1_3_co2e": ("CO2e", "EPA: kg CO2e per 2022 USD"),
    "us_supply_chain_ef_v1_4": ("CO2e", "EPA: kg CO2e per 2024 USD (USEEIO v2.6)"),
    "openio_canada_ef": ("CO2e", "CIRAIG: IMPACT World+ climate change, kg CO2e per CAD"),
    "openio_canada_ef_v2_12": ("CO2e", "CIRAIG: IMPACT World+ climate change, kg CO2e per CAD"),
    "uk_defra_spend_multipliers_1997_2023": ("CO2e", "DEFRA: kg CO2e per GBP (kg CO2 given separately)"),
    "jp_moe_emission_unit_db_v361": ("CO2e", "Ministry of the Environment: t CO2eq per million JPY"),
    "ember_yearly_electricity": ("CO2e", "Ember: g CO2e/kWh, life cycle"),
    "ember_monthly_electricity": ("CO2e", "Ember: g CO2e/kWh, life cycle"),
    "co2js_electricity_maps_yearly": ("CO2e", "Electricity Maps and Ember: g CO2eq/kWh"),
    "eea_ghg_intensity_electricity": ("CO2e", "EEA: g CO2e/kWh"),
    "google_cloud_region_carbon": ("CO2e", "Google: g CO2eq/kWh"),
    "au_cer_designated_generation_2023_24": ("CO2e", "Clean Energy Regulator: t CO2-e/MWh"),
    "au_cer_designated_generation_2024_25": ("CO2e", "Clean Energy Regulator: t CO2-e/MWh"),
    "agribalyse_3_2_synthese": ("CO2e", "ADEME: EF 3.1 climate change, kg CO2e/kg"),
    "agribalyse_3_2_etapes": ("CO2e", "ADEME: EF 3.1 climate change, kg CO2e/kg"),
    "concito_big_climate_database": ("CO2e", "CONCITO: kg CO2e/kg"),
    "concito_big_climate_database_web": ("CO2e", "CONCITO: kg CO2e/kg"),
    "owid_poore_nemecek_food": ("CO2e", "Poore and Nemecek: kg CO2e/kg"),
    "rivm_food_lca_2019": ("CO2e", "RIVM: kg CO2e/kg"),
    "rivm_food_lca_2024": ("CO2e", "RIVM: kg CO2e/kg"),
    "carbon_catalogue": ("CO2e", "Company-reported product footprints, kg CO2e"),
    "boavizta_footprint_data": ("CO2e", "Manufacturers' footprints, kg CO2e per device"),
    "boverket_klimatdatabas": ("CO2e", "Boverket: kg CO2e/kg"),
    "co2data_fi_construction": ("CO2e", "CO2data.fi: kg CO2e per unit"),
    "oekobaudat": ("CO2e", "EN 15804 GWP indicator, kg CO2e per declared unit"),
    "dk_br18_table7_2025": ("CO2e", "EN 15804 GWP indicator, kg CO2e per declared unit"),
    "cullen_chemicals_process_efs": ("CO2e", "Cullen et al. 2024: cradle-to-gate CO2e (GWP100)"),
    "cullen_chemicals_country_efs": ("CO2e", "Cullen et al. 2024: cradle-to-gate CO2e (GWP100)"),
    "chsb_hotel_index_2026": ("CO2e", "Cornell CHSB: kg CO2e per occupied room or m²"),
    "fr_ademe_dpe_aggregates": ("CO2e", "ADEME DPE: kg CO2e per m² and year"),
    "us_epa_warm_v16": ("CO2e", "EPA WARM: MTCO2E per short ton"),
    "us_carb_lcfs_certified_pathways": ("CO2e", "CARB: g CO2e/MJ (CA-GREET life cycle)"),
    "us_or_deq_cfp_carbon_intensities": ("CO2e", "Oregon DEQ: g CO2e/MJ (OR-GREET life cycle)"),
    "de_iinas_gemis_5_2_results": ("CO2e", "GEMIS: CO2 equivalents, life cycle"),
    "fr_ademe_base_carbone": ("CO2e", "ADEME Base Carbone: kg CO2e per unit"),
    "eu_cbam_default_values_definitive": ("CO2e", "CBAM default values: t CO2e per t of good"),
    **{f"uk_desnz_ghg_cf_{y}_flat": ("CO2e", "DESNZ conversion factors: kg CO2e per unit")
       for y in range(2014, 2027)},
    **{f"nz_mfe_ef_{y}_flat": ("CO2e", "Ministry for the Environment: kg CO2e per unit") for y in (2022, 2023, 2024)},
    **{f"nz_mfe_ef_{y}_long": ("CO2e", "Ministry for the Environment: kg CO2e per unit") for y in (2025, 2026)},
}

# What each "Reporting" note of negative_values.py means for a calculation (DECISIONS.md D-004).
REPORT_KINDS = {
    nv.REPORT_REMOVAL: "removal",
    nv.REPORT_BIOGENIC: "removal",
    nv.REPORT_UPTAKE: "removal",
    nv.REPORT_FEEDSTOCK: "removal",
    nv.REPORT_CREDIT: "avoided",
    nv.REPORT_MODULE_D: "avoided",
    nv.REPORT_WARM: "avoided",
    nv.REPORT_FUEL: "avoided",
    nv.REPORT_STAGE: "stage",
}


def read_payload(page: Path) -> dict:
    """The explorer's data: gzip + base64 JSON in the page's DATA_GZ constant."""
    html = page.read_text()
    m = re.search(r'const DATA_GZ = "([A-Za-z0-9+/=]+)";', html)
    if not m:
        raise SystemExit(f"{page}: no DATA_GZ constant; rebuild it with build_factor_explorer.py")
    return json.loads(gzip.decompress(base64.b64decode(m.group(1))))


def region_codes() -> dict[str, str]:
    """ISO alpha-2 and alpha-3 codes -> the region names the explorer uses (its own tables, read as text)."""
    codes: dict[str, str] = {}
    text = (Path(__file__).parent / "build_factor_explorer.py").read_text()
    block = re.search(r'^_ISO2 = dict\(.*?\.split\("\|"\)\)', text, re.S | re.M)
    literals = re.findall(r'"([^"]*)"', block.group(0).split("for x in (", 1)[1]) if block else []
    joined = "".join(literals[:-1])  # the last literal is the "|" of .split("|")
    for item in joined.split("|"):
        code, _, name = item.partition(":")
        if len(code) == 2 and name:
            codes[code] = name
    import csv
    import io

    ember = sorted((ROOT / "data" / "raw" / "ember_yearly_electricity").glob("*.csv"))
    if ember:
        for row in csv.DictReader(io.StringIO(ember[0].read_text(encoding="utf-8-sig"))):
            code = (row.get("ISO 3 code") or "").strip()
            if len(code) == 3 and code.isalpha():
                codes.setdefault(code, row["Area"])
    return codes


def file_facts(paths) -> dict[str, dict]:
    """SHA-256, size and date of each source file the payload cites (for "archive.zip!member": the archive)."""
    try:
        cache = json.loads(HASHES.read_text())
    except (OSError, ValueError):
        cache = {}
    out, keep, hashed, missing = {}, {}, 0, []
    for p in paths:
        if not p:
            continue
        disk = p.split("!", 1)[0]
        f = ROOT / disk  # an absolute path stays absolute
        try:
            st = f.stat()
        except OSError:
            missing.append(p)
            continue
        c = keep.get(disk) or cache.get(disk)
        if not c or c.get("bytes") != st.st_size or c.get("mtime_ns") != st.st_mtime_ns:
            h = hashlib.sha256()
            with f.open("rb") as fh:
                for chunk in iter(lambda: fh.read(1 << 20), b""):
                    h.update(chunk)
            c = {"sha256": h.hexdigest(), "bytes": st.st_size, "mtime_ns": st.st_mtime_ns,
                 "modified": time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(st.st_mtime))}
            hashed += 1
        keep[disk] = c
        out[p] = {k: c[k] for k in ("sha256", "bytes", "modified")}
    HASHES.parent.mkdir(parents=True, exist_ok=True)
    HASHES.write_text(json.dumps(keep, indent=1, sort_keys=True) + "\n")
    print(f"  source files: {len(keep):,} on disk ({hashed:,} hashed now, the rest unchanged since the last build)"
          + (f"; {len(missing)} cited but missing: {missing[:3]}" if missing else ""))
    return out


def main() -> None:
    t0 = time.time()
    if not PAGE.exists():
        raise SystemExit(f"{PAGE} is missing; run build_factor_explorer.py first")
    print(f"Reading {PAGE.relative_to(ROOT)} ...")
    raw = PAGE.read_bytes()
    payload = read_payload(PAGE)
    nace21 = None
    try:
        import nace_rev2_1

        nace21 = nace_rev2_1.load(ROOT / "data" / "raw" / "nace_rev2_1")
    except (ImportError, FileNotFoundError) as exc:
        print(f"  NACE Rev. 2.1 not added: {exc}")
    linker = None
    try:
        import nace_classes

        linker = nace_classes.ClassLinker(ROOT / "data" / "raw").link
    except (ImportError, FileNotFoundError) as exc:
        print(f"  no links to NACE classes: {exc}")
    origin = {
        "explorer_page": PAGE.relative_to(ROOT).as_posix(),
        "explorer_page_bytes": len(raw),
        "explorer_page_sha256": hashlib.sha256(raw).hexdigest(),
        "explorer_page_modified": time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(PAGE.stat().st_mtime)),
    }
    del raw
    facts = file_facts(payload["dicts"].get("file") or [])
    summary = build(payload, OUT, source_gas_basis=SOURCE_GAS_BASIS, report_kinds=REPORT_KINDS,
                    rounding_texts=(nv.WHY_ROUNDING,), nace21=nace21, class_linker=linker,
                    region_codes=region_codes(),
                    file_facts=facts, origin=origin)
    size = OUT.stat().st_size
    print(f"Wrote {OUT.relative_to(ROOT)}: {summary['total']:,} factors ({summary['factors']:,} published rows + "
          f"{summary['price_year_conversions']:,} Open CEDA price-year conversions), {size / 1e6:.0f} MB, "
          f"{time.time() - t0:.0f} s")
    for k, v in summary.items():
        if k.startswith(("basis_", "negative_", "id_", "source_files", "class")) or k in ("gases", "care", "located"):
            print(f"  {k}: {v:,}" if isinstance(v, int) else f"  {k}: {v}")


if __name__ == "__main__":
    main()
