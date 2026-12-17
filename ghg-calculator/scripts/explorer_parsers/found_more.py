"""Parsers for open sources found on 2026-12-06 (third round: more free factor sets with open licences).

Each generator yields the same dicts as gov_extra.row():
    src, category, activity, region, year, unit, value, scope, method, detail, sector_hint
with `value` in kg CO2e per `unit` (the denominator only).

  * US EPA SmartWay carrier data, data years 2011-2021 (2022 is parsed by added_free.p_smartway)
  * US EPA GHG Emission Factors Hub, editions 2011, 2014, 2015, 2018, 2020-2024 (2025 is in gov_extra)
  * US EPA eGRID, data years 1996-2000, 2004, 2005, 2007, 2009, 2010, 2012 (historical archive zip)
  * Canada NRCan fuel consumption ratings: tailpipe CO2 per km of every rated model, 1995-2026
  * France ADEME Car Labelling: WLTP CO2 per km of every new-car version on sale
  * UK VCA car fuel and CO2 data: the latest list and the yearly guides 2019-2025
  * Netherlands CBS (StatLine 85347NED): fleet-average road vehicle factors per vehicle-km, 2004-2025
  * Statistics Canada table 38-10-0098-01: direct plus indirect GHG intensity of ~120 industries, 2009-2022
  * California LCFS certified fuel pathways and Oregon Clean Fuels Program carbon intensities (g CO2e/MJ)
  * Australia NGA Factors 2023, 2024 and 2025 (energy sheets and state electricity)
  * RIVM food database 2019 edition (Netherlands)

Conventions follow gov_extra and added_free: gases that a source gives separately are kept unweighted in the
detail and turned into CO2e with AR5 (DECISIONS.md D-001); sources that give CO2 only say so in detail["Gases"]
(D-002). Every parser is wrapped by @robust, so one bad file never stops the others.
"""

from __future__ import annotations

import csv
import io
import json
import re
import zipfile

from . import provenance
from .gov_extra import (AR5, LB_TO_KG, RAW, clean, co2e, first_file, flag_far_above_median, fnum, gas_detail, guarded,
                        is_biomass, rnd, robust, row)

PARSERS: list = []


def _calamine(path_or_bytes):
    from python_calamine import CalamineWorkbook

    # wrapped so that sheet rows know their place (provenance.py); bytes come from the data file opened last
    if isinstance(path_or_bytes, (bytes, bytearray)):
        return provenance.calamine(CalamineWorkbook.from_filelike(io.BytesIO(path_or_bytes)))
    return provenance.calamine(CalamineWorkbook.from_path(str(path_or_bytes)), path_or_bytes)


def _text(raw: bytes) -> str:
    for enc in ("utf-8-sig", "cp1252"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("latin-1")


def _int(v):
    x = fnum(v)
    return int(x) if x is not None else None


def _gwp_name(ch4, n2o) -> str:
    sets = {"SAR": (21, 310), "AR4": (25, 298), "AR5": (28, 265), "AR6": (27.9, 273)}
    for k, (a, b) in sets.items():
        if ch4 is not None and n2o is not None and abs(ch4 - a) < 0.6 and abs(n2o - b) < 2:
            return f"{k} (CH4 {a:g}, N2O {b:g})"
    return f"CH4 {ch4}, N2O {n2o}" if ch4 is not None else "not stated"


AR5_NOTE = "CO2e computed here with AR5 (CH4 28, N2O 265), the project default (DECISIONS.md D-001)"


# ═══════════════════════════════════════════════════════════════════════════════
# 1. US EPA SmartWay carrier performance data, data years 2011-2021 (US public domain)
# ═══════════════════════════════════════════════════════════════════════════════

SW_HINT = {"Truck": "road freight truck", "Logistics": "freight logistics", "Rail": "rail freight",
           "Barge": "inland waterway barge freight", "Air": "air freight", "Multimodal": "freight logistics"}


def _sw_rows(sid, year, name, mode, cat, base, values):
    for v, unit, label, rank in values:
        if not v or v <= 0:
            continue
        yield row(sid, f"SmartWay carriers > {mode} > {cat or 'all'}", f"{name} ({mode.lower()} carrier, {label})",
                  "United States", year, unit, v / 1000, "3 (cat. 4/9)", "Activity-based",
                  {**base, "SmartWay rank (1 best - 5)": rank}, SW_HINT.get(mode, "freight"))


def _smartway_all_sheet(sid, year, wb):
    """2020 and 2021: the 'All' sheet, same layout as the 2022 file."""
    rows = wb.get_sheet_by_name("All").to_python()
    hi = next(i for i, r in enumerate(rows[:30]) if clean(r[0]) == "Carrier Fleet Name")
    h = [clean(x) for x in rows[hi]]
    ix = {k: j for j, k in enumerate(h) if k}

    def get(r, k):
        return r[ix[k]] if k in ix and ix[k] < len(r) else None

    for r in rows[hi + 1:]:
        name = clean(r[0])
        if not name:
            continue
        mode, cat = clean(get(r, "Mode")), clean(get(r, "SmartWay Ranking Category"))
        base = {"Mode": mode, "SmartWay category": cat, "Fleet type": clean(get(r, "Fleet Type")),
                "SCAC": clean(get(r, "SCAC")), "US DOT": clean(get(r, "US DOT")),
                "Gases": "CO2 only (SmartWay carrier data)", "Note": f"Carrier-specific value for data year {year}."}
        yield from _sw_rows(sid, year, name, mode, cat, base, (
            (fnum(get(r, "g/m CO2")), "vehicle-mile", "per mile", fnum(get(r, "g/m CO2 Rank"))),
            (fnum(get(r, "g/tm CO2")), "short ton-mile", "per ton-mile", fnum(get(r, "g/tm CO2 Rank")))))


def _smartway_raw_sheet(sid, year, wb):
    """2011-2019: one 'raw data' sheet with MODE, CATEGORY, FLEET_NAME, CO2 G/Mile, CO2 G/Ton-Mile, bins."""
    rows = wb.get_sheet_by_name(wb.sheet_names[0]).to_python()
    hi = next(i for i, r in enumerate(rows[:30]) if clean(r[0]).upper() == "MODE")
    h = [clean(x).upper() for x in rows[hi]]
    ix = {k: j for j, k in enumerate(h) if k}

    def get(r, k):
        return r[ix[k]] if k in ix and ix[k] < len(r) else None

    for r in rows[hi + 1:]:
        mode = clean(get(r, "MODE"))
        name = re.sub(r"^\d{5,}:\s*", "", clean(get(r, "FLEET_NAME")))  # 2012 prefixes some names with an id
        if not mode or not name:
            continue
        cat = clean(get(r, "CATEGORY"))
        fid = fnum(get(r, "FLEET_ID"))
        default = fid is not None and fid < 0  # rows like "non-SmartWay Air Carrier - Long Haul"
        scac = clean(get(r, "SCAC"))
        base = {"Mode": mode, "SmartWay category": cat or None, "SCAC": None if scac in ("N/A", "NA") else scac,
                "MC number": clean(get(r, "MCN")), "US DOT": clean(get(r, "DOT")),
                "Average payload (short tons)": fnum(get(r, "AVERAGE PAYLOAD (SHORT TONS)")),
                "Gases": "CO2 only (SmartWay carrier data)",
                "Note": (f"SmartWay default value for carriers that are not SmartWay partners (data year {year})."
                         if default else f"Carrier-specific value for data year {year}.")}
        yield from _sw_rows(sid, year, name, mode, "non-SmartWay default" if default else cat, base, (
            (fnum(get(r, "CO2 G/MILE")), "vehicle-mile", "per mile", fnum(get(r, "CO2_M1_BIN"))),
            (fnum(get(r, "CO2 G/TON-MILE")), "short ton-mile", "per ton-mile", fnum(get(r, "CO2_M2_BIN")))))


@robust
def p_smartway_years():
    rows = []
    for year in range(2011, 2022):
        sid = f"us_epa_smartway_carriers_{year}"
        f = first_file(sid, (".xlsx",))
        if f is None:
            continue
        wb = _calamine(f)
        part = _smartway_all_sheet if "All" in wb.sheet_names else _smartway_raw_sheet
        rows += list(guarded(f"p_smartway_years[{year}]", part(sid, year, wb)))
    # e.g. one barge carrier reports 82,639 kg CO2 per mile in 2017, 4,300 times the barge median
    yield from flag_far_above_median(rows, lambda r: (r["category"].split(" > ")[1], r["unit"]))


PARSERS.append(p_smartway_years)


# ═══════════════════════════════════════════════════════════════════════════════
# 2. US EPA GHG Emission Factors Hub, editions 2011-2024 (US public domain)
# ═══════════════════════════════════════════════════════════════════════════════

HUB_EDITIONS = (2011, 2014, 2015, 2018, 2020, 2021, 2022, 2023, 2024)


def _strip_fn(s) -> str:
    """'Passenger Car A' -> 'Passenger Car', 'Commuter Rail D' -> 'Commuter Rail' (footnote letters)."""
    s = clean(s)
    return re.sub(r"(?<=[a-z\s)])\s*[A-F]$", "", s).strip()


def _hub_tables(rows):
    """[(number, title, name_column, rows)] for each 'Table N' block of a hub sheet."""
    marks = []
    for i, r in enumerate(rows):
        for j in range(min(3, len(r))):
            m = re.fullmatch(r"Table (\d+[a-z]?)", clean(r[j]))
            if m:
                title = " ".join(clean(x) for x in r[j + 1:j + 4] if clean(x))
                marks.append((i, j, m.group(1), title))
                break
    out = []
    for k, (i, j, num, title) in enumerate(marks):
        end = marks[k + 1][0] if k + 1 < len(marks) else len(rows)
        out.append((num, title, j + 1, rows[i:end]))
    return out


def _hub_body(t, nc):
    """Rows of a table (from its title row, so indices match _hub_header) up to the 'Source'/'Notes' footer."""
    for k, r in enumerate(t):
        c = clean(r[nc]) if nc < len(r) else ""
        if k == 0:
            yield r
            continue
        if re.match(r"(Source|Notes?)\b", c):
            return
        yield r


def _hub_header(t, nc, *keys):
    """Index of the first row below the title (and the row itself) whose cells contain all keys (case-insensitive)."""
    for i, r in enumerate(t):
        if i == 0:
            continue
        cells = " | ".join(clean(x).lower() for x in r)
        if all(k.lower() in cells for k in keys):
            return i, [clean(x) for x in r]
    return None, None


def _cols(hdr, pattern):
    return [j for j, h in enumerate(hdr) if re.search(pattern, h, re.I)]


def _hub_gwp(tables):
    """CH4 and N2O GWPs of the edition's own GWP table (the hub tables give gases unweighted)."""
    for num, title, nc, t in tables:
        if "global warming potential" in title.lower() and "blend" not in title.lower():
            ch4 = n2o = None
            for r in t:
                name = clean(r[nc]) if nc < len(r) else ""
                nums = [fnum(x) for x in r[nc + 1:]]
                v = next((x for x in nums if x is not None), None)
                if name in ("CH4", "Methane"):
                    ch4 = v
                elif name in ("N2O", "Nitrous oxide"):
                    n2o = v
            return _gwp_name(ch4, n2o)
    return "not stated"


def _hub_edition(sid, year, path):
    wb = _calamine(path)
    rows = wb.get_sheet_by_name(wb.sheet_names[0]).to_python()
    tables = _hub_tables(rows)
    own_gwp = _hub_gwp(tables)
    region = "United States"
    ed = {"Edition": f"EPA GHG Emission Factors Hub {year}", "Publisher's GWP table in this edition": own_gwp}

    def gas_row(category, activity, unit, c, m, n, scope, hint, extra=None, reg=region, yr=year, method="Activity-based",
                bio=False):
        """c in kg, m and n in kg per unit (already converted)."""
        x = dict(ed)
        if extra:
            x.update(extra)
        if bio:
            x["Note on CO2"] = "Biogenic CO2 reported separately (outside the scopes); value = CH4 + N2O"
        x["CO2e"] = AR5_NOTE
        v = co2e(None if bio else c, m, n, AR5)
        d = gas_detail(None if bio else c, m, n, f"kg/{unit}", AR5, c if bio else None, x)
        return row(sid, category, activity, reg, yr, unit, v, scope, method, d, hint)

    def stationary(t, nc):
        hi, hdr = _hub_header(t, nc, "fuel type", "co2 factor")
        if hi is None:
            return
        co2c, ch4c, n2oc = _cols(hdr, r"^CO2 Factor"), _cols(hdr, r"^CH4 Factor"), _cols(hdr, r"^N2O Factor")
        hcol = next(iter(_cols(hdr, r"Heat(ing)? (Content|Value)")), nc + 1)
        ucol = next(iter(_cols(hdr, r"^Unit$")), None)
        units_row = [clean(x) for x in t[hi + 1]] if hi + 1 < len(t) else []
        phys = "short ton"
        if hcol < len(units_row) and units_row[hcol].lower().startswith("mmbtu per"):
            phys = units_row[hcol][len("mmBtu per"):].strip()
        cat = ""
        for r in list(_hub_body(t, nc))[hi + 1:]:
            name = clean(r[nc]) if nc < len(r) else ""
            hc = clean(r[hcol]) if hcol < len(r) else ""
            if hc.lower().startswith("mmbtu per"):
                phys = hc[len("mmBtu per"):].strip()
                continue
            vals = [fnum(r[j]) if j < len(r) else None for j in co2c + ch4c + n2oc]
            if name and all(v is None for v in vals):
                if name.lower() not in ("fuel type",):
                    cat = name
                continue
            if not name or all(v is None for v in vals):
                continue
            unit_phys = phys
            if ucol is not None and ucol < len(r) and clean(r[ucol]):
                unit_phys = re.sub(r"s$", "", clean(r[ucol]).lower().replace("short tons", "short ton"))
            bio = is_biomass(cat, name)
            for k, unit in ((0, "mmBtu"), (1, unit_phys)):
                if k >= len(co2c):
                    continue
                c = fnum(r[co2c[k]]) if co2c[k] < len(r) else None
                m = fnum(r[ch4c[k]]) if k < len(ch4c) and ch4c[k] < len(r) else None
                n = fnum(r[n2oc[k]]) if k < len(n2oc) and n2oc[k] < len(r) else None
                if c is None and m is None and n is None:
                    continue
                m, n = (x / 1000 if x is not None else None for x in (m, n))  # g -> kg
                extra = {f"Heat content (HHV, mmBtu per {unit_phys})": fnum(r[hcol]) if hcol < len(r) else None,
                         "Basis": "Higher heating value (HHV)"}
                yield gas_row(f"Stationary Combustion > {cat}" if cat else "Stationary Combustion", name, unit,
                              c, m, n, "1", "fuel", extra, bio=bio)

    def mobile_co2(t, nc):
        hi, hdr = _hub_header(t, nc, "fuel type", "kg co2")
        if hi is None:
            return
        vcol = _cols(hdr, r"kg CO2")[0]
        ucol = next(iter(_cols(hdr, r"^Unit")), vcol + 1)
        for r in list(_hub_body(t, nc))[hi + 1:]:
            name, v = clean(r[nc]) if nc < len(r) else "", fnum(r[vcol]) if vcol < len(r) else None
            if not name or v is None or is_biomass(name):
                continue  # biofuel CO2 is biogenic (reported outside the scopes)
            unit = clean(r[ucol]) if ucol < len(r) else ""
            yield row(sid, "Mobile Combustion > CO2 by fuel", name, region, year, unit or "unit", v, "1", "Activity-based",
                      {**ed, "Gases": "CO2 only (CH4 and N2O are per vehicle-mile or per gallon, in the other tables)"},
                      "fuel")

    def ch4n2o(t, nc, label, default_unit, hint):
        hi, hdr = _hub_header(t, nc, "vehicle type", "ch4 factor")
        if hi is None:
            return
        fcol = next(iter(_cols(hdr, r"^Fuel Type")), None)
        ycol = next(iter(_cols(hdr, r"(Model |Vehicle )?Year")), None)
        mcol, ncol = _cols(hdr, r"^CH4 Factor")[0], _cols(hdr, r"^N2O Factor")[0]
        unit = default_unit
        hm = hdr[mcol].lower()
        if "gallon" in hm:
            unit = "gallon"
        elif "mile" in hm:
            unit = "vehicle-mile"
        veh = fuel = ""
        for r in list(_hub_body(t, nc))[hi + 1:]:
            c = clean(r[nc]) if nc < len(r) else ""
            if c.startswith("("):
                veh = f"{veh} {c}"
            elif c:
                veh, fuel = _strip_fn(c), ""
            if fcol is not None and fcol < len(r) and clean(r[fcol]):
                fuel = clean(r[fcol])
            m, n = (fnum(r[j]) if j < len(r) else None for j in (mcol, ncol))
            if m is None and n is None:
                continue
            my = clean(r[ycol]) if ycol is not None and ycol < len(r) else ""
            my = re.sub(r"\.0$", "", my)
            act = ", ".join(x for x in (veh, fuel) if x) + (f", model year {my}" if my else "") + " (CH4 + N2O only)"
            m, n = (x / 1000 if x is not None else None for x in (m, n))
            yield gas_row(f"Mobile Combustion > {label}", act, unit, None, m, n, "1", hint,
                          {"Gases": "CH4 and N2O only (add CO2 from the fuel-based factor)"})

    def electricity(t, nc, title):
        hi, hdr = _hub_header(t, nc, "co2 factor")
        if hi is None:
            return
        units = " ".join(clean(x) for x in t[hi + 1]) if hi + 1 < len(t) else ""
        gwh = "gwh" in units.lower()
        co2c, ch4c, n2oc = _cols(hdr, r"^CO2 Factor"), _cols(hdr, r"^CH4 Factor"), _cols(hdr, r"^N2O Factor")
        acr_col = next(iter(_cols(hdr, r"Acronym")), None)
        name_col = next(iter(_cols(hdr, r"Subregion Name")), None)
        sub_col = next(iter(_cols(hdr, r"Subregion")), nc)
        nonbase_only = "non-baseload" in title.lower()
        src_line = next((clean(r[nc]) for r in t if nc < len(r) and clean(r[nc]).startswith("Source")), "")
        for r in list(_hub_body(t, nc))[hi + 2:]:
            if acr_col is not None:
                acr, name = clean(r[acr_col]), clean(r[name_col]) if name_col is not None else ""
            else:
                s = clean(r[sub_col]) if sub_col < len(r) else ""
                m = re.fullmatch(r"([A-Z]{3,5})\s*\((.+)\)", s)
                acr, name = (m.group(1), m.group(2)) if m else (s, s)
            if not acr or fnum(r[co2c[0]]) is None:
                continue
            us = acr.replace(".", "").upper().startswith("US") or "average" in acr.lower()
            reg = "United States" if us else f"United States (eGRID {acr}: {name})"
            label_name = "U.S. average" if us else name
            for k in range(len(co2c)):
                kind = "non-baseload" if (nonbase_only or k == 1) else "total output"
                c = fnum(r[co2c[k]]) if co2c[k] < len(r) else None
                m = fnum(r[ch4c[k]]) if k < len(ch4c) and ch4c[k] < len(r) else None
                n = fnum(r[n2oc[k]]) if k < len(n2oc) and n2oc[k] < len(r) else None
                if c is None:
                    continue
                if gwh:
                    m, n = (x / 1000 if x is not None else None for x in (m, n))
                c, m, n = (x * LB_TO_KG / 1000 if x is not None else None for x in (c, m, n))  # lb/MWh -> kg/kWh
                extra = {"Original CO2 (lb/MWh)": fnum(r[co2c[k]]), "Data": src_line[:240] or None}
                if kind == "non-baseload":
                    extra["Use"] = "Non-baseload: for estimating avoided emissions, not for inventories"
                yield gas_row(f"Electricity > eGRID subregion ({kind})", f"Electricity, {label_name}, {kind}", "kWh",
                              c, m, n, "2 (location-based)" if kind == "total output" else "", "electricity", extra,
                              reg=reg, method="Grid intensity")

    def steam(t, nc):
        hi, hdr = _hub_header(t, nc, "co2 factor")
        if hi is None:
            return
        c_, m_, n_ = _cols(hdr, r"^CO2 Factor")[0], _cols(hdr, r"^CH4 Factor")[0], _cols(hdr, r"^N2O Factor")[0]
        for r in list(_hub_body(t, nc))[hi + 1:]:
            c = fnum(r[c_]) if c_ < len(r) else None
            if c is None:
                continue
            m, n = (fnum(r[j]) / 1000 if j < len(r) and fnum(r[j]) is not None else None for j in (m_, n_))
            yield gas_row("Steam and Heat", "Purchased steam or heat (natural gas boiler, 80% efficiency)", "mmBtu",
                          c, m, n, "2", "heat and steam")
            return

    def travel(t, nc, category, hint):
        hi, hdr = _hub_header(t, nc, "vehicle type", "co2 factor")
        if hi is None:
            return
        c_, m_, n_ = _cols(hdr, r"^CO2 Factor")[0], _cols(hdr, r"^CH4 Factor")[0], _cols(hdr, r"^N2O Factor")[0]
        u_ = next(iter(_cols(hdr, r"^Units?$")), None)
        seen = set()
        for r in list(_hub_body(t, nc))[hi + 1:]:
            name = _strip_fn(r[nc]) if nc < len(r) else ""
            c = fnum(r[c_]) if c_ < len(r) else None
            if not name or c is None:
                continue
            unit = clean(r[u_]) if u_ is not None and u_ < len(r) else "unit"
            if unit == "ton-mile":
                unit = "short ton-mile"
            if (name, unit) in seen:
                continue  # 2011 repeats some freight rows
            seen.add((name, unit))
            m, n = (fnum(r[j]) / 1000 if j < len(r) and fnum(r[j]) is not None else None for j in (m_, n_))
            h = hint if hint != "auto" else ("freight" if "ton-mile" in unit else "road freight")
            yield gas_row(category, name, unit, c, m, n, "3", h)

    def waste(t, nc):
        body = list(_hub_body(t, nc))
        hi = next((i for i, r in enumerate(body) if nc < len(r) and clean(r[nc]) == "Material"), None)
        if hi is None:
            return
        methods = {j: _strip_fn(body[hi][j]) for j in range(nc + 1, len(body[hi])) if clean(body[hi][j])}
        for r in body[hi + 1:]:
            mat = clean(r[nc]) if nc < len(r) else ""
            if not mat:
                continue
            for j, meth in methods.items():
                v = fnum(r[j]) if j < len(r) else None
                if v is None:
                    continue
                yield row(sid, f"Scope 3 Category 5 & 12 > Waste > {mat}", f"{mat}, {meth.lower()}", region, year,
                          "short ton material", v * 1000, "3", "Activity-based",
                          {**ed, "Original value": f"{r[j]} metric t CO2e / short ton",
                           "GWP": "as used by EPA's WARM model for this edition (not stated in the table)",
                           "Note": "Excludes avoided emissions (EPA adjustment of WARM factors)"}, "waste")

    def gwp_table(t, nc, blend):
        hi, hdr = _hub_header(t, nc, "gwp")
        if hi is None:
            return
        vcol = _cols(hdr, r"GWP")[0]
        fcol = next(iter(_cols(hdr, r"Formula")), None)
        ccol = next(iter(_cols(hdr, r"Composition|Make-up")), None)
        for r in list(_hub_body(t, nc))[hi + 1:]:
            name, v = clean(r[nc]) if nc < len(r) else "", fnum(r[vcol]) if vcol < len(r) else None
            # blends made only of HCFCs (R-406A, R-409A, ...) are listed with GWP 0, because EPA's tables leave
            # Montreal Protocol gases out; "0 kg CO2e" would mislead, so they are skipped
            if not name or v is None or v <= 0:
                continue
            formula = clean(r[fcol]) if fcol is not None and fcol < len(r) else ""
            act = f"{name} ({formula}) released" if formula and formula != name else f"{name} released"
            extra = {"GWP basis": f"100-year GWP as published in this edition ({own_gwp.split(' ')[0]} set)"}
            if blend:
                extra["Blend composition"] = clean(r[ccol]) if ccol is not None and ccol < len(r) else None
            yield row(sid, "Global Warming Potential (GWP)" + (" for Blended Refrigerants" if blend else ""), act,
                      "Global", year, "kg", v, "1", "Activity-based", {**ed, **extra}, "refrigerant")

    for num, title, nc, t in tables:
        tl = title.lower()
        if tl.startswith("stationary combustion"):
            part = stationary(t, nc)
        elif "mobile combustion co2" in tl or "co2 emissions for transportation fuels" in tl:
            part = mobile_co2(t, nc)
        elif "ch4 and n2o" in tl and ("non-road" in tl or "non-highway" in tl):
            part = ch4n2o(t, nc, "CH4 and N2O, non-road vehicles", "gallon", "off-road machinery")
        elif "ch4 and n2o" in tl and "diesel" in tl:
            part = ch4n2o(t, nc, "CH4 and N2O, on-road diesel and alternative-fuel vehicles", "vehicle-mile",
                          "road vehicles")
        elif "ch4 and n2o" in tl:
            part = ch4n2o(t, nc, "CH4 and N2O, on-road gasoline vehicles", "vehicle-mile", "road vehicles")
        elif tl.startswith("electricity"):
            part = electricity(t, nc, title)
        elif tl.startswith("steam and heat"):
            part = steam(t, nc)
        elif "upstream transportation" in tl or "product transport" in tl:
            part = travel(t, nc, "Scope 3 Category 4 & 9 > Upstream and downstream transportation", "auto")
        elif "business travel" in tl:
            part = travel(t, nc, "Scope 3 Category 6 & 7 > Business travel and employee commuting", "passenger travel")
        elif "waste generated" in tl:
            part = waste(t, nc)
        elif "blended refrigerants" in tl or "blended" in tl:
            part = gwp_table(t, nc, True)
        elif "global warming potential" in tl:
            part = gwp_table(t, nc, False)
        else:
            continue
        yield from guarded(f"p_epa_hub_editions[{year} table {num}]", part)


@robust
def p_epa_hub_editions():
    for year in HUB_EDITIONS:
        sid = f"us_epa_ghg_ef_hub_{year}"
        f = first_file(sid, (".xlsx",))
        if f is not None:
            yield from guarded(f"p_epa_hub_editions[{year}]", _hub_edition(sid, year, f))


PARSERS.append(p_epa_hub_editions)


# ═══════════════════════════════════════════════════════════════════════════════
# 3. US EPA eGRID historical files, data years 1996-2000, 2004, 2005, 2007, 2009, 2010, 2012 (US public domain)
# ═══════════════════════════════════════════════════════════════════════════════

EGRID_HIST = "us_epa_egrid_historical_1996_2016"
EGRID_HIST_FILES = {  # data year -> (plant workbook, workbook with state/subregion/NERC/US sheets)
    1996: ("eGRID1996_plant.xls", None), 1997: ("eGRID1997_plant.xls", None), 1998: ("eGRID1998_plant.xls", None),
    1999: ("eGRID1999_plant.xls", None), 2000: ("eGRID2000_plant.xls", None),
    2004: ("eGRID2004_plant.xls", "eGRID2004_aggregation.xls"), 2005: ("eGRID2005_plant.xls", "eGRID2005_aggregation.xls"),
    2007: ("eGRID2007_plant.xls", "eGRID2007_aggregation.xls"), 2009: ("eGRID2009_data.xls", "eGRID2009_data.xls"),
    2010: ("eGRID2010_Data.xls", "eGRID2010_Data.xls"), 2012: ("eGRID2012_Data.xlsx", "eGRID2012_Data.xlsx"),
}  # 2014 and 2016 come from their own sources (us_epa_egrid2014_data, us_epa_egrid2016_data)
EGRID_FUELS = {"COAL": "coal", "GAS": "natural gas", "OIL": "oil", "BIOMASS": "biomass", "OFSL": "other fossil fuel",
               "OTHF": "other or unknown fuel", "GEOTHERMAL": "geothermal", "NUCLEAR": "nuclear", "HYDRO": "hydro",
               "WIND": "wind", "SOLAR": "solar", "C": "coal", "G": "natural gas", "O": "oil"}  # one-letter: 1998-2000


def _egrid_table(wb, prefix):
    """(codes, descriptions, data rows) of the sheet named like PLNT07, EGRDPLNT04, ST05 or 'SRL05 '."""
    name = next((n for n in wb.sheet_names if re.fullmatch(rf"(EGRD)?{prefix}\d{{2}}", n.strip(), re.I)), None)
    if name is None:
        return None, None, []
    rows = wb.get_sheet_by_name(name).to_python()
    code = re.compile(r"[A-Z][A-Z0-9]{3,}")
    for ci, r in enumerate(rows[:10]):
        cells = [str(c).strip() for c in r if str(c).strip()]
        if sum(1 for c in cells if code.fullmatch(c)) >= 5:  # a row of bare field codes
            joined = False
            break
        firsts = [c.split()[0] for c in cells if code.fullmatch(c.split()[0])]
        if len(firsts) >= 5 and len(set(firsts)) >= 0.8 * len(firsts):  # 1996-2000: "PSTATABB State abbreviation"
            joined = True
            break
    else:
        return None, None, []
    codes = [str(c).split()[0] if str(c).split() else "" for c in rows[ci]]
    desc = [" ".join(str(c).split()[1:]) for c in rows[ci]] if joined else [clean(x) for x in rows[ci - 1]]
    return codes, desc, rows[ci + 1:]


def _egrid_fit(pairs):
    """GWP weights behind published CO2e rates: (C2E - CO2) = w1 CH4 + w2 N2O (all lb/MWh), least squares."""
    sxx = sxy = syy = bx = by = 0.0
    for c, m, n, e in pairs:
        d = e - c
        sxx += m * m; sxy += m * n; syy += n * n; bx += m * d; by += n * d
    det = sxx * syy - sxy * sxy
    if not det:
        return "as published (eGRID CO2e)"
    w1, w2 = (bx * syy - by * sxy) / det, (by * sxx - bx * sxy) / det
    name = _gwp_name(w1, w2)
    if name.startswith(("SAR", "AR4", "AR5", "AR6")):
        return name.replace(")", "), derived from eGRID's own rates", 1)
    return f"as published: eGRID's own rates imply CH4 about {w1:.1f} and N2O about {w2:.0f}"


def _egrid_rates(r, ix, desc, pre):
    """CO2, CH4, N2O (lb/MWh) and CO2e (lb/MWh) output emission rates with the prefix PL, ST, SR, NR or US."""
    def g(code):
        j = ix.get(code)
        return fnum(r[j]) if j is not None and j < len(r) else None

    def per_mwh(code):
        v = g(code)
        j = ix.get(code)
        if v is not None and j is not None and "gwh" in desc[j].lower():
            v /= 1000
        return v

    return g(f"{pre}CO2RTA"), per_mwh(f"{pre}CH4RTA"), per_mwh(f"{pre}N2ORTA"), g(f"{pre}C2ERTA")


EGRID_CARE = ("Above 3 kg CO2e per kWh, more than any power plant emits per kWh it delivers (lignite plants reach "
              "about 1.2). Usually a combined heat and power plant whose emissions eGRID does not split between "
              "electricity and heat, or a plant with very little net generation.")


def _egrid_value(c, m, n, e, gwp_txt):
    """kg CO2e per kWh and the detail fields for one rate set."""
    conv = LB_TO_KG / 1000
    d = {"CO2 (kg/kWh)": rnd(c * conv) if c is not None else None,
         "CH4 (kg/kWh)": rnd(m * conv) if m is not None else None,
         "N2O (kg/kWh)": rnd(n * conv) if n is not None else None,
         "Original CO2 (lb/MWh)": c}
    if e:
        d.update({"Original CO2e (lb/MWh)": e, "GWP": gwp_txt})
        return e * conv, d
    if m is not None and n is not None:
        d.update({"GWP": "AR5 (CH4 28, N2O 265)", "CO2e": AR5_NOTE + "; this eGRID year publishes no CO2e rate"})
        return co2e(c, m, n, AR5) * conv, d
    d["Gases"] = "CO2 only (this eGRID year has no CH4 or N2O rates)"
    return c * conv, d


def _egrid_hist_year(year, plant_wb, agg_wb):
    sid = EGRID_HIST
    codes, desc, rows = _egrid_table(plant_wb, "PLNT")
    if codes is None:
        return
    ix = {c: j for j, c in enumerate(codes) if c}
    data = f"eGRID data year {year} (EPA historical eGRID files 1996-2016)"
    if year <= 2000:
        data += "; 1996-2000 data come from the eGRID2002 release, CO2 only"
    plants = []
    for r in rows:
        c, m, n, e = _egrid_rates(r, ix, desc, "PL")
        gen = fnum(r[ix["PLNGENAN"]]) if "PLNGENAN" in ix and ix["PLNGENAN"] < len(r) else None
        if not c or c <= 0 or not gen or gen <= 0:
            continue  # plants without combustion have no rate
        plants.append((r, c, m, n, e, gen))
    gwp_txt = _egrid_fit([(c, m, n, e) for _, c, m, n, e, _ in plants if e and m is not None and n is not None])

    def s(r, code):
        j = ix.get(code)
        return clean(r[j]) if j is not None and j < len(r) else ""

    for r, c, m, n, e, gen in plants:
        state, plant = s(r, "PSTATABB"), s(r, "PNAME")
        if not plant:
            continue
        cat = s(r, "PLFUELCT") or s(r, "PLFFLCTG")  # 1996-2000 use PLFFLCTG and PLPRIMFL
        fuel = EGRID_FUELS.get(cat.upper(), cat.lower() if cat and cat.upper() not in ("N/A", "NA") else "fuel not stated")
        value, gd = _egrid_value(c, m, n, e, gwp_txt)
        oris = fnum(s(r, "ORISPL"))
        yield row(sid, f"eGRID plant output emission rates ({fuel})",
                  f"Electricity from {plant} power plant ({fuel}, {state})", f"US-{state}", year, "kWh", value,
                  "2 (market-based)", "Grid intensity",
                  {"Plant code (EIA ORIS)": int(oris) if oris else None, "Operator": s(r, "OPRNAME"),
                   "Utility": s(r, "UTLSRVNM"), "Control area": s(r, "PCANAME") or s(r, "BANAME"),
                   "eGRID subregion": s(r, "SUBRGN"), "NERC region": s(r, "NERC"),
                   "Primary fuel": " ".join(x for x in (s(r, "PLPRMFL") or s(r, "PLPRIMFL"), f"({cat})" if cat else "")
                                            if x) or None,
                   "Nameplate capacity (MW)": fnum(s(r, "NAMEPCAP")), "Annual net generation (MWh)": round(gen), **gd,
                   "Data": data,
                   "Use": "Plant-specific rate for a past year: for electricity bought directly from this plant "
                          "(market-based). Combustion emissions at the plant only, no upstream fuel supply.",
                   **({"Use with care": EGRID_CARE} if value > 3 else {})},
                  "electricity")

    if agg_wb is None:
        return
    for prefix, pre, label in (("ST", "ST", "state"), ("SRL", "SR", "eGRID subregion"), ("NRL", "NR", "NERC region"),
                               ("US", "US", "U.S.")):
        codes, desc, arows = _egrid_table(agg_wb, prefix)
        if codes is None:
            continue
        aix = {c: j for j, c in enumerate(codes) if c}
        for r in arows:
            c, m, n, e = _egrid_rates(r, aix, desc, pre)
            if not c or c <= 0:
                continue

            def a(code):
                j = aix.get(code)
                return clean(r[j]) if j is not None and j < len(r) else ""

            if prefix == "ST":
                code = a("PSTATABB")
                region, where = f"US-{code}", code
            elif prefix == "SRL":
                code, nm = a("SUBRGN"), a("SRNAME")
                region, where = f"United States (eGRID {code}: {nm})", f"{nm} ({code})"
            elif prefix == "NRL":
                code, nm = a("NERC"), a("NERCNAME")
                region, where = f"United States (NERC {code}: {nm})", f"{nm} ({code})"
            else:
                code, region, where = "US", "United States", "U.S. total"
            if not code:
                continue
            value, gd = _egrid_value(c, m, n, e, gwp_txt)
            yield row(sid, f"eGRID {label} output emission rates (total output)", f"Electricity, {where}, total output",
                      region, year, "kWh", value, "2 (location-based)", "Grid intensity", {**gd, "Data": data},
                      "electricity")


@robust
def p_egrid_historical():
    f = first_file(EGRID_HIST, (".zip",))
    if f is None:
        return
    z = zipfile.ZipFile(f)
    members = {n.rsplit("/", 1)[-1]: n for n in z.namelist()}
    for year, (plant_file, agg_file) in EGRID_HIST_FILES.items():
        if plant_file not in members:
            continue
        plant_wb = _calamine(z.read(members[plant_file]))
        agg_wb = None
        if agg_file:
            agg_wb = plant_wb if agg_file == plant_file else _calamine(z.read(members[agg_file]))
        yield from guarded(f"p_egrid_historical[{year}]", _egrid_hist_year(year, plant_wb, agg_wb))


PARSERS.append(p_egrid_historical)


# ═══════════════════════════════════════════════════════════════════════════════
# 4. Vehicle models: Canada NRCan, France ADEME Car Labelling, UK VCA (tailpipe CO2 per km)
# ═══════════════════════════════════════════════════════════════════════════════

NRCAN = "ca_nrcan_fuel_consumption_ratings"
NRCAN_FUEL = {"X": "regular gasoline", "Z": "premium gasoline", "D": "diesel", "E": "E85 (ethanol)",
              "N": "natural gas", "B": "electricity"}
NRCAN_TRANS = {"A": "automatic", "AM": "automated manual", "AS": "automatic with select shift",
               "AV": "continuously variable", "M": "manual"}


def _nrcan_trans(code: str) -> str:
    m = re.fullmatch(r"([A-Z]+?)(\d*)", clean(code))
    if not m or m.group(1) not in NRCAN_TRANS:
        return clean(code)
    return NRCAN_TRANS[m.group(1)] + (f", {m.group(2)} gears" if m.group(2) else "")


@robust
def p_nrcan_vehicles():
    d = RAW / NRCAN
    if not d.is_dir():
        return
    seen = set()
    for f in sorted(d.glob("my*.csv")):
        if "battery-electric" in f.name:
            continue  # zero tailpipe CO2: no factor to give
        phev = "plug-in-hybrid" in f.name
        early = "1995-2014" in f.name
        for r in csv.DictReader(io.StringIO(_text(f.read_bytes()))):
            r = {clean(k): v for k, v in r.items() if k}
            g = fnum(r.get("CO2 emissions (g/km)"))
            yr = _int(r.get("Model year"))
            if not g or g <= 0 or not yr:
                continue
            make, model, vclass = clean(r.get("Make")), clean(r.get("Model")), clean(r.get("Vehicle class"))
            fuel_code = clean(r.get("Fuel type 2" if phev else "Fuel type"))
            fuel = NRCAN_FUEL.get(fuel_code, fuel_code)
            eng, cyl = fnum(r.get("Engine size (L)")), _int(r.get("Cylinders"))
            trans = _nrcan_trans(r.get("Transmission"))
            spec = ", ".join(x for x in (f"{eng:g} L" if eng else "", f"{cyl} cyl" if cyl else "", trans) if x)
            kind = "plug-in hybrid, " if phev else ""
            act = f"{yr} {make} {model} ({spec}; {kind}{fuel})"
            key = (act, g)
            if key in seen:
                continue
            seen.add(key)
            detail = {"Vehicle class": vclass, "Fuel type": f"{fuel_code} = {fuel}",
                      "Combined (L/100 km)": fnum(r.get("Combined (L/100 km)")),
                      "City (L/100 km)": fnum(r.get("City (L/100 km)")),
                      "Highway (L/100 km)": fnum(r.get("Highway (L/100 km)")),
                      "Combined (mpg, imperial)": fnum(r.get("Combined (mpg)")),
                      "CO2 rating (1 worst - 10 best)": fnum(r.get("CO2 rating")),
                      "Smog rating (1 worst - 10 best)": fnum(r.get("Smog rating")),
                      "Gases": "Tailpipe CO2 only (NRCan/ECCC rating); no CH4 or N2O and no upstream fuel production"}
            if early:
                detail["Test basis"] = ("1995-2014 ratings adjusted by NRCan to the 5-cycle method "
                                        "(approximate values, for comparison with newer models)")
            if fuel_code == "E":
                detail["Note"] = "E85 operation: tailpipe CO2 includes CO2 from the ethanol share (biogenic)"
            if phev:
                detail.update({"Electric mode (Le/100 km, kWh and L per 100 km)": clean(r.get("Combined Le/100 km")),
                               "Electric range (km)": fnum(r.get("Range 1 (km)")), "Motor (kW)": fnum(r.get("Motor (kW)")),
                               "Note": "Plug-in hybrid: CO2 mixes electric-mode and gasoline-only driving (NRCan); "
                                       "emissions from generating the electricity are not included"})
            yield row(NRCAN, f"Canada vehicles (NRCan fuel consumption ratings) > {vclass}", act, "Canada", yr, "km",
                      g / 1000, "1", "Activity-based", detail, "passenger car road vehicle")


PARSERS.append(p_nrcan_vehicles)

ADEME_CAR = "fr_ademe_car_labelling"
ADEME_ENERGY = {"ESSENCE": "petrol", "GAZOLE": "diesel", "ELECTRIC": "electric", "ESS+ELEC HNR": "petrol hybrid",
                "GAZ+ELEC HNR": "diesel hybrid", "ELEC+ESSENC HR": "plug-in hybrid (petrol)",
                "ELEC+GAZOLE HR": "plug-in hybrid (diesel)", "SUPERETHANOL": "E85 flex-fuel", "GPL": "LPG",
                "ESS+G.P.L.": "petrol and LPG", "GAZ NAT.VEH": "natural gas (CNG)", "ESS+GAZ NAT": "petrol and CNG",
                "HYDROGENE": "hydrogen"}


@robust
def p_ademe_car_labelling():
    f = first_file(ADEME_CAR, (".csv",))
    if f is None:
        return
    seen = set()
    for r in csv.DictReader(io.StringIO(_text(f.read_bytes())), delimiter=";"):
        r = {clean(k): v for k, v in r.items() if k}
        lo, hi = fnum(r.get("CO2 vitesse mixte Min")), fnum(r.get("CO2 vitesse mixte Max"))
        v = hi if hi else lo
        if not v or v <= 0:
            continue  # electric and hydrogen cars: no tailpipe CO2
        brand, desc = clean(r.get("Marque")), clean(r.get("Description Commerciale"))
        energy_raw = clean(r.get("Energie"))
        energy = ADEME_ENERGY.get(energy_raw, energy_raw.lower())
        gearbox = clean(r.get("Type de boite")).lower()
        act = f"{brand} {desc} ({energy}{', ' + gearbox if gearbox else ''})"
        key = (act, lo, hi)
        if key in seen:
            continue
        seen.add(key)
        c_lo, c_hi = fnum(r.get("Conso vitesse mixte Min")), fnum(r.get("Conso vitesse mixte Max"))
        yield row(ADEME_CAR, f"France new cars (ADEME Car Labelling) > {clean(r.get('Carrosserie')).lower()}", act,
                  "France", 2026, "km", v / 1000, "1", "Activity-based",
                  {"CO2 WLTP combined, low (g/km)": lo, "CO2 WLTP combined, high (g/km)": hi,
                   "Fuel consumption WLTP combined (l/100 km)":
                       (f"{c_lo:g} to {c_hi:g}" if c_lo and c_hi and c_lo != c_hi else (c_lo or c_hi)),
                   "Electric consumption (Wh/km)": fnum(r.get("Conso elec Max")) or fnum(r.get("Conso elec Min")),
                   "Electric range (km)": fnum(r.get("Autonomie elec Min")) or fnum(r.get("Autonomie elec Max")),
                   "Energy (ADEME code)": energy_raw, "Model": f"{clean(r.get('Libellé modèle'))} / {clean(r.get('Modèle'))}",
                   "Group": clean(r.get("Groupe")), "Segment (gamme)": clean(r.get("Gamme")).lower(),
                   "Body": clean(r.get("Carrosserie")).lower(), "Engine capacity (cm3)": fnum(r.get("Cylindrée")),
                   "Fiscal horsepower": fnum(r.get("Puissance fiscale")), "Empty weight (kg)": fnum(r.get("Poids à vide")),
                   "Bonus-malus": clean(r.get("Bonus-Malus")),
                   "Gases": "Tailpipe CO2 only (WLTP type-approval value); no CH4 or N2O and no fuel production",
                   "Note": "Value = high end of the WLTP range for this version (options and equipment raise it). "
                           "Vehicles on sale in France, list updated quarterly (data as of 2026-11-15)."},
                  "passenger car road vehicle")


PARSERS.append(p_ademe_car_labelling)

VCA = "uk_vca_car_fuel_data"


@robust
def p_vca_cars():
    d = RAW / VCA
    if not d.is_dir():
        return
    for f in sorted(d.glob("vca_*.zip")):
        m = re.match(r"vca_(latest|\d{4})_", f.name)
        if not m:
            continue
        edition = m.group(1)
        year = 2026 if edition == "latest" else int(edition)
        label = "latest list, 2026-12-06" if edition == "latest" else f"guide {edition}"
        z = zipfile.ZipFile(f)
        name = next(n for n in z.namelist() if n.lower().endswith(".csv"))
        seen = set()
        for r in csv.DictReader(io.StringIO(_text(z.read(name)))):
            r = {clean(k): v for k, v in r.items() if k}
            low = {k.lower(): k for k in r}

            def g(*names):
                for n in names:
                    k = low.get(n.lower())
                    if k is not None:
                        return r[k]
                return None

            weighted = fnum(g("WLTP CO2 Weighted"))
            wltp = fnum(g("WLTP CO2", "WLTP CO2 g/km"))
            if weighted and weighted > 1:
                v, basis = weighted, "WLTP weighted combined (plug-in hybrid)"
            elif wltp and wltp > 0:
                v, basis = wltp, "WLTP combined"
            else:
                continue  # battery-electric cars and rows without a CO2 value
            maker, model, desc = clean(g("Manufacturer")), clean(g("Model")), clean(g("Description"))
            fuel, trans = clean(g("Fuel Type")), clean(g("Transmission"))
            ps = fnum(g("Engine Power (PS)"))
            act = f"{maker} {model} {desc} ({fuel.lower()}, {trans}{f', {ps:g} PS' if ps else ''})"
            if (act, v) in seen:
                continue
            seen.add((act, v))
            yield row(VCA, f"UK new cars (VCA {label}) > {fuel}", act, "United Kingdom", year, "km", v / 1000, "1",
                      "Activity-based",
                      {"CO2 basis": basis,
                       ("WLTP CO2, engine only (charge-sustaining, g/km)" if weighted and weighted > 1 else
                        "WLTP CO2 (g/km)"): wltp,
                       "WLTP CO2 weighted (g/km)": weighted or None,
                       "NEDC CO2 (g/km)": fnum(g("NEDC CO2 g/km")),
                       "WLTP combined (l/100 km)": fnum(g("WLTP Metric Combined (Weighted)")) if weighted and weighted > 1
                       else fnum(g("WLTP Metric Combined")),
                       "Electric energy consumption (Wh/km)": fnum(g("Wh/km")),
                       "Powertrain": clean(g("Powertrain")), "Euro standard": clean(g("Euro Standard")),
                       "Engine capacity (cc)": fnum(g("Engine Capacity")), "Engine power (PS)": fnum(g("Engine Power (PS)")),
                       "Testing scheme": clean(g("Testing Scheme")), "Edition": f"VCA car fuel data, {label}",
                       "Gases": "Tailpipe CO2 only (type-approval value); no CH4 or N2O and no fuel production"},
                      "passenger car road vehicle")


PARSERS.append(p_vca_cars)


# ═══════════════════════════════════════════════════════════════════════════════
# 5. Netherlands CBS StatLine 85347NED: fleet-average road vehicle factors (CC BY 4.0)
# ═══════════════════════════════════════════════════════════════════════════════

CBS = "nl_cbs_road_fleet_emission_factors"
CBS_EN = {"Totaal motorvoertuigen": "all motor vehicles", "Personenauto's": "passenger cars",
          "Motorfietsen": "motorcycles", "Voertuigen met bromfietskenteken": "mopeds and other vehicles with a moped plate",
          "Lichte bedrijfsvoertuigen": "light commercial vehicles (vans, light special vehicles)",
          "Zware bedrijfsvoertuigen": "heavy commercial vehicles (lorries, tractor units, heavy special vehicles)",
          "Bussen": "buses"}


@robust
def p_cbs_road_fleet():
    d = RAW / CBS
    data_f, veh_f, per_f = (d / f"85347NED_{x}.json" for x in ("TypedDataSet", "Voertuigtype", "Perioden"))
    if not data_f.exists():
        return
    veh = {v["Key"]: clean(v["Title"]) for v in json.loads(veh_f.read_text())["value"]}
    per = {v["Key"]: clean(v["Title"]) for v in json.loads(per_f.read_text())["value"]}
    for k, r in enumerate(json.loads(data_f.read_text())["value"], start=1):
        provenance.here(data_f, "value", k)  # JSON (CBS OData): the k-th record
        c, n, m = (fnum(r.get(k)) for k in ("KooldioxideCO2_16", "DistikstofoxideN2O_17", "MethaanCH4_18"))
        if c is None:
            continue
        key = clean(r.get("Perioden"))
        year = _int(key[:4])
        title = veh.get(clean(r.get("Voertuigtype")), clean(r.get("Voertuigtype")))
        en = CBS_EN.get(title, title)
        c, m, n = (x / 1000 if x is not None else None for x in (c, m, n))  # g/km -> kg/km
        yield row(CBS, "CBS road traffic fleet emission factors (Netherlands)",
                  f"{en[:1].upper() + en[1:]}, fleet average on Dutch roads", "Netherlands", year, "vehicle-km",
                  co2e(c, m, n, AR5), "1", "Activity-based",
                  {**gas_detail(c, m, n, "kg/vehicle-km", AR5), "Vehicle type (CBS)": title,
                   "Period (CBS)": per.get(key, key), "CO2e": AR5_NOTE,
                   "Boundary": "Average exhaust emissions per vehicle-km of all vehicles on Dutch territory, including "
                               "foreign vehicles (CBS 'parkemissiefactoren'); no fuel production",
                   "Status": "CBS marks the figures from 1990 as provisional"},
                  "road vehicles")


PARSERS.append(p_cbs_road_fleet)


# ═══════════════════════════════════════════════════════════════════════════════
# 6. Statistics Canada 38-10-0098-01: direct plus indirect GHG intensity by industry (Statistics Canada Open Licence)
# ═══════════════════════════════════════════════════════════════════════════════

STATCAN = "ca_statcan_ghg_intensity_by_industry"


@robust
def p_statcan_intensity():
    f = first_file(STATCAN, (".zip",))
    if f is None:
        return
    z = zipfile.ZipFile(f)
    meta = _text(z.read(next(n for n in z.namelist() if n.endswith("_MetaData.csv"))))
    codes = {}
    for r in csv.reader(io.StringIO(meta)):
        if len(r) > 2 and r[0] == "3" and r[2].startswith("["):
            codes[clean(r[1])] = r[2].strip("[]")
    data = list(csv.DictReader(io.StringIO(_text(z.read(next(n for n in z.namelist() if not n.endswith("_MetaData.csv")))))))
    energy = {(r["REF_DATE"], r["Sector"]): fnum(r["VALUE"]) for r in data if "energy" in r["Intensity"].lower()}
    for r in data:
        if "greenhouse" not in r["Intensity"].lower():
            continue
        v = fnum(r["VALUE"])
        # 0.00 is a value below 0.005 after rounding to two decimals (mostly the fictive FC industries): not a factor
        if v is None or v <= 0 or clean(r.get("STATUS")) in ("x", "..", "F"):
            continue
        m = re.fullmatch(r"(.+?)\s*\[(\w+)\]", clean(r["Sector"]))
        sector, code = (m.group(1), m.group(2)) if m else (clean(r["Sector"]), codes.get(clean(r["Sector"]), ""))
        yield row(STATCAN, "Statistics Canada GHG intensity by industry (direct plus indirect)",
                  f"{sector} (IOIC {code})" if code else sector, "Canada", _int(r["REF_DATE"]),
                  "CAD (current dollars of industry output)", v, "3 (cat. 1/2, spend-based)", "Spend-based",
                  {"Original unit": "tonnes CO2e per thousand current dollars of production (= kg per dollar)",
                   "Energy intensity, direct plus indirect (GJ per thousand CAD)": energy.get((r["REF_DATE"], r["Sector"])),
                   "Industry code (IOIC)": code or None, "Table": "Statistics Canada table 38-10-0098-01",
                   "Boundary": "Emissions of the whole supply chain (direct plus indirect) per dollar of the industry's output",
                   "Terminated series": "yes" if clean(r.get("TERMINATED")) == "t" else None,
                   "GWP": "not stated in the table"},
                  sector)


PARSERS.append(p_statcan_intensity)


# ═══════════════════════════════════════════════════════════════════════════════
# 7. Fuel carbon intensities: California LCFS certified pathways, Oregon Clean Fuels Program (g CO2e per MJ)
# ═══════════════════════════════════════════════════════════════════════════════

CARB = "us_carb_lcfs_certified_pathways"
OREGON = "us_or_deq_cfp_carbon_intensities"


def _no_id(s) -> str:
    """'Corn (009)' -> 'Corn', 'LSCP, LLC (70015)' -> 'LSCP, LLC', 'Ethanol (ETH)' -> 'Ethanol'."""
    return re.sub(r"\s*\((?:[A-Z]?\d+|[A-Z]{2,4}|F\d+|C\d+|W\d+)\)\s*;?$", "", clean(s)).strip(" ;")


US_STATES = {
    "Alabama": "AL", "Alaska": "AK", "Arizona": "AZ", "Arkansas": "AR", "California": "CA", "Colorado": "CO",
    "Connecticut": "CT", "Delaware": "DE", "Florida": "FL", "Georgia": "GA", "Hawaii": "HI", "Idaho": "ID",
    "Illinois": "IL", "Indiana": "IN", "Iowa": "IA", "Kansas": "KS", "Kentucky": "KY", "Louisiana": "LA", "Maine": "ME",
    "Maryland": "MD", "Massachusetts": "MA", "Michigan": "MI", "Minnesota": "MN", "Mississippi": "MS", "Missouri": "MO",
    "Montana": "MT", "Nebraska": "NE", "Nevada": "NV", "New Hampshire": "NH", "New Jersey": "NJ", "New Mexico": "NM",
    "New York": "NY", "North Carolina": "NC", "North Dakota": "ND", "Ohio": "OH", "Oklahoma": "OK", "Oregon": "OR",
    "Pennsylvania": "PA", "Rhode Island": "RI", "South Carolina": "SC", "South Dakota": "SD", "Tennessee": "TN",
    "Texas": "TX", "Utah": "UT", "Vermont": "VT", "Virginia": "VA", "Washington": "WA", "Washinton": "WA",
    "West Virginia": "WV", "Wisconsin": "WI", "Wyoming": "WY", "Washington D.C.": "DC"}


def _facility_region(loc: str) -> str:
    """'Iowa' -> 'US-IA', 'Bakersfield, California' -> 'US-CA', 'Ontario, Canada' -> 'Canada', 'Korea, South' -> 'South Korea'."""
    loc = clean(loc)
    if loc in US_STATES:
        return f"US-{US_STATES[loc]}"
    if "korea" in loc.lower():
        return "South Korea"
    last = loc.split(",")[-1].strip()
    if last in US_STATES:
        return f"US-{US_STATES[last]}"
    return "" if last in ("", "None", "NA", "N/A", "Biodiesel") else last


@robust
def p_carb_lcfs():
    f = first_file(CARB, (".xlsx",))
    if f is None:
        return
    rows = _calamine(f).get_sheet_by_name("All Pathways").to_python()
    hi = next(i for i, r in enumerate(rows[:10]) if clean(r[0]).startswith("App/Pathway"))
    h = [clean(x) for x in rows[hi]]
    ix = {k: j for j, k in enumerate(h) if k}

    def g(r, k):
        return r[ix[k]] if k in ix and ix[k] < len(r) else None

    for r in rows[hi + 1:]:
        ci = fnum(g(r, "Current Certified CI"))
        if ci is None:
            continue
        fuel, feed, loc = clean(g(r, "Fuel Type")), clean(g(r, "Feedstock")), clean(g(r, "Facility Location"))
        fuel, feed = _no_id(fuel), _no_id(feed)
        fpc = clean(g(r, "Current Certified FPC"))
        producer, facility = _no_id(g(r, "Company (ID)")), _no_id(g(r, "Facility (ID)"))
        if loc in ("NA", "N/A"):
            loc = ""
        who = facility or producer
        date = clean(g(r, "Certification Date"))
        yr = _int(date[:4]) if re.match(r"\d{4}", date) else None
        odd_date = yr is not None and yr > 2026  # three rows carry dates after the file date (2027, 2028, 2085)
        if odd_date:
            yr = None
        yield row(CARB, f"California LCFS certified fuel pathways > {clean(g(r, 'Fuel Category')) or fuel}",
                  f"{fuel} from {feed}" + (f" ({who}, {loc})" if who else f" ({loc})" if loc else "") +
                  (f" [{fpc}]" if fpc else ""),
                  _facility_region(loc) if loc else "United States", yr, "MJ (fuel energy)", ci / 1000, "",
                  "Life-cycle (LCA)",
                  {"Carbon intensity (g CO2e/MJ)": ci, "Pathway": clean(g(r, "App/Pathway #")),
                   "Facility location (as published)": loc or None,
                   "Fuel pathway code": fpc, "Class": clean(g(r, "Class")),
                   "Calculator version (CA-GREET)": clean(g(r, "Calculator Version")),
                   "Producer": producer or None, "Facility": facility or None,
                   "Certification date": date + (" (as published; later than the file date, so no year is set)"
                                                 if odd_date else ""),
                   "Pathway description": clean(g(r, "Pathway Description") or g(r, "Applicant & Pathway Description"))[:400],
                   "Legacy CI (g CO2e/MJ)": fnum(g(r, "Legacy CI")),
                   "Negative value": ("the pathway is credited with avoided emissions (for example methane from manure "
                                      "that would otherwise escape)") if ci < 0 else None,
                   "Basis": "Certified life-cycle carbon intensity under California's Low Carbon Fuel Standard, "
                            "per MJ of fuel energy (CA-GREET model, as published by CARB)",
                   "Note": "Pathway-specific value for this producer; use for comparisons, not as a generic default"},
                  "fuel")


PARSERS.append(p_carb_lcfs)


@robust
def p_oregon_cfp():
    f = first_file(OREGON, (".xlsx",))
    if f is None:
        return
    wb = _calamine(f)
    rows = wb.get_sheet_by_name(wb.sheet_names[0]).to_python()
    revised = next((clean(r[j + 1]) for r in rows[:5] for j in range(len(r) - 1) if "revised date" in clean(r[j]).lower()), "")
    year = _int(revised[:4]) if re.match(r"\d{4}", revised) else None
    hi = next(i for i, r in enumerate(rows[:15]) if "Fuel Pathway Code" in [clean(x) for x in r])
    h = [clean(x) for x in rows[hi]]
    ix = {k: j for j, k in enumerate(h) if k}

    def g(r, k):
        return r[ix[k]] if k in ix and ix[k] < len(r) else None

    for r in rows[hi + 1:]:
        ci = fnum(g(r, "CI"))
        fuel = clean(g(r, "Fuel Name"))
        if ci is None or not fuel:
            continue
        code = clean(g(r, "Fuel Pathway Code"))
        fac, org = clean(g(r, "Facility Name")), clean(g(r, "Fuel Organization Name"))
        state, country = clean(g(r, "State")), clean(g(r, "Country"))
        where = ", ".join(x for x in (state, country) if x)
        region = f"US-{state}" if country in ("US", "USA", "United States") and len(state) == 2 else (country or "United States")
        yield row(OREGON, f"Oregon Clean Fuels Program carbon intensities > {fuel}",
                  f"{fuel} ({fac or org}{', ' + where if where else ''})" + (f" [{code}]" if code else ""), region, year,
                  "MJ (fuel energy)", ci / 1000, "", "Life-cycle (LCA)",
                  {"Carbon intensity (g CO2e/MJ)": ci, "Fuel pathway code": code, "Organization": org or None,
                   "Facility": fac or None, "Physical pathway code": clean(g(r, "Physical Pathway Code")),
                   "List revised": revised or None,
                   "Negative value": ("the pathway is credited with avoided emissions (for example methane from manure "
                                      "that would otherwise escape)") if ci < 0 else None,
                   "Basis": "Carbon intensity certified for Oregon's Clean Fuels Program, per MJ of fuel energy "
                            "(OR-GREET life-cycle model, as published by Oregon DEQ)",
                   "Note": "Pathway-specific value; use for comparisons, not as a generic default"},
                  "fuel")


PARSERS.append(p_oregon_cfp)


# ═══════════════════════════════════════════════════════════════════════════════
# 8. Australia NGA Factors 2023, 2024, 2025 (CC BY 4.0; Internet Archive copies of the official files)
# ═══════════════════════════════════════════════════════════════════════════════

def _nga_year(year, path):
    src = f"au_dcceew_nga_factors_{year}"
    wb = _calamine(path)
    gwp = f"AR5 GWP100 (NGA Factors {year}); gas columns published already weighted"
    copy = "Internet Archive capture of the official DCCEEW file (dcceew.gov.au unreachable from here)"
    for sheet, scope in (("Energy - Scope 1", "1"), ("Energy - Scope 3", "3")):
        name = next((n for n in wb.sheet_names if n.strip() == sheet), None)
        if name is None:
            continue
        rows = wb.get_sheet_by_name(name).to_python()
        hi = next(i for i, r in enumerate(rows[:10]) if clean(r[0]).startswith("Fuel Type"))
        for r in rows[hi + 1:]:
            ftype, fuel = clean(r[0]), clean(r[1]) if len(r) > 1 else ""
            if not fuel:
                continue
            if scope == "1":
                per_gj, gj, gj_unit, per_unit, unit_txt = (fnum(r[5]), fnum(r[6]), clean(r[7]), fnum(r[8]), clean(r[9]))
                gas = {"CO2 (kg CO2-e/GJ)": fnum(r[2]), "CH4 (kg CO2-e/GJ)": fnum(r[3]), "N2O (kg CO2-e/GJ)": fnum(r[4])}
            else:
                per_gj, gj, gj_unit, per_unit, unit_txt = (fnum(r[2]), fnum(r[3]), clean(r[4]), fnum(r[5]), clean(r[6]))
                gas = {"Source table": clean(r[8]) if len(r) > 8 else None}
            unit = unit_txt.split("/")[-1].strip() if "/" in unit_txt else ""
            label = "combustion (scope 1)" if scope == "1" else "upstream extraction, production and transport (scope 3)"
            base = {**gas, "Energy content": f"{gj:g} {gj_unit}" if gj else None, "GWP": gwp, "Copy": copy}
            if per_unit is not None and unit:
                yield row(src, f"NGA Factors {year} > {ftype}", f"{fuel}, {label}", "Australia", year, unit, per_unit,
                          scope, "Activity-based", base, "fuel")
            if per_gj is not None:
                yield row(src, f"NGA Factors {year} > {ftype}", f"{fuel}, {label}, per GJ", "Australia", year, "GJ",
                          per_gj, scope, "Activity-based", base, "fuel")
    if "Table 1" in wb.sheet_names:
        rows = wb.get_sheet_by_name("Table 1").to_python()
        hi = next((i for i, r in enumerate(rows[:6]) if "scope 2" in " ".join(clean(x).lower() for x in r)), None)
        if hi is not None:
            heads, units = [clean(x).lower() for x in rows[hi]], [clean(x).lower() for x in rows[hi + 1]]
            cols = [(j, "2 (location-based)" if "scope 2" in heads[j] else "3") for j in range(1, len(heads))
                    if "kwh" in (units[j] if j < len(units) else "")]
            for r in rows[hi + 2:]:
                state = clean(r[0])
                if not state:
                    continue
                for j, scope in cols:
                    v = fnum(r[j]) if j < len(r) else None
                    if v is None:
                        continue
                    what = ("consumption (scope 2)" if scope.startswith("2") else
                            "transmission and distribution losses and upstream fuel (scope 3)")
                    yield row(src, f"NGA Factors {year} > Table 1 electricity (location-based)",
                              f"Electricity, {state}, {what}", f"Australia ({state})", year, "kWh", v, scope,
                              "Grid intensity", {"GWP": gwp, "Copy": copy}, "electricity")


@robust
def p_nga_editions():
    for year in (2025, 2024, 2023):
        sid = f"au_dcceew_nga_factors_{year}"
        f = first_file(sid, (".xlsx",))
        if f is not None:
            yield from guarded(f"p_nga_editions[{year}]", _nga_year(year, f))


PARSERS.append(p_nga_editions)


# ═══════════════════════════════════════════════════════════════════════════════
# 9. RIVM food database, 2019 edition (CC BY 4.0)
# ═══════════════════════════════════════════════════════════════════════════════

RIVM19 = "rivm_food_lca_2019"
RIVM19_BOUNDARY = {"tot-en-met-distributie": "to distribution", "tot-en-met-retail": "to retail",
                   "tot-en-met-consumptie": "to consumption, incl. preparation at home"}


@robust
def p_rivm_2019():
    f = first_file(RIVM19, (".xlsx",))
    if f is None:
        return
    wb = _calamine(f)
    for sheet, boundary in RIVM19_BOUNDARY.items():
        if sheet not in wb.sheet_names:
            continue
        rows = wb.get_sheet_by_name(sheet).to_python()
        hi = next(i for i, r in enumerate(rows[:5]) if clean(r[0]) == "Naam")
        for r in rows[hi + 1:]:
            name, v = clean(r[0]), fnum(r[3]) if len(r) > 3 else None
            if not name or v is None:
                continue
            group = clean(r[1])
            nevo = fnum(r[9]) if len(r) > 9 else None
            yield row(RIVM19, f"RIVM food database 2019 > {group or 'other'}", f"{name} ({boundary})", "Netherlands",
                      2019, "kg", v, "3", "Life-cycle (LCA)",
                      {"System boundary": boundary, "NEVO code": int(nevo) if nevo else None, "Product group": group,
                       "Land use (m2a crop eq/kg)": rnd(fnum(r[7]), 4), "Water consumption (m3/kg)": rnd(fnum(r[8]), 4),
                       "Terrestrial acidification (kg SO2 eq/kg)": rnd(fnum(r[4]), 4),
                       "Freshwater eutrophication (kg P eq/kg)": rnd(fnum(r[5]), 4),
                       "Marine eutrophication (kg N eq/kg)": rnd(fnum(r[6]), 4),
                       "Note": "2019 edition (database version 4 October 2019). RIVM says its values are not directly "
                               "comparable with the 2024 edition (rivm_food_lca_2024), which uses an updated method."},
                      "food")


PARSERS.append(p_rivm_2019)
