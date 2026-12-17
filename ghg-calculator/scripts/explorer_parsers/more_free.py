"""Parsers for the free sources added to close the gap with commercial factor libraries.

Each generator yields the same dicts as gov_extra.row():
    src, category, activity, region, year, unit, value, scope, method, detail, sector_hint
with `value` in kg CO2e per `unit`.

  * UK DESNZ / BEIS / DEFRA flat files, every year from 2014 to 2026 (one source id per year)
  * AGRIBALYSE 3.2 detail by life-cycle stage
  * Open CEDA 2024 and 2025 (country tables) and the 2025 regional averages, plus Watershed's sector price
    indices and exchange rates, from which the page makes price-year rows and converts currencies
  * ÖKOBAUDAT, every EN 15804 life-cycle module (not just A1-A3)

The DESNZ files from 2017, 2019, 2021 and 2022 are old .xls workbooks that xlrd
rejects (2021, 2022) or reads slowly, so all years are read with python-calamine.
"""

from __future__ import annotations

import csv
import io
import re
from pathlib import Path

from . import provenance
from .gov_extra import clean, first_file, fnum, guarded, robust, row

RAW = Path(__file__).resolve().parents[2] / "data" / "raw"


def _csv(path: Path, delimiter: str) -> list[list[str]]:
    raw = path.read_bytes()
    for enc in ("utf-8-sig", "cp1252"):
        try:
            text = raw.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    return list(csv.reader(io.StringIO(text), delimiter=delimiter))


def _sheet(path: Path, name: str) -> list[list]:
    """Rows of one sheet, via python-calamine (reads .xls and .xlsx)."""
    from python_calamine import CalamineWorkbook

    return provenance.calamine(CalamineWorkbook.from_path(str(path)), path).get_sheet_by_name(name).to_python()


def _xlsx_sheet(path: Path, name: str) -> list[tuple]:
    import warnings

    import openpyxl

    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    return list(wb[name].iter_rows(values_only=True))  # rows that know their place (provenance.py)


# ═══════════════════════════════════════════════════════════════════════════════
# 1. UK GHG conversion factors, 2014-2026 flat files
# ═══════════════════════════════════════════════════════════════════════════════

DESNZ_YEARS = range(2014, 2027)
_TOTAL = {"kg co2e", "all gases (co2e)"}
_PUBLISHER = {y: "DEFRA/DECC" for y in (2014, 2015)} | {2016: "DEFRA/BEIS"} | \
             {y: "BEIS" for y in range(2017, 2023)} | {y: "DESNZ" for y in range(2023, 2027)}


def _gas(label: str) -> str | None:
    s = label.lower()
    if s in _TOTAL:
        return "total"
    for g in ("ch4", "n2o"):
        if re.search(rf"\b{g}\b", s):
            return g
    if re.search(r"\bco2\b(?!e)|of co2\b", s):
        return "co2"
    return None


def _desnz_year(year: int):
    src = f"uk_desnz_ghg_cf_{year}_flat"
    f = first_file(src, (".xlsx", ".xls"))
    if f is None:
        return
    rows = _sheet(f, "Factors by Category")
    hi = next(i for i, r in enumerate(rows[:20]) if "Scope" in [clean(x) for x in r])
    h = [clean(x) for x in rows[hi]]
    ix = {k: h.index(k) for k in ("Scope", "Level 1", "Level 2", "Level 3", "Level 4", "Column Text", "UOM")}
    gcol = h.index("GHG/Unit") if "GHG/Unit" in h else h.index("GHG")
    vcol = next(j for j, x in enumerate(h) if x.startswith("GHG Conversion Factor") or x == "Factor")
    idcol = h.index("ID") if "ID" in h else None

    def key(r):
        return tuple(clean(r[ix[k]]) for k in ("Scope", "Level 1", "Level 2", "Level 3", "Level 4", "Column Text", "UOM"))

    gases: dict[tuple, dict[str, float]] = {}
    totals = []
    for r in rows[hi + 1:]:
        if len(r) <= vcol:
            continue
        g = _gas(clean(r[gcol]))
        v = fnum(r[vcol])
        if g is None or v is None:
            continue
        if g == "total":
            totals.append((key(r), v, clean(r[idcol]) if idcol is not None else "", provenance.ref_of(r)))
        else:
            gases.setdefault(key(r), {})[g] = v
    for k, v, rid, ref in totals:
        provenance.at(ref)  # the row of the CO2e total; the gas rows have the same levels
        scope, l1, l2, l3, l4, ct, uom = k
        part = gases.get(k, {})
        detail = {"ID": rid, "Publisher (that year)": _PUBLISHER.get(year),
                  "CO2 part (kg CO2e)": part.get("co2"), "CH4 part (kg CO2e)": part.get("ch4"),
                  "N2O part (kg CO2e)": part.get("n2o")}
        yield row(src, f"{l1} > {l2}", " · ".join(x for x in (l3, l4, ct) if x) or l2, "United Kingdom", year,
                  uom, v, scope, "Activity-based", detail)


@robust
def p_desnz_all_years():
    for y in DESNZ_YEARS:
        yield from guarded(f"p_desnz[{y}]", _desnz_year(y))


# ═══════════════════════════════════════════════════════════════════════════════
# 2. AGRIBALYSE 3.2, climate change by life-cycle stage
# ═══════════════════════════════════════════════════════════════════════════════

_AGB_STAGES = [("Agriculture", "Agriculture"), ("Transformation", "Processing"), ("Emballage", "Packaging"),
               ("Transport", "Transport"), ("Supermarché et distribution", "Retail and distribution"),
               ("Consommation", "Consumption (cooking, storage at home)")]


@robust
def p_agribalyse_stages():
    src = "agribalyse_3_2_etapes"
    f = first_file(src, (".csv",))
    if f is None:
        return
    rows = _csv(f, ",")
    h = rows[0]
    c = {k: i for i, k in enumerate(h)}
    for r in rows[1:]:
        if len(r) < len(h):
            continue
        grp, sub = clean(r[c["Groupe d'aliment"]]), clean(r[c["Sous-groupe d'aliment"]])
        name = clean(r[c["LCI Name"]]) or clean(r[c["Nom du Produit en Français"]])
        for fr, en in _AGB_STAGES:
            v = fnum(r[c[f"Changement climatique - {fr}"]])
            if v is None:
                continue
            yield row(src, f"{grp} > {sub}", f"{name} · stage: {en}", "France", 2024,
                      "kg of product (this stage only)", v, "", "Life-cycle (LCA)",
                      {"French name": clean(r[c["Nom du Produit en Français"]]), "Code AGB": r[c["Code AGB"]],
                       "Life-cycle stage": en,
                       "Note": "Stage share of the product total; add the six stages to get the synthese value."},
                      "")


# ═══════════════════════════════════════════════════════════════════════════════
# 3. Open CEDA (Watershed): 2024 and 2025 country tables, 2025 regional averages
# ═══════════════════════════════════════════════════════════════════════════════

def _ceda_ratios(path: Path) -> dict[str, float]:
    """Watershed's purchaser/producer price ratio per CEDA sector (from U.S. BEA data).

    The workbook says: to get a purchaser-price factor, multiply the producer-price factor by this ratio.
    """
    try:
        rows = _xlsx_sheet(path, "Purchaser - producer conversion")
    except KeyError:
        return {}
    codes = next((r for r in rows if r and clean(r[0]) == "Sector Code"), None)
    vals = next((r for r in rows if r and clean(r[0]).lower().startswith("purchaser")
                 and any(fnum(x) for x in r[1:])), None)
    if not codes or not vals:
        return {}
    out = {}
    for c, v in zip(codes[1:], vals[1:]):
        c, v = clean(c), fnum(v)
        c = c[:-2] if c.endswith(".0") else c
        if c and v:
            out[c] = v
    return out


# Watershed's own conversion tables, per source id. build_factor_explorer.py reads this after the parsers ran and
# puts it in the page, which makes the price-year rows and the currency switch from it (see the template).
VARIANT_TABLES: dict[str, dict] = {}


def _ceda_code(c) -> str:
    c = clean(c)
    return c[:-2] if c.endswith(".0") else c


def _ceda_conversion(path: Path, base_year: int) -> dict | None:
    """Sector price indices and exchange rates from an Open CEDA workbook.

    The CEDA 2025 workbook (GHG_t sheet) turns a factor into another price year and currency with
        factor x index[base year] / index[price year] / (local currency per USD in the price year),
    after the purchaser/producer ratio for purchaser prices. The indices are U.S. BEA sector price indices,
    the exchange rates come from Openexchangerates.org. The CEDA 2024 workbook ships the same tables
    without the formula.
    """
    try:
        pi_rows = _xlsx_sheet(path, "Sector level Price Index")
        fx_rows = _xlsx_sheet(path, "Exchange rates")
    except KeyError:
        return None
    code_row = next((r for r in pi_rows if r and clean(r[0]) == "Sector Code"), None)
    year_rows = [r for r in pi_rows if r and re.fullmatch(r"(19|20)\d\d(\.0)?", clean(r[0]))]
    hi = next((i for i, r in enumerate(fx_rows[:20]) if r and clean(r[0]) == "Country Code"), None)
    if not code_row or not year_rows or hi is None:
        return None
    years = [int(fnum(r[0])) for r in year_rows]
    if base_year not in years:
        return None
    pi = {}
    for j in range(1, len(code_row)):
        code = _ceda_code(code_row[j])
        vals = [fnum(r[j]) if j < len(r) else None for r in year_rows]
        if code and all(v is not None and v > 0 for v in vals):
            pi[code] = [float(f"{v:.8g}") for v in vals]
    fx_cols = [(k, int(fnum(x))) for k, x in enumerate(fx_rows[hi]) if k >= 3 and fnum(x)]
    fx = {}
    for r in fx_rows[hi + 1:]:
        cur = clean(r[2]) if r and len(r) > 2 else ""
        if not cur or cur in fx:  # the first row of a currency wins, as with the workbook's VLOOKUP
            continue
        vals = [fnum(r[k]) if k < len(r) else None for k, _ in fx_cols]
        if all(v is not None and v > 0 for v in vals):
            fx[cur] = [float(f"{v:.10g}") for v in vals]
    if "US Dollar" not in fx:
        return None
    return {"base_year": base_year, "years": years, "pi": pi, "fx_years": [y for _, y in fx_cols], "fx": fx}


def _ceda_table(src: str, release: str, rows: list, region_label: str, year: int, ratios: dict | None = None,
                conversion: dict | None = None):
    """One Open CEDA sheet. With `conversion`, rows are marked for the page's price-year rows."""
    hi = next(i for i, r in enumerate(rows[:40]) if region_label in [clean(x) for x in r])
    h = rows[hi]
    rcol = [clean(x) for x in h].index(region_label)
    names = rows[hi - 1]
    first = next(j for j in range(rcol + 1, len(h)) if re.match(r"^\d|^[0-9A-Z]{6}$", clean(h[j])))
    country_name_col = rcol + 1 if region_label == "Country Code" else rcol
    for r in rows[hi + 1:]:
        if not r or not clean(r[rcol]):
            continue
        region = clean(r[country_name_col])
        ref = provenance.ref_of(r)  # the country's row; the column is the one headed by the sector code
        for j in range(first, min(len(h), len(r))):
            code = clean(h[j])
            v = fnum(r[j])
            if v is None or not code:
                continue
            code = code[:-2] if code.endswith(".0") else code
            sector = clean(names[j])
            # Release, price year and sector code are already in the source, year and activity columns.
            detail = {"Region type": "UN geoscheme sub-region average (use when no country factor exists)"} \
                if region_label == "Region" else None
            expand = bool(conversion) and code in conversion["pi"]
            provenance.at(ref)
            out = row(src, sector, f"{sector} ({code})", region, year, "USD (producer price)", v,
                      "3 (cat. 1/2, spend-based)", "Spend-based", detail)
            if expand:
                out["expand"], out["sector_code"] = src, code
            yield out
            ratio = (ratios or {}).get(code)
            if ratio:  # most company spend data is at purchaser prices (incl. trade and transport margins)
                provenance.at(ref)
                out = row(src, sector, f"{sector} ({code})", region, year, "USD (purchaser price)", v * ratio,
                          "3 (cat. 1/2, spend-based)", "Spend-based",
                          {**(detail or {}), "Producer-price factor (kg CO2e/USD)": v,
                           "Purchaser/producer price ratio for this sector": ratio,
                           "How it was made": "Producer-price factor x the sector's purchaser/producer ratio, as the "
                                              "Open CEDA workbook instructs. The ratios come from U.S. BEA data and "
                                              "Open CEDA applies them to every country."})
                if expand:
                    out["expand"], out["sector_code"] = src, code
                yield out


def _base_year(rows, default):
    for r in rows[:40]:
        cells = [clean(x) for x in r]
        for k, x in enumerate(cells):
            if x in ("Year", "Base year") and k + 1 < len(cells):
                y = fnum(cells[k + 1])
                if y:
                    return int(y)
    return default


@robust
def p_open_ceda_all():
    """Country tables (marked for price-year rows), the 2025 regional averages and Watershed's conversion tables.

    The workbook's year lookup covers country factors only, so regional averages get no price-year rows (Climatiq
    also lists them for 2023 at producer prices only). The currency switch applies to every Open CEDA row.
    """
    f = first_file("open_ceda_2025", (".xlsx",))
    if f is not None:
        ratios = _ceda_ratios(f)
        rows = _xlsx_sheet(f, "GHG_t_Raw")
        base = _base_year(rows, 2023)
        conv = _ceda_conversion(f, base)
        if conv:
            VARIANT_TABLES["open_ceda_2025"] = conv
        yield from guarded("p_open_ceda[2025]", _ceda_table("open_ceda_2025", "CEDA 2025", rows, "Country Code",
                                                             base, ratios, conv))
        rows = _xlsx_sheet(f, "Regional Average EFs")
        yield from guarded("p_open_ceda[2025 regions]", _ceda_table("open_ceda_2025", "CEDA 2025", rows, "Region",
                                                                     _base_year(rows, 2023), ratios))
    f = first_file("open_ceda_2024", (".xlsx",))
    if f is not None:
        rows = _xlsx_sheet(f, "Open CEDA")
        base = _base_year(rows, 2022)
        conv = _ceda_conversion(f, base)
        if conv:
            VARIANT_TABLES["open_ceda_2024"] = conv
        yield from guarded("p_open_ceda[2024]", _ceda_table("open_ceda_2024", "CEDA 2024", rows, "Country Code",
                                                             base, _ceda_ratios(f), conv))


# ═══════════════════════════════════════════════════════════════════════════════
# 4. ÖKOBAUDAT, all EN 15804 modules
# ═══════════════════════════════════════════════════════════════════════════════

OBD_MODULES = {
    "A1-A3": "A1-A3 product stage (cradle to gate)", "A1": "A1 raw material supply", "A2": "A2 transport to factory",
    "A3": "A3 manufacturing", "A4": "A4 transport to site", "A5": "A5 installation",
    "B1": "B1 use", "B2": "B2 maintenance", "B3": "B3 repair", "B4": "B4 replacement", "B5": "B5 refurbishment",
    "B6": "B6 operational energy use", "B7": "B7 operational water use",
    "C1": "C1 deconstruction", "C2": "C2 transport to waste processing", "C3": "C3 waste processing",
    "C4": "C4 disposal", "D": "D reuse/recovery/recycling potential (beyond the system boundary)",
}


@robust
def p_oekobaudat_modules():
    src = "oekobaudat"
    f = first_file(src, (".csv",))
    if f is None:
        return
    rows = _csv(f, ";")
    h = rows[0]
    c = {k: i for i, k in enumerate(h)}
    for r in rows[1:]:
        if len(r) < len(h):
            continue
        mod = clean(r[c["Modul"]])
        v = fnum(r[c["GWPtotal (A2)"]])
        if v is None:
            v = fnum(r[c["GWP"]])
        if v is None:
            continue
        label = OBD_MODULES.get(mod.split("/")[0], mod)
        scen = clean(r[c["Szenario"]])
        cat = " > ".join(clean(x) for x in r[c["Kategorie (en)"]].split("/"))
        qty, unit = clean(r[c["Bezugsgroesse"]]), clean(r[c["Bezugseinheit"]])
        name = clean(r[c["Name (en)"]]) or clean(r[c["Name (de)"]])
        activity = f"{name} · module {mod}" + (f" ({scen})" if scen else "")
        yield row(src, cat, activity, clean(r[c["Laenderkennung"]]), int(fnum(r[c["Referenzjahr"]]) or 0) or None,
                  f"{qty} {unit}".strip() if qty not in ("", "1", "1.0") else unit, v, "", "Life-cycle (LCA)",
                  {"Module": label, "Scenario": scen, "Scenario description": clean(r[c["Szenariobeschreibung"]])[:300],
                   "Dataset type": r[c["Typ"]], "Declaration owner": clean(r[c["Declaration owner"]]),
                   "Valid until": r[c["Gueltig bis"]], "EPD number": clean(r[c["Registrierungsnummer"]]),
                   "Dataset URL": r[c["URL"]], "GWP fossil": r[c["GWPfossil (A2)"]],
                   "GWP biogenic": r[c["GWPbiogenic (A2)"]]},
                  "")


PARSERS = [p_desnz_all_years, p_agribalyse_stages, p_open_ceda_all, p_oekobaudat_modules]

# ═══════════════════════════════════════════════════════════════════════════════
# 5. EXIOBASE 3.8.2 (CC BY-SA): spend-based factors computed by scripts/exiobase_factors.py
# ═══════════════════════════════════════════════════════════════════════════════

DERIVED = RAW.parent / "free_sources" / "derived"
EXIO_REGIONS = {
    "AT": "Austria", "BE": "Belgium", "BG": "Bulgaria", "CY": "Cyprus", "CZ": "Czechia", "DE": "Germany",
    "DK": "Denmark", "EE": "Estonia", "ES": "Spain", "FI": "Finland", "FR": "France", "GR": "Greece",
    "HR": "Croatia", "HU": "Hungary", "IE": "Ireland", "IT": "Italy", "LT": "Lithuania", "LU": "Luxembourg",
    "LV": "Latvia", "MT": "Malta", "NL": "Netherlands", "PL": "Poland", "PT": "Portugal", "RO": "Romania",
    "SE": "Sweden", "SI": "Slovenia", "SK": "Slovakia", "GB": "United Kingdom", "US": "United States",
    "JP": "Japan", "CN": "China", "CA": "Canada", "KR": "South Korea", "BR": "Brazil", "IN": "India",
    "MX": "Mexico", "RU": "Russia", "AU": "Australia", "CH": "Switzerland", "TR": "Türkiye", "TW": "Taiwan",
    "NO": "Norway", "ID": "Indonesia", "ZA": "South Africa",
    "WA": "Rest of Asia and Pacific (EXIOBASE)", "WL": "Rest of America (EXIOBASE)",
    "WE": "Rest of Europe (EXIOBASE)", "WF": "Rest of Africa (EXIOBASE)", "WM": "Rest of Middle East (EXIOBASE)",
}


def exio_data_basis(year: int) -> str:
    """How real the data behind one EXIOBASE 3.8.2 year is (from the Zenodo record, checked 2026-12-06)."""
    if year <= 2011:
        return "Compiled from full supply-use data (the original EXIOBASE 3 series covers 1995-2011)."
    nowcast = ("Estimated year (nowcast): the economic tables are extrapolated from 2011 with trade and "
               "macro-economic data. EXIOBASE warns that these years are only partly suitable for trends over time. ")
    if year <= 2015:
        return nowcast + "Energy and greenhouse-gas data are real statistics for this year."
    if year <= 2018:
        return nowcast + "Greenhouse-gas data are real statistics for this year; energy data are extrapolated from 2015."
    if year == 2019:
        return nowcast + ("Greenhouse-gas data are real statistics for 2019, except non-combustion CH4, N2O and "
                          "F-gases, which are extrapolated from 2018; energy data are extrapolated from 2015.")
    return nowcast + ("Greenhouse-gas data are extrapolated from 2019 (the latest years also use IMF "
                      "expectations), so treat this year as a projection.")


@robust
def p_exiobase():
    for f in sorted(DERIVED.glob("exiobase_3_8_2_*.csv")):
        m = re.search(r"exiobase_3_8_2_(pxp|ixi)_(\d{4})", f.stem)
        if not m:
            continue
        kind, year = m.group(1), int(m.group(2))
        src = f"exiobase_3_8_2_{kind}"
        for r in csv.DictReader(io.StringIO(f.read_text(encoding="utf-8"))):
            v = fnum(r.get("ghg_total_kg_per_eur"))
            output = fnum(r.get("output_meur")) or 0.0
            # Under EUR 1 million of annual output a country does not really make the product, and the
            # factor is numerical noise (one cell has EUR 23 of output and 48 million kg CO2e/EUR).
            if v is None or output < 1:
                continue
            prod = clean(r["product"])
            what = "product" if kind == "pxp" else "industry"
            caution = None
            if output < 10 or v > 50:
                caution = ("Use with care: a small or unusual sector in this country (output "
                           f"EUR {output:,.1f} million). EXIOBASE values for such cells can be unreliable; "
                           "prefer a regional or activity-based factor.")
            bio = fnum(r.get("co2_biogenic_kg_per_eur")) or 0.0
            if v and bio / v > 0.1:  # mostly waste-treatment products, e.g. food waste composting
                note = (f"{bio / v:.0%} of this total is biogenic CO2 from waste treatment, which EXIOBASE's AR5 "
                        "account counts but the GHG Protocol reports separately (outside the scopes).")
                caution = f"{caution} {note}" if caution else note
            yield row(src, f"EXIOBASE {'products' if kind == 'pxp' else 'industries'} > {prod}", f"{prod} (EXIOBASE {what})",
                      EXIO_REGIONS.get(r["region"], r["region"]), year, "EUR (basic price)", v,
                      "3 (cat. 1/2, spend-based)", "Spend-based",
                      {"Data quality": caution,
                       "Data basis of this year": exio_data_basis(year),
                       f"Annual output of this {what} in this region (EUR million)": round(output, 1),
                       "EXIOBASE region code": r["region"],
                       "GWP basis of the total": r.get("gwp_basis"),
                       "Direct emissions of the producer (kg CO2e/EUR)": fnum(r.get("ghg_direct_kg_per_eur")),
                       "CO2, supply chain (kg CO2/EUR, unweighted)": fnum(r.get("co2_kg_per_eur")),
                       "Biogenic CO2 from waste, supply chain (kg CO2/EUR, counted in the total)":
                           fnum(r.get("co2_biogenic_kg_per_eur")),
                       "CH4, supply chain (kg CH4/EUR, unweighted)": fnum(r.get("ch4_kg_per_eur")),
                       "N2O, supply chain (kg N2O/EUR, unweighted)": fnum(r.get("n2o_kg_per_eur")),
                       "SF6, supply chain (kg SF6/EUR, unweighted)": fnum(r.get("sf6_kg_per_eur")),
                       "HFC + PFC, supply chain (kg CO2e/EUR as published)": fnum(r.get("hfc_pfc_kgco2e_per_eur")),
                       "GHG account": r.get("ghg_account"),
                       "How it was made": "Computed here from the EXIOBASE 3.8.2 tables: M = S (I - A)^-1, "
                                          "cradle to gate, per EUR at basic prices of that year "
                                          "(scripts/exiobase_factors.py)",
                       "Licence note": "CC BY-SA 4.0: share derived factors under the same licence, credit EXIOBASE"})


PARSERS.append(p_exiobase)
