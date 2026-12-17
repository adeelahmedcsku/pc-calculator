"""Mark positive emission factors that are orders of magnitude off where they should be.

Three checks, each set so that it only flags values that cannot be right (DECISIONS.md D-007):

* Electricity above 3 kg CO2e per kWh. Even lignite plants emit only about 1.2, so a higher plant or grid rate
  comes from a tiny or incomplete generation figure (a plant that hardly ran that year, a wind or solar farm in
  its first months) or a unit error.
* Repair or maintenance (EN 15804 modules B2 to B5) more than 100 times the same product's own production
  footprint (A1-A3). Repairing a product cannot cost that much more than making it, so one of the two values is
  wrong. This catches EPD datasets such as a luminaire whose repair module is 3.7 million kg CO2e.
* A value more than 100 times the median of the same factor in the same source's other years and regions (at
  least 5 values, one per year and region). This finds the small-denominator artefacts of input-output tables and
  intensity statistics: a sector or crop with almost no output in one country and year.

Several parsers already mark the outliers of their own source (EXIOBASE sectors with a tiny output, FAOSTAT
intensities over 10 times the commodity's median, eGRID plants above 3 kg CO2e per kWh, SmartWay carriers, and
others). These checks are the safety net for every source: a row that already has a "use with care" note keeps
it and gets no second one. Some parsers write their note under "Data quality"; move_parser_notes() moves it to
"Use with care", the key the factor library and the calculator read.

A check against everything in the same category was tried and dropped: categories mix very different items
(sand and rhodium, a phone and a wind turbine, inert waste and wood in landfill), so it flagged real values. Two
things stay out of reach: a factor that is wrong in every year of its source, and a value that is too low.

mark(rows) adds a "Use with care" note to each outlier not marked yet and returns the counts by (source, rule).
"""

from __future__ import annotations

import math
import re
import statistics
from collections import Counter, defaultdict

POWER_CEILING = 3.0  # kg CO2e per kWh of electricity; even lignite plants emit only about 1.2
MODULE_RATIO = 100  # repair or maintenance against the product's own A1-A3
SERIES_RATIO = 100  # a value against the median of the same factor in other years and regions
SERIES_MIN = 5  # values a series needs before its median means anything
NOISE = 1e-6  # values below this are zero in effect, whatever their ratio

CARE_POWER = ("Not a real rate: {value} kg CO2e per kWh is more than any power plant emits per kWh it delivers "
              "(lignite plants reach about 1.2). The generation figure behind it must be tiny or incomplete, or the "
              "unit is wrong. Do not use it; take the grid, subregion or state rate.")
CARE_MODULE = ("Repair or maintenance (module {module}) is {ratio} times the product's own production footprint "
               "here (A1-A3: {a13}), which cannot be right: one of the two values is wrong. Check the EPD before "
               "using either.")
CARE_SERIES = ("{ratio} times the median of the same factor in this source's other years and regions ({median}, "
               "from {n} values). A jump this large usually means a tiny denominator, such as a sector or crop with "
               "almost no output in that country and year, or a data error. Check it before use; another year or "
               "region is usually safer.")

RULE_POWER = "use with care: electricity above 3 kg CO2e per kWh"
RULE_MODULE = "use with care: repair or maintenance over 100 times the product's A1-A3"
RULE_SERIES = "use with care: over 100 times the same factor in other years and regions"

_YEAR = re.compile(r"_?(?:19|20)\d\d(?:_(?:19|20)?\d\d)?")  # editions of a source: uk_desnz_ghg_cf_2024_flat
_POWER_TEXT = re.compile(r"electric|grid|power|generat", re.I)
_POWER_UNITS = {"kwh", "kwh (electricity)"}
_USE_STAGE = {"B2", "B3", "B4", "B5"}
_ALREADY = re.compile(r"\s*use with care", re.I)  # the older parsers put their note under "Data quality"
_PREFIX = re.compile(r"\s*use with care\s*[:,-]?\s*", re.I)


def _num(x: float) -> str:
    return f"{x:,.0f}" if abs(x) >= 1000 else f"{x:.3g}"


def _module(d: dict) -> str:
    m = str(d.get("Module") or "")
    return m.split()[0] if m else ""


def marked(r: dict) -> bool:
    """True when a parser or negative_values.py has already marked the row "use with care"."""
    d = r.get("detail") or {}
    return bool(d.get("Use with care")) or bool(_ALREADY.match(str(d.get("Data quality") or "")))


def move_parser_notes(rows: list[dict]) -> int:
    """Move "Use with care: ..." texts from the "Data quality" key to the "Use with care" key; returns the rows moved.

    The EXIOBASE, FAOSTAT and UK spend-multiplier parsers write their outlier note under "Data quality". The page
    shows it as a warning either way, but the factor library and the calculator read only "Use with care", so
    without this move they would not warn about those factors (DECISIONS.md D-005, D-007).
    """
    moved = 0
    for r in rows:
        d = r.get("detail")
        text = d.get("Data quality") if d else None
        if not isinstance(text, str) or not _ALREADY.match(text):
            continue
        rest = _PREFIX.sub("", text, count=1)
        d = {k: v for k, v in d.items() if k != "Data quality"}
        old = d.get("Use with care")
        d["Use with care"] = f"{old} {rest[:1].upper()}{rest[1:]}" if old else f"{rest[:1].upper()}{rest[1:]}"
        r["detail"] = d
        moved += 1
    return moved


def _power(rows: list[dict]) -> dict[int, str]:
    out = {}
    for i, r in enumerate(rows):
        v = r["value"]
        if (v > POWER_CEILING and str(r.get("unit", "")).strip().lower() in _POWER_UNITS
                and _POWER_TEXT.search(f"{r.get('category', '')} {r.get('activity', '')}")):
            out[i] = CARE_POWER.format(value=_num(v))
    return out


def _dataset(r: dict, d: dict) -> tuple:
    return r["src"], d.get("Dataset URL") or d.get("Sorting id") or str(r.get("activity", "")).split(" · module")[0]


def _modules(rows: list[dict]) -> dict[int, str]:
    production: dict[tuple, float] = {}
    parts: dict[tuple, dict[str, float]] = defaultdict(dict)
    use_stage = []
    for i, r in enumerate(rows):
        d = r.get("detail") or {}
        code = _module(d)
        if not code:
            continue
        if code == "A1-A3":
            production[_dataset(r, d)] = r["value"]
        elif code in ("A1", "A2", "A3"):
            parts[_dataset(r, d)][code] = r["value"]
        elif code in _USE_STAGE and r["value"] > NOISE:
            use_stage.append((i, code, _dataset(r, d)))
    for key, p in parts.items():  # datasets that declare A1, A2 and A3 separately
        if key not in production and len(p) == 3:
            production[key] = sum(p.values())
    out = {}
    for i, code, key in use_stage:
        a13 = production.get(key, 0)
        if a13 > 0 and rows[i]["value"] > MODULE_RATIO * a13:
            out[i] = CARE_MODULE.format(module=code, ratio=_num(rows[i]["value"] / a13), a13=_num(a13))
    return out


def _series(rows: list[dict]) -> dict[int, str]:
    groups: dict[tuple, list[int]] = defaultdict(list)
    for i, r in enumerate(rows):
        if r["value"] > 0:
            key = (_YEAR.sub("", r["src"]), _YEAR.sub("", str(r.get("category", ""))), r.get("activity"),
                   r.get("unit"), _module(r.get("detail") or {}))
            groups[key].append(i)
    out = {}
    for idx in groups.values():
        if len(idx) < SERIES_MIN:
            continue
        # The key must name one factor: one value per source edition, region and year. Where it does not (a
        # source repeats the same text for different companies or regions), the values are not a series.
        slots = Counter((rows[i]["src"], rows[i].get("region"), rows[i].get("year")) for i in idx)
        if max(slots.values()) > 1:
            continue
        median = statistics.median(math.log10(rows[i]["value"]) for i in idx)
        for i in idx:
            v = rows[i]["value"]
            if v >= NOISE and math.log10(v) - median >= math.log10(SERIES_RATIO):
                out[i] = CARE_SERIES.format(ratio=_num(v / 10 ** median), median=_num(10 ** median), n=len(idx))
    return out


def mark(rows: list[dict]) -> tuple[Counter, int]:
    """Add a "Use with care" note to positive outliers that have none yet.

    Returns the rows marked by (source, rule), and how many outliers already had a note from their parser.
    """
    counts: Counter = Counter()
    done: set[int] = set()
    already = 0
    for rule, found in ((RULE_POWER, _power(rows)), (RULE_MODULE, _modules(rows)), (RULE_SERIES, _series(rows))):
        for i, text in found.items():
            if i in done:
                continue
            done.add(i)
            if marked(rows[i]):
                already += 1
                continue
            rows[i]["detail"] = {**(rows[i].get("detail") or {}), "Use with care": text}
            counts[(rows[i]["src"], rule)] += 1
    return counts, already
