"""Parsers for free sources added in December 2026 (second round of closing the gap with paid libraries).

Each generator yields the same dicts as gov_extra.row():
    src, category, activity, region, year, unit, value, scope, method, detail, sector_hint
with `value` in kg CO2e per `unit`.

  * eGRID data files (every downloaded year): plant, balancing-authority and NERC output emission
    rates; subregion, state and U.S. rates too for years without a summary-table source
  * Climate TRACE power plants: modelled emission intensity of each fossil and biomass plant worldwide
    (latest full year; the per-plant values barely change from year to year)
  * FAOSTAT emissions intensities: farm-gate kg CO2e per kg for 14 commodities, every country, 1961-2024
  * RIVM food database 2024 (NL), three system boundaries
  * Boverket climate database (SE), CO2data.fi construction and infrastructure (FI), BR18 Table 7 (DK)
  * The Carbon Catalogue (company product footprints) and Boavizta (IT device footprints)
  * CONCITO Big Climate Database web table: only the values the downloadable file leaves empty
"""

from __future__ import annotations

import csv
import html
import io
import json
import re
import zipfile
from collections import defaultdict

from . import provenance
from .gov_extra import LB_TO_KG, RAW, clean, first_file, flag_far_above_median, fnum, guarded, rnd, robust, row

PARSERS: list = []


# ═══════════════════════════════════════════════════════════════════════════════
# 1. EPA eGRID data files: plant, balancing authority, NERC (and subregion/state/U.S. for older years)
# ═══════════════════════════════════════════════════════════════════════════════

EGRID_FUELS = {
    "COAL": "coal", "GAS": "natural gas", "OIL": "oil", "BIOMASS": "biomass", "OFSL": "other fossil fuel",
    "OTHF": "other or unknown fuel", "GEOTHERMAL": "geothermal", "NUCLEAR": "nuclear", "HYDRO": "hydro",
    "WIND": "wind", "SOLAR": "solar",
}
# Years whose subregion/state/U.S. rates already come from a summary-table source (us_epa_egridYYYY_summary_tables).
EGRID_SUMMARY_YEARS = {2023}


def _egrid_sheet(wb, prefix: str):
    """Rows of the sheet named like PLNT23 / BA23, with the column codes (second header row) as keys."""
    name = next((n for n in wb.sheet_names if re.fullmatch(prefix + r"\d{2}", n, re.I)), None)
    if name is None:
        return None, []
    rows = wb.get_sheet_by_name(name).to_python()
    codes = [clean(x) for x in rows[1]]
    out = [provenance.TrackedDict(zip(codes, r), provenance.ref_of(r)) for r in rows[2:]]  # rows keep their place
    for r in out:  # older editions give CH4 and N2O rates in lb/GWh: convert to lb/MWh like the newer ones
        for code, desc in zip(codes, rows[0]):
            if code.endswith(("CH4RTA", "N2ORTA")) and "lb/GWh" in str(desc) and fnum(r.get(code)) is not None:
                r[code] = fnum(r[code]) / 1000
    return name, out


EGRID_CARE = ("Above 3 kg CO2e per kWh, more than any power plant emits per kWh it delivers (lignite plants reach "
              "about 1.2). Usually a combined heat and power plant whose emissions eGRID does not split between "
              "electricity and heat, or a plant with very little net generation.")


def _egrid_gwp(plants: list[dict]) -> str:
    """The GWP set behind eGRID's CO2e, from the plants' annual totals (CO2e - CO2 = w1 CH4 + w2 N2O, least squares).

    The totals are tons (CO2, CO2e) and lbs (CH4, N2O), so w = GWP / 2000.
    """
    sxx = sxy = syy = bx = by = 0.0
    for r in plants:
        a, m, n, t = (fnum(r.get(k)) for k in ("PLCO2AN", "PLCH4AN", "PLN2OAN", "PLCO2EQA"))
        if None in (a, m, n, t) or t <= 0:
            continue
        d = t - a
        sxx += m * m; sxy += m * n; syy += n * n; bx += m * d; by += n * d
    det = sxx * syy - sxy * sxy
    if not det:
        return "as published (eGRID CO2e)"
    ch4, n2o = 2000 * (bx * syy - by * sxy) / det, 2000 * (by * sxx - bx * sxy) / det
    sets = {"SAR": (21, 310), "AR4": (25, 298), "AR5": (28, 265), "AR6": (27.9, 273)}
    for k, (w1, w2) in sets.items():
        if abs(ch4 - w1) < 0.5 and abs(n2o - w2) < 2:
            return f"{k} (CH4 {w1:g}, N2O {w2}), derived from eGRID's own totals"
    return (f"as published: eGRID's own totals imply CH4 about {ch4:.1f} and N2O about {n2o:.0f}, "
            "which matches no single IPCC set")


def _egrid_file(sid: str, path):
    from python_calamine import CalamineWorkbook

    wb = provenance.calamine(CalamineWorkbook.from_path(str(path)), path)  # rows know their place
    name, plants = _egrid_sheet(wb, "PLNT")
    year = 2000 + int(name[-2:])
    gwp = _egrid_gwp(plants)
    conv = LB_TO_KG / 1000  # lb/MWh -> kg/kWh
    data = f"eGRID{year} data file ({path.name})"

    def gases(r, pre):
        c, m, n = (fnum(r.get(f"{pre}{g}RTA")) for g in ("CO2", "CH4", "N2O"))
        return {"CO2 (kg/kWh)": rnd(c * conv) if c is not None else None,
                "CH4 (kg/kWh)": rnd(m * conv) if m is not None else None,
                "N2O (kg/kWh)": rnd(n * conv) if n is not None else None}

    for r in plants:
        rate, gen = fnum(r.get("PLC2ERTA")), fnum(r.get("PLNGENAN"))
        if not rate or not gen or gen <= 0:
            continue  # plants without combustion have no rate (blank in newer editions, 0 in older ones)
        state, plant = clean(r.get("PSTATABB")), clean(r.get("PNAME"))
        cat = clean(r.get("PLFUELCT"))
        fuel = EGRID_FUELS.get(cat, cat.lower() or "unknown fuel")
        oris = fnum(r.get("ORISPL"))
        yield row(sid, f"eGRID plant output emission rates ({fuel})",
                  f"Electricity from {plant} power plant ({fuel}, {state})", f"US-{state}", year, "kWh",
                  rate * conv, "2 (market-based)", "Grid intensity",
                  {"Plant code (EIA ORIS)": int(oris) if oris else None, "Operator": clean(r.get("OPRNAME")),
                   "Utility": clean(r.get("UTLSRVNM")), "Balancing authority": clean(r.get("BANAME")),
                   "eGRID subregion": clean(r.get("SUBRGN")), "NERC region": clean(r.get("NERC")),
                   "Primary fuel": f"{clean(r.get('PLPRMFL'))} ({cat})",
                   "Nameplate capacity (MW)": fnum(r.get("NAMEPCAP")), "Capacity factor": rnd(fnum(r.get("CAPFAC")), 3),
                   "Annual net generation (MWh)": round(gen), **gases(r, "PL"),
                   "Original CO2e (lb/MWh)": rate, "GWP": gwp,
                   "Use": "Plant-specific rate: for electricity bought directly from this plant (market-based). "
                          "Combustion emissions at the plant only, no upstream fuel supply."
                          + (" eGRID counts the CO2 from burning biomass as zero, so the rate is mostly CH4 and N2O."
                             if cat == "BIOMASS" else ""),
                   "Data": data, **({"Use with care": EGRID_CARE} if rate * conv > 3 else {})}, "electricity")

    levels = [("BA", "BANAME", "BACODE", "balancing authority")]
    levels.append(("NRL", "NERCNAME", "NERC", "NERC region"))
    if year not in EGRID_SUMMARY_YEARS:
        levels += [("SRL", "SRNAME", "SUBRGN", "eGRID subregion"), ("ST", None, "PSTATABB", "state"),
                   ("US", None, None, "United States")]
    for prefix, name_col, code_col, label in levels:
        _, rows = _egrid_sheet(wb, prefix)
        pre = {"NRL": "NR", "SRL": "SR"}.get(prefix, prefix)
        for r in rows:
            rate = fnum(r.get(f"{pre}C2ERTA"))
            if rate is None:
                continue
            code = clean(r.get(code_col)) if code_col else "US"
            nm = clean(r.get(name_col)) if name_col else ""
            if prefix == "US":
                region, where = "United States", "U.S. total"
            elif prefix == "ST":
                region, where = f"US-{code}", code
            else:
                region, where = f"United States ({label} {code}: {nm})", f"{nm} ({code})"
            yield row(sid, f"eGRID {label} output emission rates (total output)",
                      f"Electricity, {where}, total output", region, year, "kWh", rate * conv,
                      "2 (location-based)", "Grid intensity",
                      {**gases(r, pre), "Original CO2e (lb/MWh)": rate, "GWP": gwp, "Data": data},
                      "electricity")


@robust
def p_egrid_data():
    for d in sorted(RAW.glob("us_epa_egrid*_data")):
        f = first_file(d.name, (".xlsx", ".xls"))
        if f is not None:
            yield from guarded(f"p_egrid_data[{d.name}]", _egrid_file(d.name, f))


PARSERS.append(p_egrid_data)


# ═══════════════════════════════════════════════════════════════════════════════
# 2. Climate TRACE power plants (CC BY 4.0): emissions / generation per plant, latest full year
# ═══════════════════════════════════════════════════════════════════════════════

@robust
def p_climate_trace_power():
    f = first_file("climate_trace", (".zip",))
    if f is None:
        return
    z = zipfile.ZipFile(f)
    name = next(n for n in z.namelist() if re.search(r"electricity-generation_emissions_sources_v[\d_]+\.csv$", n))
    version = re.search(r"_v([\d_]+)\.csv$", name).group(1).replace("_", ".")
    agg = defaultdict(lambda: [0.0, 0.0, 0, 0.0])  # (source, year) -> emissions t, generation MWh, months, capacity
    meta = {}
    lines = defaultdict(list)  # (source, year) -> line numbers of its monthly rows
    file = None
    with z.open(name) as fh:
        rd = csv.reader(io.TextIOWrapper(fh, encoding="utf-8"))
        ix = {c: i for i, c in enumerate(next(rd))}
        for r in rd:
            if r[ix["gas"]] != "co2e_100yr":
                continue
            try:
                e, a = float(r[ix["emissions_quantity"]] or 0), float(r[ix["activity"]] or 0)
            except ValueError:
                continue
            sid, year = r[ix["source_id"]], int(r[ix["start_time"]][:4])
            ref = provenance.ref_of(r)
            if ref:
                file = ref[0]
                lines[(sid, year)].append(ref[2])
            v = agg[(sid, year)]
            v[0] += e
            v[1] += a
            v[2] += 1
            v[3] = fnum(r[ix["capacity"]]) or v[3]
            meta[sid] = (r[ix["source_name"]], r[ix["iso3_country"]], r[ix["source_type"]])
    full = defaultdict(int)
    for (sid, year), v in agg.items():
        if v[2] == 12:
            full[year] += 1
    year = max(y for y, n in full.items() if n >= 0.5 * max(full.values()))
    for (sid, y), (e, a, months, cap) in agg.items():
        if y != year or months != 12 or a <= 0 or e <= 0:
            continue
        plant, iso3, fuels = meta[sid]
        fuels = fuels.replace("_", " ")
        ln = lines.get((sid, y), [])
        provenance.at((file, None, ln[0] if ln else None))  # the first month; all twelve are in "Source rows"
        yield row("climate_trace", f"Climate TRACE power plant emission intensity ({fuels})",
                  f"Electricity from {clean(plant)} ({fuels}, {iso3})", iso3, year, "kWh", e / a,
                  "2 (market-based)", "Grid intensity",
                  {"Climate TRACE source id": sid, "Fuel types": fuels, "Capacity (MW)": cap or None,
                   "Annual generation (MWh, modelled)": round(a), "Annual emissions (t CO2e, modelled)": round(e),
                   "Capacity factor": round(a / (cap * 8760), 3) if cap else None,
                   "GWP": "AR6 GWP100 (Climate TRACE co2e_100yr)", "Source rows": provenance.span(ln),
                   "Use": "Modelled plant-level estimate (satellite, machine learning and reported data). "
                          "Combustion at the plant only; prefer reported data where it exists.",
                   "Data": f"Climate TRACE v{version}, electricity-generation emissions sources"}, "electricity")


PARSERS.append(p_climate_trace_power)


def _calamine(path):
    from python_calamine import CalamineWorkbook

    return provenance.calamine(CalamineWorkbook.from_path(str(path)), path)  # rows know their place


# ═══════════════════════════════════════════════════════════════════════════════
# 3. FAOSTAT emissions intensities (CC BY 4.0)
# ═══════════════════════════════════════════════════════════════════════════════

FAO_FLAGS = {"A": "Official value", "E": "Estimated value", "I": "Value imputed by a receiving agency",
             "L": "Missing value; data exist but were not collected", "X": "Value from an external organization"}
FAO_BOUNDARY = ("On-farm agricultural emissions per kg of product as estimated by FAO (farm gate). Land-use change "
                "and everything after the farm gate (processing, transport, retail) are not included.")


@robust
def p_faostat_ei():
    f = first_file("faostat_emissions_intensities", (".zip",))
    if f is None:
        return
    z = zipfile.ZipFile(f)
    name = next(n for n in z.namelist() if n.endswith("(Normalized).csv"))
    with z.open(name) as fh:
        rows = [r for r in csv.DictReader(io.TextIOWrapper(fh, encoding="latin-1"))
                if r["Element Code"] == "71761" and fnum(r["Value"]) is not None]  # Emissions intensity, kg CO2eq/kg
    medians: dict = {}
    for r in rows:
        medians.setdefault(r["Item"], []).append(fnum(r["Value"]))
    medians = {k: sorted(v)[len(v) // 2] for k, v in medians.items()}
    for r in rows:
        v, item = fnum(r["Value"]), clean(r["Item"])
        if v < 0:
            continue  # a few published intensities are negative (inconsistent production data): physically impossible
        caution = None
        if v > 10 * medians[r["Item"]]:
            caution = (f"Use with care: more than 10 times the median for this commodity ({medians[r['Item']]:.3g} kg/kg), "
                       "often a sign of very small or inconsistent production data in FAOSTAT.")
        yield row("faostat_emissions_intensities", f"FAOSTAT emissions intensities > {item}",
                  f"{item}, farm-gate emissions intensity", clean(r["Area"]), int(r["Year"]), "kg", v, "3",
                  "Activity-based",
                  {"Data quality": caution, "Area type": "Regional aggregate (FAO)" if int(r["Area Code"]) >= 5000 else None,
                   "Item code (CPC)": clean(r["Item Code (CPC)"]), "Flag": FAO_FLAGS.get(r["Flag"], r["Flag"]),
                   "Boundary": FAO_BOUNDARY, "GWP": "AR5 GWP100 (FAOSTAT)"}, "food")


PARSERS.append(p_faostat_ei)


# ═══════════════════════════════════════════════════════════════════════════════
# 4. RIVM food database 2024 (CC BY 4.0)
# ═══════════════════════════════════════════════════════════════════════════════

RIVM_BOUNDARY = {"tot-en-met-distributie": "to distribution", "tot-en-met-retail": "to retail",
                 "tot-en-met-consumptie": "to consumption, incl. preparation at home"}


@robust
def p_rivm_food():
    f = first_file("rivm_food_lca_2024", (".xlsx",))
    if f is None:
        return
    wb = _calamine(f)
    for sheet, boundary in RIVM_BOUNDARY.items():
        for r in wb.get_sheet_by_name(sheet).to_python()[1:]:
            name, v = clean(r[0]), fnum(r[1])
            if not name or v is None:
                continue
            nevo = fnum(r[7])
            yield row("rivm_food_lca_2024", f"RIVM food database > {clean(r[11]) or 'other'}", f"{name} ({boundary})",
                      "Netherlands", 2024, "kg", v, "3", "Life-cycle (LCA)",
                      {"System boundary": boundary, "NEVO code": int(nevo) if nevo else None,
                       "NEVO name": clean(r[10]), "NEVO product group": clean(r[11]),
                       "Land use (m2a crop eq/kg)": rnd(fnum(r[5]), 4), "Water consumption (m3/kg)": rnd(fnum(r[6]), 4),
                       "Terrestrial acidification (kg SO2 eq/kg)": rnd(fnum(r[2]), 4),
                       "Freshwater eutrophication (kg P eq/kg)": rnd(fnum(r[3]), 4),
                       "Marine eutrophication (kg N eq/kg)": rnd(fnum(r[4]), 4),
                       "Note": "RIVM: no ISO 14040 critical review, so compare food groups rather than single foods."},
                      "food")


PARSERS.append(p_rivm_food)


# ═══════════════════════════════════════════════════════════════════════════════
# 5. Boverket climate database (Sweden), CO2data.fi (Finland), BR18 Table 7 (Denmark)
# ═══════════════════════════════════════════════════════════════════════════════

@robust
def p_boverket():
    f = first_file("boverket_klimatdatabas", (".xlsx",))
    if f is None:
        return
    rows = _calamine(f).get_sheet_by_name(_calamine(f).sheet_names[0]).to_python()
    for r in rows[1:]:
        name = clean(r[1])
        unit = clean(r[8]).split("/")[-1] if "/" in clean(r[8]) else "kg"
        if not name:
            continue
        rid = fnum(r[0])
        base = {"Boverket resource id": int(rid) if rid else None, "Category": clean(r[2]),
                "Version": clean(r[3]), "Technical service life": clean(r[13]),
                "Conversion factor": f"{clean(r[14])} {clean(r[15])}".strip(),
                "Biogenic carbon (calculated)": fnum(r[16]), "Product standard": clean(r[17]),
                "Use of climate data": clean(r[21])[:300]}
        mods = [("· module A1-A3 (typical value)", 9, "A1-A3 product stage, typical value"),
                ("· module A1-A3 (conservative value)", 5,
                 f"A1-A3 product stage, conservative value (typical x {clean(r[11])}): Boverket's value to use when "
                 "no product-specific EPD is available"),
                ("· module A4", 6, "A4 transport to the building site"),
                ("· module A5 (conservative value)", 7, "A5 construction installation: waste on site (waste factor "
                 f"{clean(r[12])}), conservative value"),
                ("(energy product, typical value)", 10, "Energy product")]
        for label, j, meaning in mods:
            v = fnum(r[j])
            if v is None:
                continue
            yield row("boverket_klimatdatabas", f"Boverket climate database > {clean(r[2])}", f"{name} {label}",
                      "Sweden", 2026, unit, v, "3", "Life-cycle (LCA)", {"Module": meaning, **base},
                      f"construction material {clean(r[2])}")


PARSERS.append(p_boverket)

CO2DATA_MODULES = {"A1-A3 Typical": ("· module A1-A3 (typical value)", "A1-A3 product stage, typical value"),
                   "A1-A3 Conservative": ("· module A1-A3 (conservative value)",
                                          "A1-A3 product stage, conservative value (use when no EPD is available)"),
                   "C3 Total": ("· module C3", "C3 waste processing at end of life"),
                   "B6": ("· module B6", "B6 operational energy use")}
# Finnish group names of the infrastructure database, in English (they also guide the NACE mapping)
CO2DATA_GROUPS = {"teräs": "steel", "betoni": "concrete", "muovi": "plastic", "metalli": "metal", "kuljetus": "transport",
                  "työkoneet": "work machines (hours)", "puu": "wood", "kiviainekset": "aggregates, crushed stone",
                  "asfaltti": "asphalt", "luonnonkivi": "natural stone", "viherrakentaminen": "landscaping, soil and plants",
                  "uusiomateriaali": "recycled materials", "työt": "construction works", "räjäytys": "blasting explosives",
                  "polttoaineet": "fuels", "pinnoitus": "coatings, paint", "vedeneriste": "waterproofing bitumen membrane",
                  "valaisin": "luminaires, lighting", "saumat": "joints, sealants", "kumi": "rubber", "tiilet": "bricks",
                  "lasikuitu": "glass fibre", "silikoni": "silicone"}


def _strip_gwpref(name: str) -> str:
    """Finnish concrete carbon classes (GWP.REF, GWP.85, GWP.70...) as words, so they don't read as a GWP list."""
    return re.sub(r"GWP\.(\w+)®?", r"carbon class \1", name).strip(" ,")


@robust
def p_co2data_fi():
    f = first_file("co2data_fi_construction", (".json",))
    if f is not None:
        d = json.loads(f.read_text(encoding="utf-8-sig"))
        year = int(str(d.get("PublishDate", "2026"))[:4])
        for k, res in enumerate(d["Resources"], start=1):
            provenance.here(f, "Resources", k)  # JSON: the k-th resource
            di = res.get("DataItems") or {}
            unit = clean(di.get("PropertyUnitCode", "")).split("/")[-1].strip() or res.get("InventoryUnit") or "kg"
            vals = {x.get("DataModuleCode"): x.get("Value") for x in di.get("DataValueItems") or []}
            if "C3 Total" not in vals and "C3" in vals:
                vals["C3 Total"] = vals["C3"]
            cat = next((c.get("Title") for c in res.get("Categories") or [] if c.get("CategorySystem") == "Base"), "")
            names = res.get("Names") or {}
            base = {"CO2data resource id": res.get("ResourceId"), "Type": res.get("ResourceType"),
                    "Finnish name": names.get("FI"), "Swedish name": names.get("SV"), "Standard": res.get("StdName"),
                    "Conservative factor": res.get("ConservativeDataConversionFactor"),
                    "Waste factor": res.get("WasteFactor"),
                    "Biogenic carbon A1-A3 (kg CO2e)": vals.get("A1-A3 biogenic"),
                    "Carbon handprint, recycling (kg CO2e)": vals.get("Carbon handprint_recycling") or None,
                    "Carbon handprint, carbon storage (kg CO2e)": vals.get("Carbon handprint_carbon storage") or None,
                    "Report": res.get("ReportURL")}
            name = clean(res.get("Name"))
            if "GWP." in name:
                base["Original name"] = name
            for code, (label, meaning) in CO2DATA_MODULES.items():
                v = vals.get(code)
                if v is None or (code != "A1-A3 Typical" and v == 0):
                    continue
                yield row("co2data_fi_construction", f"CO2data.fi construction > {cat}", f"{_strip_gwpref(name)} {label}",
                          "Finland", year, unit, v, "3", "Life-cycle (LCA)", {"Module": meaning, **base},
                          f"construction material {cat}")
    f = first_file("co2data_fi_infra", (".json",))
    if f is not None:
        d = json.loads(f.read_text(encoding="utf-8-sig"))
        year = int(str(d.get("PublishDate", "2026"))[:4]) if d.get("PublishDate") else 2026
        units = {"kpl": "piece", "h": "hour (machine)", "tkm": "tonne-km"}
        for k, res in enumerate(d["Resources"], start=1):
            provenance.here(f, "Resources", k)  # JSON: the k-th resource
            names = res.get("Names") or {}
            name = clean(names.get("EN") or res.get("Name"))
            groups = {c.get("CategorySystem"): c.get("Title") for c in res.get("Categories") or []}
            per_kg = next((x.get("Value") for di in res.get("DataItems") or [] if di.get("PropertyName") == "GWP per kg"
                           for x in di.get("DataValueItems") or []), None)
            for di in res.get("DataItems") or []:
                if di.get("PropertyName") != "Global Warming Potential":
                    continue
                unit = clean(di.get("PropertyUnitCode", "")).split("/")[-1].strip()
                unit = units.get(unit, unit or res.get("InventoryUnit") or "unit")
                for x in di.get("DataValueItems") or []:
                    v = x.get("Value")
                    if v is None:
                        continue
                    code = x.get("DataModuleCode")
                    label, meaning = {"A1-A3 Fossil": ("· module A1-A3 (fossil)", "A1-A3 product stage, fossil GWP"),
                                      "A4": ("· module A4", "A4 transport to site"),
                                      "A5": ("· module A5", "A5 installation")}.get(code, (f"· {code}", code))
                    group = CO2DATA_GROUPS.get(groups.get("group", ""), groups.get("group", ""))
                    yield row("co2data_fi_infra", f"CO2data.fi infrastructure > {group}",
                              f"{_strip_gwpref(name)} {label}", "Finland", year, unit, v, "3", "Life-cycle (LCA)",
                              {"Module": meaning, "CO2data resource id": res.get("ResourceId"),
                               "Finnish name": res.get("Name"), "Swedish name": names.get("SV"),
                               "Group (Finnish)": groups.get("group"), "Subgroup (Finnish)": groups.get("subgroup"),
                               "GWP per kg (kg CO2e/kg)": per_kg, "Gases": "Fossil GWP (biogenic carbon not included)"},
                              f"construction material {group}")


PARSERS.append(p_co2data_fi)

# Danish words in BR18 names -> English hints for the NACE keyword rules
BR18_HINTS = {"træ": "wood timber", "krydsfiner": "plywood wood", "spånplade": "particle board wood", "mdf": "wood fibreboard",
              "beton": "concrete", "huldæk": "precast concrete slab", "element": "precast concrete element",
              "letklinker": "lightweight concrete block", "porebeton": "aerated concrete", "tegl": "clay brick",
              "mursten": "clay brick", "tagsten": "roof tiles clay", "stål": "steel", "armering": "reinforcing steel",
              "jern": "iron steel", "aluminium": "aluminium", "kobber": "copper", "zink": "zinc", "glas": "glass",
              "rude": "glazing glass", "vindue": "window", "dør": "door", "mineraluld": "mineral wool insulation",
              "stenuld": "stone wool insulation", "glasuld": "glass wool insulation", "isolering": "insulation",
              "eps": "polystyrene insulation", "xps": "polystyrene insulation", "pur": "polyurethane insulation",
              "gips": "gypsum plasterboard", "plast": "plastic", "pvc": "pvc plastic", "maling": "paint", "mørtel": "mortar",
              "puds": "plaster render", "cement": "cement", "kalk": "lime", "asfalt": "asphalt", "tagpap": "bitumen roofing",
              "bitumen": "bitumen", "linoleum": "linoleum floor", "vinyl": "vinyl floor plastic", "tæppe": "carpet textile",
              "fliser": "ceramic tiles", "klinker": "ceramic tiles", "keramik": "ceramic", "natursten": "natural stone",
              "granit": "granite stone", "skifer": "slate stone", "grus": "gravel aggregate", "sand": "sand aggregate",
              "fiber": "fibre", "papir": "paper", "pap": "cardboard paper", "ahu": "air handling unit ventilation",
              "ventilation": "ventilation", "varmepumpe": "heat pump", "radiator": "radiator heating", "kabel": "cable",
              "solcelle": "solar panel photovoltaic", "elevator": "lift elevator",
              # German names in the rows taken from OEKOBAUDAT, and more Danish words
              "holz": "wood timber", "furnier": "veneer wood", "parkett": "parquet wood floor", "kies": "gravel aggregate",
              "schotter": "crushed stone aggregate", "brechsand": "sand aggregate", "lava": "lava aggregate",
              "blähschiefer": "expanded shale aggregate", "hütten": "slag aggregate", "isolierglas": "insulating glazing glass",
              "lüfter": "ventilation fan", "farbe": "paint", "lack": "paint varnish", "rohr": "pipe", "pex": "plastic pipe",
              "fußbodenheizung": "underfloor heating", "gerät": "boiler heating appliance", "speicher": "storage tank",
              "stahl": "steel", "ziegel": "clay brick", "dämm": "insulation", "folie": "plastic film", "fahrstuhl": "lift elevator",
              "solaranlage": "solar thermal collector", "kollektor": "solar thermal collector", "difluormethan": "refrigerant",
              "tetrafluorpropen": "refrigerant", "chlorodifluormethan": "refrigerant", "zellulose": "cellulose insulation",
              "flachs": "flax insulation", "epdm": "rubber insulation", "steinzeug": "stoneware ceramic pipe",
              "flüssiggas": "lpg tank", "kunststein": "artificial stone", "tragdeckschicht": "asphalt layer",
              "stråtag": "thatched roof straw", "strå": "straw", "ålegræs": "eelgrass insulation", "hamp": "hemp insulation",
              "græs": "grass insulation", "slagge": "slag aggregate", "fjernvarme": "district heating", "brønd": "concrete well",
              "tagrende": "steel gutter", "membran": "membrane bitumen", "primer": "primer paint", "lim": "adhesive glue",
              "epoxy": "epoxy resin", "skum": "foam insulation", "fuge": "joint sealant", "silikone": "silicone sealant",
              "støbemasse": "casting mortar", "spartel": "filler mortar", "akustik": "acoustic panel",
              "pulverlack": "powder coating paint", "vlies": "fleece insulation", "platte": "board panel",
              "lehm": "clay earth building material", "putz": "plaster render", "faserplatte": "fibreboard wood",
              "spanplatte": "particle board wood", "strand board": "osb wood", "naturstein": "natural stone",
              "marmor": "marble stone", "schiefer": "slate stone", "splitt": "crushed stone aggregate",
              "perlite": "perlite insulation", "bims": "pumice concrete block", "silikatplatte": "calcium silicate board",
              "harz": "resin plastic", "polycarbonat": "plastic sheet", "pmma": "plastic sheet", "transparente": "plastic sheet",
              "polybutadien": "plastic pipe", "schornstein": "chimney brick", "fahrtreppe": "escalator",
              "afløb": "drainage pipes plumbing", ", vand": "water pipes plumbing", "dampfbremse": "vapour barrier plastic film",
              "sonnenschutz": "sun shading textile", "dichtmasse": "sealant", "voranstrich": "primer paint",
              "wdvs": "external insulation plaster render", "hpl": "laminate board plastic", "kalziumhydroxid": "lime"}

BR18_TYPES = {"Generisk data": "Generic data (taken from OEKOBAUDAT 2020-II)", "Dansk generisk data": "Danish generic data",
              "Branche data": "Industry data (Danish EPDs)", "Standardværdi": "Standard value"}


@robust
def p_br18_table7():
    f = first_file("dk_br18_table7_2025", (".xlsx",))
    if f is None:
        return
    wb = _calamine(f)
    for r in wb.get_sheet_by_name(wb.sheet_names[0]).to_python()[1:]:
        name = clean(r[2]) if clean(r[2]) not in ("", "-") else clean(r[3])
        if not name:
            continue
        fu, fu_unit = fnum(r[8]), clean(r[9])
        unit = fu_unit if fu in (None, 1) else f"{fu:g} {fu_unit}"
        dtype = BR18_TYPES.get(clean(r[1]), clean(r[1]))
        base = {"Sorting id": clean(r[0]), "Data type": dtype, "Danish name": clean(r[3]),
                "Mass factor": f"{clean(r[10])} {clean(r[11])}".strip(), "Source": clean(r[12]), "Comment": clean(r[13])}
        hint = "construction material " + " ".join(en for dk, en in BR18_HINTS.items() if dk in name.lower())
        for j, mod, meaning in ((4, "A1-A3", "A1-A3 product stage"), (5, "C3", "C3 waste processing at end of life"),
                                (6, "C4", "C4 disposal"), (7, "D", "D benefits and loads beyond the system boundary")):
            v = fnum(r[j])
            if v is None or (j > 4 and v == 0):
                continue
            yield row("dk_br18_table7_2025", f"BR18 Table 7 > {dtype}", f"{name} · module {mod}", "Denmark", 2025,
                      unit or "unit", v, "3", "Life-cycle (LCA)", {"Module": meaning, **base}, hint)


PARSERS.append(p_br18_table7)


# ═══════════════════════════════════════════════════════════════════════════════
# 6. Product footprints: The Carbon Catalogue (CC0) and Boavizta IT devices (ODbL)
# ═══════════════════════════════════════════════════════════════════════════════

def _share(x):
    v = fnum(x)
    return f"{v:.0%}" if v is not None else None


@robust
def p_carbon_catalogue():
    f = first_file("carbon_catalogue", (".xlsx",))
    if f is None:
        return
    for r in _calamine(f).get_sheet_by_name("Product Level Data").to_python()[1:]:
        v = fnum(r[12])
        name = clean(r[3])
        if v is None or not name:
            continue
        yr = fnum(r[1])
        yield row("carbon_catalogue", f"Carbon Catalogue > {clean(r[9])}", f"{name} ({clean(r[5])})", clean(r[6]),
                  int(yr) if yr else None, "product (functional unit in the name)", v, "3", "Life-cycle (LCA)",
                  {"PCF id": clean(r[0]), "Product detail": clean(r[4])[:300], "Company": clean(r[5]),
                   "Product weight (kg)": fnum(r[10]), "Carbon intensity (kg CO2e/kg)": fnum(r[13]),
                   "Protocol": clean(r[14]), "Upstream share": _share(r[19]), "Operations share": _share(r[20]),
                   "Downstream share": _share(r[21]), "GICS industry": clean(r[8]),
                   "Note": "Company-reported product footprint (CDP); use for screening and examples, not as a generic factor."},
                  f"{clean(r[9])} {clean(r[8])}")


PARSERS.append(p_carbon_catalogue)

BOAVIZTA_LOC = {"WW": "World", "EU": "Europe", "US": "United States", "FR": "France", "DE": "Germany", "CN": "China"}


@robust
def p_boavizta():
    f = first_file("boavizta_footprint_data", (".csv",))
    if f is None:
        return
    for r in csv.DictReader(io.StringIO(f.read_text(encoding="utf-8"))):
        v = fnum(r.get("gwp_total"))
        if v is None:
            continue
        m = re.search(r"(19|20)\d{2}", r.get("report_date") or "")
        loc = clean(r.get("use_location"))
        yield row("boavizta_footprint_data", f"Boavizta IT devices > {clean(r['category'])} > {clean(r['subcategory'])}",
                  f"{clean(r['manufacturer'])} {clean(r['name'])}", BOAVIZTA_LOC.get(loc, loc or "World"),
                  int(m.group(0)) if m else None, "device (whole life cycle)", v, "3", "Life-cycle (LCA)",
                  {"Lifetime (years)": fnum(r.get("lifetime")), "Yearly energy use (kWh)": fnum(r.get("yearly_tec")),
                   "Use phase share": _share(r.get("gwp_use_ratio")),
                   "Manufacturing share": _share(r.get("gwp_manufacturing_ratio")),
                   "Transport share": _share(r.get("gwp_transport_ratio")), "End-of-life share": _share(r.get("gwp_eol_ratio")),
                   "Uncertainty (+/-)": _share(r.get("gwp_error_ratio")), "Weight (kg)": fnum(r.get("weight")),
                   "Screen size (inch)": fnum(r.get("screen_size")), "Source": clean(r.get("sources")),
                   "Note": "Manufacturer's product carbon footprint for the whole device life (use phase in the stated region)."},
                  "computers and electronic equipment")


PARSERS.append(p_boavizta)


# ═══════════════════════════════════════════════════════════════════════════════
# 7. CONCITO web table: values the downloadable Big Climate Database file leaves empty
# ═══════════════════════════════════════════════════════════════════════════════

CONCITO_COUNTRIES = {"DK": "Denmark", "GB": "United Kingdom", "NL": "Netherlands", "FR": "France", "ES": "Spain"}


def _unmojibake(s: str) -> str:
    if "Ã" in s or "Â" in s:
        try:
            return s.encode("latin-1").decode("utf-8")
        except UnicodeError:
            return s
    return s


@robust
def p_concito_web():
    f = first_file("concito_big_climate_database_web", (".html",))
    x = first_file("concito_big_climate_database", (".xlsx",))
    if f is None or x is None:
        return
    import openpyxl

    wb = openpyxl.load_workbook(x, read_only=True, data_only=True)
    have = set()
    for code in CONCITO_COUNTRIES:
        for r in list(wb[code].iter_rows(values_only=True))[1:]:
            if r and r[0] and isinstance(r[5], (int, float)):
                have.add((code, str(r[0]).strip()))
    page = f.read_text(encoding="utf-8")
    for k, tr in enumerate(re.findall(r"<tr[^>]*>(.*?)</tr>", page, re.S), start=1):
        provenance.here(f, "HTML table", k)  # the k-th <tr> of the saved page
        c = [_unmojibake(html.unescape(re.sub(r"<[^>]+>", "", td)).strip()) for td in re.findall(r"<td[^>]*>(.*?)</td>", tr, re.S)]
        if len(c) < 11 or c[1] not in CONCITO_COUNTRIES:
            continue
        rid = c[10].rsplit("-", 1)[0]
        v = fnum(c[3])
        if v is None or (c[1], rid) in have:
            continue
        stages = dict(zip(("Agriculture", "iLUC", "Food processing", "Packaging", "Transport", "Retail"),
                          (fnum(y) for y in c[4:10])))
        yield row("concito_big_climate_database_web", c[2], c[0], CONCITO_COUNTRIES[c[1]], 2024, "kg of food", v, "",
                  "Life-cycle (LCA)",
                  {**stages, "Id": c[10],
                   "Data quality": "Shown on thebigclimatedatabase.com but empty in the downloadable v1.2 file for this "
                                   "country, so use with care."}, "food")


PARSERS.append(p_concito_web)



# ═══════════════════════════════════════════════════════════════════════════════
# 8. Transport: fueleconomy.gov vehicles and EPA SmartWay carriers (US public domain)
# ═══════════════════════════════════════════════════════════════════════════════

@robust
def p_fueleconomy():
    f = first_file("us_fueleconomy_vehicles", (".zip",))
    if f is None:
        return
    z = zipfile.ZipFile(f)
    with z.open(next(n for n in z.namelist() if n.endswith(".csv"))) as fh:
        for r in csv.DictReader(io.TextIOWrapper(fh, encoding="utf-8")):
            g = fnum(r.get("co2TailpipeGpm"))
            if not g or g <= 0:
                continue  # battery-electric and fuel-cell vehicles have no tailpipe CO2
            year = int(r["year"])
            engine = ", ".join(x for x in (f"{clean(r.get('displ'))} L" if fnum(r.get("displ")) else "",
                                            clean(r.get("trany")), clean(r.get("drive"))) if x)
            alt = fnum(r.get("co2TailpipeAGpm"))
            yield row("us_fueleconomy_vehicles", f"US vehicles (fueleconomy.gov) > {clean(r.get('VClass'))}",
                      f"{year} {clean(r['make'])} {clean(r['model'])} ({engine}; {clean(r.get('fuelType'))})",
                      "United States", year, "mile", g / 1000, "1", "Activity-based",
                      {"Combined fuel economy (mpg)": fnum(r.get("comb08")), "City (mpg)": fnum(r.get("city08")),
                       "Highway (mpg)": fnum(r.get("highway08")), "Fuel type": clean(r.get("fuelType")),
                       "Vehicle class": clean(r.get("VClass")), "Cylinders": fnum(r.get("cylinders")),
                       "Alternative fuel tailpipe CO2 (g/mile)": alt if alt and alt > 0 else None,
                       "Electric consumption (kWh/100 mi, plug-in hybrids)": fnum(r.get("combE")) or None,
                       "Vehicle id (fueleconomy.gov)": clean(r.get("id")),
                       "Gases": "Tailpipe CO2 only (EPA label value); no CH4/N2O and no upstream fuel production"},
                      "passenger car road vehicle")


PARSERS.append(p_fueleconomy)

SMARTWAY_HINT = {"Truck": "road freight truck", "Logistics": "freight logistics", "Rail": "rail freight",
                 "Barge": "inland waterway barge freight", "Air": "air freight"}


@robust
def p_smartway():
    f = first_file("us_epa_smartway_carriers_2022", (".xlsx",))
    if f is None:
        return
    rows = _calamine(f).get_sheet_by_name("All").to_python()
    hi = next(i for i, r in enumerate(rows[:30]) if clean(r[0]) == "Carrier Fleet Name")
    h = [clean(x) for x in rows[hi]]
    ix = {k: h.index(k) for k in h if k}
    out = []
    for r in rows[hi + 1:]:
        name = clean(r[0])
        if not name:
            continue
        mode, cat = clean(r[ix["Mode"]]), clean(r[ix["SmartWay Ranking Category"]])
        base = {"Mode": mode, "SmartWay category": cat, "Fleet type": clean(r[ix["Fleet Type"]]),
                "SCAC": clean(r[ix["SCAC"]]), "US DOT": clean(r[ix["US DOT"]]),
                "Gases": "CO2 only (SmartWay carrier data)", "Note": "Carrier-specific value for data year 2022."}
        for col, unit, label in (("g/m CO2", "vehicle-mile", "per mile"), ("g/tm CO2", "short ton-mile", "per ton-mile")):
            v = fnum(r[ix[col]])
            if not v:
                continue
            rank = fnum(r[ix.get(col + " Rank", ix[col])]) if (col + " Rank") in ix else None
            out.append(row("us_epa_smartway_carriers_2022", f"SmartWay carriers > {mode} > {cat}",
                           f"{name} ({mode.lower()} carrier, {label})", "United States", 2022, unit, v / 1000,
                           "3 (cat. 4/9)", "Activity-based", {**base, "SmartWay rank (1 best - 5)": rank},
                           SMARTWAY_HINT.get(mode, "freight")))
    yield from flag_far_above_median(out, lambda r: (r["category"].split(" > ")[1], r["unit"]))


PARSERS.append(p_smartway)


# ═══════════════════════════════════════════════════════════════════════════════
# 9. Europe: Eurostat GHG intensity per value added, EEA electricity intensity (CC BY 4.0 / EEA reuse)
# ═══════════════════════════════════════════════════════════════════════════════

EUROSTAT_GEO = {"EL": "Greece", "EU27_2020": "European Union (27)", "UK": "United Kingdom", "XK": "Kosovo"}


def _nace_titles() -> dict:
    """Official NACE Rev. 2 titles (Eurostat): the intensity file uses Rev. 2 codes (env_ac_aeint_r2)."""
    try:
        from nace_mapping import load_nace

        return {k: v["title"] for k, v in load_nace(RAW.parent).items()}
    except Exception:  # noqa: BLE001
        return {}


# Eurostat aggregates that are not a single NACE heading
_EUROSTAT_NACE_LABELS = {
    "TOTAL": "All NACE activities",
    "L68A": "Imputed rents of owner-occupied dwellings",
    "G-U_X_H": "Services, except transportation and storage",
}


@robust
def p_eurostat_aeint():
    f = first_file("eurostat_env_ac_aeint_r2", (".csv",))
    if f is None:
        return
    titles = _nace_titles()

    def label(code: str) -> str:
        if code in _EUROSTAT_NACE_LABELS:
            return _EUROSTAT_NACE_LABELS[code]
        parts = re.findall(r"([A-U])(\d{2})?", code.replace("_", "-"))
        names = []
        for sec, div in parts[:2]:
            t = titles.get(div) if div else titles.get(sec)
            names.append(t or f"{sec}{div or ''}")
        names = list(dict.fromkeys(names))
        names = names[:1] + [n[:1].lower() + n[1:] for n in names[1:]]  # "Manufacture of food ... to manufacture of"
        text = " to ".join(names) if "-" in code else " and ".join(names)
        return text[:1].upper() + text[1:]

    for r in csv.DictReader(io.StringIO(f.read_text(encoding="utf-8-sig"))):
        v = fnum(r.get("OBS_VALUE"))
        if v is None:
            continue
        code, geo = r["nace_r2"], r["geo"]
        yield row("eurostat_env_ac_aeint_r2", "Eurostat GHG intensity per value added",
                  f"{label(code)} (NACE {code}), direct GHG per EUR of value added", EUROSTAT_GEO.get(geo, geo),
                  int(r["TIME_PERIOD"]), "EUR gross value added", v / 1000, "1 (direct, of the industry)",
                  "Intensity per value added",
                  {"NACE Rev. 2 code": code, "Flag": r.get("OBS_FLAG") or None, "Unit (published)": "g CO2e per EUR, current prices",
                   "Note": "Direct emissions of the industry divided by its gross value added (residence principle). "
                           "Not a supply-chain factor and not per EUR of revenue or spend."}, "")


PARSERS.append(p_eurostat_aeint)


@robust
def p_eea_intensity():
    f = first_file("eea_ghg_intensity_electricity", (".csv",))
    if f is None:
        return
    rows = list(csv.reader(io.StringIO(f.read_text(encoding="utf-8-sig"))))
    h = rows[0]
    for r in rows[1:]:
        country = clean(r[-1])
        for j, y in enumerate(h[:-1]):
            v = fnum(r[j]) if j < len(r) else None
            if v is None or not re.fullmatch(r"\d{4}", y.strip()):
                continue
            yield row("eea_ghg_intensity_electricity", "EEA GHG emission intensity of electricity generation",
                      f"Electricity generation, {country} (EEA ENER 038)", country, int(y), "kWh", v / 1000,
                      "2 (location-based)", "Grid intensity",
                      {"Unit (published)": "g CO2e per kWh of gross electricity generation",
                       "Note": "Emissions of power plants per kWh generated (not consumed): no imports, no grid losses."},
                      "electricity")


PARSERS.append(p_eea_intensity)


# ═══════════════════════════════════════════════════════════════════════════════
# 10. Chemicals: Cullen et al. 2024 (CC BY 4.0)
# ═══════════════════════════════════════════════════════════════════════════════

def _chem(name: str) -> str:
    name = clean(name)
    return name[:1] + name[1:].lower() if name.isupper() else name


CULLEN_NOTE = ("Cradle-to-gate kg CO2e per kg of product (GWP100) from Cullen et al., Nature Chemical Engineering 1 (2024); "
               "the GWP set is not stated in the data record. Process recipes behind the model come from IHS (S&P Global).")


@robust
def p_cullen_chemicals():
    f = first_file("cullen_chemicals_process_efs", (".csv",))
    if f is not None:
        for r in csv.DictReader(io.StringIO(f.read_text(encoding="utf-8-sig"))):
            v = fnum(r.get("Total"))
            if v is None:
                continue
            parts = {k: rnd(fnum(r.get(k)), 4) for k in ("Direct Utilities", "Indirect Utilities", "Feedstock",
                                                          "Primary chemicals", "Direct Process", "Intermediates")}
            yield row("cullen_chemicals_process_efs", "Chemicals (Cullen et al. 2024) > production routes",
                      f"{_chem(r['Product'])}, route: {_chem(r['Process'])}", "Global", 2024, "kg", v, "3",
                      "Life-cycle (LCA)",
                      {"Uncertainty (+/-, kg CO2e/kg)": rnd(fnum(r.get("Total uncertainty")), 3),
                       **{f"{k} (kg CO2e/kg)": x for k, x in parts.items()}, "Allocation": "mass", "Source note": CULLEN_NOTE},
                      "chemical")
    f = first_file("cullen_chemicals_country_efs", (".csv",))
    if f is not None:
        year = "2020"
        parts: dict = {}
        part_rows: dict = {}
        totals = []
        with open(f, encoding="utf-8-sig") as fh:
            for r in csv.DictReader(fh):
                v = fnum(r.get(year))
                key = (r["PRODUCT"], r["COUNTRY/TERRITORY"])
                if r["Type"] == "Total":
                    if v and v > 0:
                        totals.append((key, v, fnum(r.get(f"{year} uncertainty")), provenance.ref_of(r)))
                elif v:
                    parts.setdefault(key, {})[f"{r['Type']} (kg CO2e/kg)"] = rnd(v, 4)
                    part_rows.setdefault(key, []).append(provenance.ref_of(r))
        for (prod, country), v, unc, ref in totals:
            provenance.at(ref)  # the "Total" row; its part rows are in "Source rows"
            yield row("cullen_chemicals_country_efs", "Chemicals (Cullen et al. 2024) > production by country",
                      f"{_chem(prod)}, average production in {clean(country).title()}", clean(country).title(),
                      int(year), "kg", v, "3", "Life-cycle (LCA)",
                      {"Uncertainty (+/-, kg CO2e/kg)": rnd(unc, 3), **parts.get((prod, country), {}),
                       "Source rows": provenance.span([ref, *part_rows.get((prod, country), [])]),
                       "Year": "2020 (the file also has 1978-2050; later years are projections)", "Source note": CULLEN_NOTE},
                      "chemical")


PARSERS.append(p_cullen_chemicals)


# ═══════════════════════════════════════════════════════════════════════════════
# 11. UK spend-based multipliers 1997-2023 (Defra / University of Leeds, OGL)
# ═══════════════════════════════════════════════════════════════════════════════

@robust
def p_defra_multipliers():
    f = first_file("uk_defra_spend_multipliers_1997_2023", (".ods",))
    if f is None:
        return
    wb = _calamine(f)
    for kind, sheet, co2_sheet, vat in (("SIC", "GHG_SIC_multipliers", "CO2_SIC_multipliers", "excluding VAT"),
                                        ("COICOP", "GHG_COICOP_multipliers", "CO2_COICOP_multipliers", "including VAT")):
        rows = wb.get_sheet_by_name(sheet).to_python()
        co2 = {clean(r[0]): r for r in wb.get_sheet_by_name(co2_sheet).to_python()}
        hi = next(i for i, r in enumerate(rows[:20]) if clean(r[0]).startswith(f"{kind} code"))
        years = [(j, int(fnum(y))) for j, y in enumerate(rows[hi]) if j > 1 and fnum(y)]
        for r in rows[hi + 1:]:
            ref = provenance.ref_of(r)  # the GHG sheet's row (the CO2 sheet's row is only looked up)
            code, name = clean(r[0]), clean(r[1])
            if not code or not name:
                continue
            code = code[:-2] if code.endswith(".0") else code
            c2 = co2.get(clean(r[0]))
            for j, y in years:
                v = fnum(r[j]) if j < len(r) else None
                if v is None:
                    continue
                provenance.at(ref)
                yield row("uk_defra_spend_multipliers_1997_2023", f"UK spend-based multipliers > by {kind}",
                          f"{name} ({kind} {code})", "United Kingdom", y, f"GBP ({vat}, current prices)", v,
                          "3 (cat. 1/2, spend-based)", "Spend-based",
                          {"Data quality": "Use with care: an unusually high multiplier, usually from a very small household "
                                          "spend in this category and year." if v > 20 else None,
                           f"{kind} code": code, "CO2 only (kg CO2/GBP)": fnum(c2[j]) if c2 and j < len(c2) else None,
                           "Basis": f"Full supply chain of UK final demand, current prices, {vat}"},
                          "household spend" if kind == "COICOP" else "")


PARSERS.append(p_defra_multipliers)


# ═══════════════════════════════════════════════════════════════════════════════
# 12. Australia NGA Factors 2026 (CC BY 4.0; Internet Archive copy of the official file)
# ═══════════════════════════════════════════════════════════════════════════════

@robust
def p_nga_2026():
    f = first_file("au_dcceew_nga_factors", (".xlsx",))
    if f is None:
        return
    wb = _calamine(f)
    src, yr = "au_dcceew_nga_factors", 2026
    gwp = "AR5 GWP100 (NGA Factors 2026)"
    for sheet, scope in (("Energy - Scope 1 ", "1"), ("Energy - Scope 3", "3")):
        rows = wb.get_sheet_by_name(sheet).to_python()
        hi = next(i for i, r in enumerate(rows[:10]) if clean(r[0]).startswith("Fuel Type"))
        for r in rows[hi + 1:]:
            ftype, fuel = clean(r[0]), clean(r[1])
            if not fuel:
                continue
            if scope == "1":
                per_gj, gj, gj_unit, per_unit, unit_txt = fnum(r[5]), fnum(r[6]), clean(r[7]), fnum(r[8]), clean(r[9])
                gas = {"CO2 (kg CO2-e/GJ)": fnum(r[2]), "CH4 (kg CO2-e/GJ)": fnum(r[3]), "N2O (kg CO2-e/GJ)": fnum(r[4])}
            else:
                per_gj, gj, gj_unit, per_unit, unit_txt = fnum(r[2]), fnum(r[3]), clean(r[4]), fnum(r[5]), clean(r[6])
                gas = {"Source table": clean(r[8]) if len(r) > 8 else None}
            unit = unit_txt.split("/")[-1].strip() if "/" in unit_txt else ""
            label = "combustion (scope 1)" if scope == "1" else "upstream extraction, production and transport (scope 3)"
            base = {**gas, "Energy content": f"{gj:g} {gj_unit}" if gj else None, "GWP": gwp,
                    "Copy": "Internet Archive capture of the official DCCEEW file (dcceew.gov.au unreachable from here)"}
            if per_unit is not None and unit:
                yield row(src, f"NGA Factors 2026 > {ftype}", f"{fuel}, {label}", "Australia", yr, unit, per_unit,
                          scope, "Activity-based", base, "fuel")
            if per_gj is not None:
                yield row(src, f"NGA Factors 2026 > {ftype}", f"{fuel}, {label}, per GJ", "Australia", yr, "GJ", per_gj,
                          scope, "Activity-based", base, "fuel")
    rows = wb.get_sheet_by_name("Table 1").to_python()
    for r in rows[3:]:
        state = clean(r[0])
        if not state or fnum(r[1]) is None:
            continue
        for j, scope, what in ((1, "2 (location-based)", "consumption (scope 2)"),
                               (2, "3", "transmission and distribution losses and upstream fuel (scope 3)")):
            v = fnum(r[j])
            if v is not None:
                yield row(src, "NGA Factors 2026 > Table 1 electricity (location-based)",
                          f"Electricity, {state}, {what}", f"Australia ({state})", yr, "kWh", v, scope, "Grid intensity",
                          {"GWP": gwp}, "electricity")
    rows = wb.get_sheet_by_name("Table 2").to_python()
    for r in rows[1:]:
        cells = [clean(x) for x in r]
        nums = [fnum(x) for x in r]
        if cells and cells[0] and any(n is not None for n in nums[1:]):
            v = next(n for n in nums[1:] if n is not None)
            yield row(src, "NGA Factors 2026 > Table 2 electricity (market-based)",
                      f"Electricity, {cells[0]} (market-based residual mix)", "Australia", yr, "kWh", v,
                      "2 (market-based)", "Grid intensity", {"GWP": gwp, "Table row": " | ".join(c for c in cells if c)[:200]},
                      "electricity")


PARSERS.append(p_nga_2026)



# ═══════════════════════════════════════════════════════════════════════════════
# 13. More years of existing sources: Japan supplier factors R04-R07, AIB 2022-2024, CER (Australia)
# ═══════════════════════════════════════════════════════════════════════════════

JP_YEARS = {"r07": 2023, "r06": 2022, "r05": 2021, "r04": 2020}  # file for FYn+1 reporting holds FYn results


def _jp_file(sid: str, fy: int):
    f = first_file(sid, (".xlsx",))
    if f is None:
        return
    wb = _calamine(f)
    rows = wb.get_sheet_by_name(wb.sheet_names[0]).to_python()
    base = {"Gases": "CO2 only", "Original unit": "t-CO2/kWh",
            "Use": f"FY{fy + 1} inventories under the Act on Promotion of Global Warming Countermeasures (FY{fy} results)"}
    cat_r = "電気事業者別排出係数 (electricity supplier factors) > 小売電気事業者 (retail suppliers)"
    cat_g = "電気事業者別排出係数 (electricity supplier factors) > 一般送配電事業者 (grid operators)"
    hi = next(i for i, r in enumerate(rows[:20]) if clean(r[0]) == "登録番号")
    new_layout = clean(rows[hi][2]) == "メニュー名"
    sect, reg, name = "retail", "", ""

    def out(cat, who, v, lab, extra):
        d = dict(base, **{"Factor type": lab}, **{k: x for k, x in extra.items() if x not in (None, "")})
        return row(sid, cat, f"{who} - {lab}", "Japan", fy, "kWh", v * 1000, "2 (market-based)", "Grid intensity",
                   d, "electricity")

    for r in rows[hi + 2:]:
        cells = [clean(x) for x in r] + [""] * 8
        c0 = cells[0]
        if c0.startswith("【一般送配電事業者】"):
            sect = "grid"
            continue
        joined = " ".join(cells[:3])
        for key, label, scope in (("全国平均係数", "全国平均係数 (national average factor)", "2 (location-based)"),
                                  ("代替値", "代替値 (substitute value for suppliers without own factor)", "2 (market-based)")):
            if key in joined:
                v = next((fnum(x) for x in cells[1:4] if fnum(x) is not None), None)
                if v is not None:
                    yield row(sid, "電気事業者別排出係数 (electricity supplier factors)", label, "Japan", fy, "kWh",
                              v * 1000, scope, "Grid intensity", base, "electricity")
                break
        else:
            if sect == "retail":
                if re.match(r"^[A-Z]\d{4}", c0):
                    reg, name = c0, cells[1]
                if not name:
                    continue
                if new_layout:
                    menu, basic, adj, rate, reason = cells[2], fnum(cells[3]), fnum(cells[4]), cells[5], cells[6]
                else:
                    basic, menu, adj, rate, reason = fnum(cells[2]), cells[3], fnum(cells[4]), cells[5], cells[6]
                who = f"{name}, {menu}" if menu else name
                extra = {"Registration no.": reg, "Menu": menu, "Capture rate (%)": rate if fnum(rate) is not None else None,
                         "Reason not captured": reason, "Substitute value": "yes" if "※" in " ".join(cells[2:5]) else None}
                if basic is not None:
                    yield out(cat_r, name if not new_layout else who, basic, "基礎排出係数 (basic factor)", extra)
                if adj is not None:
                    yield out(cat_r, who, adj, "調整後排出係数 (adjusted factor)", extra)
            else:
                if not re.fullmatch(r"\d+(\.0)?", c0):
                    continue
                gname = cells[1]
                basic = fnum(cells[2])
                adj = fnum(cells[3]) if fnum(cells[3]) is not None else fnum(cells[4])
                for v, lab in ((basic, "基礎排出係数 (basic factor)"), (adj, "調整後排出係数 (adjusted factor)")):
                    if v is not None:
                        yield out(cat_g, gname, v, lab, {"Registration no.": c0.replace(".0", "")})


@robust
def p_jp_denki_years():
    for code, fy in JP_YEARS.items():
        yield from guarded(f"p_jp_denki_years[{code}]", _jp_file(f"jp_moe_denki_coefficient_{code}", fy))


PARSERS.append(p_jp_denki_years)


@robust
def p_aib_years():
    for yr in (2024, 2023, 2022):
        sid = f"aib_european_residual_mix_{yr}"
        f = first_file(sid, (".xlsx",))
        if f is None:
            continue
        wb = _calamine(f)
        if "CO2" in wb.sheet_names:
            mixes = ((2, "Residual mix (market-based, no certificates)"), (1, "Production mix"), (3, "Total supplier mix"))
            rows = wb.get_sheet_by_name("CO2").to_python()[1:]
        else:
            sheet = next(n for n in wb.sheet_names if n.startswith("Residual Mixes") and "," not in n and "Comparison" not in n)
            rows = wb.get_sheet_by_name(sheet).to_python()
            j = next(k for k, h in enumerate(rows[0]) if "CO2" in str(h))
            mixes = ((j, "Residual mix (market-based, no certificates)"),)
            rows = rows[1:]
        for r in rows:
            if not r or not clean(r[0]):
                continue
            for j, label in mixes:
                v = fnum(r[j]) if j < len(r) else None
                if not v:  # 0 or NA: the country has no residual mix (full disclosure) or no data
                    continue
                yield row(sid, "Electricity mixes (AIB)", label, clean(r[0]), yr, "kWh", v / 1000,
                          "2 (market-based)" if "Residual" in label else "2", "Grid intensity",
                          {"Note": "CO2 only (AIB publishes direct CO2 g/kWh)"}, "electricity")


PARSERS.append(p_aib_years)


@robust
def p_cer_generation():
    for sid, fy in (("au_cer_designated_generation_2024_25", "2024-25"), ("au_cer_designated_generation_2023_24", "2023-24")):
        d = RAW / sid
        files = sorted(x for x in d.iterdir() if x.is_file()) if d.is_dir() else []
        if not files:
            continue
        wb = _calamine(files[0])
        rows = wb.get_sheet_by_name(wb.sheet_names[0]).to_python()
        hi = next(i for i, r in enumerate(rows[:15]) if clean(r[0]) == "Reporting entity")
        h = [clean(x) for x in rows[hi]]
        ix = lambda pref: next(k for k, x in enumerate(h) if x.startswith(pref))  # noqa: E731
        ci, cmwh, cs1, cfuel = ix("Emission intensity"), ix("Electricity production (MWh)"), ix("Total scope 1"), ix("Primary fuel")
        for r in rows[hi + 1:]:
            name = clean(r[1])
            published, mwh, s1 = fnum(r[ci]), fnum(r[cmwh]), fnum(r[cs1])
            v = s1 / mwh if s1 and mwh else None  # CER rounds the intensity to 2 decimals; it equals scope 1 / MWh
            if not name or not v:
                continue
            state = clean(r[3])
            yield row(sid, f"CER designated generation facilities > {clean(r[cfuel]) or 'other'}",
                      f"Electricity from {name} ({clean(r[cfuel]).lower() or 'unknown fuel'}, {state})",
                      f"Australia ({state})" if state else "Australia", int(fy[:4]) + 1, "kWh", v, "2 (market-based)",
                      "Grid intensity",
                      {"Reporting entity": clean(r[0]), "Facility type": clean(r[2]), "Grid": clean(r[h.index("Grid")]),
                       "Grid connected": clean(r[h.index("Grid connected")]), "Generation (MWh)": fnum(r[cmwh]),
                       "Scope 1 emissions (t CO2-e)": s1, "Published intensity (t CO2-e/MWh, rounded)": published,
                       "Reporting year": f"financial year {fy} (July-June)",
                       "Use": "Facility-specific scope 1 emission intensity reported under NGER (t CO2-e/MWh = kg/kWh)."},
                      "electricity")


PARSERS.append(p_cer_generation)



# ═══════════════════════════════════════════════════════════════════════════════
# 14. OpenIO-Canada v2.12 (CC BY 4.0): 2023 factors with and without capital goods
# ═══════════════════════════════════════════════════════════════════════════════

@robust
def p_openio_v212():
    f = first_file("openio_canada_ef_v2_12", (".xlsx",))
    if f is None:
        return
    wb = _calamine(f)
    for sheet in wb.sheet_names:
        if not sheet.startswith("GHG per scope"):
            continue
        endo = "without" not in sheet
        rows = wb.get_sheet_by_name(sheet).to_python()
        h = [clean(x).lower() for x in rows[0]]
        ic, ip, it = h.index("commodity"), h.index("province"), h.index("total")
        scopes = {k: h.index(k) for k in ("scope 1", "scope 2", "scope 3") if k in h}
        model = "OpenIO-Canada v2.12, " + ("capital endogenized (includes infrastructure)" if endo else
                                           "without capital endogenization")
        for r in rows[1:]:
            v = fnum(r[it])
            if not r[ic] or v is None or v <= 0:
                continue
            d = {f"Of which {k}": rnd(fnum(r[j]) or 0.0, 6) for k, j in scopes.items()}
            d.update({"Price basis": "purchaser price, 2023 CAD", "Model": model,
                      "Indicator": "Climate change, short term (IMPACT World+, GWP100), kg CO2 eq", "Province code": clean(r[ip])})
            yield row("openio_canada_ef_v2_12", "Commodity (OpenIO-Canada)",
                      f"{clean(r[ic])}{'' if endo else ' (without capital goods)'}", clean(r[ip]), 2023,
                      "CAD (purchaser price)", v, "3", "Spend-based", d, "spend")


PARSERS.append(p_openio_v212)


# ═══════════════════════════════════════════════════════════════════════════════
# 14b. OpenIO-Canada v2.1 (CC BY 4.0): 2016 and 2017, computed by scripts/openio_v21_factors.py
# ═══════════════════════════════════════════════════════════════════════════════

@robust
def p_openio_v21():
    """CIRAIG published 2016 and 2017 only as v2.1 model tables; the script turns them into factors.

    Cells with less than 1 million CAD of output are left out (noise, as with EXIOBASE), and factors above 10x the
    commodity's median across provinces carry a "use with care" note (for example "natural gas" made in New
    Brunswick, 80 kg CO2e/CAD in 2017, where the province has almost no gas production).
    """
    import pandas as pd

    src = "openio_canada_v2_1"
    for y in (2016, 2017):
        p = RAW.parent / "free_sources" / "derived" / f"openio_canada_v2_1_{y}.csv"
        if not p.exists():
            continue
        d = pd.read_csv(p)
        d = d[(d.ghg_total_kg_per_cad > 0) & (d.output_cad >= 1e6)].copy()
        med = d.groupby("commodity").ghg_total_kg_per_cad.transform("median")
        many = d.groupby("commodity").ghg_total_kg_per_cad.transform("size") >= 3
        d["care"] = many & (d.ghg_total_kg_per_cad > 10 * med)
        for r in d.itertuples():
            provenance.here(p, None, int(r.Index) + 2)  # line in the derived CSV (header = line 1)
            det = {"Of which direct (the commodity's own emissions)": rnd(r.ghg_direct_kg_per_cad),
                   "CO2 (kg per CAD, supply chain)": rnd(r.co2_kg_per_cad),
                   "CH4 (kg per CAD, supply chain)": rnd(r.ch4_kg_per_cad),
                   "N2O (kg per CAD, supply chain)": rnd(r.n2o_kg_per_cad),
                   "Other gases (kg CO2e per CAD, halocarbons and CO from NPRI)": rnd(r.other_kgco2e_per_cad),
                   "GWP": "IMPACT World+ v1.30, climate change short term (GWP100): CO2 1, CH4 36, N2O 298 "
                          "(AR5 values with climate-carbon feedback, all methane counted as fossil)",
                   "Price basis": f"basic price, {y} CAD",
                   "Model": "OpenIO-Canada v2.1 (2021): no capital goods; international imports modelled with "
                            "Canadian technology (EXIOBASE linking came with v2.2)",
                   "GHG accounts year": str(int(r.ghg_accounts_year)),  # text, so the panel shows 2017, not 2,017
                   "Province output of this commodity (CAD)": rnd(r.output_cad, 4),
                   "How it was made": "CIRAIG published this year only as model tables (A, S, C). Computed here "
                                      "as C x S x (I - A)^-1 with scripts/openio_v21_factors.py; the weighted "
                                      "gases equal the total.",
                   "Province code": f"CA-{r.province}"}
            if r.care:
                det["Use with care"] = ("More than 10 times the median of this commodity across provinces; "
                                        "probably an artefact of small or misallocated output in the v2.1 tables.")
            yield row(src, "Commodity (OpenIO-Canada)", f"{r.commodity} (without capital goods)", f"CA-{r.province}",
                      y, "CAD (basic price)", float(r.ghg_total_kg_per_cad), "3", "Spend-based", det, "spend")


PARSERS.append(p_openio_v21)



# ═══════════════════════════════════════════════════════════════════════════════
# 15. Japan MOE emission unit database Ver.3.61 (PDL 1.0): input-output sectors and buildings per m2
# ═══════════════════════════════════════════════════════════════════════════════

# Japanese IO 2005 sector groups (first two digits of the 6-digit code) -> NACE division and English label
JIO_GROUPS = {
    "01": ("01", "agriculture: crops and livestock"), "02": ("02", "forestry"), "03": ("03", "fishing and aquaculture"),
    "06": ("08", "mining and quarrying"), "07": ("06", "coal, crude oil and natural gas"),
    "11": ("10", "food, beverages and tobacco"), "15": ("13", "textiles and apparel"), "16": ("16", "wood products"),
    "17": ("31", "furniture and fixtures"), "18": ("17", "pulp, paper and paper products"), "19": ("18", "printing"),
    "20": ("20", "chemicals"), "21": ("19", "petroleum and coal products"), "22": ("22", "plastic products"),
    "23": ("22", "rubber products"), "24": ("15", "leather products"),
    "25": ("23", "glass, cement, ceramics and stone products"), "26": ("24", "iron and steel"),
    "27": ("24", "non-ferrous metals"), "28": ("25", "fabricated metal products"), "30": ("28", "general machinery"),
    "31": ("28", "office and service machinery"), "32": ("27", "electrical machinery"),
    "33": ("26", "consumer electronics and communication equipment"), "34": ("26", "electronic components"),
    "35": ("29", "motor vehicles"), "36": ("30", "other transport equipment"), "37": ("26", "precision instruments"),
    "39": ("32", "other manufactured products"), "41": ("41", "construction and civil engineering"),
    "51": ("35", "electricity, gas and heat supply"), "52": ("36", "water supply, sewerage and waste"),
    "61": ("46", "wholesale and retail trade"), "62": ("64", "finance and insurance"), "64": ("68", "real estate"),
    "71": ("49", "transport"), "73": ("61", "post, telecommunications, broadcasting and information services"),
    "81": ("84", "public administration"), "82": ("85", "education and research"),
    "83": ("86", "health care and social work"), "84": ("94", "non-profit organisations"),
    "85": ("82", "business services"), "86": ("96", "personal and leisure services"), "89": ("32", "office supplies"),
}
# Finer divisions inside a group, by a word in the Japanese sector name
JIO_WORDS = [("金属鉱物", "07"), ("飲料", "11"), ("酒", "11"), ("たばこ", "12"), ("衣服", "14"), ("医薬品", "21"),
             ("下水", "37"), ("廃棄物", "38"), ("小売", "47"), ("保険", "65"), ("航空", "51"), ("水運", "50"),
             ("海運", "50"), ("倉庫", "52"), ("郵便", "53"), ("放送", "60"), ("情報サービス", "62"), ("ソフトウェア", "62"),
             ("インターネット", "63"), ("研究", "72"), ("介護", "88"), ("社会福祉", "88"), ("広告", "73"), ("賃貸", "77"),
             ("貸自動車", "77"), ("自動車修理", "45"), ("機械修理", "33"), ("宿泊", "55"), ("飲食", "56"),
             ("映画", "59"), ("興行", "90"), ("遊戯", "93"), ("競走", "92")]
JP_MOE_DB = "jp_moe_emission_unit_db_v361"


def jio_division(code: str, name: str) -> str | None:
    div = JIO_GROUPS.get(code[:2], (None, ""))[0]
    for word, d in JIO_WORDS:
        if word in name:
            return d
    return div


@robust
def p_jp_moe_db():
    f = first_file(JP_MOE_DB, (".xlsx",))
    if f is None:
        return
    wb = _calamine(f)
    note = ("Japan's official Scope 3 unit database (MOE Ver.3.61, 2026). The input-output values still come from the "
            "2005 Japanese input-output table (Nansai et al. 2012, 3EID), so prices are 2005 JPY.")
    for r in wb.get_sheet_by_name("5産連表DB").to_python()[60:]:
        code = r[1]
        if not isinstance(code, (int, float)) or not code:
            continue
        code = f"{int(code):06d}"
        name = clean(r[2]).replace("★", "")
        group = JIO_GROUPS.get(code[:2])
        if group is None or not name:
            continue  # unclassified sector and totals
        for j, price in ((5, "producer price"), (6, "purchaser price")):
            v = fnum(r[j])
            if v is None:
                continue
            yield row(JP_MOE_DB, f"Japan MOE unit database > input-output > {group[1]}",
                      f"{name} [{group[1]}] (Japan IO 2005 sector {code})", "Japan", 2005, f"1,000 JPY ({price}, 2005)",
                      v, "3 (cat. 1/2, spend-based)", "Spend-based",
                      {"Published unit": "t-CO2eq per million JPY (equal to kg per 1,000 JPY)", "Japan IO code": code,
                       "Group": group[1], "NACE division (approx.)": jio_division(code, name), "Note": note}, "")
    rows = wb.get_sheet_by_name("16建物【面積】").to_python()
    hi = next(i for i, r in enumerate(rows) if "事務所ビル" in [clean(x) for x in r])
    uses = {"事務所ビル": "office building", "卸・小売業": "wholesale and retail", "飲食店": "restaurant", "学校": "school",
            "ホテル・旅館": "hotel and inn", "病院": "hospital", "その他サービス業": "other services"}
    energy = {"電力": "electricity", "都市ガス": "city gas", "LPG": "LPG", "A重油": "fuel oil A", "灯油": "kerosene",
              "地域熱供給": "district heating", "合計": "total (representative value)"}
    head = [clean(x) for x in rows[hi]]
    for r in rows[hi + 1:]:
        lab = clean(r[2]) if len(r) > 2 else ""
        key = next((k for k in energy if lab.startswith(k)), None)
        if key is None:
            if lab == "":
                break
            continue
        for j, h in enumerate(head):
            if h in uses and fnum(r[j]) is not None:
                yield row(JP_MOE_DB, "Japan MOE unit database > buildings per floor area",
                          f"Building operation, {uses[h]}, {energy[key]} (per m2 of floor area per year)", "Japan", 2026,
                          "m2 floor area per year", fnum(r[j]) * 1000, "1/2 (building operation)", "Activity-based",
                          {"Published unit": "t-CO2 per m2 per year", "Building use (Japanese)": h, "Energy (Japanese)": lab,
                           "Note": "MOE table 16: annual emissions per m2 by building use; electricity uses the national average factor."},
                          "building")


PARSERS.append(p_jp_moe_db)



# ═══════════════════════════════════════════════════════════════════════════════
# 16. US EPA Supply Chain GHG Emission Factors v1.1.1 (2010-2016, public domain): CO2e from the gas split
# ═══════════════════════════════════════════════════════════════════════════════

@robust
def p_epa_v111():
    sid = "us_epa_supply_chain_ef_v1_1_1"
    f = first_file(sid, (".xlsx",))
    if f is None:
        return
    wb = _calamine(f)
    gwp = {"Carbon dioxide": 1, "Methane": 25, "Nitrous oxide": 298, "Other Greenhouse Gases": 1}  # AR4, as EPA
    for sheet in wb.sheet_names:
        m = re.fullmatch(r"(\d{4})_Detail_(Commodity|Industry)", sheet)
        if not m:
            continue
        year, kind = int(m.group(1)), m.group(2)
        acc: dict = {}
        for r in wb.get_sheet_by_name(sheet).to_python()[1:]:
            code, name, gas = clean(r[0]), clean(r[1]), clean(r[2])
            v = fnum(r[6])  # with margins (cradle to point of sale), purchaser price
            if not code or gas not in gwp or v is None:
                continue
            a = acc.setdefault(code, {"name": name, "gases": {}, "dq": fnum(r[7]), "refs": []})
            a["gases"][gas] = v
            a["refs"].append(provenance.ref_of(r))
        for code, a in acc.items():
            g = a["gases"]
            if "Carbon dioxide" not in g:
                continue
            total = sum(gwp[k] * v for k, v in g.items())
            provenance.at(a["refs"][0])  # the first gas row of this code; all rows used are in "Source rows"
            yield row(sid, f"US supply chain factors v1.1.1 > {kind.lower()} ({year})", f"{a['name']} ({code})",
                      "United States", year, "2018 USD, purchaser price", total, "3 (cat. 1/2, spend-based)",
                      "Spend-based",
                      {"Commodity or industry": kind, "BEA/USEEIO code": code,
                       "CO2, supply chain (kg CO2/USD, unweighted)": g.get("Carbon dioxide"),
                       "CH4, supply chain (kg CH4/USD, unweighted)": g.get("Methane"),
                       "N2O, supply chain (kg N2O/USD, unweighted)": g.get("Nitrous oxide"),
                       "Other GHGs (kg CO2e/USD as published, AR4)": g.get("Other Greenhouse Gases"),
                       "GWP of the total": "AR4 (CH4 25, N2O 298), computed here from EPA's gas split as EPA does",
                       "DQ reliability score (1 best - 5)": a["dq"], "Source rows": provenance.span(a["refs"]),
                       "Price basis": f"{year} data in 2018 USD, purchaser price, with margins"}, "spend")


PARSERS.append(p_epa_v111)



# ═══════════════════════════════════════════════════════════════════════════════
# 17. FAOSTAT livestock (CC BY 4.0): emissions per head, derived from FAO's emissions and animal numbers
# ═══════════════════════════════════════════════════════════════════════════════

FAO_LIVESTOCK = {"72254": "Enteric fermentation CH4", "72256": "Manure management CH4", "72306": "Manure management N2O",
                 "72300": "Manure left on pasture N2O", "72301": "Manure applied to soils N2O",
                 "72441": "Livestock total CH4", "72431": "Livestock total N2O", "5111": "Stocks"}


@robust
def p_faostat_livestock():
    sid = "faostat_emissions_livestock"
    f = first_file(sid, (".zip",))
    if f is None:
        return
    z = zipfile.ZipFile(f)
    name = next(n for n in z.namelist() if n.endswith("(Normalized).csv"))
    data: dict = {}
    lines: dict = {}  # (key, year) -> {element code: line number}
    file = None
    with z.open(name) as fh:
        for r in csv.DictReader(io.TextIOWrapper(fh, encoding="latin-1")):
            code = r["Element Code"]
            if code not in FAO_LIVESTOCK or int(r["Year"]) > 2024:  # later years are FAO projections
                continue
            v = fnum(r["Value"])
            if v is None:
                continue
            key = (r["Area Code"], clean(r["Area"]), clean(r["Item"]))
            data.setdefault(key, {}).setdefault(int(r["Year"]), {})[code] = v
            ref = provenance.ref_of(r)
            if ref:
                file = ref[0]
                lines.setdefault((key, int(r["Year"])), {})[code] = ref[2]
    for (acode, area, item), years in data.items():
        full = [y for y, d in years.items() if d.get("5111") and ("72441" in d or "72431" in d)]
        if not full:
            continue
        y = max(full)
        d = years[y]
        heads = d["5111"]
        ch4, n2o = d.get("72441", 0.0), d.get("72431", 0.0)  # kt per year
        total = (ch4 * 28 + n2o * 265) * 1e6 / heads
        if total <= 0:
            continue
        parts = {f"{FAO_LIVESTOCK[c]} (kg per head per year)": rnd(d[c] * 1e6 / heads, 4)
                 for c in ("72254", "72256", "72306", "72300", "72301") if c in d}
        ln = lines.get(((acode, area, item), y), {})
        provenance.at((file, None, ln.get("72441") or ln.get("72431") or ln.get("5111")))  # the CH4 total row
        yield row(sid, f"FAOSTAT livestock emissions per head > {item}",
                  f"{item}, livestock emissions per head per year (enteric fermentation and manure)", area, y,
                  "head of livestock per year", total, "1 (farm)", "Activity-based",
                  {"CH4, all livestock sources (kg CH4 per head, unweighted)": rnd(ch4 * 1e6 / heads, 4),
                   "N2O, all livestock sources (kg N2O per head, unweighted)": rnd(n2o * 1e6 / heads, 4), **parts,
                   "Animals (head)": round(heads), "Area type": "Regional aggregate (FAO)" if int(acode) >= 5000 else None,
                   "Source rows": provenance.span(ln.values()),
                   "How it was made": "FAOSTAT emissions (kt CH4 and N2O, IPCC methods as applied by FAO) divided by the "
                                      "animal stock of the same year; CO2e with AR5 GWP100 (CH4 28, N2O 265) as FAOSTAT uses",
                   "Boundary": "Enteric fermentation and manure (management, pasture, applied to soils); no feed, energy or land use."},
                  "livestock farm")


PARSERS.append(p_faostat_livestock)



# NGA 2026, further tables: (sheet, scope, category, {column header start: (unit, multiplier to kg)}, sector hint)
NGA_TABLES = [
    ("Table 3", "2 (location-based)", "Table 3 electricity grids", {"Emission factor": ("kWh", 1)}, "electricity"),
    ("Table 16", "3", "Table 16 waste to landfill", {"Scope 3 emission factor": ("t waste", 1000)}, "waste landfill"),
    ("Table 17", "1", "Table 17 wastewater treatment", {"Emission factors": ("person per year", 1000)}, "wastewater treatment"),
    ("Table 18", "1", "Table 18 waste incineration", {"Emission factors": ("t waste", 1000)}, "waste incineration"),
    ("Table 19", "1", "Table 19 biological treatment of waste", {"Scope 1 emission factors": ("t waste", 1000)}, "waste composting"),
    ("Table 27", "1", "Table 27 rice cultivation", {"Scope 1 emission factor": ("ha", 1000)}, "rice farming"),
    ("Table 28", "1", "Table 28 inorganic fertiliser", {"Emission factor (t CO2-e": ("t N applied", 1000)}, "fertiliser farming"),
    ("Table 32", "1", "Table 32 urea application", {"Scope 1 emission factor": ("t urea", 1000)}, "fertiliser farming"),
    ("Table 33", "1", "Table 33 forest clearing", {"Primary Clearing": ("ha", 1000), "Secondary Clearing": ("ha", 1000),
                                                    "Ongoing decay": ("ha per year", 1000)}, "forestry land clearing"),
    ("Table 34", "1", "Table 34 forest regeneration (removals)", {"Regeneration": ("ha per year", 1000)}, "forestry"),
    ("Table 40", "3", "Table 40 transmission and distribution losses", {"Transmission and distribution": ("kWh", 1)}, "electricity"),
]
NGA_LIVESTOCK = {"Table 20": "Beef cattle on pasture", "Table 21": "Feedlot beef cattle", "Table 22": "Dairy cattle",
                 "Table 23": "Sheep", "Table 24": "Pigs", "Table 25": None, "Table 26": None}


@robust
def p_nga_2026_more():
    f = first_file("au_dcceew_nga_factors", (".xlsx",))
    if f is None:
        return
    wb = _calamine(f)
    src, yr, gwp = "au_dcceew_nga_factors", 2026, "AR5 GWP100 (NGA Factors 2026)"
    for sheet, scope, cat, cols, hint in NGA_TABLES:
        rows = wb.get_sheet_by_name(sheet).to_python()
        h = [clean(x) for x in rows[1]]
        use = [(j, h[j], unit, mult) for j in range(1, len(h)) for start, (unit, mult) in cols.items() if h[j].startswith(start)]
        for r in rows[2:]:
            label = clean(r[0])
            if not label:
                continue
            for j, head, unit, mult in use:
                v = fnum(r[j]) if j < len(r) else None
                if v is None:
                    continue
                act = label if len(use) == 1 else f"{label}, {head.split('(')[0].strip().lower()}"
                yield row(src, f"NGA Factors 2026 > {cat}", act, "Australia", yr, unit, v * mult, scope, "Activity-based",
                          {"Published": f"{head}: {r[j]}", "GWP": gwp}, hint)
    for sheet, animal in NGA_LIVESTOCK.items():
        rows = wb.get_sheet_by_name(sheet).to_python()
        states = [clean(x) for x in rows[1]]
        current, gases = animal, {}
        for r in rows[2:]:
            lab = clean(r[0])
            if lab and all(fnum(x) is None for x in r[1:]):
                current = f"Poultry, {lab.lower()}" if sheet == "Table 26" else lab  # sub-heading (tables 25 and 26)
                gases = {}
                continue
            if lab in ("CH4", "N2O"):
                gases[lab] = r
                continue
            if lab.startswith("CO2") and current:
                ref = provenance.ref_of(r)  # the CO2-e row holds the published value
                used = provenance.span([provenance.ref_of(g) for g in gases.values()] + [ref])
                for j, st in enumerate(states):
                    v = fnum(r[j]) if j < len(r) and j > 0 else None
                    if not st or v is None:
                        continue
                    d = {"CH4 (kg CH4 per head, unweighted)": fnum(gases.get("CH4", [None] * 20)[j]),
                         "N2O (kg N2O per head, unweighted)": fnum(gases.get("N2O", [None] * 20)[j]),
                         "Table": sheet, "GWP": gwp, "Source rows": used}
                    provenance.at(ref)
                    yield row(src, "NGA Factors 2026 > livestock implied emission factors",
                              f"{current}, emissions per head per year ({st})", f"Australia ({st})", yr,
                              "head of livestock per year", v, "1", "Activity-based", d, "livestock farm")


PARSERS.append(p_nga_2026_more)



# ═══════════════════════════════════════════════════════════════════════════════
# 18. Climate TRACE industry, mining and refining assets (CC BY 4.0): emissions per unit of output
# ═══════════════════════════════════════════════════════════════════════════════

# subsector file -> (English label, unit of output, NACE division)
CT_SUBSECTORS = {
    "iron-and-steel": ("iron and steel plant", "t steel", "24"), "cement": ("cement plant", "t cement", "23"),
    "aluminum": ("alumina refinery or aluminium smelter", "t alumina or aluminium", "24"),
    "chemicals": ("chemical plant (ammonia, methanol, soda ash)", "t chemical", "20"),
    "petrochemical-steam-cracking": ("steam cracker (petrochemicals)", "t high-value chemicals", "20"),
    "glass": ("glass plant", "t glass", "23"), "lime": ("lime plant", "t lime", "23"),
    "pulp-and-paper": ("pulp and paper mill", "t pulp and paper", "17"),
    "oil-and-gas-refining": ("oil refinery", "barrel of crude processed", "19"),
    "coal-mining": ("coal mine", "t coal", "05"), "bauxite-mining": ("bauxite mine", "t bauxite ore", "07"),
    "copper-mining": ("copper mine", "t copper ore", "07"), "iron-mining": ("iron ore mine", "t iron ore", "07"),
}


def _ct_assets(sid: str, z, name: str, sub: str):
    label, unit, _ = CT_SUBSECTORS[sub]
    version = re.search(r"_v([\d_]+)\.csv$", name).group(1).replace("_", ".")
    agg = defaultdict(lambda: [0.0, 0.0, 0, 0.0])
    meta = {}
    lines = defaultdict(list)  # (asset, year) -> line numbers of its monthly rows
    file = None
    with z.open(name) as fh:
        rd = csv.reader(io.TextIOWrapper(fh, encoding="utf-8"))
        ix = {c: i for i, c in enumerate(next(rd))}
        for r in rd:
            if r[ix["gas"]] != "co2e_100yr":
                continue
            try:
                e, a = float(r[ix["emissions_quantity"]] or 0), float(r[ix["activity"]] or 0)
            except ValueError:
                continue
            key = (r[ix["source_id"]], int(r[ix["start_time"]][:4]))
            ref = provenance.ref_of(r)
            if ref:
                file = ref[0]
                lines[key].append(ref[2])
            v = agg[key]
            v[0] += e
            v[1] += a
            v[2] += 1
            v[3] = fnum(r[ix["capacity"]]) or v[3]
            meta[r[ix["source_id"]]] = (r[ix["source_name"]], r[ix["iso3_country"]], r[ix["source_type"]])
    full = defaultdict(int)
    for (asset, y), v in agg.items():
        if v[2] == 12:
            full[y] += 1
    if not full:
        return
    year = max(y for y, n in full.items() if n >= 0.5 * max(full.values()))
    for (asset, y), (e, a, months, cap) in agg.items():
        if y != year or months != 12 or a <= 0 or e <= 0:
            continue
        plant, iso3, kind = meta[asset]
        kind = clean(kind)
        ln = lines.get((asset, y), [])
        provenance.at((file, None, ln[0] if ln else None))  # the first month; all twelve are in "Source rows"
        plural = {"oil refinery": "oil refineries", "chemical plant (ammonia, methanol, soda ash)": "chemical plants",
                  "steam cracker (petrochemicals)": "steam crackers (petrochemicals)",
                  "alumina refinery or aluminium smelter": "alumina refineries and aluminium smelters"}.get(label, label + "s")
        yield row(sid, f"Climate TRACE {plural}", f"{clean(plant)} ({label}{', ' + kind if kind else ''}, {iso3})", iso3,
                  year, unit, e / a * 1000, "3 (cat. 1)", "Activity-based",
                  {"Climate TRACE source id": asset, "Type": kind or None, "Annual output (modelled)": f"{a:,.0f} {unit}",
                   "Annual emissions (t CO2e, modelled)": round(e), "Capacity": cap or None, "Source rows": provenance.span(ln),
                   "GWP": "AR6 GWP100 (Climate TRACE co2e_100yr)",
                   "Use": "Modelled asset-level estimate (satellite, machine learning and reported data), direct emissions "
                          "of the site per unit of output; prefer reported or EPD data where it exists.",
                   "Data": f"Climate TRACE v{version}, {sub} emissions sources"}, sub.replace("-", " "))


@robust
def p_climate_trace_industry():
    for sid in ("climate_trace_manufacturing", "climate_trace_fossil_fuel_operations", "climate_trace_mineral_extraction"):
        f = first_file(sid, (".zip",))
        if f is None:
            continue
        z = zipfile.ZipFile(f)
        for name in z.namelist():
            m = re.search(r"DATA/([a-z\-]+)_emissions_sources_v[\d_]+\.csv$", name)
            if m and m.group(1) in CT_SUBSECTORS:
                yield from guarded(f"p_climate_trace_industry[{m.group(1)}]", _ct_assets(sid, z, name, m.group(1)))


PARSERS.append(p_climate_trace_industry)



# ═══════════════════════════════════════════════════════════════════════════════
# 19. FAOSTAT crops (CC BY 4.0): implied factors = FAO emissions / activity of the same year
# ═══════════════════════════════════════════════════════════════════════════════

# (emission element(s) and gas, activity element, unit, multiplier from kt/activity to kg per unit, label)
FAO_CROPS = [
    ({"72303": "N2O"}, "5162", "t N in synthetic fertiliser applied", 1e9,  # kt / kg N -> kg per t N
     "Synthetic nitrogen fertiliser applied to soils, N2O (direct and indirect)"),
    ({"72255": "CH4"}, "5312", "ha of rice harvested", 1e6, "Rice cultivation, CH4"),
    ({"72257": "CH4", "72307": "N2O"}, "7245", "t dry matter burned", 1e6, "Burning crop residues in the field, CH4 and N2O"),
]


@robust
def p_faostat_crops():
    sid = "faostat_emissions_crops"
    f = first_file(sid, (".zip",))
    if f is None:
        return
    z = zipfile.ZipFile(f)
    name = next(n for n in z.namelist() if n.endswith("(Normalized).csv"))
    wanted = {c for gases, act, *_ in FAO_CROPS for c in (*gases, act)}
    data: dict = {}
    lines: dict = {}  # (key, year) -> {element code: line number}
    file = None
    with z.open(name) as fh:
        for r in csv.DictReader(io.TextIOWrapper(fh, encoding="latin-1")):
            if r["Element Code"] not in wanted or int(r["Year"]) > 2024:
                continue
            v = fnum(r["Value"])
            if v is not None:
                key = (r["Area Code"], clean(r["Area"]), clean(r["Item"]))
                data.setdefault(key, {}).setdefault(int(r["Year"]), {})[r["Element Code"]] = v
                ref = provenance.ref_of(r)
                if ref:
                    file = ref[0]
                    lines.setdefault((key, int(r["Year"])), {})[r["Element Code"]] = ref[2]
    gwp = {"CH4": 28, "N2O": 265}
    for (acode, area, item), years in data.items():
        for gases, act, unit, mult, label in FAO_CROPS:
            ok = [y for y, d in years.items() if d.get(act) and any(g in d for g in gases)]
            if not ok:
                continue
            y = max(ok)
            d = years[y]
            per = {g: d[c] * mult / d[act] for c, g in gases.items() if c in d}
            total = sum(gwp[g] * v for g, v in per.items())
            if total <= 0:
                continue
            what = label if item in ("Nutrient nitrogen N (total)", "Rice", "All Crops") else f"{label}: {item}"
            ln = lines.get(((acode, area, item), y), {})
            used = [ln.get(c) for c in (*gases, act) if ln.get(c)]
            provenance.at((file, None, used[0] if used else None))  # the first emissions row; the activity row too
            yield row(sid, "FAOSTAT crop emissions, implied factors", what, area, y, unit, total, "1 (farm)",
                      "Activity-based",
                      {**{f"{g} (kg {g} per unit, unweighted)": rnd(v, 5) for g, v in per.items()},
                       "Area type": "Regional aggregate (FAO)" if int(acode) >= 5000 else None,
                       "Source rows": provenance.span(used),
                       "How it was made": "FAOSTAT emissions (kt) divided by the activity of the same year; CO2e with AR5 "
                                          "GWP100 (CH4 28, N2O 265) as FAOSTAT uses"}, "crop farming")


PARSERS.append(p_faostat_crops)



# ═══════════════════════════════════════════════════════════════════════════════
# 20. ADEME DPE certificates (Licence Ouverte 2.0): average GHG per m2 of French dwellings
# ═══════════════════════════════════════════════════════════════════════════════

DPE_TYPES = {"maison": "house", "appartement": "apartment", "immeuble": "apartment building"}
DPE_DIMS = {"etiquette_dpe": "energy label (DPE)", "etiquette_ges": "climate label (GES)",
            "type_energie_principale_chauffage": "main heating energy", "periode_construction": "built",
            "zone_climatique": "climate zone", "type_batiment": "building type"}
DPE_WORDS = {"Électricité": "electricity", "Gaz naturel": "natural gas", "Fioul domestique": "heating oil",
             "Bois – Bûches": "wood logs", "Bois – Granulés (pellets) ou briquettes": "wood pellets",
             "Réseau de Chauffage urbain": "district heating", "GPL": "LPG", "Charbon": "coal", "Propane": "propane",
             "Butane": "butane", "avant 1948": "before 1948", "après 2021": "after 2021"}


@robust
def p_ademe_dpe():
    sid = "fr_ademe_dpe_aggregates"
    d = RAW / sid
    if not d.is_dir():
        return
    for f in sorted(d.glob("dpe03existant_*.json")):
        data = json.loads(f.read_text(encoding="utf-8"))
        dims = f.stem.replace("dpe03existant_", "")
        first, second = next(((a, dims[len(a) + 1:]) for a in ("code_departement_ban", "type_batiment") if dims.startswith(a)))
        for i, a in enumerate(data.get("aggs", [])):
            for j, b in enumerate(a.get("aggs", [])):
                provenance.here(f, f"aggs[{i}].aggs[{j}]")  # JSON: the bucket of this average
                v, n = b.get("metric"), b.get("total")
                if v is None or not n or n < 30:
                    continue  # too few certificates for a stable average
                if first == "code_departement_ban":
                    dept, btype = clean(a["value"]), DPE_TYPES.get(b["value"], b["value"])
                    act, region = f"Dwelling ({btype}), average of DPE certificates in département {dept}", f"FR-{dept}"
                else:
                    btype = DPE_TYPES.get(a["value"], a["value"])
                    val = clean(b["value"])
                    act = f"Dwelling ({btype}), {DPE_DIMS.get(second, second)} {DPE_WORDS.get(val, val)}"
                    region = "France"
                yield row(sid, f"ADEME DPE certificates > by {DPE_DIMS.get(second, second)}",
                          f"{act}: GHG per m2 per year", region, 2026, "m2 of living area per year", v, "1/2 (building operation)",
                          "Activity-based",
                          {"Certificates (count)": n, "Grouping": f"{first} x {second}", "Value as published": clean(b["value"]),
                           "Method": "3CL-DPE 2021, five uses (heating, hot water, cooling, lighting, auxiliaries), French "
                                     "regulatory emission factors (CO2e)",
                           "Dataset": "DPE Logements existants (since July 2021), averages from the ADEME data-fair API (2026-12-06)"},
                          "building")


PARSERS.append(p_ademe_dpe)



# ═══════════════════════════════════════════════════════════════════════════════
# 21. Japan: city gas suppliers (R06, R07) and district heat suppliers (R06-R08), basic and adjusted factors
# ═══════════════════════════════════════════════════════════════════════════════

JP_SUPPLY = [("jp_moe_gas_coefficient_r07", "gas", 2024), ("jp_moe_gas_coefficient_r06", "gas", 2023),
             ("jp_moe_heat_coefficient_r08", "heat", 2025), ("jp_moe_heat_coefficient_r07", "heat", 2024),
             ("jp_moe_heat_coefficient_r06", "heat", 2023)]


def _jp_supply(sid: str, kind: str, fy: int):
    f = first_file(sid, (".xlsx",))
    if f is None:
        return
    wb = _calamine(f)
    key = "ガス事業者" if kind == "gas" else "熱供給事業者"
    sheet = next(n for n in wb.sheet_names if key in n)
    rows = wb.get_sheet_by_name(sheet).to_python()
    hi = next(i for i, r in enumerate(rows[:15]) if clean(r[0]) == "登録番号")
    new_layout = clean(rows[hi][3]) == "メニュー名"
    if kind == "gas":
        unit, mult, cat, hint = "m³ (city gas)", 1, "ガス事業者別排出係数 (gas supplier factors)", "fuel"
        base = {"Gases": "CO2 only", "Original unit": "t-CO2/千m³ (= kg/m³)"}
    else:
        unit, mult, cat, hint = "GJ (purchased heat or cooling)", 1000, "熱供給事業者別排出係数 (heat supplier factors)", "district heating"
        base = {"Gases": "CO2 only", "Original unit": "t-CO2/GJ"}
    base["Use"] = f"FY{fy + 1} reports under the Act on Promotion of Global Warming Countermeasures (FY{fy} results)"
    reg = comp = area = ""
    for r in rows[hi + 2:]:
        cells = [clean(x) for x in r] + [""] * 8
        if any(c.startswith("代替値") for c in cells[:4]):
            v = next((fnum(x) for x in cells[1:8] if fnum(x) is not None), None)
            if v is not None:
                yield row(sid, cat, "代替値 (substitute value)", "Japan", fy, unit, v * mult,
                          "1" if kind == "gas" else "2 (market-based)", "Activity-based", base, hint)
            continue
        if re.match(r"^([A-Z]\d{4}|\d{3})$", cells[0]):
            reg, comp, area = cells[0], cells[1], ""
        if cells[2]:
            area = cells[2]
        if new_layout:
            menu, basic, adj = cells[3], fnum(cells[4]), fnum(cells[5])
        else:
            basic, menu, adj = fnum(cells[3]), cells[4], fnum(cells[5])
        if not comp or (basic is None and adj is None):
            continue
        who = ", ".join(x for x in (comp, area, menu) if x)
        for v, lab in ((basic, "基礎排出係数 (basic factor)"), (adj, "調整後排出係数 (adjusted factor)")):
            if v is None:
                continue
            yield row(sid, cat, f"{who} - {lab}", "Japan", fy, unit, v * mult, "1" if kind == "gas" else "2 (market-based)",
                      "Activity-based" if kind == "gas" else "Grid intensity",
                      dict(base, **{"Registration no.": reg, "Supply area": area or None, "Menu": menu or None,
                                    "Factor type": lab, "Remarks": cells[6] or None}), hint)


@robust
def p_jp_gas_heat():
    for sid, kind, fy in JP_SUPPLY:
        yield from guarded(f"p_jp_gas_heat[{sid}]", _jp_supply(sid, kind, fy))


PARSERS.append(p_jp_gas_heat)



# ═══════════════════════════════════════════════════════════════════════════════
# 22. Cloud Carbon Footprint coefficients (Apache-2.0): embodied emissions of the server behind each instance type
# ═══════════════════════════════════════════════════════════════════════════════

@robust
def p_ccf_embodied():
    sid = "cloud_carbon_footprint_coefficients"
    for cloud, fname in (("AWS", "coefficients-aws-embodied.csv"), ("Azure", "coefficients-azure-embodied.csv"),
                         ("Google Cloud", "coefficients-gcp-embodied.csv")):
        f = RAW / sid / fname
        if not f.exists():
            continue
        for r in csv.DictReader(io.StringIO(f.read_text(encoding="utf-8"))):
            v = fnum(r.get("total"))
            if not v:
                continue
            itype, fam, arch = clean(r.get("type")), clean(r.get("family")), clean(r.get("microarchitecture"))
            what = f"{cloud} {itype}" + (f" ({arch})" if arch and arch != "Unknown" else "")
            yield row(sid, f"Cloud Carbon Footprint > embodied emissions > {cloud}" + (f" > {fam}" if fam else ""),
                      f"Cloud server embodied emissions: {what}", "Global", None, "host server (embodied, whole life)", v,
                      "3 (cat. 1/2, embodied)", "Life-cycle (LCA)",
                      {"Base server (kg CO2e)": 1000, "Additional memory (kg CO2e)": fnum(r.get("additional_memory")),
                       "Additional storage (kg CO2e)": fnum(r.get("additional_storage")),
                       "Additional CPUs (kg CO2e)": fnum(r.get("additional_cpus")),
                       "Additional GPUs (kg CO2e)": fnum(r.get("additional_gpus")), "Microarchitecture": arch or None,
                       "How to use": "CCF spreads it over usage: total x (instance vCPUs / host vCPUs) / (4 years x 8,760 hours) "
                                     "per instance-hour."}, "computer servers hardware")


PARSERS.append(p_ccf_embodied)



# ═══════════════════════════════════════════════════════════════════════════════
# 23. Spain: electricity retailers' factors from the MITECO calculator (years and retailers the factor list lacks)
# ═══════════════════════════════════════════════════════════════════════════════

def _norm_name(x: str) -> str:
    return re.sub(r"[\s.,]+", " ", clean(x).upper()).strip()


@robust
def p_miteco_retailers():
    sid = "es_miteco_calculadora_hc"
    f = first_file(sid, (".xlsx",))
    if f is None:
        return
    from .gov_extra import p_es_miteco

    have = {(_norm_name(re.sub(r"\s*\(electricity retailer\)$", "", r["activity"])), r["year"])
            for r in p_es_miteco() if "comercializ" in r["category"].lower()}
    rows = _calamine(f).get_sheet_by_name("Datos").to_python()
    hi = next(i for i, r in enumerate(rows) if any(str(c).startswith("Comercializadoras2007") for c in r))
    pairs = [(j, int(m.group(1))) for j, c in enumerate(rows[hi])
             if (m := re.fullmatch(r"Comercializadoras(\d{4})", clean(c)))]
    for j, year in pairs:
        for r in rows[hi + 1:]:
            name = clean(r[j]) if j < len(r) else ""
            v = fnum(r[j + 1]) if j + 1 < len(r) else None
            if not name or v is None or (_norm_name(name), year) in have:
                continue
            yield row(sid, "Factores de mix eléctricos (electricity mix factors) > Comercializadoras (calculadora MITECO)",
                      f"{name} (electricity retailer)", "Spain", year, "kWh", v, "2 (market-based)", "Grid intensity",
                      {"Gases": "CO2 only", "Original unit": "kg CO2/kWh",
                       "Source": "MITECO carbon footprint calculator (sheet Datos), retailer mixes for each year",
                       "Note": "Retailer and year not in the separate MITECO emission factor list, so taken from the calculator."},
                      "electricity")


PARSERS.append(p_miteco_retailers)



# ═══════════════════════════════════════════════════════════════════════════════
# 24. New Zealand MfE emission factors 2022-2024 (flat files, one row per gas)
# ═══════════════════════════════════════════════════════════════════════════════

@robust
def p_nz_flat():
    for year in (2024, 2023, 2022):
        sid = f"nz_mfe_ef_{year}_flat"
        f = first_file(sid, (".xlsx",))
        if f is None:
            continue
        wb = _calamine(f)
        rows = wb.get_sheet_by_name(wb.sheet_names[0]).to_python()
        h = [clean(x) for x in rows[0]]
        hl = [x.lower() for x in h]
        iscope = hl.index("scope")
        iunit, igas = hl.index("unit"), hl.index("ghg")
        ival = next(i for i, x in enumerate(hl) if x.startswith("emissionfactor") or x.startswith("ghg emission"))
        ilabel = hl.index("label") if "label" in hl else hl.index("column text")
        levels = [i for i in range(iscope + 1, ilabel)]
        acc: dict = {}
        refs: dict = {}
        for r in rows[1:]:
            label, unit, gas, v = clean(r[ilabel]), clean(r[iunit]), clean(r[igas]).upper().replace("-", ""), fnum(r[ival])
            if not label or v is None:
                continue
            lv = tuple(clean(r[i]) for i in levels if clean(r[i]))
            key = (clean(r[iscope]), lv, label, unit)
            acc.setdefault(key, {})[gas] = v
            refs.setdefault(key, {})[gas] = provenance.ref_of(r)
        for (scope, lv, label, unit), g in acc.items():
            total = g.get("CO2E")
            if total is None:
                continue
            provenance.at(refs[(scope, lv, label, unit)]["CO2E"])  # the CO2e row; the gas rows are in "Source rows"
            sc = scope[:-2] if scope.endswith(".0") else scope
            yield row(sid, " > ".join(lv[:3]) or "NZ emission factors", f"{label} · {lv[-1]}" if len(lv) > 3 else label,
                      "New Zealand", year, re.sub(r"^per ", "", unit), total, sc, "Activity-based",
                      {"CO2 (kg CO2e per unit)": g.get("CO2"), "CH4 (kg CO2e per unit)": g.get("CH4"),
                       "N2O (kg CO2e per unit)": g.get("N2O"), "Levels": " > ".join(lv), "Edition": f"{year} flat file",
                       "Source rows": provenance.span(refs[(scope, lv, label, unit)].values())}, "")


PARSERS.append(p_nz_flat)
