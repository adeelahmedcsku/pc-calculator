"""Units of factor-library factors.

Publishers label their units in many ways ("kWh (GCV)", "tonne.km", "keuro (2019) HT", "2022 USD, purchaser
price", "36 kg"). :func:`parse_unit` reads such a label into a base unit the converter understands, a scale
(per 36 kg, per 1,000 JPY) and the words around it (calorific basis, price type, "this stage only"), and
:func:`to_factor_units` converts an activity quantity into the factor's unit, or says why it cannot.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from ..units.converter import converter

# ISO 4217 codes the labels use, with the words some publishers write instead.
_CURRENCY_WORDS = {
    "usd": "USD", "$": "USD", "us dollar": "USD", "eur": "EUR", "euro": "EUR", "euros": "EUR", "keuro": "EUR",
    "meur": "EUR", "gbp": "GBP", "cad": "CAD", "jpy": "JPY", "chf": "CHF", "aud": "AUD", "nzd": "NZD",
    "sek": "SEK", "nok": "NOK", "dkk": "DKK", "cny": "CNY",
}
_CURRENCY_SCALE = {"keuro": 1000.0, "meur": 1_000_000.0}

# Physical units: label word -> (pint expression, family). A family that is not None must match on both sides:
# passenger-km only converts to passenger-km or passenger-miles, never to tonne-km or plain km.
_PHYSICAL: dict[str, tuple[str, str | None]] = {
    "g": ("g", None), "kg": ("kg", None), "kgs": ("kg", None), "kilogram": ("kg", None),
    "t": ("metric_ton", None), "ton": ("metric_ton", None), "tons": ("metric_ton", None),
    "tonne": ("metric_ton", None), "tonnes": ("metric_ton", None), "metric_ton": ("metric_ton", None),
    "short ton": ("short_ton", None), "short_ton": ("short_ton", None), "lb": ("lb", None),
    "kwh": ("kWh", None), "mwh": ("MWh", None), "gwh": ("GWh", None), "twh": ("TWh", None), "wh": ("Wh", None),
    "kwhpci": ("kWh", None), "mj": ("MJ", None), "gj": ("GJ", None), "tj": ("TJ", None), "pj": ("PJ", None),
    "toe": ("toe", None), "tep": ("toe", None), "mmbtu": ("MMBtu", None), "btu": ("BTU", None),
    "therm": ("therm", None), "therms": ("therm", None),
    "l": ("liter", None), "liter": ("liter", None), "liters": ("liter", None), "litre": ("liter", None),
    "litres": ("liter", None), "ml": ("milliliter", None), "kl": ("kiloliter", None),
    "million litres": ("megaliter", None), "m3": ("m**3", None), "m³": ("m**3", None), "nm3": ("m**3", None),
    "nm³": ("m**3", None), "cubic metres": ("m**3", None), "cubic meters": ("m**3", None),
    "scf": ("ft**3", None), "ft3": ("ft**3", None), "mcf": ("MCF", None), "ccf": ("CCF", None),
    "gallon": ("gallon", None), "gallons": ("gallon", None), "us gallon": ("gallon", None),
    "km": ("km", None), "m": ("m", None), "mile": ("mile", None), "miles": ("mile", None),
    "m2": ("m**2", None), "m²": ("m**2", None), "qm": ("m**2", None), "sqm": ("m**2", None),
    "sqft": ("ft**2", None), "ha": ("hectare", None), "hectare": ("hectare", None),
    "hour": ("hour", None), "hours": ("hour", None), "h": ("hour", None),
    "passenger.km": ("km", "passenger"), "passenger-km": ("km", "passenger"), "passenger_km": ("km", "passenger"),
    "pkm": ("km", "passenger"), "passager.km": ("km", "passenger"), "reizigerskilometer": ("km", "passenger"),
    "passenger-mile": ("mile", "passenger"), "passenger_mile": ("mile", "passenger"), "pmile": ("mile", "passenger"),
    "tonne.km": ("metric_ton*km", None), "tonne-km": ("metric_ton*km", None), "tonne_km": ("metric_ton*km", None),
    "t.km": ("metric_ton*km", None), "tkm": ("metric_ton*km", None), "ton.km": ("metric_ton*km", None),
    "tonkilometer": ("metric_ton*km", None), "short ton-mile": ("short_ton*mile", None),
    "vehicle.km": ("km", "vehicle"), "vehicle-km": ("km", "vehicle"), "vkm": ("km", "vehicle"),
    "voertuigkilometer": ("km", "vehicle"), "vehicle-mile": ("mile", "vehicle"),
}
# Words after the unit that do not change the quantity but must be checked by the user.
_BASIS_WORDS = re.compile(r"\b(gcv|ncv|lhv|hhv|pci|pcs|icv|scv|ivc|gross cv|net cv|net calorific|gross calorific)\b", re.I)

try:  # tonne of oil equivalent (IEA), used by French and EU sources ("toe", "tep")
    converter.ureg.define("toe = 41.868 * GJ")
except Exception:  # already defined (module reloaded)
    pass


class UnitMismatch(ValueError):
    """The activity's unit cannot be turned into the factor's unit."""


@dataclass(frozen=True)
class FactorUnit:
    label: str
    kind: str  # "currency", "physical" or "other"
    base: str = ""  # ISO code for currencies, pint expression for physical units
    family: str | None = None  # "passenger" or "vehicle" for per-passenger and per-vehicle distances
    scale: float = 1.0  # the factor is per `scale` base units ("36 kg", "1,000 JPY", "keuro")
    note: str = ""  # words around the unit: calorific basis, price type, "this stage only", ...
    price_year: int | None = None  # for currency units that name one ("2022 USD")

    @property
    def basis_words(self) -> str:
        m = _BASIS_WORDS.search(self.label)
        return m.group(0).upper() if m else ""


def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", text.strip().lower())


def parse_unit(label: str) -> FactorUnit:
    """Read a unit label. Unknown labels come back as kind "other" (only an identical label matches)."""
    raw = (label or "").strip()
    text = _norm(raw)
    if not text:
        return FactorUnit(raw, "other")

    # Currencies: "USD (purchaser price)", "2022 USD, purchaser price", "1,000 JPY (producer price, 2005)",
    # "keuro (2019) HT", "EUR gross value added", "GBP (excluding VAT, current prices)", "euro spent".
    m = re.match(r"^(?:(?P<year>(?:19|20)\d\d) )?(?:(?P<num>[\d,.]+) )?(?P<cur>usd|eur|euro|euros|keuro|meur|gbp|cad|"
                 r"jpy|chf|aud|nzd|sek|nok|dkk|cny|\$)\b(?P<rest>.*)$", text)
    if m:
        cur = m["cur"]
        scale = _CURRENCY_SCALE.get(cur, 1.0)
        if m["num"]:
            scale *= float(m["num"].replace(",", ""))
        year = int(m["year"]) if m["year"] else None
        ym = re.search(r"\b((?:19|20)\d\d)\b", m["rest"])
        if year is None and ym:
            year = int(ym.group(1))
        return FactorUnit(raw, "currency", _CURRENCY_WORDS[cur], None, scale, m["rest"].strip(" ,()"), year)

    # Physical units with an optional leading amount ("36 kg", "1000 m") and trailing words in brackets.
    m = re.match(r"^(?P<num>\d+(?:[.,]\d+)?(?:e-?\d+)?)\s+(?P<rest>.+)$", text)
    scale, rest = (float(m["num"].replace(",", ".")), m["rest"]) if m else (1.0, text)
    core = re.sub(r"\s*\(.*\)\s*", " ", rest).strip()
    note = " ".join(re.findall(r"\(([^)]*)\)", rest))
    for words in (core, core.split(" ")[0], " ".join(core.split(" ")[:2])):
        if words in _PHYSICAL:
            base, family = _PHYSICAL[words]
            extra = core[len(words):].strip()
            return FactorUnit(raw, "physical", base, family, scale, " ".join(x for x in (extra, note) if x))
    return FactorUnit(raw, "other", text, None, scale, "")


def to_factor_units(quantity: float, unit: str, factor_unit: FactorUnit) -> tuple[float, list[str]]:
    """Express ``quantity`` (in ``unit``) in the factor's unit. Returns the amount and notes for the result.

    Currencies are never converted here: an amount in another currency raises UnitMismatch (the calculator
    converts Open CEDA amounts with Watershed's own exchange rates before calling this).
    """
    notes: list[str] = []
    if _norm(unit) == _norm(factor_unit.label):
        return quantity, notes
    au = parse_unit(unit)
    fu = factor_unit
    if fu.kind == "currency":
        if au.kind != "currency":
            raise UnitMismatch(f"the factor is per {fu.label!r}: give the amount spent in {fu.base}")
        if au.base != fu.base:
            raise UnitMismatch(f"the factor is per {fu.base} ({fu.label!r}) and the amount is in {au.base}")
        return quantity * au.scale / fu.scale, notes
    if fu.kind == "physical":
        if au.kind != "physical":
            raise UnitMismatch(f"cannot convert {unit!r} into the factor's unit {fu.label!r}")
        if au.family != fu.family:
            want = {"passenger": "passenger-km or passenger-miles", "vehicle": "vehicle-km or vehicle-miles"}
            raise UnitMismatch(f"the factor is per {fu.label!r}: give the quantity in "
                               f"{want.get(fu.family or '', 'a plain unit') if fu.family else 'a plain unit'}")
        try:
            amount = converter.convert(quantity * au.scale, au.base, fu.base) / fu.scale
        except Exception as exc:
            raise UnitMismatch(f"cannot convert {unit!r} into {fu.label!r}: {exc}") from None
        if fu.basis_words and fu.basis_words != au.basis_words:
            notes.append(f"The factor is per {fu.label}: the quantity must be on the same calorific basis "
                         f"({fu.basis_words}).")
        if fu.note and "stage only" in fu.note:
            notes.append("The factor covers one life-cycle stage only.")
        return amount, notes
    raise UnitMismatch(f"the factor is per {fu.label!r}: give the quantity in exactly that unit")
