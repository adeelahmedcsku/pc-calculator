#!/usr/bin/env python3
"""Build a filterable HTML explorer of the emission factors in data/raw/.

Reads the downloaded publisher files (see download_free_sources.py), turns the
machine-readable ones into one table of factors (kg CO2e per unit), gives each
a common sector, and writes data/free_sources/factor_explorer.html: a single
self-contained page with filters, a sortable table, a detail panel and CSV export.

Run (the readers are only needed for this script, so they are pulled in on the fly):
    uv run --no-project --with openpyxl --with pyarrow --with xlrd --with python-calamine --with pandas \
        python scripts/build_factor_explorer.py

Options:
    --reuse-data     re-embed the data already in the page into the current template, without parsing the
                     sources again (after a change to the template or to the NACE files; fast, little memory)
    --no-downstream  skip the automatic rebuild of the factor library, the CSV files and the row check

After writing the page, the build rebuilds what is made from it: the calculator's factor library
(build_factor_library.py) and the CSV files by type (export_factor_csvs.py), so they never fall behind the
explorer (DECISIONS.md D-005), and re-opens a sample of the cited source rows (check_factor_rows.py, D-008).

Sectors: every factor gets a NACE Rev. 2 division from the mapping rules (nace_mapping.py) and, through Eurostat's
correspondence table, a NACE Rev. 2.1 division (nace_rev2_1.py, DECISIONS.md D-006). The page shows either version.

Every negative value gets a note explaining it, and so does a positive Cullen chemical total that nets an
unexplained negative term (scripts/negative_values.py, DECISIONS.md D-004). Positive values that are orders of
magnitude off where they should be are marked "use with care" (scripts/outliers.py, DECISIONS.md D-007).

Every factor records where its value sits in the source file: the file, the sheet (or table) and the row
(explorer_parsers/provenance.py, DECISIONS.md D-008). The page shows it as "Read from" in the detail panel and
exports it with the CSV; the factor library stores it with each file's SHA-256.

PDF-only and model/database files (e.g. UBA reports, USLCI) are listed on the
Sources tab but not parsed into factors.
"""

from __future__ import annotations

import base64
import csv
import gzip
import importlib
import io
import json
import math
import os
import re
from collections import Counter, defaultdict
from pathlib import Path

import negative_values
from explorer_parsers import provenance

provenance.install()  # rows read with openpyxl, csv or calamine know their file, sheet and row (DECISIONS.md D-008)
import outliers
import openpyxl
from nace_mapping import NOT_MAPPED, TOPICS, load_nace
from nace_mapping import classify as nace_classify
from nace_mapping import topic_for_division

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"
OUT_DIR = ROOT / "data" / "free_sources"
NACE21_DIR = RAW / "nace_rev2_1"
PAGE = OUT_DIR / "factor_explorer.html"
TEMPLATE = Path(__file__).resolve().parent / "factor_explorer_template.html"

SECTORS = [
    "Energy: fuels",
    "Energy: electricity & heat",
    "Transport & travel",
    "Food & agriculture",
    "Materials & construction",
    "Waste & water",
    "Refrigerants & process gases",
    "Goods & services",
    "Cloud & IT",
    "Other",
]

# Keyword rules, checked in order on lower-cased category + activity text.
# Several languages because publishers are French, Dutch, German, English...
_RULES = [
    ("Cloud & IT", r"\bcloud\b|computing|data ?cent|\bserver|computer|software|\bit services|informatique"),
    ("Refrigerants & process gases", r"refrigerant|frigorig|koudemiddel|\bprg\b|\bgwp\b|\bhfc|\bpfc|\bsf6|\bnf3|kyoto|fugitive|process emission|émissions? fugitive|industrial process"),
    ("Energy: electricity & heat", r"electricit|électricit|elektri|\bgrid\b|heat and steam|steam|vapeur|réseaux? de chaleur|district heat|warmte|\bt&d\b|transmission and distribution|residual mix|power generation|electric power"),
    ("Waste & water", r"waste|déchet|afval|abfall|wastewater|water supply|water treatment|\beau\b|assainissement|sewage|landfill|recycl|compost|incinerat"),
    ("Transport & travel", r"travel|vehicle|freight|transport|flight|\bair\b|aviation|aérien|avion|\brail|train|ferroviaire|\bsea\b|ferry|maritime|ship|taxi|\bbus\b|coach|\bcars?\b|\bvan\b|hgv|truck|camion|voiture|fret|road|mobilit|commut|courier|logistic|personenverkehr|güterverkehr|vervoer|delivery vehicles|passenger"),
    ("Food & agriculture", r"\bfood|aliment|agro|agricult|livestock|crop|farming|élevage|boisson|beverage|\bmeat|\bfish|dairy|\bmilk|cattle|poultry|\begg|fruit|vegetable|légume|cereal|céréal|grain|\bbeer|wine|\bvin\b|coffee|cocoa|sugar|baker|fertili|forestry|fishing|tobacco|restaurant|\butcf\b|forêt|land use"),
    ("Energy: fuels", r"\bfuel|combustible|brandstof|brennstoff|natural gas|\bgas\b|\bgaz\b|\boil\b|diesel|petrol|gasoline|benzine|\bcoal|charbon|lignite|bioenerg|biomass|biogas|\blpg|propane|kerosene|fioul|heating oil|wood pellet|energy carrier|énergie|energie|petroleum|refiner"),
    ("Materials & construction", r"material|matériau|construction|bâtiment|building|steel|acier|iron|cement|ciment|concrete|béton|plastic|plastique|polymer|paper|papier|\bmetal|métal|alumin|copper|glass|verre|wood|\bbois|timber|textile|insulation|chemical|chimi|rubber|cbam|mineral|mining|quarr"),
    ("Goods & services", r"service|achats|purchase|retail|wholesale|finance|insurance|real estate|rental|education|health|hospital|hotel|accommodation|hébergement|consult|advertis|legal|government|repair|telecom|publishing|arts|recreation|hôtel"),
]
_COMPILED = [(s, re.compile(p)) for s, p in _RULES]


def classify(*texts: str | None, default: str = "Other") -> str:
    t = " ".join(x for x in texts if x).lower()
    for sector, rx in _COMPILED:
        if rx.search(t):
            return sector
    return default


def num(v) -> float | None:
    if v is None:
        return None
    if isinstance(v, (int, float)):
        return float(v)
    s = str(v).strip().replace(" ", "").replace(" ", "")
    if not s or s.upper() in ("NA", "N/A", "-", "NAN"):
        return None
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
    files = sorted(p for p in d.iterdir() if p.suffix.lower() in suffixes)
    return files[0] if files else None


def read_csv(path: Path, delimiter: str | None = None) -> list[list[str]]:
    raw = path.read_bytes()
    for enc in ("utf-8-sig", "cp1252"):
        try:
            text = raw.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    if delimiter is None:
        first = text.split("\n", 1)[0]
        delimiter = ";" if first.count(";") > first.count(",") else ","
    return list(csv.reader(io.StringIO(text), delimiter=delimiter))


def sheet_rows(path: Path, sheet: str):
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    return list(wb[sheet].iter_rows(values_only=True))


def clean(s) -> str:
    return re.sub(r"\s+", " ", str(s or "")).strip().strip("'\"").strip()


_ISO2 = dict(x.split(":", 1) for x in (
    "AD:Andorra|AE:United Arab Emirates|AF:Afghanistan|AG:Antigua and Barbuda|AL:Albania|AM:Armenia|AO:Angola|"
    "AR:Argentina|AT:Austria|AU:Australia|AW:Aruba|AZ:Azerbaijan|BA:Bosnia and Herzegovina|BB:Barbados|"
    "BD:Bangladesh|BE:Belgium|BF:Burkina Faso|BG:Bulgaria|BH:Bahrain|BI:Burundi|BJ:Benin|BL:Saint Barthélemy|"
    "BN:Brunei|BO:Bolivia|BR:Brazil|BS:Bahamas|BT:Bhutan|BW:Botswana|BY:Belarus|BZ:Belize|CA:Canada|"
    "CD:DR Congo|CF:Central African Republic|CG:Congo|CH:Switzerland|CI:Côte d'Ivoire|CL:Chile|CM:Cameroon|"
    "CN:China|CO:Colombia|CR:Costa Rica|CU:Cuba|CV:Cape Verde|CY:Cyprus|CZ:Czechia|DE:Germany|DJ:Djibouti|"
    "DK:Denmark|DO:Dominican Republic|DZ:Algeria|EC:Ecuador|EE:Estonia|EG:Egypt|ER:Eritrea|ES:Spain|"
    "ET:Ethiopia|FI:Finland|FJ:Fiji|FR:France|GA:Gabon|GB:United Kingdom|UK:United Kingdom|GE:Georgia|"
    "GF:French Guiana|GH:Ghana|GI:Gibraltar|GM:Gambia|GN:Guinea|GP:Guadeloupe|GQ:Equatorial Guinea|GR:Greece|"
    "GT:Guatemala|GY:Guyana|HK:Hong Kong|HN:Honduras|HR:Croatia|HT:Haiti|HU:Hungary|ID:Indonesia|IE:Ireland|"
    "IL:Israel|IN:India|IQ:Iraq|IR:Iran|IS:Iceland|IT:Italy|JM:Jamaica|JO:Jordan|JP:Japan|KE:Kenya|"
    "KG:Kyrgyzstan|KH:Cambodia|KP:North Korea|KR:South Korea|KW:Kuwait|KZ:Kazakhstan|LA:Laos|LB:Lebanon|"
    "LI:Liechtenstein|LK:Sri Lanka|LR:Liberia|LS:Lesotho|LT:Lithuania|LU:Luxembourg|LV:Latvia|LY:Libya|"
    "MA:Morocco|MD:Moldova|ME:Montenegro|MF:Saint Martin|MG:Madagascar|MK:North Macedonia|ML:Mali|MM:Myanmar|"
    "MN:Mongolia|MO:Macao|MQ:Martinique|MR:Mauritania|MT:Malta|MU:Mauritius|MV:Maldives|MW:Malawi|MX:Mexico|"
    "MY:Malaysia|MZ:Mozambique|NA:Namibia|NC:New Caledonia|NE:Niger|NG:Nigeria|NI:Nicaragua|NL:Netherlands|"
    "NO:Norway|NP:Nepal|NZ:New Zealand|OM:Oman|PA:Panama|PE:Peru|PF:French Polynesia|PG:Papua New Guinea|"
    "PH:Philippines|PK:Pakistan|PL:Poland|PM:Saint Pierre and Miquelon|PR:Puerto Rico|PS:Palestine|"
    "PT:Portugal|PY:Paraguay|QA:Qatar|RE:Réunion|RO:Romania|RS:Serbia|RU:Russia|RW:Rwanda|SA:Saudi Arabia|"
    "SC:Seychelles|SD:Sudan|SE:Sweden|SG:Singapore|SI:Slovenia|SK:Slovakia|SL:Sierra Leone|SN:Senegal|"
    "SO:Somalia|SR:Suriname|SS:South Sudan|SV:El Salvador|SY:Syria|SZ:Eswatini|TD:Chad|TG:Togo|TH:Thailand|"
    "TJ:Tajikistan|TL:Timor-Leste|TM:Turkmenistan|TN:Tunisia|TR:Türkiye|TT:Trinidad and Tobago|TW:Taiwan|"
    "TZ:Tanzania|UA:Ukraine|UG:Uganda|US:United States|UY:Uruguay|UZ:Uzbekistan|VE:Venezuela|VN:Vietnam|"
    "XK:Kosovo|YE:Yemen|YT:Mayotte|ZA:South Africa|ZM:Zambia|ZW:Zimbabwe"
).split("|"))
_REGION_ALIASES = {
    "GLO": "World", "Monde": "World", "Global": "World", "GLOBAL": "World", "RER": "Europe", "RNA": "North America",
    "RAS": "Asia", "RoW": "Rest of world", "Rest of World": "Rest of world", "Autre pays du monde": "Rest of world",
    "France continentale": "France", "Outre-mer": "France (overseas territories)", "EU-27": "European Union",
    "EU": "European Union", "EU27": "European Union", "Czech Republic": "Czechia", "Slovak Republic": "Slovakia",
    "Russian Federation": "Russia", "Iran, Islamic Republic of": "Iran", "Moldova, Republic of": "Moldova",
    "Macedonia, the former Yugoslav Republic of": "North Macedonia", "Hong Kong, China": "Hong Kong",
    "Chinese Taipei": "Taiwan", "Swaziland": "Eswatini", "Bosnia & Herzegovina": "Bosnia and Herzegovina",
    "Lao People’s Democratic Rep.": "Laos", "Korea, Republic of": "South Korea", "Turkey": "Türkiye",
    "United States of America": "United States", "USA": "United States", "Viet Nam": "Vietnam",
    "Bosnia Herzegovina": "Bosnia and Herzegovina", "Cote d'Ivoire": "Côte d'Ivoire", "Reunion": "Réunion",
}


_ISO3: dict[str, str] = {}


def learn_iso3() -> None:
    f = first_file("ember_yearly_electricity", (".csv",))
    if not f:
        return
    for row in csv.DictReader(io.StringIO(f.read_text(encoding="utf-8-sig"))):
        code = (row.get("ISO 3 code") or "").strip()
        if len(code) == 3 and code.isalpha():
            _ISO3.setdefault(code, row["Area"])


def norm_region(r: str | None) -> str:
    r = clean(r)
    if len(r) == 3 and r.isupper() and r in _ISO3:
        r = _ISO3[r]
    if r in _REGION_ALIASES:
        return _REGION_ALIASES[r]
    if r in _ISO2:
        return _ISO2[r]
    m = re.fullmatch(r"([A-Z]{2})-([A-Z0-9-]+)", r)
    if m and m.group(1) in _ISO2:  # sub-national code, e.g. AU-NSW, GB-LON
        return f"{_ISO2[m.group(1)]} ({m.group(2)})"
    return r or "Unspecified"


# ─── Parsers: each yields dicts with the common fields ─────────────────────────
# src, sector, category, activity, region, year, unit, value, scope, method, detail


def p_desnz():
    f = first_file("uk_desnz_ghg_cf_2026_flat", (".xlsx",))
    rows = sheet_rows(f, "Factors by Category")
    hi = next(i for i, r in enumerate(rows) if r and "Scope" in r)
    h = list(rows[hi])
    ix = {k: h.index(k) for k in ("Scope", "Level 1", "Level 2", "Level 3", "Level 4", "Column Text", "UOM", "GHG/Unit")}
    vi = len(h) - 1
    for r in rows[hi + 1:]:
        if not r or r[ix["GHG/Unit"]] != "kg CO2e":
            continue
        v = num(r[vi])
        if v is None:
            continue
        l1, l2, l3, l4, ct = (clean(r[ix[k]]) for k in ("Level 1", "Level 2", "Level 3", "Level 4", "Column Text"))
        act = " · ".join(x for x in (l3, l4, ct) if x) or l2
        scope = clean(r[ix["Scope"]])
        yield dict(src="uk_desnz_ghg_cf_2026_flat", sector=classify(l1, l2, l3), category=f"{l1} > {l2}",
                   activity=act, region="United Kingdom", year=2026, unit=clean(r[ix["UOM"]]), value=v,
                   scope=scope, method="Activity-based", detail={"ID": r[0]})


def p_base_carbone():
    f = first_file("fr_ademe_base_carbone", (".csv",))
    rows = read_csv(f, ";")
    h = rows[0]
    c = {k: h.index(k) for k in h}
    for r in rows[1:]:
        if len(r) < len(h) or r[0] != "Elément" or not r[c["Statut de l'élément"]].startswith("Valide"):
            continue
        v = num(r[c["Total poste non décomposé"]])
        if v is None:
            continue
        name = clean(r[c["Nom base anglais"]]) or clean(r[c["Nom base français"]])
        attr = clean(r[c["Nom attribut anglais"]]) or clean(r[c["Nom attribut français"]])
        border = clean(r[c["Nom frontière anglais"]]) or clean(r[c["Nom frontière français"]])
        unit = clean(r[c["Unité anglais"]]) or clean(r[c["Unité français"]])
        unit = re.sub(r"^kg ?CO2e?q?\.?/", "", unit, flags=re.I)
        cat = clean(r[c["Code de la catégorie"]])
        yr = re.search(r"(\d{4})", r[c["Période de validité"]] or r[c["Date de modification"]] or "")
        yield dict(src="fr_ademe_base_carbone", sector=classify(cat, name), category=cat,
                   activity=" · ".join(x for x in (name, attr, border) if x),
                   region=clean(r[c["Localisation géographique"]]) or "France", year=int(yr.group(1)) if yr else None,
                   unit=unit, value=v, scope="", method="Activity-based",
                   detail={"Element ID": r[c["Identifiant de l'élément"]], "Status": r[c["Statut de l'élément"]],
                           "Programme": clean(r[c["Programme"]]), "Uncertainty %": r[c["Incertitude"]],
                           "CO2 fossil": r[c["CO2f"]], "CH4 fossil": r[c["CH4f"]], "CH4 biogenic": r[c["CH4b"]],
                           "N2O": r[c["N2O"]], "CO2 biogenic (not in total)": r[c["CO2b"]],
                           "Comment": clean(r[c["Commentaire anglais"]] or r[c["Commentaire français"]])[:400]})


def p_agribalyse():
    f = first_file("agribalyse_3_2_synthese", (".csv",))
    rows = read_csv(f, ",")
    h = rows[0]
    c = {k: i for i, k in enumerate(h)}
    cc = c["Changement climatique"]
    for r in rows[1:]:
        if len(r) < len(h):
            continue
        v = num(r[cc])
        if v is None:
            continue
        grp, sub = clean(r[c["Groupe d'aliment"]]), clean(r[c["Sous-groupe d'aliment"]])
        yield dict(src="agribalyse_3_2_synthese", sector="Food & agriculture", category=f"{grp} > {sub}",
                   activity=clean(r[c["LCI Name"]]) or clean(r[c["Nom du Produit en Français"]]), region="France",
                   year=2024, unit="kg of product (at retail, incl. packaging and transport)", value=v, scope="",
                   method="Life-cycle (LCA)",
                   detail={"French name": clean(r[c["Nom du Produit en Français"]]), "Code AGB": r[c["Code AGB"]],
                           "Data quality (DQR, lower is better)": r[c["DQR"]], "Delivery": r[c["Livraison"]],
                           "Fossil": r[c["Changement climatique - émissions fossiles"]],
                           "Biogenic": r[c["Changement climatique - émissions biogéniques"]],
                           "Land-use change": r[c["Changement climatique - émissions liées au changement d'affectation des sols"]]})


def p_oekobaudat():
    f = first_file("oekobaudat", (".csv",))
    rows = read_csv(f, ";")
    h = rows[0]
    c = {k: i for i, k in enumerate(h)}
    for r in rows[1:]:
        if len(r) < len(h) or r[c["Modul"]] != "A1-A3":
            continue
        v = num(r[c["GWPtotal (A2)"]])
        if v is None:
            v = num(r[c["GWP"]])
        if v is None:
            continue
        cat = " > ".join(clean(x) for x in r[c["Kategorie (en)"]].split("/"))
        qty, unit = clean(r[c["Bezugsgroesse"]]), clean(r[c["Bezugseinheit"]])
        yield dict(src="oekobaudat", sector=classify(cat, default="Materials & construction"),
                   category=cat, activity=clean(r[c["Name (en)"]]) or clean(r[c["Name (de)"]]),
                   region=clean(r[c["Laenderkennung"]]), year=int(num(r[c["Referenzjahr"]]) or 0) or None,
                   unit=f"{qty} {unit}".strip() if qty not in ("", "1", "1.0") else unit, value=v, scope="",
                   method="Life-cycle (LCA)",
                   detail={"Module": "A1-A3 (cradle to gate)", "Dataset type": r[c["Typ"]],
                           "Declaration owner": clean(r[c["Declaration owner"]]), "Valid until": r[c["Gueltig bis"]],
                           "EPD number": clean(r[c["Registrierungsnummer"]]), "Dataset URL": r[c["URL"]],
                           "GWP fossil": r[c["GWPfossil (A2)"]], "GWP biogenic": r[c["GWPbiogenic (A2)"]]})


def p_nz():
    yield from nz_long("nz_mfe_ef_2026_long", 2026)
    if first_file("nz_mfe_ef_2025_long", (".csv",)):
        yield from nz_long("nz_mfe_ef_2025_long", 2025)


def nz_long(source_id: str, year: int):
    f = first_file(source_id, (".csv",))
    rows = list(csv.DictReader(io.StringIO(f.read_text(encoding="utf-8-sig"))))
    gases: dict[str, dict] = {}
    for r in rows:
        gases.setdefault(r["UUID"], {})[r["GHG"]] = r["EmissionFactor"]
    for r in rows:
        if r["GHG"] != "GHG_TOTAL_KGCO2_e":
            continue
        v = num(r["EmissionFactor"])
        if v is None:
            continue
        g = gases.get(r["UUID"], {})
        act = clean(r["EmissionsFactorLabel"])
        if clean(r["Type"]) and clean(r["Type"]) != act:
            act = f"{act} · {clean(r['Type'])}"
        yield dict(src=source_id, sector=classify(r["Page"], r["Section"], act), category=f"{r['Page']} > {r['Section']}",
                   activity=act, region="New Zealand", year=year, unit=re.sub(r"^per ", "", clean(r["Unit"])), value=v,
                   scope="", method="Activity-based",
                   detail={"Sub-section": r["SubSection"], "Assumptions": clean(r.get("Assumptions"))[:400],
                           "Uncertainty": r["Uncertainties"], "CO2": g.get("GHG_CO2_KGCO2_e"),
                           "CH4": g.get("GHG_CH4_KGCO2_e"), "N2O": g.get("GHG_N2O_KGCO2_e")})


def p_naics(source_id: str, rows: list[list], year: int):
    h = [clean(x) for x in rows[0]]
    for r in rows[1:]:
        if not r or len(r) < 7 or clean(r[2]) != "All GHGs":
            continue
        v = num(r[6])
        if v is None:
            continue
        unit = clean(r[3]).replace("kg CO2e/", "")
        yield dict(src=source_id, sector=classify(r[1], default="Goods & services"), category=f"NAICS {clean(r[0])[:2]}",
                   activity=f"{clean(r[1])} (NAICS {clean(r[0])})", region="United States", year=year, unit=unit, value=v,
                   scope="3 (cat. 1/2, spend-based)", method="Spend-based",
                   detail={h[4]: r[4], h[5]: r[5], "USEEIO code": r[7] if len(r) > 7 else ""})


def epa_gases(path: Path | None) -> dict[str, dict]:
    """Unweighted gases per NAICS code from an EPA by-GHG file (with margins, kg per USD of that edition)."""
    out: dict[str, dict] = {}
    if path is None:
        return out
    main = {"Carbon dioxide": "CO2", "Methane": "CH4", "Nitrous oxide": "N2O", "Sulfur hexafluoride": "SF6",
            "Nitrogen trifluoride": "NF3"}
    fgas: dict[str, list[str]] = {}
    for r in csv.DictReader(io.StringIO(path.read_text(encoding="utf-8-sig"))):
        code, gas, v = clean(r["2017 NAICS Code"]), clean(r["GHG"]), num(r["Supply Chain Emission Factors with Margins"])
        if not v:
            continue
        d = out.setdefault(code, {})
        if gas in main:
            d[f"{main[gas]}, supply chain (kg {main[gas]}/USD, unweighted)"] = v
        elif "CO2e" in r["Unit"]:
            d["HFCs and PFCs, unspecified (kg CO2e/USD as published)"] = v
        else:
            fgas.setdefault(code, []).append(f"{gas} {v:.3g}")
    for code, parts in fgas.items():
        out[code]["Other HFCs and PFCs (kg/USD, unweighted)"] = "; ".join(parts)
    return out


def p_epa_v13():
    f = first_file("us_epa_supply_chain_ef_v1_3_co2e", (".csv",))
    gases = epa_gases(first_file("us_epa_supply_chain_ef_v1_3_byghg", (".csv",)))
    for r in p_naics("us_epa_supply_chain_ef_v1_3_co2e", read_csv(f, ","), 2022):
        m = re.search(r"\(NAICS (\d+)\)$", r["activity"])
        if m and m.group(1) in gases:
            r["detail"] = {**r["detail"], **gases[m.group(1)],
                           "Gas split": "From EPA's by-GHG file (same version), so CO2e can be recalculated with another GWP set"}
        yield r


def p_epa_v12():
    """The previous edition (2019 data, 2021 USD), with its own gas split."""
    f = first_file("us_epa_supply_chain_ef_v1_2_co2e", (".csv",))
    gases = epa_gases(first_file("us_epa_supply_chain_ef_v1_2_byghg", (".csv",)))
    for r in p_naics("us_epa_supply_chain_ef_v1_2_co2e", read_csv(f, ","), 2021):
        m = re.search(r"\(NAICS (\d+)\)$", r["activity"])
        if m and m.group(1) in gases:
            r["detail"] = {**r["detail"], **gases[m.group(1)],
                           "Gas split": "From EPA's by-GHG file (same version), so CO2e can be recalculated with another GWP set"}
        yield r


def p_cornerstone():
    f = first_file("us_supply_chain_ef_v1_4", (".xlsx",))
    yield from p_naics("us_supply_chain_ef_v1_4", list(sheet_rows(f, "CO2e")), 2024)  # rows keep their place


def p_open_ceda():
    f = first_file("open_ceda_2025", (".xlsx",))
    rows = sheet_rows(f, "GHG_t_Raw")
    names, codes = rows[2], rows[3]
    for r in rows[4:]:
        if not r or not r[0]:
            continue
        country = clean(r[1])
        for j in range(3, len(codes)):
            v = num(r[j]) if j < len(r) else None
            if v is None or not codes[j]:
                continue
            sector_name = clean(names[j])
            yield dict(src="open_ceda_2025", sector=classify(sector_name, default="Goods & services"), category=sector_name,
                       activity=f"{sector_name} ({clean(codes[j])})", region=country, year=2025, unit="USD (producer price)",
                       value=v, scope="3 (cat. 1/2, spend-based)", method="Spend-based", detail=None)


def p_ember():
    f = first_file("ember_yearly_electricity", (".csv",))
    for r in csv.DictReader(io.StringIO(f.read_text(encoding="utf-8-sig"))):
        if r["Electricity source"] != "Total generation":
            continue
        v = num(r["Emissions intensity (gCO2e/kWh)"])
        if v is None:
            continue
        yield dict(src="ember_yearly_electricity", sector="Energy: electricity & heat", category="Grid average (generation)",
                   activity="Electricity generation, grid average", region=r["Area"], year=int(r["Year"]), unit="kWh",
                   value=v / 1000, scope="2 (location-based)", method="Grid intensity",
                   detail={"Area type": r["Area type"], "Generation (TWh)": r["Generation (TWh)"],
                           "Emissions (MtCO2e)": r["Emissions (MtCO2e)"], "Basis": "Ember: life-cycle emissions of power plants"})


def p_jrc():
    f = first_file("jrc_com_ef_national_electricity_generation_2026", (".xlsx",))
    wb = openpyxl.load_workbook(f, read_only=True, data_only=True)
    for sheet, label in (("Table2_EF_IPCC_GHG", "IPCC approach (direct, CO2e)"), ("Table3_LC_GHG", "Life-cycle approach (CO2e)")):
        rows = list(wb[sheet].iter_rows(values_only=True))
        hi = next(i for i, r in enumerate(rows) if r and r[0] == "Country")
        years = rows[hi]
        for r in rows[hi + 1:]:
            if not r or not r[1]:
                continue
            for j in range(2, len(years)):
                v = num(r[j]) if j < len(r) else None
                y = num(years[j])
                if v is None or not y:
                    continue
                yield dict(src="jrc_com_ef_national_electricity_generation_2026", sector="Energy: electricity & heat",
                           category="National electricity generation", activity=f"Electricity generation, {label}",
                           region=clean(r[1]), year=int(y), unit="kWh", value=v, scope="2 (location-based)",
                           method="Grid intensity", detail={"Country code": r[0], "Table": sheet})
    rows = list(wb["Table4_EFs_by_fuel"].iter_rows(values_only=True))
    for r in rows[2:]:
        if not r or not r[1] or num(r[4]) is None:
            continue
        yield dict(src="jrc_com_ef_national_electricity_generation_2026", sector="Energy: fuels", category="Fuel used for power",
                   activity=f"{clean(r[1])} (per kWh of fuel)", region="EU", year=2026, unit="kWh", value=num(r[4]),
                   scope="", method="Activity-based",
                   detail={"SIEC code": r[0], "IPCC category": r[2], "CO2 only": r[3], "Life-cycle CO2e": r[5]})


def p_aib():
    f = first_file("aib_european_residual_mix_2025", (".xlsx",))
    rows = sheet_rows(f, "CO2")
    for r in rows[1:]:
        if not r or not r[0]:
            continue
        for j, label in ((2, "Residual mix (market-based, no certificates)"), (1, "Production mix"), (3, "Total supplier mix")):
            v = num(r[j]) if j < len(r) else None
            if v is None:
                continue
            yield dict(src="aib_european_residual_mix_2025", sector="Energy: electricity & heat", category="Electricity mixes (AIB)",
                       activity=label, region=clean(r[0]), year=2025, unit="kWh", value=v / 1000,
                       scope="2 (market-based)" if j == 2 else "2", method="Grid intensity",
                       detail={"Note": "CO2 only (AIB publishes direct CO2 g/kWh)"})


def p_nl():
    f = first_file("nl_co2emissiefactoren_2026", (".xlsx",))
    wb = openpyxl.load_workbook(f, read_only=True, data_only=True)
    cat = ""
    for r in wb.worksheets[0].iter_rows(values_only=True):
        if not r or not r[0]:
            continue
        v = num(r[1]) if len(r) > 1 else None
        if v is None:
            if all(x in (None, "") for x in r[1:4]):
                cat = clean(r[0])
            continue
        yield dict(src="nl_co2emissiefactoren_2026", sector=classify(cat, r[0]), category=cat, activity=clean(r[0]),
                   region="Netherlands", year=2026, unit=clean(r[5]) if len(r) > 5 else "", value=v, scope="",
                   method="Activity-based",
                   detail={"Value shown": "Total well-to-wheel (WTW)", "Combustion (TTW)": r[2], "Upstream (WTT)": r[3],
                           "Biogenic": r[4]})


def p_concito():
    f = first_file("concito_big_climate_database", (".xlsx",))
    wb = openpyxl.load_workbook(f, read_only=True, data_only=True)
    names = {"DK": "Denmark", "GB": "United Kingdom", "NL": "Netherlands", "FR": "France", "ES": "Spain"}
    for code, country in names.items():
        rows = list(wb[code].iter_rows(values_only=True))
        h = [clean(x) for x in rows[0]]
        for r in rows[1:]:
            v = num(r[5]) if r and len(r) > 5 else None
            if v is None:
                continue
            yield dict(src="concito_big_climate_database", sector="Food & agriculture", category=clean(r[4]),
                       activity=clean(r[3]), region=country, year=2025, unit="kg of food", value=v, scope="",
                       method="Life-cycle (LCA)", detail={h[i]: r[i] for i in range(6, min(12, len(h)))})
            # The six life-cycle stages as their own factors, like AGRIBALYSE's (they add up to the total).
            for i in range(6, min(12, len(h))):
                sv = num(r[i]) if i < len(r) else None
                if sv is None:
                    continue
                yield dict(src="concito_big_climate_database", sector="Food & agriculture", category=clean(r[4]),
                           activity=f"{clean(r[3])} · stage: {h[i]}", region=country, year=2025,
                           unit="kg of food (this stage only)", value=sv, scope="", method="Life-cycle (LCA)",
                           detail={"Life-cycle stage": h[i], "Product total (kg CO2e/kg)": v,
                                   "Note": "Stage share of the product total; the six stages add up to the total."})


def p_sueatable():
    f = first_file("su_eatable_life", (".xlsx",))
    rows = sheet_rows(f, "SEL CF for users")
    for r in rows[1:]:
        v = num(r[2]) if r and len(r) > 2 else None
        if v is None:
            continue
        yield dict(src="su_eatable_life", sector="Food & agriculture", category=clean(r[0]).title(),
                   activity=clean(r[1]).capitalize(), region="Global (mostly Europe)", year=2021, unit="kg of food",
                   value=v, scope="", method="Life-cycle (LCA)",
                   detail={"Uncertainty": r[3], "Use note": r[4], "Typology": r[5]})


def p_owid_food():
    f = first_file("owid_poore_nemecek_food", (".csv",))
    for r in csv.DictReader(io.StringIO(f.read_text(encoding="utf-8-sig"))):
        stages = {k: num(v) for k, v in r.items() if k not in ("Entity", "Code", "Year")}
        total = sum(v for v in stages.values() if v is not None)
        yield dict(src="owid_poore_nemecek_food", sector="Food & agriculture", category="Food products (global average)",
                   activity=r["Entity"], region="Global", year=int(r["Year"]), unit="kg of food", value=total, scope="",
                   method="Life-cycle (LCA)", detail={k: round(v, 4) for k, v in stages.items() if v is not None})


def p_oefdb():
    f = first_file("climatiq_open_emission_factors_db", (".csv",))
    for r in csv.DictReader(io.StringIO(f.read_text(encoding="utf-8-sig"))):
        v = num(r["factor"])
        if v is None:
            continue
        yield dict(src="climatiq_open_emission_factors_db", sector=classify(r["sector"], r["category"], r["name"]),
                   category=f"{r['sector']} > {r['category']}", activity=clean(r["name"]), region=r["region"],
                   year=int(num(r["year"]) or 0) or None, unit=re.sub(r"^kg-?CO2e?/", "", r["unit"]), value=v, scope="",
                   method="Activity-based",
                   detail={"Original source": r["source"], "Description": clean(r["description"])[:400],
                           "Link": r["source_link"], "Note": "2021 snapshot; check the original source for updates"})


def p_google():
    f = first_file("google_cloud_region_carbon", (".csv",))
    for r in csv.DictReader(io.StringIO(f.read_text(encoding="utf-8-sig"))):
        v = num(r["Grid carbon intensity (gCO2eq / kWh)"])
        if v is None:
            continue
        yield dict(src="google_cloud_region_carbon", sector="Cloud & IT", category="Google Cloud region grid",
                   activity=f"Google Cloud {r['Google Cloud Region']}", region=r["Location"], year=2025, unit="kWh",
                   value=v / 1000, scope="2 (location-based)", method="Grid intensity",
                   detail={"Carbon-free energy share": r["Google CFE"]})


# p_desnz, p_oekobaudat and p_open_ceda are kept for reference; explorer_parsers.more_free replaces them
# (all DESNZ years, all ÖKOBAUDAT modules, Open CEDA 2024 + 2025 + regional averages).
PARSERS = [p_base_carbone, p_agribalyse, p_nz, p_epa_v13, p_epa_v12, p_cornerstone,
           p_ember, p_jrc, p_aib, p_nl, p_concito, p_sueatable, p_owid_food, p_oefdb, p_google]


CURATED = OUT_DIR / "curated"


def p_curated():
    """Factor tables typed in / extracted from PDF reports (data/free_sources/curated/<source_id>.csv)."""
    for f in sorted(CURATED.glob("*.csv")):
        for r in csv.DictReader(io.StringIO(f.read_text(encoding="utf-8-sig"))):
            v = num(r.get("value"))
            if v is None:
                continue
            yield dict(src=f.stem, category=clean(r.get("category")), activity=clean(r.get("activity")),
                       region=clean(r.get("region")), year=int(num(r.get("year")) or 0) or None,
                       unit=clean(r.get("unit")), value=v, scope=clean(r.get("scope")),
                       method=clean(r.get("method")) or "Activity-based",
                       detail={"Gases": r.get("gases"), "PDF page": r.get("page"), "Note": r.get("note"),
                               "Extracted from": "PDF report (curated table)"},
                       sector_hint="")


PARSER_MODULES: list = []  # loaded parser modules; a module may publish VARIANT_TABLES for the page


def all_parsers(errors: dict) -> list:
    """Built-in parsers + optional modules in scripts/explorer_parsers/ + curated PDF tables."""
    parsers = list(PARSERS)
    for mod in ("gov_extra", "open_extra", "more_free", "added_free", "found_more"):
        try:
            module = importlib.import_module(f"explorer_parsers.{mod}")
            PARSER_MODULES.append(module)
            parsers += list(module.PARSERS)
        except ModuleNotFoundError as exc:
            if "explorer_parsers" not in str(exc):
                errors[mod] = repr(exc)  # a missing dependency (e.g. pyarrow), not a missing module
        except Exception as exc:
            errors[mod] = repr(exc)
    return parsers + [p_curated]


def main() -> None:
    catalog = json.loads((OUT_DIR / "catalog.json").read_text())
    manifest = json.loads((RAW / "MANIFEST.json").read_text())
    nace = load_nace(ROOT / "data")
    learn_iso3()
    rows, counts, errors = [], {}, {}
    negatives: Counter = Counter()  # (source, rule) -> rows; every negative value gets a note (negative_values.py)
    netted: Counter = Counter()  # positive values that net an unexplained negative term, marked too (D-004)
    located: Counter = Counter()  # factors per source whose file, sheet and row are known
    for p in all_parsers(errors):
        provenance.reset()
        try:
            got = [provenance.stamp(r) for r in p()]  # the place of the row being read when the factor is yielded
        except Exception as exc:  # keep going; report which source failed
            errors[p.__name__] = repr(exc)
            print(f"  {p.__name__}: FAILED {exc!r}")
            continue
        # finite numbers only: NaN or inf (one source divides by a zero spend) would break the page's JSON
        got = [r for r in got if isinstance(r.get("value"), (int, float)) and math.isfinite(r["value"])]
        for r in got:
            r["region"] = norm_region(r["region"])
            div, topic = nace_classify(r)
            r["nace"] = div if div in nace else NOT_MAPPED
            r["topic"] = topic
            counts[r["src"]] = counts.get(r["src"], 0) + 1
            located[r["src"]] += bool(r.get("ref") and r["ref"][0])
            rule = negative_values.label(r)
            if rule:
                (negatives if r["value"] < 0 else netted)[(r["src"], rule)] += 1
        rows += got
        print(f"  {p.__name__}: {len(got):,} factors")

    if negatives:
        by_rule = Counter()
        for (_, rule), k in negatives.items():
            by_rule[rule] += k
        care = sum(k for rule, k in by_rule.items() if rule.startswith("use with care"))
        print(f"  negative values: {sum(by_rule.values()):,}, each with a note; {care:,} of them marked 'use with care'")
        for rule, k in by_rule.most_common():
            print(f"    {k:7,}  {rule}")
    for (src, rule), k in netted.items():
        print(f"  positive values marked too: {k:,} from {src} ({rule})")

    # Positive values orders of magnitude off where they should be (outliers.py, DECISIONS.md D-007)
    moved = outliers.move_parser_notes(rows)
    print(f"  parser warnings moved from 'Data quality' to 'Use with care': {moved:,}")
    found, already = outliers.mark(rows)
    by_rule = Counter()
    for (_, rule), k in found.items():
        by_rule[rule] += k
    print(f"  positive outliers: {sum(by_rule.values()):,} marked 'use with care'; {already:,} more already had a "
          "note from their parser")
    for rule, k in by_rule.most_common():
        print(f"    {k:7,}  {rule}")

    # Columnar, dictionary-encoded payload keeps the page small and the browser's memory low:
    # texts that repeat (activity names, categories, long notes in the detail panel) are stored once.
    fields = ("src", "nace", "category", "activity", "region", "unit", "scope", "method", "topic", "file", "table")
    dicts: dict[str, list[str]] = {k: [] for k in fields}
    index: dict[str, dict[str, int]] = {k: {} for k in fields}

    def code(field: str, value) -> int:
        value = "" if value is None else str(value)
        d = index[field]
        if value not in d:
            d[value] = len(dicts[field])
            dicts[field].append(value)
        return d[value]

    # Detail panel: a row stores 0 or the JSON text of [schema, value, ...]. A schema is a list of [key, kind] pairs, shared
    # by all rows with the same keys; kind 1 means the value is an index into `dd`, the list of detail texts
    # that occur more than once (for example a method note repeated on 200,000 EXIOBASE rows).
    details = [{k: v for k, v in (r.get("detail") or {}).items()
                if v not in (None, "", "-") and not (isinstance(v, float) and not math.isfinite(v))} for r in rows]
    repeats = Counter(v for d in details for v in d.values() if isinstance(v, str))
    dd: list[str] = []
    dd_index: dict[str, int] = {}
    schemas: list[list] = []
    schema_index: dict[tuple, int] = {}

    def pack(detail: dict):
        if not detail:
            return 0
        keys, vals = [], []
        for k, v in detail.items():
            if isinstance(v, str) and repeats[v] > 1:
                if v not in dd_index:
                    dd_index[v] = len(dd)
                    dd.append(v)
                keys.append((k, 1))
                vals.append(dd_index[v])
            else:
                keys.append((k, 0))
                vals.append(v)
        sk = tuple(keys)
        if sk not in schema_index:
            schema_index[sk] = len(schemas)
            schemas.append([list(p) for p in sk])
        # a JSON text, decoded by the page only when the detail panel opens (much less memory than an array)
        return json.dumps([schema_index[sk], *vals], ensure_ascii=False, separators=(",", ":"))

    data = []
    for r, detail in zip(rows, details):
        data.append([code("src", r["src"]), code("nace", r["nace"]), code("category", r["category"]),
                     code("activity", r["activity"]), code("region", r["region"]), r["year"], code("unit", r["unit"]),
                     float(f"{r['value']:.6g}"), code("scope", r["scope"]), code("method", r["method"]),
                     pack(detail), code("topic", r["topic"]), 0, *_ref_columns(r.get("ref"), code)])
    del details

    # Price-year rows the page makes itself (Open CEDA): which rows it copies, Watershed's tables, and how many rows
    # that gives. Shipping the tables instead of the rows keeps about 25 MB out of the file.
    variants, made_total = {}, 0
    tables = {}
    for module in PARSER_MODULES:
        tables.update(getattr(module, "VARIANT_TABLES", None) or {})
    for src, t in tables.items():
        marked = [i for i, r in enumerate(rows) if r.get("expand") == src and r["year"] == t["base_year"]]
        if not marked:
            continue
        bi = t["years"].index(t["base_year"])
        made = sum(1 for i in marked for k, p in enumerate(t["pi"][rows[i]["sector_code"]]) if k != bi and p > 0)
        ranges, start = [], marked[0]
        for a, b in zip(marked, marked[1:] + [None]):
            if b != a + 1:
                ranges.append([start, a + 1])
                start = b
        act = sorted({(index["activity"][str(rows[i]["activity"])], rows[i]["sector_code"]) for i in marked})
        variants[src] = {**t, "ranges": ranges, "act": [list(p) for p in act], "rows": made}
        counts[src] = counts.get(src, 0) + made
        made_total += made
        print(f"  {src}: the page makes {made:,} price-year rows from {len(marked):,} country factors")

    # NACE tree for the filter: sections -> divisions that have factors.
    used = set(dicts["nace"])
    sections = []
    for sec in sorted(c for c, v in nace.items() if v["level"] == "section"):
        divs = sorted(c for c, v in nace.items() if v["level"] == "division" and v["section"] == sec and c in used)
        if divs:
            sections.append({"code": sec, "title": nace[sec]["title"],
                             "divisions": [{"code": d, "title": nace[d]["title"]} for d in divs]})
    if NOT_MAPPED in used:
        sections.append({"code": NOT_MAPPED, "title": "not mapped to a NACE activity",
                         "divisions": [{"code": NOT_MAPPED, "title": "not mapped (territorial statistics, generic ratios…)"}]})

    sources = []
    known = {e["id"] for e in catalog}
    for e in catalog:
        m = manifest.get(e["id"])
        sources.append({"id": e["id"], "name": e.get("name"), "publisher": e.get("publisher"), "region": e.get("region"),
                        "coverage": e.get("coverage"), "year": e.get("year"), "license": e.get("license"),
                        "format": e.get("format"), "group": e.get("group"),
                        "link": e.get("landing_url") or e.get("url"), "url": e.get("url"),
                        "file": m["file"] if m else None, "size": m["size_bytes"] if m else None,
                        "downloaded": bool(m), "factors": counts.get(e["id"], 0), "located": located.get(e["id"], 0),
                        "status": "parsed" if counts.get(e["id"]) else ("downloaded" if m else
                                  ("opt-in" if e.get("access") == "direct" else "manual"))})
    unknown = sorted(set(counts) - known)
    if unknown:
        errors["catalog"] = f"factors from sources not in catalog.json: {unknown}"

    payload = {"dicts": dicts, "rows": data, "ds": schemas, "dd": dd, "sources": sources, "nace": sections,
               "topics": TOPICS, "variants": variants, "errors": errors}
    add_nace_versions(payload)
    write_page(payload, f"{len(rows) + made_total:,} factors from {len(counts)} sources ({len(rows):,} in the file, "
                        f"{made_total:,} price-year rows made by the page)")
    if errors:
        print("Problems:", json.dumps(errors, indent=1))


def _ref_columns(ref, code) -> list:
    """Payload columns 13-15: the file (index into dicts["file"]), the sheet or table (dicts["table"]) and the row."""
    if not ref or not ref[0]:
        return [code("file", ""), code("table", ""), 0]
    file, table, row = ref
    return [code("file", file), code("table", table or ""), int(row) if row else 0]


def _tree(nodes: list[tuple[str, str, str, str | None]], used: set[str]) -> list[dict]:
    """Sections -> the divisions that have factors, from (code, level, title, parent) nodes; "not mapped" last."""
    divisions: dict[str, list[dict]] = defaultdict(list)
    for code, lvl, title, parent in nodes:
        if lvl == "division" and code in used:
            divisions[parent].append({"code": code, "title": title})
    sections = [{"code": code, "title": title, "divisions": sorted(divisions[code], key=lambda x: x["code"])}
                for code, lvl, title, _ in nodes if lvl == "section" and divisions.get(code)]
    if NOT_MAPPED in used:
        sections.append({"code": NOT_MAPPED, "title": "not mapped to a NACE activity",
                         "divisions": [{"code": NOT_MAPPED, "title": "not mapped (territorial statistics, generic ratios…)"}]})
    return sections


def add_nace_versions(payload: dict) -> None:
    """Official NACE Rev. 2 and Rev. 2.1 trees, and each row's Rev. 2.1 division (DECISIONS.md D-006).

    The mapping rules give each row a division from the project's code list. At division level these are NACE
    Rev. 2 codes (division 45 included), so they are shown under the official Rev. 2 structure, and Eurostat's
    correspondence table turns them into Rev. 2.1 divisions. Adds dicts["nace21"], column 12 of every row (an index
    into it), payload["nace21"] (the Rev. 2.1 tree) and payload["nace21_map"] (every Rev. 2.1 division that each
    Rev. 2 division sends classes to). Without the Eurostat files the page keeps the code list's tree only.
    """
    try:
        import nace_rev2_1

        n21 = nace_rev2_1.load(NACE21_DIR)
        rev2 = nace_rev2_1.load_rev2(NACE21_DIR)
    except (ImportError, FileNotFoundError, ValueError) as exc:
        print(f"  NACE Rev. 2.1 not added: {exc}")
        return
    d, rows = payload["dicts"], payload["rows"]
    assign = nace_rev2_1.assigner(n21)
    try:
        import nace_classes

        linker = nace_classes.ClassLinker(RAW)
    except (ImportError, FileNotFoundError) as exc:
        print(f"  divisions not checked against the sources' own codes: {exc}")
        linker = None
    codes: list[str] = []
    index: dict[str, int] = {}
    cache: dict[tuple[int, int, int, int, int], tuple[int, int, int]] = {}
    moved = corrected = 0

    def index_in(values: list[str], value: str) -> int:
        if value not in values:
            values.append(value)
        return values.index(value)

    for r in rows:
        key = (r[0], r[1], r[2], r[3], r[11])  # source, NACE Rev. 2, category, activity, topic
        if key not in cache:
            code2, topic = d["nace"][r[1]], d["topic"][r[11]]
            code = NOT_MAPPED if code2 == NOT_MAPPED else (assign(code2, d["category"][r[2]], d["activity"][r[3]])
                                                           or NOT_MAPPED)
            # The source's own sector code or category tree beats the division found by words (DECISIONS.md D-014).
            new = linker and linker.division(d["src"][r[0]], d["category"][r[2]], d["activity"][r[3]],
                                             None if code == NOT_MAPPED else code)
            if new:
                if topic == topic_for_division(code2):  # a topic that only follows from the division moves with it
                    topic = topic_for_division(new[1])
                code, code2 = new
            k = index.get(code)
            if k is None:
                k = index[code] = len(codes)
                codes.append(code)
            cache[key] = (index_in(d["nace"], code2), k, index_in(d["topic"], topic))
        r_nace, k, r_topic = cache[key]
        corrected += r_nace != r[1]
        r[1], r[11] = r_nace, r_topic
        if len(r) > 12:
            r[12] = k
        else:
            r.append(k)
        moved += codes[k] != d["nace"][r[1]]
    d["nace21"] = codes
    payload["nace"] = _tree(rev2, set(d["nace"]))
    payload["nace21"] = _tree(n21["nodes"], set(codes))
    payload["nace21_map"] = {rev2_code: [t for t, _, _ in targets] for rev2_code, targets in n21["map"].items()}
    print(f"  NACE: {sum(len(s['divisions']) for s in payload['nace'])} Rev. 2 and "
          f"{sum(len(s['divisions']) for s in payload['nace21'])} Rev. 2.1 tree entries; {moved:,} rows change "
          f"division code between the versions; {corrected:,} rows moved to the division of their source's own code")


def write_page(payload: dict, summary: str) -> None:
    blob = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode()
    packed = base64.b64encode(gzip.compress(blob, compresslevel=9, mtime=0)).decode("ascii")
    html = TEMPLATE.read_text().replace("/*__DATA_GZ__*/", packed)
    PAGE.write_text(html)
    print(f"Wrote {PAGE.relative_to(ROOT)}: {summary}, {PAGE.stat().st_size / 1e6:.1f} MB "
          f"(data {len(blob) / 1e6:.0f} MB before compression)")


def reuse_data() -> None:
    """Re-embed the data already in the page into the current template, without parsing the sources again."""
    m = re.search(r'const DATA_GZ = "([A-Za-z0-9+/=]+)";', PAGE.read_text())
    if not m:
        raise SystemExit(f"{PAGE} has no embedded data: run a full build")
    payload = json.loads(gzip.decompress(base64.b64decode(m.group(1))))
    del m
    d = payload["dicts"]
    if "file" not in d:  # a page built before rows knew their place: no file, table or row
        d["file"], d["table"] = [""], [""]
    for r in payload["rows"]:
        if len(r) < 16:
            r.extend([0] * (16 - len(r)))
    add_nace_versions(payload)
    n, made = len(payload["rows"]), sum(v.get("rows", 0) for v in (payload.get("variants") or {}).values())
    write_page(payload, f"{n + made:,} factors ({n:,} in the file, {made:,} price-year rows made by the page; "
                        "data reused from the previous page)")


def refresh_downstream() -> None:
    """Rebuild what is made from the page: the calculator's factor library, its residual mix table, the CSV files
    by type and the check of the cited source rows.

    The project owner asked for these to follow every update of the explorer data (DECISIONS.md D-005, D-008,
    D-010).
    The library and the CSV files are made in the project environment, which has the calculator package, so this
    process hands over to `uv run` (and frees its own memory first by replacing itself).
    """
    env = {k: v for k, v in os.environ.items() if k not in ("VIRTUAL_ENV", "PYTHONPATH", "PYTHONHOME")}
    cmd = ("uv run python scripts/build_factor_library.py && uv run python scripts/build_residual_mix_defaults.py && "
           "uv run python scripts/export_factor_csvs.py && "
           "uv run --no-project --with openpyxl --with pyarrow --with python-calamine "
           "python scripts/check_factor_rows.py")
    print("Updating the factor library, the residual mix table, the CSV files and the row check "
          "(build_factor_library.py, build_residual_mix_defaults.py, export_factor_csvs.py, check_factor_rows.py) ...",
          flush=True)
    os.chdir(ROOT)
    os.execvpe("bash", ["bash", "-c", cmd], env)


if __name__ == "__main__":
    import argparse

    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--reuse-data", action="store_true",
                    help="re-embed the page's data into the current template without parsing the sources")
    ap.add_argument("--no-downstream", action="store_true",
                    help="do not rebuild the factor library and the CSV files afterwards")
    args = ap.parse_args()
    if args.reuse_data:
        reuse_data()
    else:
        main()
    if not args.no_downstream:
        refresh_downstream()
