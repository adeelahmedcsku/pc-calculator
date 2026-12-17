"""Parsers for extra open-data emission-factor files (data/raw/<source_id>/).

Each generator yields dicts with the keys
    src, category, activity, region, year, unit, value, scope, method, detail, sector_hint
where `value` is kg CO2e per `unit` (the denominator only).

Optional packages, imported inside the parser that needs them so a missing one
only disables that source:
    openpyxl  (chsb, openio, wrap)
    pyarrow   (hestia)
    xlrd      (warm)

Sources looked at but deliberately not registered in PARSERS:
  * cloud_carbon_footprint_coefficients: the downloaded file (coefficients-aws-use.csv)
    only holds min/max watts and GB per chip architecture, i.e. energy, not emissions.
  * exioml: the PxP factor-accounting CSV holds absolute totals (GHG kg, value added
    M.EUR, employment, energy), not an intensity per output. Dividing GHG by value added
    gives direct (on-site) emissions per EUR of value added, which is not a purchase
    factor; `p_exioml_value_added_intensity` does that if it is ever wanted.
"""

from __future__ import annotations

import csv
import json
import re
import zipfile
from collections import defaultdict
from pathlib import Path

from . import provenance

RAW = Path(__file__).resolve().parents[2] / "data" / "raw"


# ─── small local helpers (kept local to avoid a circular import with the builder) ──

def num(v) -> float | None:
    if v is None or isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return float(v)
    s = str(v).strip().replace(" ", "").replace(" ", "")
    if not s or s.upper() in ("NA", "N/A", "-", "--", "NAN"):
        return None
    if "," in s and "." not in s:
        s = s.replace(",", ".")
    try:
        return float(s)
    except ValueError:
        return None


def clean(s) -> str:
    return re.sub(r"\s+", " ", str(s or "")).strip().strip("'\"").strip()


def first_file(source_id: str, suffixes: tuple[str, ...] | None = None) -> Path | None:
    d = RAW / source_id
    if not d.is_dir():
        return None
    files = sorted(p for p in d.iterdir() if p.is_file() and (suffixes is None or p.suffix.lower() in suffixes))
    return files[0] if files else None


def _need(source_id: str, suffixes: tuple[str, ...] | None = None) -> Path:
    f = first_file(source_id, suffixes)
    if f is None:
        raise FileNotFoundError(f"no {suffixes or 'file'} in data/raw/{source_id}")
    return f


def _row(src, category, activity, region, year, unit, value, scope, method, detail, hint):
    return provenance.stamp(dict(src=src, category=category, activity=activity, region=region, year=year, unit=unit,
                                 value=float(value), scope=scope, method=method, detail=detail or None,
                                 sector_hint=hint))


# ─── 1. Cornell Hotel Sustainability Benchmarking (CHSB) 2026 ──────────────────

_CHSB_MEASURES = {
    # measure prefix: (activity, unit, scope)
    "Measure1:": ("Hotel stay, room-night footprint (HCMI method)", "occupied room night", "3"),
    "Measure3:": ("Hotel operations, whole-hotel emissions per occupied room night", "occupied room night", "3"),
    "Measure2:": ("Hotel operations, annual emissions per available room", "room-year", ""),
    "Measure4:": ("Hotel operations, annual emissions per m² of floor area", "m²-year", ""),
    "Measure7:": ("Hotel meeting space, emissions per m² per hour (HMCI method)", "m²-hour (meeting space)", "3"),
}


def p_chsb():
    import openpyxl

    src = "chsb_hotel_index_2026"
    f = _need(src, (".xlsx",))
    wb = openpyxl.load_workbook(f, read_only=True, data_only=True)
    rows = list(wb["Dataset"].iter_rows(values_only=True))
    # The header row ("Category", "MEASURE", ...) is offset by some empty columns.
    hi, off = next((i, list(r).index("Category")) for i, r in enumerate(rows) if r and "Category" in r)
    h = [clean(x) for x in rows[hi][off:]]
    c = {k: h.index(k) for k in ("Category", "MEASURE", "Country", "Country ISO Code", "Segment Type", "Segments",
                                 "Count", "Low", "Mean", "High", "SD")}
    data_year = 2024  # "2024 CALENDAR YEAR BENCHMARKS" in the 2026 edition
    for i in range(hi - 3, hi):
        m = re.search(r"(20\d\d) CALENDAR YEAR", " ".join(clean(x) for x in rows[i] if x)) if i >= 0 else None
        if m:
            data_year = int(m.group(1))
    for r in rows[hi + 1:]:
        if not r or len(r) <= off:
            continue
        r = r[off:]
        if clean(r[c["Category"]]) != "Carbon":
            continue
        measure = clean(r[c["MEASURE"]])
        spec = next((v for k, v in _CHSB_MEASURES.items() if measure.startswith(k)), None)
        v = num(r[c["Mean"]])
        if spec is None or v is None:
            continue
        act, unit, scope = spec
        seg_type, seg = clean(r[c["Segment Type"]]), clean(r[c["Segments"]])
        yield _row(src, f"Carbon > {measure} > {seg_type}", f"{act}: {seg}", clean(r[c["Country"]]), data_year,
                   unit, v, scope, "Activity-based",
                   {"Segment type": seg_type, "Segment": seg, "Statistic": "Mean of hotels in segment",
                    "Hotels (count)": r[c["Count"]], "Low": num(r[c["Low"]]), "High": num(r[c["High"]]),
                    "SD": num(r[c["SD"]]), "Country code": clean(r[c["Country ISO Code"]]),
                    "Basis": "Location-based electricity emissions; 2024 calendar-year data, CHSB 2026 edition"},
                   "hotel")


# ─── 2. OpenIO-Canada v2.11 (spend-based, provincial) ──────────────────────────

def p_openio_canada():
    import openpyxl

    src = "openio_canada_ef"
    f = _need(src, (".xlsx",))
    m = re.search(r"(20\d\d)", f.stem)
    year = int(m.group(1)) if m else None
    price = "purchaser price" if "purchaser" in f.stem else ("basic price" if "basic" in f.stem else "")
    wb = openpyxl.load_workbook(f, read_only=True, data_only=True)
    rows = list(wb["GHG emission factors per scope"].iter_rows(values_only=True))
    h = [clean(x).lower() for x in rows[0]]
    ip, ic, it = h.index("province"), h.index("commodity"), h.index("total")
    scopes = {k: h.index(k) for k in ("scope 1", "scope 2", "scope 3") if k in h}
    for r in rows[1:]:
        if not r or not r[ic]:
            continue
        v = num(r[it])
        if v is None or v <= 0:  # a few government-service rows are exactly 0 in small territories
            continue
        d = {f"Of which {k}": round(num(r[j]) or 0.0, 6) for k, j in scopes.items()}
        d.update({"Price basis": f"{price}, {year} CAD".strip(", "), "Model": "OpenIO-Canada v2.11, capital endogenized",
                  "Indicator": "Climate change, short term (GWP100), kg CO2 eq",
                  "Province code": clean(r[ip])})
        yield _row(src, "Commodity (OpenIO-Canada)", clean(r[ic]), clean(r[ip]), year,
                   f"CAD ({price})" if price else "CAD", v, "3", "Spend-based", d, "spend")


# ─── 3. WRAP Emission Factor Database v2.0 (food & drink) ──────────────────────

def p_wrap():
    import openpyxl

    src = "wrap_emission_factor_database_v2"
    f = _need(src, (".xlsx",))
    wb = openpyxl.load_workbook(f, read_only=True, data_only=True)

    # (a) "full" set: one row per source product, life-cycle stages as columns.
    rows = list(wb["emissions_per_stage_full"].iter_rows(values_only=True))
    hi = next(i for i, r in enumerate(rows) if r and "GPC Classification" in r)
    h = [clean(x) for x in rows[hi]]
    c = {k: h.index(k) for k in h if k}
    stages = ("Cradle to Processing Gate (plus Transport)", "Cradle to Farm Gate",
              "Cradle to Plant Gate (Feed materials only)")
    parts = ("Land Use Change", "Feed", "Farm", "Processing", "Packaging", "Transport")
    for r in rows[hi + 1:]:
        if not r or not r[c["GPC Classification"]]:
            continue
        stage, v = next(((s, num(r[c[s]])) for s in stages if s in c and num(r[c[s]]) is not None), (None, None))
        if v is None:
            continue
        fu = clean(r[c["Functional Unit"]])
        unit = "litre" if re.search(r"\blit(re|er)\b", fu, re.I) else "kg"
        d = {"Boundary": stage, "Functional unit": fu, "Source database": clean(r[c["Source Database"]]),
             "Origin region": clean(r[c["Origin Region"]]), "Production system": clean(r[c["Production System"]]),
             "Data quality score (lower = better)": num(r[c["Data Quality Score (lower score = better)"]])}
        if stage != "Cradle to Farm Gate" and num(r[c["Cradle to Farm Gate"]]) is not None:
            d["Cradle to farm gate (kg CO2e)"] = num(r[c["Cradle to Farm Gate"]])
        for p in parts:
            if p in c and num(r[c[p]]) is not None:
                d[f"{p} (kg CO2e)"] = num(r[c[p]])
        name, system = clean(r[c["Source Product Name"]]), d["Production system"]
        if system and system.lower() != "mixed" and system.lower() not in name.lower():
            name = f"{name} ({system})"
        # Region: where the factor applies; for 'global' factors that describe one producing
        # region (e.g. GLEAM 'Cattle Meat', Latin America) use that origin region instead.
        applic = clean(r[c["Applicable Region"]])
        region = re.sub(r"\s*-\s*Processing Location$", "", applic, flags=re.I) or "Global"
        origin = d["Origin region"]
        if region.lower() == "global" and origin and not re.match(r"(?i)multi|global|average|mixed", origin):
            region = origin
        if region.lower() == "global":
            region = "Global"
        elif origin and origin != region and not re.match(r"(?i)multi|global|average|mixed", origin):
            name = f"{name}, from {origin}"
        d["Applicable region (as given)"] = applic
        cat = f"WRAP full dataset > {clean(r[c['GPC Classification']])}"
        yield _row(src, cat, name, region, None, unit, v, "3", "Life-cycle (LCA)", d, "food")
        # The life-cycle parts as their own factors, like AGRIBALYSE's stages (they add up to the total).
        for p in parts:
            pv = num(r[c[p]]) if p in c else None
            if pv is None:
                continue
            yield _row(src, cat, f"{name} · stage: {p}", region, None, f"{unit} (this stage only)", pv, "3",
                       "Life-cycle (LCA)", {"Life-cycle stage": p, "Product total (kg CO2e)": v, "Boundary": stage,
                                            "Functional unit": fu, "Note": "Stage share of the product total."}, "food")

    # (b) HESTIA-derived set: GWP100 total per product x country.
    rows = list(wb["emissions_per_stage_hestia"].iter_rows(values_only=True))
    hi = next(i for i, r in enumerate(rows) if r and "Product" in r and "GWP100" in r)
    h = [clean(x) for x in rows[hi]]
    ix = {k: h.index(k) for k in ("Product", "Year", "Country", "Production technology", "Functional unit")}
    ig = len(h) - 1 - h[::-1].index("GWP100")  # the total, right-most GWP100 column
    for r in rows[hi + 1:]:
        if not r or not r[ix["Product"]]:
            continue
        v = num(r[ig])
        if v is None:
            continue
        tech = clean(r[ix["Production technology"]])
        act = clean(r[ix["Product"]]) + (f" ({tech})" if tech else "")
        fu = clean(r[ix["Functional unit"]])
        yield _row(src, "WRAP HESTIA dataset", act, clean(r[ix["Country"]]) or "Global", None,
                   "litre" if re.search(r"\blit(re|er)\b", fu, re.I) else "kg", v, "3", "Life-cycle (LCA)",
                   {"Boundary": "Cradle to farm gate", "Functional unit": fu, "Period": clean(r[ix["Year"]]),
                    "Method": "GWP100 (IPCC 2021)", "Underlying data": "HESTIA"}, "food")


# ─── 4. CO2.js copy of Electricity Maps yearly averages ───────────────────────

def p_co2js_electricity_maps():
    src = "co2js_electricity_maps_yearly"
    f = _need(src, (".json",))
    m = re.search(r"(20\d\d)", f.stem)
    year = int(m.group(1)) if m else None
    data = json.loads(f.read_text(encoding="utf-8"))
    for code, z in data.items():
        provenance.here(f, code)  # JSON: the zone's object
        try:
            ci = z["carbonIntensity"]
            v = num(ci.get("value"))
            unit = clean(ci.get("unit")).lower()
        except (KeyError, TypeError, AttributeError):
            continue
        if v is None:
            continue
        if unit.startswith("g"):
            v /= 1000.0
        elif not unit.startswith("kg"):
            continue
        name = clean((z.get("zone") or {}).get("zoneName")) or code
        yield _row(src, "Electricity Maps yearly zone average", f"Electricity consumed, grid average: {name}",
                   code, year, "kWh", v, "2 (location-based)", "Grid intensity",
                   {"Zone": code, "Zone name": name,
                    "Renewable share (%)": num((z.get("renewableEnergy") or {}).get("value")),
                    "Carbon-free share (%)": num((z.get("carbonFreeEnergy") or {}).get("value")),
                    "Basis": "Electricity Maps annual average (their default: life-cycle, consumption-based)",
                    "Licence": "ODbL (Electricity Maps data via CO2.js): attribution and share-alike"},
                   "electricity")


# ─── 5. IFI harmonised default grid factors 2021 v3.1 ─────────────────────────

_IFI_COLS = [
    (1, "Combined margin, firm energy projects (e.g. hydro, geothermal)", "CM firm"),
    (2, "Combined margin, intermittent energy projects (e.g. solar, wind)", "CM intermittent"),
    (3, "Combined margin, energy-efficiency projects", "CM energy efficiency"),
    (4, "Combined margin, electricity consumption", "CM consumption"),
    (5, "Operating margin (also used for PCAF accounting)", "OM"),
]


def p_ifi_grid():
    src = "ifi_default_grid_factors"
    f = _need(src, (".csv",))
    text = f.read_text(encoding="utf-8-sig", errors="replace")
    rows = list(csv.reader(text.splitlines(True)))
    head = " ".join(" ".join(r) for r in rows[:3]).lower()
    scale = 1 / 1000.0 if "gco2/kwh" in head else 1.0  # file states gCO2/kWh
    m = re.search(r"(20\d\d)", f.stem)
    year = int(m.group(1)) if m else None
    start = next(i for i, r in enumerate(rows) if r and clean(r[0]).startswith("Country")) + 1
    for r in rows[start:]:
        if len(r) < 6 or not clean(r[0]) or clean(r[0]).startswith("Note"):
            continue
        region = re.sub(r"^Memo:\s*", "", clean(r[0]))
        for j, label, short in _IFI_COLS:
            v = num(r[j])
            if v is None:
                continue
            yield _row(src, f"IFI default grid factors > {short}", f"Grid electricity, {label}", region, year,
                       "kWh", v * scale, "", "Grid intensity",
                       {"Gases": "CO2 only", "Margin": short,
                        "Intended use": "Project-level accounting (IFI harmonised approach, AHG-001)",
                        "Original unit": "gCO2/kWh", "Version": "v3.1 (UNFCCC)"}, "electricity")


# ─── 7. Ember monthly electricity (latest 24 months per area) ─────────────────

def p_ember_monthly():
    src = "ember_monthly_electricity"
    f = _need(src, (".csv",))
    by_area: dict[str, list[dict]] = defaultdict(list)
    with f.open(encoding="utf-8-sig", newline="") as fh:
        for r in csv.DictReader(fh):
            if r.get("Electricity source") != "Total generation":
                continue
            if num(r.get("Emissions intensity (gCO2e/kWh)")) is None or not r.get("Date"):
                continue
            by_area[r["Area"]].append(r)
    for area, rs in by_area.items():
        rs.sort(key=lambda r: r["Date"])
        for r in rs[-24:]:
            ym = r["Date"][:7]
            yield _row(src, "Grid average (generation), monthly", f"Electricity generation, grid average ({ym})",
                       r.get("ISO 3 code") or area, int(ym[:4]), "kWh",
                       num(r["Emissions intensity (gCO2e/kWh)"]) / 1000.0, "2 (location-based)", "Grid intensity",
                       {"Month": ym, "Area": area, "Area type": r.get("Area type"),
                        "Generation (TWh)": num(r.get("Generation (TWh)")),
                        "Emissions (MtCO2e)": num(r.get("Emissions (MtCO2e)")),
                        "Basis": "Ember: life-cycle emissions of power plants, generation-based"}, "electricity")


# ─── 8. HESTIA aggregated agri-food impacts (GWP100) ──────────────────────────

def p_hestia():
    import pyarrow.parquet as pq

    src = "hestia_aggregated"
    f = _need(src, (".parquet",))
    cols = ["release", "productName", "countryName", "startDate", "endDate", "organic", "irrigated",
            "functionalUnitQuantity", "allocationMethod", "aggregatedQualityScore", "aggregatedQualityScoreMax",
            "termId", "termUnits", "value", "min", "max", "methodModelId"]
    t = pq.read_table(f, columns=cols)
    for k, r in enumerate(t.to_pylist(), start=1):
        provenance.here(f, None, k)  # Parquet: the k-th record
        if r["termId"] != "gwp100" or r["value"] is None:
            continue
        if clean(r["termUnits"]).lower() not in ("kg co2 eq", "kg co2e", "kg co2-eq"):
            continue
        fq = r["functionalUnitQuantity"] or 1
        period = f"{r['startDate']}-{r['endDate']}" if r["startDate"] else ""
        yield _row(src, "HESTIA aggregated impacts > GWP100", clean(r["productName"]),
                   clean(r["countryName"]) or "World", None, "kg", r["value"] / fq, "3", "Life-cycle (LCA)",
                   {"Period": period, "Boundary": "Cradle to farm gate (HESTIA aggregated cycle)",
                    "Organic": "yes" if r["organic"] else "no", "Irrigated": "yes" if r["irrigated"] else "no",
                    "Min": r["min"], "Max": r["max"], "Allocation": r["allocationMethod"],
                    "Quality score": (f"{r['aggregatedQualityScore']}/{r['aggregatedQualityScoreMax']}"
                                      if r["aggregatedQualityScore"] is not None else None),
                    "Method": f"GWP100 ({r['methodModelId']})", "Release": r["release"]}, "food")


# ─── 9. ExioML (not registered: totals only, no per-output intensity) ─────────

def p_exioml_value_added_intensity(min_va_meur: float = 50.0):
    """Direct GHG per EUR of value added, latest year. Not a purchase (spend) factor."""
    src = "exioml"
    f = _need(src)
    with f.open(encoding="utf-8-sig", newline="") as fh:
        rows = list(csv.DictReader(fh))
    year = max(int(r["Year"]) for r in rows if r.get("Year", "").isdigit())
    for r in rows:
        if r.get("Year") != str(year):
            continue
        va, g = num(r.get("Value Added [M.EUR]")), num(r.get("GHG emissions [kg CO2 eq.]"))
        if va is None or g is None or va < min_va_meur:
            continue
        yield _row(src, "EXIOBASE PxP product", f"{clean(r['sector'])} (direct emissions per EUR value added)",
                   r["region"], year, "EUR value added", g / (va * 1e6), "", "Spend-based",
                   {"Value added (M EUR)": va, "GHG emissions (kt CO2e)": g / 1e6,
                    "Caveat": "Direct emissions only, divided by value added; not a supply-chain purchase factor"},
                   "spend")


# ─── 10. US EPA WARM v16 (per-material pathway factors) ───────────────────────

_WARM_PATHWAYS = {
    # header prefix in 'Summary Data' -> short label
    "Source Reduction": "Source reduction (avoided production)",
    "Recycling": "Recycling",
    "Landfilling, National Average": "Landfilling (national average)",
    "Landfilling, No Recovery": "Landfilling (no gas recovery)",
    "Landfilling, Flaring": "Landfilling (gas flaring)",
    "Landfilling, Energy Recovery": "Landfilling (gas energy recovery)",
    "Combustion": "Combustion",
    "Composting": "Composting",
    "Wet Digestion with Curing": "Anaerobic digestion (wet, with curing)",
    "Wet Digestion Direct Application": "Anaerobic digestion (wet, direct application)",
    "Dry Digestion with Curing": "Anaerobic digestion (dry, with curing)",
    "Dry Digestion Direct Application": "Anaerobic digestion (dry, direct application)",
}


def p_warm():
    import xlrd

    src = "us_epa_warm_v16"
    f = _need(src, (".xls",))
    s = xlrd.open_workbook(str(f)).sheet_by_name("Summary Data")
    head = [clean(x) for x in s.row_values(0)]
    if head[0] != "Material":
        raise ValueError("WARM 'Summary Data' layout changed")
    cols = []
    for j, hdr in enumerate(head):
        for k, label in _WARM_PATHWAYS.items():
            if hdr.startswith(k) and not (k == "Landfilling, National Average" and "Recovery Assumptions" in hdr):
                cols.append((j, label))
                break
    units_ok = any("MTCO2E/ton" in clean(x) for i in range(s.nrows) for x in s.row_values(i)[:2])
    if not units_ok:
        raise ValueError("WARM 'Summary Data' unit note not found")
    for i in range(1, s.nrows):
        provenance.here(f, "Summary Data", i + 1)  # xlrd row i is spreadsheet row i + 1
        r = s.row_values(i)
        mat = clean(r[0])
        if not mat or mat.startswith("All Units"):
            break
        for j, label in cols:
            v = num(r[j])
            if v is None:
                continue
            yield _row(src, f"WARM v16 > {label}", f"{mat}, {label.lower()}", "United States", 2023, "short ton",
                       v * 1000.0, "3", "Life-cycle (LCA)",
                       {"Material": mat, "Pathway": label, "Original value (MTCO2E per short ton)": v,
                        "Basis": "Net life-cycle factor per short ton of material managed; negative = net "
                                 "emissions avoided (credits for avoided virgin production / energy)",
                        "Settings": "WARM default inputs as shipped"}, "waste")


# ─── 11. PlasticsEurope eco-profiles (ILCD inventory XML) ─────────────────────

# IPCC AR6 GWP100 (as in EF 3.1 "Climate change") for the gases that matter here.
_GWP = [  # (flow-name pattern, gas label, GWP100)
    (r"^Carbon dioxide, fossil", "CO2", 1.0),
    (r"^Carbon dioxide, from soil or biomass stock", "CO2", 1.0),
    (r"^Carbon dioxide, to soil or biomass stock", "CO2", -1.0),
    (r"^Carbon monoxide, fossil", "CO", 1.57),
    (r"^Methane, fossil", "CH4", 29.7),
    (r"^Methane, from soil or biomass stock", "CH4", 29.7),
    (r"^Methane, non-fossil", "CH4", 27.0),
    (r"^Dinitrogen monoxide", "N2O", 273.0),
    (r"^Sulfur hexafluoride", "SF6", 25200.0),
    (r"^Nitrogen fluoride", "NF3", 17400.0),
    (r"^Methane, tetrafluoro", "CF4", 7380.0),
    (r"^Ethane, hexafluoro", "C2F6", 12400.0),
]
_EXCH = re.compile(r"<exchange\b[^>]*>.*?<common:shortDescription[^>]*>([^<]*)</common:shortDescription>"
                   r".*?<meanAmount>([^<]*)</meanAmount>", re.S)


def p_plasticseurope():
    src = "plasticseurope_eco_profiles"
    f = _need(src, (".zip",))
    with zipfile.ZipFile(f) as z:
        for name in sorted(z.namelist()):
            if not name.lower().endswith(".xml"):
                continue
            text = z.read(name).decode("utf-8", "replace")
            provenance.here(f"{f}!{name}", "ILCD exchanges (emissions to air, summed)")
            base = re.search(r"<baseName[^>]*>([^<]*)</baseName>", text)
            base = clean(base.group(1)) if base else Path(name).stem
            m = re.match(r"1\s*kg\s+(.+?)\s+product--(.+?)--(.+)$", base)
            polymer, region = (m.group(2), m.group(3).title()) if m else (base, "Europe")
            exch = _EXCH.findall(text)
            if not exch or not re.search(r"is reference product", text):
                continue
            parts: dict[str, float] = defaultdict(float)
            for flow, amount in exch:
                if "- emissions to air" not in flow and "to soil or biomass stock" not in flow:
                    continue
                a = num(amount)
                if a is None:
                    continue
                for pat, gas, cf in _GWP:
                    if re.match(pat, flow):
                        parts[gas] += a * cf
                        break
            total = sum(parts.values())
            if not 0.2 < total < 20:  # guard against a misparsed file
                continue
            yield _row(src, "Eco-profile (cradle-to-gate) > Polyolefins", f"{polymer} granulate, cradle to gate",
                       region, 2026, "kg", total, "3", "Life-cycle (LCA)",
                       {"Dataset": base,
                        "How computed": "Summed from the ILCD inventory (ecoinvent 3.11 flows) with IPCC AR6 GWP100 "
                                        "for CO2, CH4, N2O, CO, SF6, NF3, CF4, C2F6; matches the eco-profile "
                                        "report's EF 3.1 climate-change result to within ~1%",
                        "Of which CO2 (kg CO2e)": round(parts.get("CO2", 0.0), 4),
                        "Of which CH4 (kg CO2e)": round(parts.get("CH4", 0.0), 4),
                        "Of which N2O (kg CO2e)": round(parts.get("N2O", 0.0), 4)},
                       "plastics")


PARSERS = [p_chsb, p_openio_canada, p_wrap, p_co2js_electricity_maps, p_ifi_grid, p_ember_monthly, p_hestia,
           p_warm, p_plasticseurope]
