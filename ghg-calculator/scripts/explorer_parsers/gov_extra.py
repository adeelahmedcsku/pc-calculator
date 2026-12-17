"""Parsers for government / regulator emission-factor spreadsheets in data/raw/<source_id>/.

Each generator yields dicts with the keys
    src, category, activity, region, year, unit, value, scope, method, detail, sector_hint
where `value` is kg CO2e per `unit` (the denominator only).

Conventions used here
  * Gas totals are computed only when the table gives CO2, CH4 and N2O; the GWP set is
    the one the publisher uses (stated in detail["GWP"]). Tables that give CO2 alone are
    kept with detail["Gases"] = "CO2 only".
  * Biomass fuels: biogenic CO2 is left out of `value` (GHG Protocol convention) and
    shown in the detail; the value then holds the CH4 + N2O part only.
  * Every parser is wrapped by @robust: an exception in one table logs a warning to
    stderr and the other tables / sources still come through.

Looked at but not registered in PARSERS:
  * fr_ademe_fe_transport_routier: the file holds only CO, HC, NOx and particulate
    factors (g/km), no CO2 or other greenhouse gas.
"""

from __future__ import annotations

import functools
import re
import sys
import traceback
from pathlib import Path

from . import provenance

RAW = Path(__file__).resolve().parents[2] / "data" / "raw"

LB_TO_KG = 0.45359237
AR5 = {"CH4": 28.0, "N2O": 265.0}
AR6 = {"CH4": 27.0, "N2O": 273.0}  # CH4 non-fossil, as used for combustion


# ─── small local helpers (kept local to avoid a circular import with the builder) ──

def clean(s) -> str:
    return re.sub(r"\s+", " ", str(s or "")).strip().strip("'\"").strip()


def fnum(v) -> float | None:
    """Robust number: handles comma decimals, thin/nb spaces, footnote letters ('1515a',
    '2 560c', '0.000422※'), and NA-like markers."""
    if v is None or isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return float(v)
    s = re.sub(r"[\s   ]", "", str(v))
    s = s.replace("※", "").replace("*", "")
    if not s or s.upper() in ("NA", "N/A", "-", "--", "–", "NAN", "NO", "NE", "X", "C"):
        return None
    s = re.sub(r"(?<=\d)[a-zA-Z](,?[a-zA-Z])*$", "", s)  # trailing footnote letters
    if "," in s and "." not in s:
        s = s.replace(",", ".")
    try:
        return float(s)
    except ValueError:
        return None


def first_file(source_id: str, suffixes: tuple[str, ...]) -> Path | None:
    d = RAW / source_id
    if not d.is_dir():
        return None
    files = sorted(p for p in d.iterdir() if p.is_file() and p.suffix.lower() in suffixes)
    return files[0] if files else None


def workbook(source_id: str):
    import openpyxl
    import warnings

    f = first_file(source_id, (".xlsx", ".xlsm"))
    if f is None:
        return None
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        return openpyxl.load_workbook(f, read_only=True, data_only=True)


def rows_of(ws) -> list[tuple]:
    """All rows of a sheet; each row knows its place (provenance.py), so a factor built from it can cite it."""
    return list(ws.iter_rows(values_only=True))


def cell(r, j):
    return r[j] if r is not None and j < len(r) else None


def rnd(x: float | None, n: int = 6):
    return None if x is None else float(f"{x:.{n}g}")


def co2e(co2, ch4, n2o, gwp=AR5) -> float:
    return (co2 or 0.0) + (ch4 or 0.0) * gwp["CH4"] + (n2o or 0.0) * gwp["N2O"]


def gwp_label(gwp) -> str:
    return f"{'AR5' if gwp is AR5 else 'AR6' if gwp is AR6 else 'custom'} (CH4 {gwp['CH4']:g}, N2O {gwp['N2O']:g})"


def row(src, category, activity, region, year, unit, value, scope="", method="Activity-based", detail=None,
        sector_hint=""):
    d = {k: v for k, v in (detail or {}).items() if v not in (None, "", "-")}
    return provenance.stamp(dict(src=src, category=clean(category), activity=clean(activity), region=region,
                                 year=int(year) if year not in (None, "") else None, unit=unit, value=float(value),
                                 scope=scope, method=method, detail=d or None, sector_hint=sector_hint))


def _warn(name: str, exc: BaseException) -> None:
    tb = traceback.extract_tb(exc.__traceback__)[-1]
    print(f"  [gov_extra] {name}: {type(exc).__name__}: {exc} (line {tb.lineno})", file=sys.stderr)


def robust(fn):
    """Generator wrapper: an exception stops this parser but keeps the rows already yielded."""

    @functools.wraps(fn)
    def wrapper(*a, **k):
        try:
            yield from fn(*a, **k)
        except Exception as exc:  # noqa: BLE001 - one bad file must not break the build
            _warn(fn.__name__, exc)

    return wrapper


def guarded(name, gen):
    """Same as @robust but for one table inside a multi-table parser."""
    try:
        yield from gen
    except Exception as exc:  # noqa: BLE001
        _warn(name, exc)


def flag_far_above_median(rows: list, key, factor: float = 10.0, note: str = "") -> list:
    """Add a "Use with care" note to rows more than `factor` times the median of their group (at least 3 rows)."""
    groups: dict = {}
    for r in rows:
        groups.setdefault(key(r), []).append(r["value"])
    med = {k: sorted(v)[len(v) // 2] for k, v in groups.items() if len(v) >= 3}
    for r in rows:
        m = med.get(key(r))
        if m and r["value"] > factor * m:
            r["detail"] = {**(r.get("detail") or {}), "Use with care": note or
                           f"More than {factor:g} times the median of similar rows ({m:.3g}); probably a reporting error."}
    return rows


def gas_detail(co2=None, ch4=None, n2o=None, unit="kg", gwp=None, biogenic=None, extra=None):
    d = {}
    if co2 is not None:
        d[f"CO2 ({unit})"] = rnd(co2)
    if ch4 is not None:
        d[f"CH4 ({unit})"] = rnd(ch4)
    if n2o is not None:
        d[f"N2O ({unit})"] = rnd(n2o)
    if biogenic is not None:
        d[f"Biogenic CO2, not in value ({unit})"] = rnd(biogenic)
    if gwp is not None and (ch4 is not None or n2o is not None):
        d["GWP"] = gwp_label(gwp)
    if extra:
        d.update(extra)
    return d


def is_biomass(*texts) -> bool:
    t = " ".join(str(x or "") for x in texts).lower()
    if "peat" in t:  # peat is listed under biomass by EPA but its CO2 counts as fossil (IPCC)
        return False
    return bool(re.search(r"biomass|biomasa|wood|bagasse|bamboo|straw|landfill gas|biogas|softwood|hardwood"
                          r"|kraft|pulping|agricultural byproduct|solid byproduct|biodiesel|ethanol \(100%\)"
                          r"|rendered animal fat|vegetable oil", t))


# ═══════════════════════════════════════════════════════════════════════════════
# 1. Cornerstone Emission Factors Hub 2026 (machine-readable, long format by gas)
# ═══════════════════════════════════════════════════════════════════════════════

CORNERSTONE = "cornerstone_emission_factors_hub_2026"


@robust
def p_cornerstone_hub():
    wb = workbook(CORNERSTONE)
    if wb is None:
        return
    gwp = dict(AR6)
    try:
        for r in rows_of(wb["GWPs (100-year)"])[1:]:
            if clean(cell(r, 1)) in ("CH4", "N2O") and fnum(cell(r, 2)):
                gwp[clean(r[1])] = fnum(r[2])
    except KeyError:
        pass
    gwp_text = f"AR6 (CH4 non-fossil {gwp['CH4']:g}, N2O {gwp['N2O']:g})"

    def grouped(sheet):
        rows = rows_of(wb[sheet])
        h = [clean(x) for x in rows[0]]
        ig, iv, inum, iden = (h.index(k) for k in ("Greenhouse Gas", "Emission Factor", "UOM Numerator",
                                                   "UOM Denominator"))
        keys = [j for j, k in enumerate(h) if k and j not in (ig, iv, inum, iden) and k != "Emission Category"
                and not k.startswith("Notes")]
        notes = next((j for j, k in enumerate(h) if k.startswith("Notes")), None)
        groups: dict[tuple, dict] = {}
        for r in rows[1:]:
            if not r or cell(r, ig) in (None, ""):
                continue
            key = tuple(clean(cell(r, j)) for j in keys) + (clean(cell(r, iden)),)
            g = groups.setdefault(key, {"fields": {h[j]: clean(cell(r, j)) for j in keys}, "unit": clean(cell(r, iden)),
                                        "num": clean(cell(r, inum)), "gases": {}, "note": "",
                                        "cat": clean(cell(r, 0)), "refs": []})
            g["gases"][clean(r[ig])] = fnum(cell(r, iv))
            g["refs"].append(provenance.ref_of(r))  # one row per gas; the factor cites the first
            if notes is not None and cell(r, notes):
                g["note"] = clean(r[notes])
        return list(groups.values())

    def emit(g, category, activity, scope, hint, year=2026, unit=None, extra=None, method="Activity-based",
             region="United States"):
        provenance.at(g["refs"][0])  # the group's first gas row (the sheet was read to its end before)
        gs = g["gases"]
        div = 1000.0 if g["num"] == "g" else 1.0
        co2, ch4, n2o = (gs.get(k) for k in ("CO2", "CH4", "N2O"))
        co2, ch4, n2o = (x / div if x is not None else None for x in (co2, ch4, n2o))
        unit = unit or g["unit"]
        conv = 1000.0 if unit == "MWh" else 1.0
        if unit == "MWh":
            unit = "kWh"
        extra = dict(extra or {})
        if g["note"]:
            extra["Note"] = g["note"]
        if len(g["refs"]) > 1:
            extra["Source rows"] = provenance.span(g["refs"])
        if "CO2e" in gs and gs["CO2e"] is not None:
            v = gs["CO2e"] / div
            d = {"GWP": "AR4 (WARM model)"} if "AR4" in g["note"] else {}
            d.update(extra)
            yield row(CORNERSTONE, category, activity, region, year, unit, v / conv, scope, method, d, hint)
            return
        biogenic = None
        if co2 is not None and is_biomass(category, activity):
            if ch4 is None and n2o is None:
                return  # only biogenic CO2 given: nothing to count in scope 1
            biogenic, co2 = co2, None
            extra["Note on CO2"] = "Biogenic CO2 reported separately (outside scopes); value = CH4 + N2O"
            activity += " (biogenic CO2 excluded)"
        if co2 is None and biogenic is None and (ch4 is not None or n2o is not None):
            extra["Gases"] = "CH4 and N2O only (CO2 is in the fuel-based factors)"
            activity += " (CH4 + N2O only)"
        elif ch4 is None and n2o is None and co2 is not None:
            extra["Gases"] = "CO2 only"
        v = co2e(co2, ch4, n2o, gwp)
        d = gas_detail(co2, ch4, n2o, f"kg/{g['unit']}", None, biogenic, extra)
        if ch4 is not None or n2o is not None:
            d["GWP"] = gwp_text
        yield row(CORNERSTONE, category, activity, region, year, unit, v / conv, scope, method, d, hint)

    def sheet_name(prefix):
        return next(s for s in wb.sheetnames if s.strip().startswith(prefix))

    def stationary():
        for g in grouped("Stationary Combustion"):
            f = g["fields"]
            yield from emit(g, f"Stationary Combustion > {f['Emission Source Category']}", f["Emission Source"], "1",
                            "fuel")

    def mobile_co2():
        for g in grouped("Mobile Combustion CO2"):
            yield from emit(g, "Mobile Combustion > CO2 by fuel", g["fields"]["Fuel Type"], "1", "fuel")

    def mobile_ch4():
        for g in grouped("Mobile Combustion CH4 N2O"):
            f = g["fields"]
            my = f["Model Year"]
            act = f"{f['Vehicle Type']}, {f['Fuel Type']}" + (
                f", model year {my}" if my and my.lower() not in ("all", "n/a", "none") else "")
            yield from emit(g, f"Mobile Combustion > {f['Emission Source Category']} CH4 and N2O", act, "1",
                            "road vehicles" if f["Emission Source Category"] == "On-Road" else "off-road machinery")

    def electricity():
        rows = rows_of(wb["Electricity"])
        loss = {clean(r[1]): fnum(r[5]) for r in rows[1:] if r and clean(cell(r, 6)).startswith("Grid Gross Loss")}
        for g in grouped("Electricity"):
            f = g["fields"]
            if f["Emission Source"] in ("N/A", ""):
                continue
            acr, name, src = f["eGRID Subregion Acronym"], f["eGRID Subregion Name"], f["Emission Source"]
            total = src == "Total Output"
            extra = {"eGRID subregion": f"{acr} ({name})", "Grid gross loss (%)": loss.get(acr),
                     "Data": "eGRID2024 (released March 2026)"}
            if not total:
                extra["Use"] = "Non-baseload: for estimating avoided emissions, not for inventories"
            yield from emit(g, f"Electricity > eGRID subregion ({src})", f"Electricity, {name} ({acr}), {src.lower()}",
                            "2 (location-based)" if total else "", "electricity", year=2024, extra=extra,
                            method="Grid intensity", region=f"United States (eGRID {acr}: {name})")

    def steam():
        for g in grouped("Steam and Heat"):
            yield from emit(g, "Steam and Heat", "Purchased steam or heat (natural gas boiler, 80% efficiency)", "2",
                            "heat and steam")

    def transport():
        for g in grouped(sheet_name("Scope 3 Cat 4")):
            yield from emit(g, "Scope 3 Category 4 & 9 > Upstream and downstream transportation",
                            g["fields"]["Vehicle Type"], "3", "freight")

    def waste():
        for g in grouped(sheet_name("Scope 3 Cat 5")):
            f = g["fields"]
            yield from emit(g, f"Scope 3 Category 5 & 12 > Waste > {f['Emission Source Category']}",
                            f"{f['Emission Source Category']}, {f['Emission Source'].lower()}", "3", "waste")

    def travel():
        for g in grouped(sheet_name("Scope 3 Cat 6")):
            yield from emit(g, "Scope 3 Category 6 & 7 > Business travel and employee commuting",
                            g["fields"]["Vehicle Type"], "3", "passenger travel")

    def gwps():
        for r in rows_of(wb["GWPs (100-year)"])[1:]:
            v = fnum(cell(r, 2))
            if v is None or not cell(r, 1):
                continue
            yield row(CORNERSTONE, f"GWPs (100-year) > {clean(r[0])}", f"{clean(r[1])} released (leak / emission)",
                      "Global", 2026, "kg", v, "1", "Activity-based",
                      {"GWP basis": "IPCC AR6, 100-year", "Note": clean(cell(r, 3))[:300]}, "refrigerant")

    for name, part in (("stationary", stationary), ("mobile_co2", mobile_co2), ("mobile_ch4", mobile_ch4),
                       ("electricity", electricity), ("steam", steam), ("transport", transport), ("waste", waste),
                       ("travel", travel), ("gwps", gwps)):
        yield from guarded(f"p_cornerstone_hub.{name}", part())


# ═══════════════════════════════════════════════════════════════════════════════
# 2. US EPA GHG Emission Factors Hub 2025 (one human-readable sheet)
# ═══════════════════════════════════════════════════════════════════════════════

EPA_HUB = "us_epa_ghg_ef_hub_2025"


def _strip_fn(s: str) -> str:
    """'Passenger Car A' -> 'Passenger Car', 'Medium- and Heavy-Duty TruckC' -> '... Truck', 'RecycledA'."""
    s = clean(s)
    return re.sub(r"(?<=[a-z\s)])\s*[A-E]$", "", s).strip()


@robust
def p_epa_hub():
    wb = workbook(EPA_HUB)
    if wb is None:
        return
    rows = rows_of(wb.worksheets[0])
    starts = [(i, int(m.group(1))) for i, r in enumerate(rows)
              if (m := re.fullmatch(r"Table (\d+)", clean(cell(r, 1))))]
    tables = {}
    for k, (i, n) in enumerate(starts):
        end = starts[k + 1][0] if k + 1 < len(starts) else len(rows)
        tables[n] = rows[i:end]
    gwp, yr, region = AR5, 2025, "United States"

    def body(t):
        """Rows up to the 'Source:' footer."""
        for r in t[1:]:
            if clean(cell(r, 2)).startswith("Source"):
                return
            yield r

    def t1():
        unit_phys, cat = "short ton", ""
        for r in body(tables[1]):
            c2, c3 = clean(cell(r, 2)), clean(cell(r, 3))
            if c3.startswith("mmBtu per"):
                unit_phys = c3.replace("mmBtu per", "").strip()
                continue
            if c2 and all(cell(r, j) in (None, "") for j in range(3, 10)):
                cat = c2
                continue
            co2 = fnum(cell(r, 4))
            if not c2 or co2 is None or c2 == "Fuel Type":
                continue
            bio = is_biomass(cat, c2)
            hc = fnum(cell(r, 3))
            for unit, ic in (("mmBtu", 4), (unit_phys, 7)):
                c, m, n = fnum(cell(r, ic)), fnum(cell(r, ic + 1)), fnum(cell(r, ic + 2))
                if c is None:
                    continue
                m, n = (x / 1000 if x is not None else None for x in (m, n))
                extra = {"Heat content (HHV, mmBtu per " + unit_phys + ")": hc, "Basis": "Higher heating value (HHV)"}
                if bio:
                    extra["Note on CO2"] = "Biogenic CO2 reported separately (outside scopes); value = CH4 + N2O"
                v = co2e(None if bio else c, m, n, gwp)
                d = gas_detail(None if bio else c, m, n, f"kg/{unit}", gwp, c if bio else None, extra)
                yield row(EPA_HUB, f"Stationary Combustion > {cat}", c2, region, yr, unit, v, "1", "Activity-based",
                          d, "fuel")

    def t2():
        for r in body(tables[2]):
            v = fnum(cell(r, 3))
            if v is None or not cell(r, 2) or is_biomass(cell(r, 2)):
                continue  # biofuel CO2 is biogenic (reported outside the scopes)
            yield row(EPA_HUB, "Mobile Combustion > CO2 by fuel", clean(r[2]), region, yr, clean(cell(r, 4)), v, "1",
                      "Activity-based", {"Gases": "CO2 only (CH4 and N2O are per vehicle-mile, Tables 3-5)"}, "fuel")

    def ch4n2o(table, label, unit, cols, hint):
        veh = fuel = ""
        for r in body(tables[table]):
            c2 = clean(cell(r, 2))
            if c2.startswith("("):
                veh = f"{veh} {c2}"
            elif c2 and c2 not in ("Vehicle Type",):
                veh, fuel = _strip_fn(c2), ""
            fcol, ycol, mcol, ncol = cols
            if fcol is not None and clean(cell(r, fcol)):
                fuel = clean(cell(r, fcol))
            m, n = fnum(cell(r, mcol)), fnum(cell(r, ncol))
            if m is None and n is None:
                continue
            my = clean(cell(r, ycol)) if ycol is not None else ""
            act = ", ".join(x for x in (veh, fuel) if x) + (f", model year {my}" if my else "") + " (CH4 + N2O only)"
            m, n = (x / 1000 if x is not None else None for x in (m, n))
            yield row(EPA_HUB, f"Mobile Combustion > {label}", act, region, yr, unit, co2e(None, m, n, gwp), "1",
                      "Activity-based",
                      gas_detail(None, m, n, f"kg/{unit}", gwp,
                                 extra={"Gases": "CH4 and N2O only (add CO2 from the fuel-based factor)"}), hint)

    def t6():
        for r in body(tables[6]):
            acr, name = clean(cell(r, 2)), clean(cell(r, 3))
            if fnum(cell(r, 4)) is None:
                continue
            reg = "United States" if acr == "US Average" else f"United States (eGRID {acr}: {name})"
            for ic, label, scope in ((4, "total output", "2 (location-based)"), (7, "non-baseload", "")):
                c, m, n = (fnum(cell(r, ic + k)) for k in range(3))
                if c is None:
                    continue
                c, m, n = (x * LB_TO_KG / 1000 if x is not None else None for x in (c, m, n))
                extra = {"Original unit": "lb/MWh", "Original CO2": cell(r, ic), "Grid gross loss (%)": cell(r, 10),
                         "Data": "eGRID2023 (January 2025)"}
                if scope == "":
                    extra["Use"] = "Non-baseload: for estimating avoided emissions, not for inventories"
                yield row(EPA_HUB, f"Electricity > eGRID subregion ({label})", f"Electricity, {name}, {label}", reg,
                          2023, "kWh", co2e(c, m, n, gwp), scope, "Grid intensity",
                          gas_detail(c, m, n, "kg/kWh", gwp, extra=extra), "electricity")

    def t7():
        for r in body(tables[7]):
            c = fnum(cell(r, 3))
            if c is None:
                continue
            m, n = fnum(cell(r, 4)) / 1000, fnum(cell(r, 5)) / 1000
            yield row(EPA_HUB, "Steam and Heat", "Purchased steam or heat (natural gas boiler, 80% efficiency)", region,
                      yr, "mmBtu", co2e(c, m, n, gwp), "2", "Activity-based", gas_detail(c, m, n, "kg/mmBtu", gwp),
                      "heat and steam")

    def t8_10(table, category, scope, hint):
        for r in body(tables[table]):
            c = fnum(cell(r, 3))
            if c is None or not cell(r, 2):
                continue
            m, n = (fnum(cell(r, j)) for j in (4, 5))
            m, n = (x / 1000 if x is not None else None for x in (m, n))
            unit = clean(cell(r, 6))
            act = _strip_fn(r[2])
            h = hint if hint != "auto" else ("freight" if "ton-mile" in unit else "road freight")
            yield row(EPA_HUB, category, act, region, yr, unit, co2e(c, m, n, gwp), scope, "Activity-based",
                      gas_detail(c, m, n, f"kg/{unit}", gwp), h)

    def t9():
        t = list(body(tables[9]))
        hi = next(i for i, r in enumerate(t) if clean(cell(r, 2)) == "Material")
        methods = {j: _strip_fn(cell(t[hi], j)) for j in range(3, 9) if cell(t[hi], j)}
        for r in t[hi + 1:]:
            mat = clean(cell(r, 2))
            if not mat:
                continue
            for j, meth in methods.items():
                v = fnum(cell(r, j))
                if v is None:
                    continue
                yield row(EPA_HUB, f"Scope 3 Category 5 & 12 > Waste > {mat}", f"{mat}, {meth.lower()}", region, yr,
                          "short ton material", v * 1000, "3", "Activity-based",
                          {"Original value": f"{cell(r, j)} metric t CO2e / short ton", "GWP": "AR4 (WARM model)",
                           "Note": "Excludes avoided emissions (EPA adjustment of WARM factors)"}, "waste")

    def t11_12():
        for r in body(tables[11]):
            v = fnum(cell(r, 4))
            if v is None or not cell(r, 2):
                continue
            yield row(EPA_HUB, "Global Warming Potential (GWP)", f"{clean(r[2])} ({clean(cell(r, 3))}) released",
                      "Global", yr, "kg", v, "1", "Activity-based", {"GWP basis": "IPCC AR5, 100-year"}, "refrigerant")
        for r in body(tables[12]):
            v = fnum(cell(r, 3))
            if v is None or not cell(r, 2):
                continue
            yield row(EPA_HUB, "Global Warming Potential (GWP) for Blended Refrigerants", f"{clean(r[2])} released",
                      "Global", yr, "kg", v, "1", "Activity-based",
                      {"GWP basis": "IPCC AR5, 100-year", "Blend composition": clean(cell(r, 4))}, "refrigerant")

    parts = (("t1", t1), ("t2", t2),
             ("t3", lambda: ch4n2o(3, "CH4 and N2O, on-road gasoline vehicles", "vehicle-mile", (None, 3, 4, 5),
                                   "road vehicles")),
             ("t4", lambda: ch4n2o(4, "CH4 and N2O, on-road diesel and alternative-fuel vehicles", "vehicle-mile",
                                   (3, 4, 5, 6), "road vehicles")),
             ("t5", lambda: ch4n2o(5, "CH4 and N2O, non-road vehicles", "gallon", (3, None, 4, 5),
                                   "off-road machinery")),
             ("t6", t6), ("t7", t7),
             ("t8", lambda: t8_10(8, "Scope 3 Category 4 & 9 > Upstream and downstream transportation", "3", "auto")),
             ("t9", t9),
             ("t10", lambda: t8_10(10, "Scope 3 Category 6 & 7 > Business travel and employee commuting", "3",
                                   "passenger travel")),
             ("t11_12", t11_12))
    for name, part in parts:
        yield from guarded(f"p_epa_hub.{name}", part())


# ═══════════════════════════════════════════════════════════════════════════════
# 3. EPA eGRID2023 summary tables (subregion + state output emission rates)
# ═══════════════════════════════════════════════════════════════════════════════

EGRID = "us_epa_egrid2023_summary_tables"


@robust
def p_egrid_summary():
    wb = workbook(EGRID)
    if wb is None:
        return

    def table(sheet, subregion):
        rows = rows_of(wb[sheet])
        hi = next(i for i, r in enumerate(rows) if r and "CO₂" in [clean(x) for x in r])
        h = [clean(x) for x in rows[hi]]
        # blocks start at each 'CO₂' column: CO2, CH4, N2O, CO2e
        blocks = [j for j, x in enumerate(h) if x == "CO₂"]
        loss_col = next((j for j, x in enumerate(h) if x.startswith("Grid Gross Loss")), None)
        for r in rows[hi + 1:]:
            code = clean(cell(r, 1))
            if not code or fnum(cell(r, blocks[0])) is None:
                continue
            name = clean(cell(r, 2)) if subregion else ""
            if code == "U.S.":
                reg = "United States"
            elif subregion:
                reg = f"United States (eGRID {code}: {name})"
            else:
                reg = f"US-{code}"
            for k, j in enumerate(blocks):
                c, m, n, e = (fnum(cell(r, j + d)) for d in range(4))
                if e is None:
                    continue
                total = k == 0
                label = "total output" if total else "non-baseload output"
                conv = LB_TO_KG / 1000
                extra = {"Original CO2e (lb/MWh)": cell(r, j + 3), "CO2 (kg/kWh)": rnd(c * conv),
                         "CH4 (kg/kWh)": rnd(m * conv) if m is not None else None,
                         "N2O (kg/kWh)": rnd(n * conv) if n is not None else None,
                         "GWP": "AR5 (eGRID2023 CO2e)", "Data": "eGRID2023 (rev 2)"}
                if loss_col is not None:
                    extra["Grid gross loss (%)"] = cell(r, loss_col)
                if not total:
                    extra["Use"] = "Non-baseload: for estimating avoided emissions, not for inventories"
                where = f"{name} ({code})" if subregion else (code if code != "U.S." else "U.S. total")
                cat = f"{'Subregion' if subregion else 'State'} output emission rates ({label})"
                yield row(EGRID, cat, f"Electricity, {where}, {label}", reg, 2023, "kWh", e * conv,
                          "2 (location-based)" if total else "", "Grid intensity", extra, "electricity")

    yield from guarded("p_egrid_summary.table1", table("Table 1", True))
    yield from guarded("p_egrid_summary.table3", table("Table 3", False))


# ═══════════════════════════════════════════════════════════════════════════════
# 4. EU CBAM default values (definitive period, correcting act Aug 2026)
# ═══════════════════════════════════════════════════════════════════════════════

CBAM = "eu_cbam_default_values_definitive"


@robust
def p_cbam():
    wb = workbook(CBAM)
    if wb is None:
        return
    for ws in wb.worksheets:
        if ws.title in ("Overview", "Version History"):
            continue
        yield from guarded(f"p_cbam[{ws.title}]", _cbam_sheet(ws))


def _cbam_sheet(ws):
    rows = rows_of(ws)
    if len(rows) < 3:
        return
    country = clean(cell(rows[0], 0)) or ws.title
    h = [clean(x) for x in rows[1]]
    annex4 = any("Highest default" in x for x in h)
    sector = ""
    for r in rows[2:]:
        code, desc = clean(cell(r, 0)), clean(cell(r, 1))
        if code and not desc:
            sector = code
            continue
        if not code:
            continue
        if annex4:
            tot, direct, indirect, route = fnum(cell(r, 2)), None, None, clean(cell(r, 3))
        else:
            direct, indirect, tot, route = fnum(cell(r, 2)), fnum(cell(r, 3)), fnum(cell(r, 4)), clean(cell(r, 5))
        if tot is None:
            continue
        detail = {"CN / TARIC code": code,
                  "Direct emissions (kg CO2e/t)": rnd(direct * 1000) if direct is not None else None,
                  "Indirect emissions (kg CO2e/t)": rnd(indirect * 1000) if indirect is not None
                  else ("not applicable" if clean(cell(r, 3)) == "N/A" and not annex4 else None),
                  "Production route (CBAM benchmark)": route,
                  "Original value": f"{cell(r, 4) if not annex4 else cell(r, 2)} tCO2e/t",
                  "Legal basis": "Implementing Reg. (EU) 2025/2621 Annex I/IV as corrected by (EU) 2026/1740",
                  "Boundary": "CBAM embedded emissions (direct + precursors; indirect = electricity)"}
        if annex4:
            detail["Use"] = "Annex IV: highest default value, applies when no country-specific value exists"
        activity = f"{desc} (CN {code})" + (" - highest default value (Annex IV)" if annex4 else "")
        hint = "CBAM goods: steel/aluminium/cement/fertiliser/hydrogen"
        region = "World (any origin)" if annex4 else country
        yield row(CBAM, f"CBAM default values > {sector}", activity, region, 2026, "tonne of product", tot * 1000, "",
                  "Life-cycle (LCA)", detail, hint)
        # The regulation lists direct and indirect parts separately; declarants report them separately,
        # and indirect emissions only count towards the CBAM obligation for cement and fertilisers.
        for part, val, label in (("direct", direct, "direct emissions only"),
                                 ("indirect", indirect, "indirect emissions only (electricity)")):
            if val is None:
                continue
            yield row(CBAM, f"CBAM default values ({part} part) > {sector}", f"{activity} - {label}", region,
                      2026, "tonne of product", val * 1000, "", "Life-cycle (LCA)",
                      {**detail, "Part": f"{label}; the total row for this CN code holds direct + indirect"}, hint)


# ═══════════════════════════════════════════════════════════════════════════════
# 5. Canada NIR Annex 7 (electricity intensity) and Annex 6 (emission factors)
# ═══════════════════════════════════════════════════════════════════════════════

CA7 = "ca_eccc_nir_annex7_electricity"
CA6 = "ca_eccc_nir_annex6_ef"
_CA_PROV = {"BC": "British Columbia", "AB": "Alberta", "SK": "Saskatchewan", "MB": "Manitoba", "QC": "Quebec",
            "ON": "Ontario", "NB": "New Brunswick", "NS": "Nova Scotia", "PE": "Prince Edward Island",
            "NL": "Newfoundland and Labrador", "YT": "Yukon", "NT": "Northwest Territories", "NU": "Nunavut"}


def _ca_label(s) -> str:
    """Drop footnote markers glued to labels: 'Diesel – Upgradersd', 'Motor Gasolinee', 'Advanced Control*'."""
    s = clean(s).rstrip("*† ").strip()
    return re.sub(r"(Others|Upgraders|Gasoline)[a-e]$", r"\1", s)


def _ca_region(code: str) -> str:
    code = re.sub(r"[a-z]+$", "", clean(code))
    return "Canada" if code == "Canada" else f"Canada ({_CA_PROV.get(code, code)})"


@robust
def p_ca_annex7():
    wb = workbook(CA7)
    if wb is None:
        return
    for ws in wb.worksheets:
        if not ws.title.startswith("Table A7"):
            continue
        yield from guarded(f"p_ca_annex7[{ws.title}]", _ca7_sheet(ws))


def _ca7_sheet(ws):
    rows = rows_of(ws)
    title = clean(cell(rows[0], 1))
    m = re.search(r"for (?:the )?(.+)$", title)
    place = m.group(1) if m else ws.title
    region = "Canada" if place == "Canada" else f"Canada ({place})"
    yi = next(i for i, r in enumerate(rows) if r and re.fullmatch(r"\d{4}a?", clean(cell(r, 2))))
    years = {j: clean(x) for j, x in enumerate(rows[yi]) if j >= 2 and re.fullmatch(r"\d{4}a?", clean(x))}
    lab = {}
    for r in rows:
        t = clean(cell(r, 1))
        for key, pat in (("CO2", r"^CO2 intensity"), ("CH4", r"^CH4 intensity"), ("N2O", r"^N2O intensity"),
                         ("GEN", r"^Generation Intensity \(g CO2 eq"), ("CON", r"^Consumption Intensity \(g CO2 eq")):
            if re.match(pat, t):
                lab[key] = r
    for key, label, scope in (("CON", "Electricity consumed (consumption intensity, incl. losses)",
                               "2 (location-based)"),
                              ("GEN", "Electricity generated (generation intensity)", "")):
        r = lab.get(key)
        if r is None:
            continue
        ref = provenance.ref_of(r)  # the intensity row (the gas rows are read after it)
        for j, y in years.items():
            v = fnum(cell(r, j))
            if v is None:
                continue
            d = {"Original value": f"{cell(r, j)} g CO2e/kWh", "Table": ws.title,
                 "Preliminary": "yes" if y.endswith("a") else None, "GWP": "AR5 (NIR)"}
            if key == "GEN":
                for g in ("CO2", "CH4", "N2O"):
                    if g in lab and fnum(cell(lab[g], j)) is not None:
                        d[f"{g} (g/kWh)"] = fnum(cell(lab[g], j))
                d["Source rows"] = provenance.span([ref] + [provenance.ref_of(lab[g]) for g in ("CO2", "CH4", "N2O")
                                                            if g in lab])
            else:
                d["Note"] = "Consumption intensity is impacted by unallocated energy (losses)"
            provenance.at(ref)
            yield row(CA7, f"Electricity in Canada > {'Consumption' if key == 'CON' else 'Generation'} intensity",
                      label, region, int(y[:4]), "kWh", v / 1000, scope, "Grid intensity", d, "electricity")


@robust
def p_ca_annex6():
    wb = workbook(CA6)
    if wb is None:
        return
    sheets = {re.sub(r"\s+", "", ws.title).replace("–", "-"): ws for ws in wb.worksheets}

    def get(name):
        return rows_of(sheets[re.sub(r"\s+", "", name).replace("–", "-")])

    yr = 2024
    base = {"Inventory": "Canada NIR 1990-2024 (2026 submission), Annex 6"}

    def by_gas_table(name, category, hint, unit="litre", div=1000.0):
        """Tables with Source | CO2 | CH4 | N2O in g per unit (A6.1-3, A6.1-6)."""
        fuel = ""
        sectors = ("Electric Utilities", "Industrial", "Producer Consumption", "Residential", "Forestry",
                   "All Other Uses")
        for r in get(name)[3:]:
            lab = _ca_label(cell(r, 1))
            if lab.startswith("Notes"):
                return
            c, m, n = fnum(cell(r, 2)), fnum(cell(r, 3)), fnum(cell(r, 4))
            if not lab:
                continue
            if c is None and m is None and n is None:
                if not clean(cell(r, 2)):
                    fuel = lab
                continue
            is_sector = lab.startswith(sectors)
            act = f"{fuel}, {lab}" if is_sector and fuel else lab
            if not is_sector:
                fuel = ""
            if c is None or m is None or n is None:
                continue
            c, m, n = c / div, m / div, n / div
            yield row(CA6, category, act, "Canada", yr, unit, co2e(c, m, n), "1", "Activity-based",
                      gas_detail(c, m, n, f"kg/{unit}", AR5, extra={**base, "Table": name}), hint)

    def mobile():
        modes = {"Road Transport", "Off-road", "Railways", "Marine", "Aviation", "Renewable Fuels"}
        mode, stack = "", {}
        for r in get("Table A6.1–15")[4:]:
            raw = str(cell(r, 1) or "")
            lab = _ca_label(raw)
            if lab.startswith("Notes"):
                return
            if not lab:
                continue
            ind = len(raw) - len(raw.lstrip(" "))
            if lab in modes:
                mode, stack = lab, {}
                continue
            c, m, n = fnum(cell(r, 2)), fnum(cell(r, 4)), fnum(cell(r, 6))
            stack = {k: v for k, v in stack.items() if k < ind}
            if c is None:
                stack[ind] = lab
                continue
            act = ", ".join([stack[k] for k in sorted(stack)] + [lab])
            if m is None or n is None:  # ethanol / biodiesel: biogenic CO2, CH4/N2O by vehicle technology
                continue
            if "Natural Gas" in act:
                unit, cv, mv, nv = "m³", c, m, n  # g/L == kg/m³
            else:
                unit, cv, mv, nv = "litre", c / 1000, m / 1000, n / 1000
            yield row(CA6, f"Energy - Mobile combustion > {mode}", act, "Canada", yr, unit, co2e(cv, mv, nv), "1",
                      "Activity-based",
                      gas_detail(cv, mv, nv, f"kg/{unit}", AR5, extra={**base, "Table": "A6.1-15"}),
                      "road vehicles" if mode == "Road Transport" else "transport")

    def marketable_gas():
        rows = get("Table A6.1–1")
        hi = next(i for i, r in enumerate(rows) if clean(cell(r, 2)) == "Canada")
        cols = {j: clean(x) for j, x in enumerate(rows[hi]) if j >= 2 and clean(x)}
        for r in rows[hi + 1:]:
            y = fnum(cell(r, 1))
            if y is None or y < 1900:
                continue
            for j, code in cols.items():
                v = fnum(cell(r, j))
                if v is None:
                    continue
                yield row(CA6, "Fuel combustion > Marketable natural gas", "Marketable natural gas, combustion",
                          _ca_region(code), int(y), "m³", v / 1000, "1", "Activity-based",
                          {**base, "Table": "A6.1-1", "Gases": "CO2 only", "Original value": f"{rnd(v)} g CO2/m³"},
                          "fuel")

    def coal():
        rows = get("Table A6.1–10")
        for r in rows[5:]:
            prov, typ, origin, v = clean(cell(r, 1)), clean(cell(r, 2)), clean(cell(r, 3)), fnum(cell(r, 4))
            if prov.startswith("Notes"):
                return
            if v is None or not typ:
                continue
            yield row(CA6, "Fuel combustion > Coal", f"{typ} coal (origin {origin}), used in {prov}", "Canada", yr,
                      "tonne", v, "1", "Activity-based",
                      {**base, "Table": "A6.1-10", "Gases": "CO2 only", "Basis": "wet basis",
                       "Uncertainty 95% CI": f"{cell(r, 5)} / {cell(r, 6)}", "Oxidation factor (%)": cell(r, 7),
                       "Moisture (wt %)": cell(r, 8)}, "fuel")

    def coal_products():
        for r in get("Table A6.1–11")[3:]:
            lab, txt = clean(cell(r, 1)), clean(cell(r, 2))
            m = re.match(r"([\d\s.,]+)\s*g/(m3|kg)", txt)
            if not lab or not m:
                continue
            v = fnum(m.group(1)) / 1000
            unit = "m³" if m.group(2) == "m3" else "kg"
            yield row(CA6, "Fuel combustion > Coal products", re.sub(r"[a-z]$", "", lab), "Canada", yr, unit, v, "1",
                      "Activity-based", {**base, "Table": "A6.1-11", "Gases": "CO2 only", "Original value": txt},
                      "fuel")

    def alt_fuel():
        for r in get("Table A6.1–14")[5:]:
            y, c, m, n = fnum(cell(r, 1)), fnum(cell(r, 2)), fnum(cell(r, 3)), fnum(cell(r, 4))
            if y is None or c is None or m is None or n is None:
                continue
            yield row(CA6, "Fuel combustion > Alternative fuels", "Cement industry waste fuel (fossil part)", "Canada",
                      int(y), "GJ", co2e(c, m, n), "1", "Activity-based",
                      gas_detail(c, m, n, "kg/GJ", AR5, extra={**base, "Table": "A6.1-14"}), "fuel")

    def biomass():
        for r in get("Table A6.6–1")[4:]:
            lab, desc = clean(cell(r, 1)), clean(cell(r, 2))
            if lab.startswith("Notes"):
                return
            c, m, n, u = fnum(cell(r, 3)), fnum(cell(r, 4)), fnum(cell(r, 5)), clean(cell(r, 6))
            if m is None or n is None or not u:
                continue
            if u == "g/kg fuel":
                unit, k = "kg (fuel)", 1000.0
            elif u == "kg/GJ":
                unit, k = "GJ", 1.0
            else:
                continue
            c, m, n = (x / k if x is not None else None for x in (c, m, n))
            yield row(CA6, "Biomass combustion", f"{lab}, {desc}" if desc else lab, "Canada", yr, unit,
                      co2e(None, m, n), "1", "Activity-based",
                      gas_detail(None, m, n, f"kg/{unit}", AR5, biogenic=c,
                                 extra={**base, "Table": "A6.6-1",
                                        "Note on CO2": "Biogenic CO2 reported separately; value = CH4 + N2O"}),
                      "fuel")

    parts = (("A6.1-3", lambda: by_gas_table("Table A6.1–3", "Fuel combustion > Natural gas liquids", "fuel")),
             ("A6.1-6", lambda: by_gas_table("Table A6.1–6", "Fuel combustion > Refined petroleum products", "fuel")),
             ("A6.1-15", mobile), ("A6.1-1", marketable_gas), ("A6.1-10", coal), ("A6.1-11", coal_products),
             ("A6.1-14", alt_fuel), ("A6.6-1", biomass))
    for name, part in parts:
        yield from guarded(f"p_ca_annex6.{name}", part())


# ═══════════════════════════════════════════════════════════════════════════════
# 6. Spain MITECO factores de emisión (2007-2025)
# ═══════════════════════════════════════════════════════════════════════════════

ES = "es_miteco_factores_emision"
_ES_UNITS = {"l": "litre", "kg": "kg", "km": "vehicle.km", "kWhPCS": "kWh (GCV)", "kwhpcs": "kWh (GCV)"}
_ES_EN = {"A. Transporte por carretera": "road transport",
          "B. Transporte ferroviario, marítimo y aéreo (emisiones directas)": "rail, sea and air transport",
          "C. Funcionamiento de maquinaria": "machinery",
          "Opción A.1: Cantidad de combustible o aditivo consumido": "by fuel or additive consumed",
          "Opción A.2: distancia recorrida (km)": "by distance travelled"}


def _es_year_header(r):
    ys = [(j, int(fnum(x))) for j, x in enumerate(r) if fnum(x) is not None and 2000 <= fnum(x) <= 2040
          and float(fnum(x)).is_integer()]
    if len(ys) < 5:
        return None, None
    consecutive = all(b[0] - a[0] == 1 for a, b in zip(ys, ys[1:]))
    return dict(ys), consecutive


@robust
def p_es_miteco():
    wb = workbook(ES)
    if wb is None:
        return
    for ws in wb.worksheets:
        t = ws.title
        if t.startswith("2.") or t.startswith("3."):
            yield from guarded(f"p_es_miteco[{t}]", _es_co2e_blocks(ws))
        elif t.startswith("4."):
            yield from guarded(f"p_es_miteco[{t}]", _es_fugitive(ws))
        elif t.startswith("5."):
            yield from guarded(f"p_es_miteco[{t}]", _es_electricity(ws))


def _es_label(s):
    s = clean(s)
    return f"{s} ({_ES_EN[s]})" if s in _ES_EN else s


def _es_co2e_blocks(ws):
    stationary = ws.title.startswith("2.")
    top = "Instalaciones fijas (stationary installations)" if stationary else "Vehículos y maquinaria (vehicles and machinery)"
    section = option = ""
    years, fuel = None, ""
    for r in rows_of(ws):
        ys, consecutive = _es_year_header(r)
        if ys is not None:
            years, fuel = (ys if consecutive else None), ""  # per-gas blocks (3 cols per year) are skipped
            continue
        c3 = clean(cell(r, 3))
        if not stationary and re.match(r"^[A-C]\. ", c3):
            section, option, years = c3, "", None
            continue
        if not stationary and c3.startswith("Opción"):
            option, years = c3, None
            continue
        if not years:
            continue
        first = min(years)
        name_c, sub_c = first - 2, first - 1
        name, sub = clean(cell(r, name_c)), clean(cell(r, sub_c))
        vals = {y: fnum(cell(r, j)) for j, y in years.items()}
        if all(v is None for v in vals.values()):
            continue
        if name:
            fuel = name
        m = re.search(r"\(([^)]*)\)\s*\**$", fuel)
        unit = _ES_UNITS.get(m.group(1).strip(), m.group(1).strip()) if m else ""
        bio = fuel.endswith("**") and stationary
        act = re.sub(r"\s*\([^)]*\)\s*\**$", "", fuel) or fuel
        act = f"{act}, {sub}" if sub else act
        cat = " > ".join(x for x in (top, _es_label(section), _es_label(option)) if x)
        hint = "fuel" if stationary else ("road vehicles" if section.startswith("A.") else
                                          "transport" if section.startswith("B.") else "off-road machinery")
        for y, v in vals.items():
            if v is None:
                continue
            d = {"Unit as published": "kgCO2e/ud", "GWP": "AR6 (MITECO calculator)"}
            if bio:
                d["Note on CO2"] = "Biomass: biogenic CO2 counted as zero; value = CH4 + N2O"
            if "km" in unit:
                d["Note"] = "Per-km factors exclude AdBlue and lubricant emissions"
            yield row(ES, cat, act, "Spain", y, unit, v, "1", "Activity-based", d, hint)


def _es_fugitive(ws):
    section = ""
    for r in rows_of(ws):
        c4 = clean(cell(r, 4))
        if re.match(r"^[A-B]\. ", c4):
            section = c4
            continue
        v = fnum(cell(r, 8))
        if not c4 or v is None or c4 in ("Otros",):
            continue
        comp = clean(cell(r, 5)) or clean(cell(r, 6))
        label = {"A. Climatización / refrigeración": "air conditioning / refrigeration", "B. Otros": "other"}.get(section)
        cat = "Emisiones fugitivas (fugitive emissions)" + (f" > {section} ({label})" if label else
                                                            f" > {section}" if section else "")
        yield row(ES, cat, f"{c4} ({comp})" if comp and comp != c4 else c4, "Spain", 2025, "kg", v, "1",
                  "Activity-based", {"GWP basis": "PCA 6AR (IPCC AR6, 100-year)", "Use": "kg of gas leaked"},
                  "refrigerant")


def _es_electricity(ws):
    rows = rows_of(ws)
    yr_row = next(i for i, r in enumerate(rows) if sum(1 for x in r if fnum(x) and 2000 <= fnum(x) <= 2040) >= 5)
    blocks = [(j, int(fnum(x))) for j, x in enumerate(rows[yr_row]) if fnum(x) and 2000 <= fnum(x) <= 2040]
    top_names = {"Mix sin GdO": ("Residual mix without guarantees of origin (mix sin GdO)", "2 (market-based)"),
                 "Factor GdO renovable": ("Renewable guarantee of origin (GdO renovable)", "2 (market-based)"),
                 "Factor GdO cog. alta eficiencia": ("High-efficiency CHP guarantee of origin (GdO cogeneración)",
                                                     "2 (market-based)")}
    for c, year in blocks:
        title, hdr = "", None
        for i, r in enumerate(rows[yr_row + 1:], start=yr_row + 1):
            lab = clean(cell(r, c + 2))
            if lab in top_names and fnum(cell(r, c + 3)) is not None:
                unit_txt = clean(cell(r, c + 4))
                act, scope = top_names[lab]
                d = {"Unit as published": unit_txt}
                if "CO2e" not in unit_txt:
                    d["Gases"] = "CO2 only"
                yield row(ES, "Factores de mix eléctricos (electricity mix factors)", act, "Spain", year, "kWh",
                          fnum(cell(r, c + 3)), scope, "Grid intensity", d, "electricity")
                continue
            c0 = clean(cell(r, c))
            if c0.startswith("Etiquetado"):
                title = c0
                continue
            if c0 == "Comercializadora":
                hdr = clean(cell(r, c + 4))
                continue
            if hdr is None or not c0:
                continue
            if c0.startswith("http"):
                break
            v = fnum(cell(r, c + 4))
            if v is None:
                continue
            d = {"Unit as published": hdr, "Basis": title}
            if "CO2e" not in hdr:
                d["Gases"] = "CO2 only"
            yield row(ES, f"Factores de mix eléctricos (electricity mix factors) > {title}",
                      f"{c0} (electricity retailer)", "Spain", year, "kWh", round(v, 4), "2 (market-based)",
                      "Grid intensity", d, "electricity")


# ═══════════════════════════════════════════════════════════════════════════════
# 7. Japan MOE: electricity supplier and gas supplier coefficients (R8 publication)
# ═══════════════════════════════════════════════════════════════════════════════

JP_E = "jp_moe_denki_coefficient_r08"
JP_G = "jp_moe_gas_coefficient_r08"


@robust
def p_jp_denki():
    wb = workbook(JP_E)
    if wb is None:
        return
    rows = rows_of(wb.worksheets[0])
    base = {"Gases": "CO2 only", "Original unit": "t-CO2/kWh",
            "Use": "FY2025 inventories (reported FY2026) under the Act on Promotion of Global Warming Countermeasures"}
    yr = 2024  # R6年度実績 (FY2024 results)
    cat_r = "電気事業者別排出係数 (electricity supplier factors) > 小売電気事業者 (retail suppliers)"
    cat_g = "電気事業者別排出係数 (electricity supplier factors) > 一般送配電事業者 (grid operators)"
    name = reg = ""
    sect = "retail"
    for i, r in enumerate(rows[8:], start=8):
        c0 = clean(cell(r, 0))
        if c0.startswith("【一般送配電事業者】"):
            sect = "grid"
            continue
        if c0 == "代替値":
            v = fnum(cell(r, 1))
            if v is not None:
                yield row(JP_E, "電気事業者別排出係数 (electricity supplier factors)",
                          "代替値 (substitute value for suppliers without own factor)", "Japan", yr, "kWh", v * 1000,
                          "2 (market-based)", "Grid intensity", base, "electricity")
            continue
        if c0.startswith("全国平均係数"):
            v = fnum(cell(r, 1))
            if v is not None:
                yield row(JP_E, "電気事業者別排出係数 (electricity supplier factors)", "全国平均係数 (national average factor)",
                          "Japan", yr, "kWh", v * 1000, "2 (location-based)", "Grid intensity", base, "electricity")
            continue
        if sect == "retail":
            if c0 and re.match(r"^[A-Z]\d{4}", c0):
                reg, name = c0, clean(cell(r, 1))
            menu = clean(cell(r, 2))
            basic, adj, rate = cell(r, 3), cell(r, 4), cell(r, 5)
            reason = clean(cell(r, 6))
            cat = cat_r
        else:
            if not re.fullmatch(r"\d+", c0):
                continue
            reg, name, menu = c0, clean(cell(r, 1)), ""
            basic, adj, rate, reason = cell(r, 2), cell(r, 3), cell(r, 4), clean(cell(r, 5))
            cat = cat_g
        b, a = fnum(basic), fnum(adj)
        if not name or (b is None and a is None):
            continue
        who = f"{name}, {menu}" if menu else name
        for v, raw, lab in ((b, basic, "基礎排出係数 (basic factor)"), (a, adj, "調整後排出係数 (adjusted factor)")):
            if v is None:
                continue
            d = dict(base, **{"Registration no.": reg, "Menu": menu or None, "Factor type": lab,
                              "Capture rate (%)": rnd(fnum(rate), 4) if fnum(rate) is not None else None,
                              "Reason not captured": reason or None,
                              "Substitute value": "yes" if "※" in str(raw) else None})
            yield row(JP_E, cat, f"{who} - {lab}", "Japan", yr, "kWh", v * 1000, "2 (market-based)", "Grid intensity",
                      d, "electricity")


@robust
def p_jp_gas():
    wb = workbook(JP_G)
    if wb is None:
        return
    rows = rows_of(wb.worksheets[0])
    yr = 2025  # R7年度供給実績 (FY2025 supply results)
    base = {"Gases": "CO2 only", "Original unit": "t-CO2/千m³ (= kg/m³)"}
    reg = comp = area = ""
    for r in rows[6:]:
        c0 = clean(cell(r, 0))
        if any(clean(x).startswith("代替値") for x in r[:3] if x):
            v = next((fnum(x) for x in r if fnum(x) is not None), None)
            if v is not None:
                yield row(JP_G, "ガス事業者別排出係数 (gas supplier factors)",
                          "代替値 (substitute value, ministerial ordinance factor)", "Japan", yr, "m³ (city gas)", v,
                          "1", "Activity-based", base, "fuel")
            continue
        if re.match(r"^[A-Z]\d{4}", c0):
            reg, comp, area = c0, clean(cell(r, 1)), ""
        if clean(cell(r, 2)):
            area = clean(cell(r, 2))
        menu = clean(cell(r, 3))
        b, a = fnum(cell(r, 4)), fnum(cell(r, 5))
        if not comp or (b is None and a is None):
            continue
        who = ", ".join(x for x in (comp, area, menu) if x)
        for v, lab in ((b, "基礎排出係数 (basic factor)"), (a, "調整後排出係数 (adjusted factor)")):
            if v is None:
                continue
            yield row(JP_G, "ガス事業者別排出係数 (gas supplier factors)", f"{who} - {lab}", "Japan", yr, "m³ (city gas)",
                      v, "1", "Activity-based",
                      dict(base, **{"Registration no.": reg, "Supply area": area, "Menu": menu or None,
                                    "Factor type": lab, "Remarks": clean(cell(r, 6)) or None}), "fuel")


# ═══════════════════════════════════════════════════════════════════════════════
# 8. India CEA CO2 Baseline Database v22
# ═══════════════════════════════════════════════════════════════════════════════

IN_CEA = "in_cea_co2_baseline_v22_db"


@robust
def p_in_cea():
    wb = workbook(IN_CEA)
    if wb is None:
        return
    rows = rows_of(wb["Results"])
    hi = next(i for i, r in enumerate(rows) if clean(cell(r, 2)).startswith("Emission Factors (tCO2/MWh)"))
    for c0, label in ((2, "excl. imports"), (16, "incl. imports")):
        years = {j: clean(x) for j, x in enumerate(rows[hi]) if j > c0 and re.fullmatch(r"\d{4}-\d{2}", clean(x))
                 and j < c0 + 13}
        for r in rows[hi + 1:hi + 8]:
            name = clean(cell(r, c0))
            if not name or name.startswith("("):
                continue
            base = re.sub(r"\s*\(\d\)", "", name).strip()
            grid = base.startswith("Weighted Average Grid Emission Rate")
            for j, fy in years.items():
                v = fnum(cell(r, j))
                if v is None:
                    continue
                yield row(IN_CEA, f"CO2 Baseline Database v22 > Emission factors ({label})",
                          f"{base} ({label})", "India", int(fy[:4]), "kWh", v,
                          "2 (location-based)" if grid else "", "Grid intensity",
                          {"Fiscal year": fy, "Gases": "CO2 only", "Original unit": "tCO2/MWh",
                           "Methodology": "CDM ACM0002 / Tool to calculate the EF for an electricity system",
                           "Note": None if grid else "CDM baseline metric (operating / build / combined margin)"},
                          "electricity")


# ═══════════════════════════════════════════════════════════════════════════════
# 9. Norway NVE, Sweden Naturvårdsverket, Germany GEMIS
# ═══════════════════════════════════════════════════════════════════════════════

NO_NVE = "no_nve_stromdeklarasjoner"


@robust
def p_no_nve():
    wb = workbook(NO_NVE)
    if wb is None:
        return
    for ws in wb.worksheets:
        rows = rows_of(ws)
        vare = ws.title.startswith("Vare")
        for r in rows[1:]:
            y, v = fnum(cell(r, 0)), fnum(cell(r, 2))
            if y is None or v is None:
                continue
            if vare:
                yield row(NO_NVE, "Varedeklarasjon (product declaration)",
                          "Electricity without guarantees of origin (residual mix product declaration)", "Norway",
                          int(y), "kWh", v / 1000, "2 (market-based)", "Grid intensity",
                          {"Gases": "CO2 only", "Original value": f"{v} g CO2/kWh",
                           "Radioactive waste (RW/kWh)": cell(r, 4), "Description": clean(cell(r, 1))}, "electricity")
            else:
                yield row(NO_NVE, "Klimadeklarasjon (climate declaration)",
                          "Physically delivered electricity in Norway (location-based)", "Norway", int(y), "kWh",
                          v / 1000, "2 (location-based)", "Grid intensity",
                          {"Original value": f"{v} g CO2e/kWh", "Description": clean(cell(r, 1))}, "electricity")


SE_NV = "se_naturvardsverket_ef_klimat"


@robust
def p_se_naturvardsverket():
    wb = workbook(SE_NV)
    if wb is None:
        return
    specs = (("Stationary Combustion", ("Fuel type", "Sector", "CRT/NFR"), "Stationary combustion",
              lambda k: (k[1], k[0]), "fuel"),
             ("Road Transportation", ("subsector", "technology", "CRT"), "Road transportation",
              lambda k: (k[0], k[1]), "road vehicles"),
             ("Working machinery", ("Subsector", "Fueltype", "CRT/NFR"), "Working machinery",
              lambda k: (k[0], k[1]), "off-road machinery"),
             ("Other Transportation", ("Fuel type", "Sector", "CRF/NFR"), "Other transportation",
              lambda k: (k[1], k[0]), "transport"))
    for sheet, keys, label, cat_act, hint in specs:
        if sheet in wb.sheetnames:
            yield from guarded(f"p_se_naturvardsverket[{sheet}]", _se_sheet(wb[sheet], keys, label, cat_act, hint))


def _se_sheet(ws, keys, label, cat_act, hint):
    rows = rows_of(ws)
    h = [clean(x) for x in rows[0]]
    isub, iyear = h.index("Substance"), h.index("Year")
    ik = [h.index(k) for k in keys]
    imwh = next(j for j, x in enumerate(h) if "MWh" in x or "GWh" in x)
    groups: dict[tuple, dict] = {}
    grefs: dict[tuple, list] = {}  # one row per gas: the rows combined into each factor
    for r in rows[1:]:
        sub, y, v = clean(cell(r, isub)), fnum(cell(r, iyear)), fnum(cell(r, imwh))
        if not sub or y is None or v is None:
            continue
        key = (int(y),) + tuple(clean(cell(r, j)) for j in ik)
        gas = {"CO2, Fossil": "CO2", "CO2_fossil": "CO2", "CO2": "CO2", "CO2, Biogen": "CO2b"}.get(sub, sub)
        groups.setdefault(key, {})[gas] = v / 1000  # kg/MWh (= t/GWh) -> kg/kWh
        grefs.setdefault(key, []).append(provenance.ref_of(r))
    for key, g in groups.items():
        y, k = key[0], key[1:]
        cat, act = cat_act(k)
        co2, ch4, n2o, bio = g.get("CO2"), g.get("CH4"), g.get("N2O"), g.get("CO2b")
        if co2 is None and ch4 is None and n2o is None:
            continue
        provenance.at(grefs[key][0])  # the first gas row; all of them are in "Source rows"
        extra = {"CRF/NFR code": k[2], "Basis": "per kWh of fuel (net calorific value)",
                 "Source rows": provenance.span(grefs[key])}
        if ch4 is None and n2o is None:
            extra["Gases"] = "CO2 only"
        elif co2 is None and bio is None:
            extra["Gases"] = "CH4 and N2O only"
        if bio is not None:
            extra["Note on CO2"] = "Biogenic CO2 reported separately; value excludes it"
        yield row(SE_NV, f"{label} > {cat}", act, "Sweden", y, "kWh (fuel, NCV)", co2e(co2, ch4, n2o), "1",
                  "Activity-based", gas_detail(co2, ch4, n2o, "kg/kWh", AR5, bio, extra), hint)


DE_GEMIS = "de_iinas_gemis_5_2_results"
_GEMIS_KWH = {"Nutzwärme": "useful heat", "Strom": "electricity", "Kraftstoffeinsatz": "fuel input",
              "Endenergie": "final energy"}


@robust
def p_de_gemis():
    wb = workbook(DE_GEMIS)
    if wb is None:
        return
    for ws in wb.worksheets:
        rows = rows_of(ws)
        if not any(clean(cell(r, 0)) == "Treibhausgase" for r in rows):
            continue
        yield from guarded(f"p_de_gemis[{ws.title}]", _gemis_sheet(ws, rows))


def _gemis_sheet(ws, rows):
    title = clean(cell(rows[0], 2)) or clean(cell(rows[0], 1))
    scen = clean(cell(rows[2], 1))
    bounds = clean(cell(rows[4], 1))
    oi = next(i for i, r in enumerate(rows) if clean(cell(r, 0)).startswith("Szenario-Option") or clean(cell(r, 0)) == "Option")
    opts = {}
    for r in rows[oi + 1:]:
        n = clean(cell(r, 0))
        if not n:
            break
        opts[n] = (clean(cell(r, 1)), fnum(cell(r, 7)))
    ti = next(i for i, r in enumerate(rows) if clean(cell(r, 0)) == "Treibhausgase")
    hdr = clean(cell(rows[ti + 1], 0))
    m = re.search(r"\[(?:g)?/?([^\]]*)\]", hdr)
    u = m.group(1).strip() if m else ""
    m2 = re.search(r"je kWh (\w+)", title)
    kwh_q = m2.group(1) if m2 else ""
    for r in rows[ti + 2:]:
        n = clean(cell(r, 0))
        if not n:
            if any(clean(cell(x, 0)) for x in rows[ti + 2:ti + 3]):
                break
            continue
        if n.startswith("Kumulierter") or n in ("Flächeninanspruchnahme",):
            break
        e = fnum(cell(r, 1))
        if e is None:
            continue
        if u in ("Einheit", ""):
            mu = re.search(r"\bje (m3|kWh(?: \([^)]*\))?|Liter|kg)", n)
            unit = {"Liter": "litre", "m3": "m³", "kWh (Heizwert)": "kWh (NCV)",
                    "kWh (Brennwert)": "kWh (GCV)"}.get(mu.group(1), mu.group(1)) if mu else (
                f"kWh ({_GEMIS_KWH.get(kwh_q, kwh_q)})" if kwh_q else "unit")
        elif u == "kWh":
            unit = f"kWh ({_GEMIS_KWH.get(kwh_q, kwh_q)})" if kwh_q else "kWh"
        else:
            unit = u
        comment, year = opts.get(n, ("", None))
        c, ch4, n2o = fnum(cell(r, 2)), fnum(cell(r, 3)), fnum(cell(r, 4))
        d = {"Scenario": scen, "Comment": comment[:300], "System boundary": bounds[:200],
             "CO2 (kg)": rnd(c / 1000) if c is not None else None,
             "CH4 (kg)": rnd(ch4 / 1000) if ch4 is not None else None,
             "N2O (kg)": rnd(n2o / 1000) if n2o is not None else None,
             "Original value": f"{rnd(e)} g CO2e/{u or 'unit'}"}
        t = ws.title.lower()
        hint = ("electricity" if t.startswith("strom") else "heat" if t.startswith(("heizen", "wärme")) else
                "car" if t.startswith("pkw") else "food" if t.startswith("ernährung") else
                "construction materials" if t.startswith("baustoff") else "plastics" if t.startswith("kunststoff")
                else "metals" if t.startswith("metall") else
                "electricity" if "strom" in n.lower() else "heat" if "wärme" in n.lower() else "fuel")
        yield row(DE_GEMIS, f"GEMIS 5.2 > {ws.title}", n.replace("\\", " / "), "Germany",
                  int(year) if year else None, unit, e / 1000, "", "Life-cycle (LCA)", d, hint)


# ═══════════════════════════════════════════════════════════════════════════════
# 10. JRC Covenant of Mayors factors
# ═══════════════════════════════════════════════════════════════════════════════

JRC_DEF = "jrc_com_default_ef"
JRC_LOCAL = "jrc_com_ef_local_energy_2024"
JRC_NAT = "jrc_com_ef_national_electricity_2024"


def _jrc_energy_tables(src, year):
    wb = workbook(src)
    if wb is None:
        return
    for ws in wb.worksheets:
        if not ws.title.startswith("Table") or "LCI" in ws.title:
            continue
        yield from guarded(f"{src}[{ws.title}]", _jrc_energy_sheet(src, ws, year))


def _jrc_energy_sheet(src, ws, year):
    rows = rows_of(ws)
    title = clean(cell(rows[0], 0))
    # header rows: approach row (merged labels) and unit row
    ui = next(i for i, r in enumerate(rows[:6]) if any("MWh" in clean(x) for x in r if x))
    ai = ui - 1
    approach, last = {}, ""
    for j in range(len(rows[ui])):
        a = clean(cell(rows[ai], j))
        if a and j >= 1 and not a.startswith("Energy"):
            last = a
        approach[j] = last
    cols = [(j, clean(x)) for j, x in enumerate(rows[ui]) if x and "MWh" in clean(x)]
    cn_col = next((j for j, x in enumerate(rows[ui]) if x and "neutral" in clean(x).lower()), None)
    if cn_col is None:
        cn_col = next((j for j, x in enumerate(rows[ai]) if x and "neutral" in clean(x).lower()), None)
    has_ipcc_col = any("ipcc" in clean(x).lower() or "denomination" in clean(x).lower() or "category" in clean(x).lower()
                       for x in rows[ui][:2] if x) or any("IPCC" in clean(x) for x in rows[ai][:2] if x)
    carrier = ipcc = ""
    elec = "electricity" in title.lower() or "Electricity" in ws.title
    for r in rows[ui + 1:]:
        c0 = clean(cell(r, 0))
        if c0:
            carrier = c0
        c1 = clean(cell(r, 1))
        if has_ipcc_col and c1 and fnum(c1) is None:
            ipcc = c1
        vals = {j: fnum(cell(r, j)) for j, _ in cols}
        if all(v is None for v in vals.values()):
            continue
        cn = clean(cell(r, cn_col)) if cn_col is not None else ""
        name = carrier
        if has_ipcc_col and ipcc and ipcc not in ("-",) and ipcc.lower() != carrier.lower():
            name = f"{carrier}: {ipcc}"
        if cn in ("cn", "ncn"):
            name += " (carbon-neutral biomass)" if cn == "cn" else " (not carbon-neutral biomass)"
        co2_only = {approach[j]: v for j, u in cols if "CO2-eq" not in u and "GHG" not in u and (v := vals[j]) is not None}
        for j, u in cols:
            if ("CO2-eq" not in u and "GHG" not in u) or vals[j] is None:
                continue
            ap = approach[j]
            lca = "LC" in ap or "LCA" in ap or "ife" in ap
            d = {"Approach": ap, "Original unit": "t CO2-eq/MWh", "Table": title[:200],
                 "CO2 only (same approach)": rnd(co2_only.get(ap)) if co2_only.get(ap) is not None else None}
            yield row(src, f"{ws.title.replace('_', ' ')} > {carrier}", name, "European Union", year,
                      "kWh (final energy)" if not elec else "kWh (electricity)", vals[j], "",
                      "Life-cycle (LCA)" if lca else "Activity-based", d,
                      "electricity" if elec else "fuel" if ws.title.startswith("Table 1") or "NRES" in ws.title
                      else "renewable energy")


@robust
def p_jrc_default():
    yield from _jrc_energy_tables(JRC_DEF, None)


@robust
def p_jrc_local_energy():
    yield from _jrc_energy_tables(JRC_LOCAL, 2024)


@robust
def p_jrc_national_electricity():
    wb = workbook(JRC_NAT)
    if wb is None:
        return
    for ws in wb.worksheets:
        if "GHG" not in ws.title and "LC" not in ws.title:
            continue  # CO2-only tables duplicate the GHG ones
        yield from guarded(f"p_jrc_national_electricity[{ws.title}]", _jrc_nat_sheet(ws))


def _jrc_nat_sheet(ws):
    rows = rows_of(ws)
    title = clean(cell(rows[0], 0))
    lca = "Life-cycle" in title
    group, years = "EU member states, Iceland and Norway" if "_EU_" in ws.title else "", {}
    for r in rows[1:]:
        c0, c1 = clean(cell(r, 0)), clean(cell(r, 1))
        if c0 == "Country":
            years = {j: int(fnum(x)) for j, x in enumerate(r) if j >= 2 and fnum(x)}
            continue
        if c0 and not c1:
            group = re.sub(r"^\d+\.\d+\s*", "", c0)
            continue
        if not c1 or not years:
            continue
        for j, y in years.items():
            v = fnum(cell(r, j))
            if v is None:
                continue
            yield row(JRC_NAT, f"National electricity consumption > {'Life-cycle' if lca else 'IPCC (direct)'}",
                      f"Electricity consumed, national average ({'life-cycle' if lca else 'IPCC activity-based'})",
                      c1, y, "kWh", v, "2 (location-based)", "Grid intensity",
                      {"Country code": c0, "Country group": group, "Table": title[:200],
                       "Original unit": "t CO2-eq/MWh"}, "electricity")


# ═══════════════════════════════════════════════════════════════════════════════
# 11. Netherlands CO2emissiefactoren archive (2015-2026, one sheet per year)
# ═══════════════════════════════════════════════════════════════════════════════

NL_ARCH = "nl_co2emissiefactoren_archive"
_NL_UNITS = {"voertuigkilometer": "vehicle.km", "reizigerskilometer": "passenger.km", "tonkilometer": "tonne.km",
             "liter": "litre", "kg ds": "kg (dry matter)", "nm3": "Nm³", "m3": "m³"}


@robust
def p_nl_archive():
    wb = workbook(NL_ARCH)
    if wb is None:
        return
    for ws in wb.worksheets:
        m = re.search(r"(20\d\d)", ws.title)
        if not m:
            continue
        yield from guarded(f"p_nl_archive[{ws.title}]", _nl_sheet(ws, int(m.group(1))))


def _nl_sheet(ws, year):
    rows = rows_of(ws)
    hi = next(i for i, r in enumerate(rows[:10]) if r and any(clean(x) == "Eenheid" for x in r))
    h = [clean(x) for x in rows[hi]]

    def col(pat):
        return next((j for j, x in enumerate(h) if re.search(pat, x, re.I)), None)

    iu, iwtw, ittw, iwtt = col(r"^Eenheid$"), col(r"\(WTW\)"), col(r"\(TTW\)"), col(r"\(WTT\)")
    ibio, isrc, inote = col(r"Biogene"), col(r"^Bron"), col(r"^Toelichting")
    top = sub = prev_unit = ""
    for r in rows[hi + 1:]:
        c0, c1, c2 = clean(cell(r, 0)), clean(cell(r, 1)), clean(cell(r, 2))
        if c0.startswith(("Bronnen", "Nieuwe bronnen")) or re.match(r"^\d+\.", c0):
            break
        if c0 and not c1:
            if c0.startswith("CO2emissiefactoren"):
                continue
            top, sub = c0, ""
            continue
        if c0 and c0.lower() != "nieuw":
            sub = c0
        if not c1:
            continue
        wtw, ttw, wtt = (fnum(cell(r, j)) if j is not None else None for j in (iwtw, ittw, iwtt))
        v, basis = (wtw, "WTW (well-to-wheel)") if wtw is not None else (ttw, "TTW only (no WTW published)")
        if v is None:
            continue
        unit = clean(cell(r, iu)) if iu is not None else ""
        inferred = not unit
        unit = unit or prev_unit
        if not unit:
            continue
        prev_unit = unit
        unit = _NL_UNITS.get(unit.lower(), unit)
        name = f"{c1} {c2}".strip() if c2 else c1
        cat = " > ".join(x for x in (top, sub if sub != top else "") if x)
        d = {"Value shown": basis, "Combustion (TTW)": ttw, "Upstream (WTT)": wtt,
             "Biogenic CO2": fnum(cell(r, ibio)) if ibio is not None else None,
             "Source": clean(cell(r, isrc))[:200] if isrc is not None else None,
             "Explanation": clean(cell(r, inote))[:300] if inote is not None else None,
             "New in this year": "yes" if c0.lower() == "nieuw" else None,
             "Unit": "not given in the sheet; taken from the row above" if inferred else None,
             "Gases": "as published in 'kg CO2/eenheid' (list values are CO2-equivalents; refrigerants = GWP)"}
        low = f"{top} {sub} {c1}".lower()
        hint = ("refrigerant" if "koudemiddel" in low else "fuel" if "brandstof" in low else
                "electricity" if "elektriciteit" in low else "heat" if "warmte" in low else
                "freight" if "goederen" in low else "passenger travel" if "personen" in low else "fuel")
        yield row(NL_ARCH, cat, name, "Netherlands", year, unit, v, "", "Activity-based", d, hint)


# ─── registry ─────────────────────────────────────────────────────────────────

PARSERS = [
    p_cornerstone_hub,
    p_epa_hub,
    p_egrid_summary,
    p_cbam,
    p_ca_annex7,
    p_ca_annex6,
    p_es_miteco,
    p_jp_denki,
    p_jp_gas,
    p_in_cea,
    p_no_nve,
    p_se_naturvardsverket,
    p_de_gemis,
    p_jrc_default,
    p_jrc_local_energy,
    p_jrc_national_electricity,
    p_nl_archive,
]
