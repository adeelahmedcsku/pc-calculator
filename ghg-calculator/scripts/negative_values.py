"""Explain every negative emission factor in the explorer.

A negative factor is either real or a calculation error, and the two need different handling:

* Real ones are removals (carbon taken up by forests, soils, wood products or concrete) or credits (emissions
  avoided elsewhere: EN 15804 module D, recycling credits in EPA WARM, avoided methane in fuel-standard pathways,
  by-product credits in consequential food LCAs). The GHG Protocol reports removals separately from emissions and
  leaves avoided emissions out of an inventory; neither may be subtracted from a company's emissions. These rows get
  a "Negative value" note (why) and a "Reporting" note (how to use it).
* Errors come from dividing by a negative number (an industry's value added, a utility's net generation) or from
  a negative entry in the source's own accounts. These rows get a "Use with care" note that says why and what
  to use instead.

label(row) is called by build_factor_explorer.py for every parsed row and returns the rule it applied (None when the
row needs no note), so the build can report the counts. Any negative value no rule explains gets a "Use with care"
note, so a new source cannot slip negative values in without one. One rule covers positive values: a Cullen et al.
chemical total that silently nets a negative feedstock term of 5% or more of the total is marked too. See
DECISIONS.md, D-004.
"""

from __future__ import annotations

import re

ROUNDING_LIMIT = 1e-9  # |value| below this is arithmetic noise in the source (e.g. -5.55e-17), not a negative value

# How to use a real negative value. Each text is shared by many rows, so the page stores it once.
REPORT_REMOVAL = ("Report removals separately from emissions and never subtract them from your total (GHG Protocol). "
                  "Claiming a removal also needs evidence that the carbon stays stored.")
REPORT_CREDIT = ("Avoided emissions are not part of a GHG inventory: report them separately, if at all, and never "
                 "subtract them from your emissions (GHG Protocol).")
REPORT_MODULE_D = ("EN 15804 reports module D separately from the life cycle (modules A to C). Do not add it to a "
                   "product's footprint or subtract it from a company's emissions.")
REPORT_BIOGENIC = ("The stored carbon goes back to the air at end of life (modules C3 and C4), so this value only "
                   "balances out when those modules are counted too; on its own it understates emissions. A company "
                   "inventory reports biogenic removals separately from emissions.")
REPORT_UPTAKE = ("Counts in a whole-building life-cycle assessment (EN 15978). In a company inventory it is a removal: "
                 "report it separately, never subtract it from emissions.")
REPORT_FEEDSTOCK = ("Cradle to gate only: the stored carbon goes back to the air when the product is burned or breaks "
                    "down, so on its own this value understates emissions. A company inventory reports biogenic "
                    "removals separately from emissions.")
REPORT_STAGE = "A single stage is not a factor on its own: use the product total."
REPORT_WARM = ("Avoided emissions are not part of a GHG inventory. For Scope 3 categories 5 and 12, use the EPA GHG "
               "Emission Factors Hub waste factors, which leave these credits out.")
REPORT_FUEL = ("These carbon intensities exist for trading credits under the fuel standard. A company inventory leaves "
               "the avoided-emissions credit out: use combustion factors for the fuel and report its biogenic CO2 "
               "separately.")

WHY_ROUNDING = "Zero in effect: a rounding remainder in the source's own arithmetic, not a real negative value."
WHY_MODULE_D = ("Module D: the benefit of reusing, recovering or recycling the product after its end of life, outside "
                "the system boundary (EN 15804).")
WHY_BIOGENIC = ("Carbon taken up by the plants the product is made from and stored in it (biogenic carbon, the EN 15804 "
                "'-1/+1' rule) is larger than the emissions of making it.")
WHY_UPTAKE = ("CO2 taken up during use or at end of life, for example by cement-based products as they carbonate; "
              "some EPDs also book credits in this module.")
WHY_EPD_UNEXPLAINED = ("The dataset declares a negative value for this module and the reason is not visible here "
                       "(it is not biogenic carbon). Check the EPD before using it.")
WHY_BOTTOM_ASH = ("Slag gravel is bottom ash from waste incineration. It takes up CO2 from the air (carbonation) while "
                  "it is stored for about three months to stabilise. The one EPD behind this value (Afatek, EPD Danmark "
                  "MD-21032) counts 10 kg CO2 per tonne of that uptake in production and gives the incineration "
                  "plant's emissions to its electricity and heat. The Danish generic value is that EPD's figure "
                  "x 0.9.")
CARE_EPD_USE_STAGE = ("Not a real value: maintenance, repair, replacement or refurbishment (modules B2 to B5) adds "
                      "parts and work, so it cannot lower emissions. The module holds a credit that EN 15804 reports "
                      "only in module D, or a sign error. Do not use it; take this module from a comparable product, "
                      "or leave it out and say so.")
WHY_BIOCHAR = ("The dataset includes a credit for the heat recovered while the biochar is made, which replaces "
               "fossil heat.")
WHY_CONCITO = ("CONCITO's consequential method credits by-products with the production they replace (system "
               "expansion), so one stage can be negative.")
WHY_WRAP_LUC = ("Negative land-use change: carbon builds up on the land where the crop grows (typically trees in "
                "orchards and plantations) and is counted as a removal in this stage.")
WHY_WRAP_TOTAL = ("The source's farm-stage figure is negative: it counts carbon stored in trees or soil as a removal "
                  "larger than the farm's emissions.")
WHY_FOREST = "Carbon taken up each year by growing forest (sequestration per hectare)."
WHY_NGA_FOREST = "Carbon taken up by regenerating native forest (removals, NGA Table 34)."
WHY_ADEME_AVOIDED = ("The emissions avoided by recycling or energy recovery, which ADEME publishes as a separate line "
                     "from the treatment's own emissions.")
WHY_ADEME_GRASS = ("Carbon stored in the soil of permanent grassland, which AGRIBALYSE credits to grass and hay from "
                   "meadows; it is larger than the emissions of producing them.")
WHY_WARM = ("WARM factors are net life-cycle values: they subtract credits for avoided virgin production, recovered "
            "energy and carbon kept in landfills or soil, which here are larger than the emissions.")
WHY_CULLEN_BIO = ("The negative feedstock term is the CO2 taken up by the plants the chemical is made from; it goes "
                  "back to the air when the product is burned or breaks down.")
CULLEN_UNTRACEABLE = ("Cullen et al. (2024) take feedstock factors from ecoinvent 3.8 and do not explain negative "
                      "ones, and the process recipes are licensed (IHS), so the input behind it cannot be traced.")
CARE_CULLEN = ("Not a removal: this chemical is not made from plants, yet its feedstock term is negative ({feed} kg "
               "CO2e/kg). " + CULLEN_UNTRACEABLE + " Do not use this value; take another route or source.")
CARE_CULLEN_NETTED = ("This total includes a negative feedstock term of {feed} kg CO2e/kg, though this chemical is "
                      "not made from plants. " + CULLEN_UNTRACEABLE + " Without that term the total would be at least "
                      "{gross} kg CO2e/kg instead of {total}; prefer another route or source.")
NETTED_SHARE = 0.05  # flag a netted negative term from 5% of the total, a common materiality threshold

CARE_EUROSTAT = ("Not a real intensity: this industry's gross value added was negative in this country and year (its "
                 "costs were larger than its output), so emissions divided by value added come out negative and mean "
                 "nothing. Do not use it; take another year or country.")
CARE_EGRID = ("Not a real rate: this balancing authority's net generation was negative that year (its plants used more "
              "electricity than they produced) while its emissions were positive, so emissions per kWh come out "
              "negative. Do not use it; take the eGRID subregion or state rate.")
CARE_EXIOBASE = ("Not a real factor: EXIOBASE's own environmental account gives this sector negative direct "
                 "emissions{detail}, which is a data error in the source, not a removal. Do not use it; take another "
                 "year, a neighbouring region or an activity-based factor.")
CARE_UNKNOWN = ("Negative value that the source does not explain. Check the source before using it; removals and "
                "credits are reported separately from emissions, never subtracted.")

BIO_MATERIAL = re.compile(
    r"træ|holz|wood|timber|kork|cork|strå|stroh|straw|ålegræs|seegras|græs|\bgras\b|hamp|hanf|hemp|bomuld|baumwolle"
    r"|cotton|papir|papier|paper|cellulose|zellulose|spånplade|spanplatte|\bosb|\bhpl|\bmdf|\bhdf|parket|parkett|finer"
    r"|limtræ|\bclt\b|kerto|\blvl\b|bambus|bamboo|flachs|jute|linoleum", re.I)
BIO_CHEMICAL = re.compile(r"ethanol|biodiesel|bagasse|biomass|lignocellulos|corn stover|\bbio", re.I)
BOTTOM_ASH = re.compile(r"slaggegrus|bottom ash|bundaske|rostasche", re.I)
EN15804_SOURCES = {"oekobaudat", "dk_br18_table7_2025", "co2data_fi_infra"}
FOREST_SOURCES = re.compile(r"^nz_mfe_ef_")


def _num(x) -> float | None:
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def _real(d: dict, why: str | None, report: str) -> None:
    old = str(d.get("Negative value") or "")  # a parser may already explain it (LCFS and Oregon pathways do)
    if old:
        d["Negative value"] = old[:1].upper() + old[1:]
    elif why:
        d["Negative value"] = why
    d["Reporting"] = report


def _with_total(why: str, d: dict) -> str:
    """Say whether the product total is positive too, when the source gives one."""
    total = next((_num(v) for k, v in d.items() if k.startswith("Product total")), None)
    if total is None:
        return why
    return f"{why} The product total is {'positive' if total > 0 else 'negative as well'}."


def _care(d: dict, text: str) -> None:
    old = d.get("Use with care")
    d["Use with care"] = f"{old} {text}" if old else text


def _en15804(r: dict, d: dict) -> str:
    module = str(d.get("Module") or "")
    code = module.split()[0] if module else ""
    if code == "D":
        _real(d, WHY_MODULE_D, REPORT_MODULE_D)
        return "module D"
    bio, fossil = _num(d.get("GWP biogenic")), _num(d.get("GWP fossil"))
    names = f"{r.get('activity', '')} {d.get('Danish name', '')}"
    biogenic = (bio is not None and bio < 0 and bio <= (fossil or 0)) or (
        bio is None and code.startswith("A") and BIO_MATERIAL.search(names))
    if biogenic:
        _real(d, WHY_BIOGENIC, REPORT_BIOGENIC)
        return "biogenic carbon stored in the product"
    if r["src"] == "co2data_fi_infra" and re.search(r"biochar", names, re.I) and re.search(r"heat", names, re.I):
        _real(d, WHY_BIOCHAR, REPORT_CREDIT)
        return "credit for recovered heat"
    if code.startswith("A") and BOTTOM_ASH.search(names):
        _real(d, WHY_BOTTOM_ASH, REPORT_UPTAKE)
        return "CO2 uptake by bottom ash as it stabilises"
    if code in ("B1", "C3", "C4"):
        _real(d, WHY_UPTAKE, REPORT_UPTAKE)
        return "CO2 uptake in use or at end of life"
    if code in ("B2", "B3", "B4", "B5"):
        _care(d, CARE_EPD_USE_STAGE)
        return "use with care: negative repair or maintenance module"
    _care(d, WHY_EPD_UNEXPLAINED)
    return "use with care: EPD value not explained"


def _cullen_feedstock(r: dict, d: dict) -> float | None:
    """The negative feedstock term of a Cullen row that is not made from plants, else None."""
    feed = _num(d.get("Feedstock (kg CO2e/kg)"))
    if feed is None or feed >= 0 or BIO_CHEMICAL.search(f"{r.get('category', '')} {r.get('activity', '')}"):
        return None
    return feed


def _netted(r: dict) -> str | None:
    """Positive values: mark a Cullen total that nets an unexplained negative feedstock term (D-004: never net silently)."""
    if r["src"] != "cullen_chemicals_process_efs":
        return None
    v, d = r["value"], dict(r.get("detail") or {})
    feed = _cullen_feedstock(r, d)
    if feed is None or v <= 0 or -feed < NETTED_SHARE * v:
        return None
    _care(d, CARE_CULLEN_NETTED.format(feed=f"{feed:.3g}", gross=f"{v - feed:.3g}", total=f"{v:.3g}"))
    r["detail"] = d
    return "use with care: positive total nets a negative feedstock term"


def label(r: dict) -> str | None:
    """Add a note to a row with a negative value, or to a positive one that nets an unexplained negative term.

    Returns the rule applied, or None when the row needs no note.
    """
    v = r.get("value")
    if not isinstance(v, (int, float)):
        return None
    if v >= 0:
        return _netted(r)
    d = dict(r.get("detail") or {})
    r["detail"] = d
    src = r["src"]
    text = f"{r.get('category', '')} {r.get('activity', '')}"

    if abs(v) < ROUNDING_LIMIT:
        d["Negative value"] = WHY_ROUNDING
        return "rounding noise"

    # Calculation errors: the value has no meaning.
    if src == "eurostat_env_ac_aeint_r2":
        _care(d, CARE_EUROSTAT)
        return "use with care: negative value added"
    if src.startswith("us_epa_egrid"):
        _care(d, CARE_EGRID)
        return "use with care: negative net generation"
    if src.startswith("exiobase_"):
        direct = _num(d.get("Direct emissions of the producer (kg CO2e/EUR)"))
        gases = [k.split(",")[0] for k, x in d.items() if ", supply chain" in k and (_num(x) or 0) < 0]
        detail = ""
        if direct is not None and direct < 0:
            detail = f" ({direct:.3g} kg CO2e per EUR" + (f", from negative {' and '.join(gases)})" if gases else ")")
        _care(d, CARE_EXIOBASE.format(detail=detail))
        return "use with care: negative entry in EXIOBASE's account"

    # Removals and credits.
    if src in EN15804_SOURCES or (d.get("Module") and re.match(r"^(A\d|B\d|C\d|D)\b", str(d["Module"]))):
        return _en15804(r, d)
    if src == "concito_big_climate_database" and d.get("Life-cycle stage"):
        _real(d, _with_total(WHY_CONCITO, d), REPORT_STAGE)
        return "by-product credit in one stage"
    if src.startswith("wrap_emission_factor_database"):
        stage = str(d.get("Life-cycle stage") or "").lower()
        if "land use" in stage:
            _real(d, _with_total(WHY_WRAP_LUC, d), REPORT_STAGE)
            return "land-use removal in one stage"
        if not stage:
            _real(d, WHY_WRAP_TOTAL, REPORT_REMOVAL)
            return "tree or soil carbon removal"
    if src.startswith("us_epa_warm"):
        _real(d, WHY_WARM, REPORT_WARM)
        return "avoided emissions (WARM)"
    if src in ("us_carb_lcfs_certified_pathways", "us_or_deq_cfp_carbon_intensities"):
        _real(d, "The pathway is credited with avoided emissions, for example methane from manure that would "
                 "otherwise escape.", REPORT_FUEL)
        return "fuel-standard credit"
    if src.startswith("au_dcceew_nga") and re.search(r"removal|regeneration|sequestration", text, re.I):
        _real(d, WHY_NGA_FOREST, REPORT_REMOVAL)
        return "forest removal"
    if FOREST_SOURCES.search(src) and re.search(r"forest|land use|lulucf", text, re.I):
        _real(d, WHY_FOREST, REPORT_REMOVAL)
        return "forest removal"
    if src == "fr_ademe_base_carbone":
        if re.search(r"^UTCF|forêt|forest", r.get("category", ""), re.I):
            _real(d, WHY_FOREST, REPORT_REMOVAL)
            return "forest removal"
        if re.search(r"avoided|évité", text, re.I):
            _real(d, WHY_ADEME_AVOIDED, REPORT_CREDIT)
            return "avoided emissions (waste)"
        if re.search(r"grass|hay|meadow|pasture|prairie|herbe|foin", text, re.I):
            _real(d, WHY_ADEME_GRASS, REPORT_REMOVAL)
            return "grassland soil carbon"
    if src == "cullen_chemicals_process_efs":
        if BIO_CHEMICAL.search(text):
            _real(d, WHY_CULLEN_BIO, REPORT_FEEDSTOCK)
            return "biogenic carbon in the feedstock"
        feed = _cullen_feedstock(r, d)
        _care(d, CARE_CULLEN.format(feed=f"{feed:.3g}") if feed is not None else CARE_UNKNOWN)
        return "use with care: negative feedstock term not explained"

    _care(d, CARE_UNKNOWN)
    return "use with care: not explained by the source"
