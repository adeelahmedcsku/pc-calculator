"""Build the factor library: one SQLite file with every factor of the Emission Factor Explorer.

The explorer build (``scripts/build_factor_explorer.py``) parses all free sources into one table and embeds
it in ``data/free_sources/factor_explorer.html``. ``scripts/build_factor_library.py`` reads that payload and
calls :func:`build`, which writes ``data/factor_library/factors.sqlite``. The calculator reads it through
:mod:`ghg_calculator.factors.library`.

What the library adds to the explorer's rows:

* a stable id per factor, ``<source>:<16 hex digits>``, so an activity file can name a factor and still find
  it after a rebuild. Open CEDA price-year conversions add ``@<price year>`` to the id of the published factor;
* the gas basis (CO2 only, CO2e, ...) and the publisher's GWP set, where the source or the explorer records
  them (DECISIONS.md D-002 and D-001);
* the unweighted gases, where the explorer kept them and they explain the published total, so the calculator
  can recompute CO2e with the GWP set it is told to use (D-001, requirement 4);
* how a negative value must be reported (removal, avoided emissions, single stage, rounding noise), and
  whether the factor is marked "use with care" (D-004);
* the official NACE Rev. 2.1 list as the database's NACE (DECISIONS.md D-006): every heading of Eurostat's
  structure in 24 languages, its explanatory notes, the official Rev. 2 -> Rev. 2.1 correspondence table, and
  each factor's Rev. 2.1 division in the ``nace`` column (its NACE Rev. 2 division stays in ``nace_rev2``);
* where each value sits in its source file (DECISIONS.md D-008): ``source_file`` (a ``source_files`` row with
  the file's path, SHA-256 and size), ``source_table`` (the sheet, JSON path or table; none for a CSV file) and
  ``source_row`` (the row number a spreadsheet program shows; the line number for a CSV file), so anyone can
  open the file and find the number again.

Only the standard library is used, so the calculator needs no new dependency.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
import sqlite3
import time
from collections import Counter
from collections.abc import Callable, Iterable
from pathlib import Path
from typing import Any

SCHEMA_VERSION = 4  # 4 (2026-12-26): factors.class_set, class_sets and class_links: NACE Rev. 2.1 classes (D-014)
# 3 (2026-12-08): factors.source_file, source_table, source_row and the source_files table
# 2 (2026-12-08): factors.nace is the official NACE Rev. 2.1 division, nace_rev2 the Rev. 2 one

# Payload row layout (build_factor_explorer.py): every text column is an index into payload["dicts"][column].
SRC, NACE, CATEGORY, ACTIVITY, REGION, YEAR, UNIT, VALUE, SCOPE, METHOD, DETAIL, TOPIC = range(12)
NACE21 = 12  # pages built since 2026-12-08 add each row's NACE Rev. 2.1 division (index into dicts["nace21"])
# Pages built since 2026-12-08 add where the value sits in its source file (D-008): the file and the sheet or
# table (indexes into dicts["file"] and dicts["table"], "" when not known) and the row number (0 when not known).
SRC_FILE, SRC_TABLE, SRC_ROW = 13, 14, 15
NOT_MAPPED = "–"

# Detail keys that hold notes which may change between builds; they are left out of the identity of a factor.
NOTE_KEYS = ("Use with care", "Negative value", "Reporting")
GWP_KEYS = ("GWP", "GWP basis of the total", "GWP of the total")

# GWP100 sets used only to check that a gas split explains the published total (the calculator's own
# tables are in gwp.py). SF6 stays at 25,200 in the AR6 sets here: that is the value of the first AR6 tables, which
# publishers used; gwp.py has the 24,300 of the GHG Protocol's list of August 2024. The check decides whether the calculator may recompute CO2e from the gases.
CHECK_SETS: dict[str, dict[str, float]] = {
    "AR5": {"ch4": 28.0, "n2o": 265.0, "sf6": 23500.0, "nf3": 16100.0},
    "AR6": {"ch4": 27.9, "n2o": 273.0, "sf6": 25200.0, "nf3": 17400.0},
    "AR6, fossil CH4 29.8": {"ch4": 29.8, "n2o": 273.0, "sf6": 25200.0, "nf3": 17400.0},
    "AR6, non-fossil CH4 27.0": {"ch4": 27.0, "n2o": 273.0, "sf6": 25200.0, "nf3": 17400.0},
    "AR4": {"ch4": 25.0, "n2o": 298.0, "sf6": 22800.0, "nf3": 17200.0},
    "SAR": {"ch4": 21.0, "n2o": 310.0, "sf6": 23900.0, "nf3": 16100.0},
    "IMPACT World+ short term (CH4 36, N2O 298)": {"ch4": 36.0, "n2o": 298.0, "sf6": 23500.0, "nf3": 16100.0},
}
FIT_TOLERANCE = 0.005  # relative: the parts must give the published total within 0.5%

# A detail key that holds one gas per unit of activity, e.g. "CH4, supply chain (kg CH4/EUR, unweighted)",
# "CO2 (kg/kWh)" or "N2O (g/kWh)". Keys in CO2e ("CH4 part (kg CO2e)") are weighted parts and are skipped.
_GAS_KEY = re.compile(r"^(?P<gas>CO2|CH4|N2O|SF6|NF3)\b(?P<qual>[^()]*)\((?P<unit>[^)]*)\)\s*$")
# Parts that sources publish already in CO2e (HFCs and PFCs, "other gases"): kept as they are.
_FIXED_CO2E_KEY = re.compile(r"^(HFC \+ PFC|HFCs and PFCs|Other GHGs|Other gases)\b.*\(kg CO2e\b")
# Biogenic CO2 that the published total includes with weight 1 (EXIOBASE's AR5 account, see D-001).
_BIOGENIC_IN_TOTAL = re.compile(r"^Biogenic CO2\b.*counted in the total")

# What a "Reporting" note (negative_values.py) means for the calculator. The build script passes the exact
# texts; these keywords are the fallback for texts it does not know.
NEGATIVE_KINDS = ("removal", "avoided", "stage", "rounding", "use with care", "unexplained")


def decode_detail(packed: Any, schemas: list, texts: list) -> dict[str, Any]:
    """Unpack the explorer's detail encoding: 0 or the JSON text of [schema, value, ...]."""
    if not packed:
        return {}
    arr = json.loads(packed) if isinstance(packed, str) else packed
    out: dict[str, Any] = {}
    for (key, kind), value in zip(schemas[arr[0]], arr[1:]):
        out[key] = texts[value] if kind == 1 else value
    return out


def _number(v: Any) -> float | None:
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return None
    return float(v) if math.isfinite(v) else None


def split_gases(detail: dict[str, Any], total: float) -> dict[str, Any] | None:
    """Unweighted gases per unit of activity, if the detail has them and they explain ``total``.

    Returns ``{"co2": .., "ch4": .., ..., "fit": <GWP set>, "residual_co2e": ..}`` or None. ``fit`` names the
    IPCC set that turns the parts into the published total (within 0.5%). Whatever the parts do not explain
    (for example HFCs that a source gives only as one unweighted mass) is kept as ``residual_co2e``, so
    re-weighting never drops a gas silently.
    """
    parts: dict[str, float] = {}
    for key, raw in detail.items():
        v = _number(raw)
        if v is None:
            continue
        if _BIOGENIC_IN_TOTAL.match(key):
            parts["co2_biogenic"] = parts.get("co2_biogenic", 0.0) + v
            continue
        if _FIXED_CO2E_KEY.match(key):
            parts["other_co2e"] = parts.get("other_co2e", 0.0) + v
            continue
        m = _GAS_KEY.match(key)
        if not m:
            continue
        unit, qual = m["unit"], m["qual"].lower()
        if re.search(r"co2-?e", unit, re.I) or "biogenic" in qual or "not in" in unit:
            continue
        if not (unit.startswith("kg") or unit.startswith("g/") or unit.startswith("g ")):
            continue
        gas = m["gas"].lower()
        if gas in parts:  # two numbers for one gas: not a clean split
            return None
        parts[gas] = v * (0.001 if unit.startswith("g") else 1.0)
    if not any(g in parts for g in ("ch4", "n2o", "sf6", "nf3")):
        return None  # nothing to re-weight
    fixed = parts.get("co2", 0.0) + parts.get("co2_biogenic", 0.0) + parts.get("other_co2e", 0.0)
    best: tuple[float, str] | None = None
    for name, gwp in CHECK_SETS.items():
        recon = fixed + sum(parts.get(g, 0.0) * w for g, w in gwp.items())
        diff = abs(recon - total)
        if diff <= FIT_TOLERANCE * abs(total) + 1e-12 and (best is None or diff < best[0] - 1e-15):
            best = (diff, name)
    if best is None:
        return None
    gwp = CHECK_SETS[best[1]]
    recon = fixed + sum(parts.get(g, 0.0) * w for g, w in gwp.items())
    out: dict[str, Any] = {k: v for k, v in parts.items()}
    out["fit"] = best[1]
    residual = total - recon
    if residual:
        out["residual_co2e"] = residual
    return out


def gas_basis(detail: dict[str, Any], gases: dict | None, source_default: str) -> str:
    """CO2 only, CH4 and N2O only, CO2e, ... as recorded for this factor; "" if nothing records it."""
    text = detail.get("Gases")
    if isinstance(text, str) and text:
        low = text.lower()
        if low.startswith(("co2 only", "tailpipe co2 only")):
            return "CO2 only"
        if low.startswith("ch4 and n2o only"):
            return "CH4 and N2O only"
        if low.startswith("fossil gwp"):
            return "CO2e (fossil only)"
        if low.startswith("co2e") or "co2-equivalents" in low:
            return "CO2e"
        return text
    if gases:
        return "CO2e"
    if any(detail.get(k) for k in GWP_KEYS):
        return "CO2e"
    return source_default


def gwp_set(detail: dict[str, Any], gases: dict | None) -> str:
    """The GWP set the publisher used, as recorded, or as found by the gas-split check."""
    for k in GWP_KEYS:
        if isinstance(detail.get(k), str) and detail[k]:
            return detail[k]
    if gases:
        return f"{gases['fit']} (found by checking the gas split against the total)"
    return ""


def negative_kind(value: float, detail: dict[str, Any], report_kinds: dict[str, str],
                  rounding_texts: Iterable[str] = ()) -> str | None:
    """How a negative factor must be reported (see NEGATIVE_KINDS); None for a value of zero or more."""
    if value >= 0:
        return None
    why, report = detail.get("Negative value"), detail.get("Reporting")
    if why in set(rounding_texts) or abs(value) < 1e-9:
        return "rounding"
    if report in report_kinds:
        return report_kinds[report]
    if isinstance(report, str):
        low = report.lower()
        if "single stage" in low:
            return "stage"
        if "removal" in low:
            return "removal"
        if "avoided" in low or "module d" in low or "credit" in low:
            return "avoided"
    if detail.get("Use with care"):
        return "use with care"
    return "unexplained"


def short_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def _identity(src: str, d: dict[str, list[str]], r: list) -> str:
    return json.dumps([src, d["category"][r[CATEGORY]], d["activity"][r[ACTIVITY]], d["region"][r[REGION]],
                       r[YEAR], d["unit"][r[UNIT]], d["scope"][r[SCOPE]], d["method"][r[METHOD]]],
                      ensure_ascii=False, separators=(",", ":"))


def stable_ids(payload: dict) -> tuple[list[str], dict[str, int]]:
    """One id per payload row. Identity: source, category, activity, region, year, unit, scope and method.

    Rows that share all of these (a source listing the same activity twice with different details) add their
    details, without the notes, to the identity; rows that are still equal get "-2", "-3", ... in row order.
    """
    d, rows, ds, dd = payload["dicts"], payload["rows"], payload["ds"], payload["dd"]
    first = [f"{d['src'][r[SRC]]}:{short_hash(_identity(d['src'][r[SRC]], d, r))}" for r in rows]
    counts = Counter(first)
    stats = {"rows": len(rows), "duplicate_identities": sum(1 for c in counts.values() if c > 1)}
    ids = list(first)
    dup_rows = [i for i, k in enumerate(first) if counts[k] > 1]
    second: dict[int, str] = {}
    for i in dup_rows:
        r = rows[i]
        det = {k: v for k, v in decode_detail(r[DETAIL], ds, dd).items() if k not in NOTE_KEYS}
        extra = json.dumps(det, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        second[i] = f"{d['src'][r[SRC]]}:{short_hash(_identity(d['src'][r[SRC]], d, r) + extra)}"
    seen: Counter = Counter()
    suffixed = 0
    for i in dup_rows:
        k = second[i]
        seen[k] += 1
        if seen[k] > 1:
            k = f"{k}-{seen[k]}"
            suffixed += 1
        ids[i] = k
    stats["rows_with_detail_in_id"] = len(dup_rows)
    stats["rows_with_suffix"] = suffixed
    if len(set(ids)) != len(ids):  # a 64-bit hash collision between different identities: never seen, but fatal
        raise ValueError("factor ids are not unique; widen short_hash")
    return ids, stats


SCHEMA = """
CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT) WITHOUT ROWID;
CREATE TABLE dict (kind TEXT NOT NULL, id INTEGER NOT NULL, value TEXT NOT NULL, PRIMARY KEY (kind, id)) WITHOUT ROWID;
CREATE TABLE combos (id INTEGER PRIMARY KEY, category INTEGER NOT NULL, activity INTEGER NOT NULL, text TEXT NOT NULL);
CREATE TABLE detail_schemas (id INTEGER PRIMARY KEY, keys TEXT NOT NULL);
CREATE TABLE detail_texts (id INTEGER PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE sources (
    key TEXT PRIMARY KEY, src INTEGER, name TEXT, publisher TEXT, region TEXT, coverage TEXT, year TEXT,
    license TEXT, link TEXT, url TEXT, grp TEXT, status TEXT, factors INTEGER,
    gas_basis TEXT, gas_basis_evidence TEXT) WITHOUT ROWID;
CREATE TABLE factors (
    rowid INTEGER PRIMARY KEY, id TEXT NOT NULL, src INTEGER NOT NULL, combo INTEGER NOT NULL,
    nace TEXT, nace_rev2 TEXT, region INTEGER, year INTEGER, unit INTEGER, value REAL NOT NULL,
    scope INTEGER, method INTEGER, topic INTEGER, gas_basis TEXT, gwp_set TEXT, gases TEXT,
    care INTEGER NOT NULL DEFAULT 0, negative TEXT, code TEXT, detail TEXT,
    source_file INTEGER, source_table INTEGER, source_row INTEGER, class_set INTEGER);
CREATE TABLE class_sets (id INTEGER PRIMARY KEY, classes TEXT NOT NULL, basis TEXT NOT NULL, factors INTEGER);
CREATE TABLE class_links (class TEXT NOT NULL, class_set INTEGER NOT NULL, PRIMARY KEY (class, class_set)) WITHOUT ROWID;
CREATE TABLE source_files (id INTEGER PRIMARY KEY, path TEXT NOT NULL, sha256 TEXT, bytes INTEGER, modified TEXT,
    factors INTEGER);
CREATE TABLE price_years (
    factor INTEGER NOT NULL, year INTEGER NOT NULL, value REAL NOT NULL, PRIMARY KEY (factor, year)) WITHOUT ROWID;
CREATE TABLE conversion_meta (source TEXT PRIMARY KEY, base_year INTEGER, years TEXT, fx_years TEXT) WITHOUT ROWID;
CREATE TABLE price_index (
    source TEXT NOT NULL, code TEXT NOT NULL, year INTEGER NOT NULL, value REAL NOT NULL,
    PRIMARY KEY (source, code, year)) WITHOUT ROWID;
CREATE TABLE exchange_rates (
    source TEXT NOT NULL, currency TEXT NOT NULL, year INTEGER NOT NULL, per_usd REAL NOT NULL,
    PRIMARY KEY (source, currency, year)) WITHOUT ROWID;
CREATE TABLE nace_titles (rev TEXT NOT NULL, code TEXT NOT NULL, lang TEXT NOT NULL, title TEXT NOT NULL,
    PRIMARY KEY (rev, code, lang)) WITHOUT ROWID;
CREATE TABLE nace_notes (rev TEXT NOT NULL, code TEXT NOT NULL, implementation_rule TEXT, includes TEXT,
    includes_also TEXT, excludes TEXT, PRIMARY KEY (rev, code)) WITHOUT ROWID;
CREATE TABLE nace_correspondence (level INTEGER, rev2_code TEXT, rev2_title TEXT, rev21_code TEXT, rev21_title TEXT,
    common_content TEXT, rev21_codes_linked INTEGER, mapping TEXT, correspondence TEXT);
CREATE TABLE nace (rev TEXT NOT NULL, code TEXT NOT NULL, level TEXT, title TEXT, parent TEXT,
    PRIMARY KEY (rev, code)) WITHOUT ROWID;
CREATE TABLE nace_map (rev2 TEXT NOT NULL, rev21 TEXT NOT NULL, kind TEXT, classes INTEGER,
    PRIMARY KEY (rev2, rev21)) WITHOUT ROWID;
CREATE TABLE region_codes (code TEXT PRIMARY KEY, name TEXT NOT NULL) WITHOUT ROWID;
"""

INDEXES = """
CREATE UNIQUE INDEX factors_id ON factors (id);
CREATE INDEX factors_src ON factors (src);
CREATE INDEX factors_combo ON factors (combo);
CREATE INDEX factors_nace ON factors (nace);
CREATE INDEX factors_nace_rev2 ON factors (nace_rev2);
CREATE INDEX factors_class_set ON factors (class_set) WHERE class_set IS NOT NULL;
CREATE INDEX nace_correspondence_rev2 ON nace_correspondence (rev2_code);
CREATE INDEX nace_correspondence_rev21 ON nace_correspondence (rev21_code);
CREATE INDEX factors_method_topic ON factors (method, topic);
CREATE INDEX factors_region ON factors (region);
"""

# One row per factor, price-year conversions included, with every text spelled out: for browsing the file in
# a database tool. The calculator reads the tables directly.
VIEW = """
CREATE VIEW factor_list AS
SELECT f.id AS id, s.value AS source, m.value AS type, t.value AS topic, f.nace AS nace_rev2_1, f.nace_rev2 AS nace_rev2,
       c.value AS category, a.value AS activity, r.value AS region, f.year AS year, f.value AS kg_per_unit,
       u.value AS unit, sc.value AS scope, f.gas_basis AS gas_basis, f.gwp_set AS gwp_set, f.care AS use_with_care,
       f.negative AS negative, NULL AS based_on, sf.path AS source_file, tb.value AS source_table,
       f.source_row AS source_row, cs.classes AS nace_rev2_1_classes, cs.basis AS nace_classes_basis
FROM factors f
JOIN combos cb ON cb.id = f.combo
JOIN dict s ON s.kind = 'src' AND s.id = f.src
JOIN dict m ON m.kind = 'method' AND m.id = f.method
JOIN dict t ON t.kind = 'topic' AND t.id = f.topic
JOIN dict c ON c.kind = 'category' AND c.id = cb.category
JOIN dict a ON a.kind = 'activity' AND a.id = cb.activity
JOIN dict r ON r.kind = 'region' AND r.id = f.region
JOIN dict u ON u.kind = 'unit' AND u.id = f.unit
JOIN dict sc ON sc.kind = 'scope' AND sc.id = f.scope
LEFT JOIN source_files sf ON sf.id = f.source_file
LEFT JOIN dict tb ON tb.kind = 'table' AND tb.id = f.source_table
LEFT JOIN class_sets cs ON cs.id = f.class_set
UNION ALL
SELECT f.id || '@' || p.year, s.value, m.value, t.value, f.nace, f.nace_rev2, c.value, a.value, r.value, p.year, p.value,
       u.value, sc.value, f.gas_basis, f.gwp_set, f.care, f.negative, f.id, sf.path, tb.value, f.source_row,
       cs.classes, cs.basis
FROM price_years p
JOIN factors f ON f.rowid = p.factor
JOIN combos cb ON cb.id = f.combo
JOIN dict s ON s.kind = 'src' AND s.id = f.src
JOIN dict m ON m.kind = 'method' AND m.id = f.method
JOIN dict t ON t.kind = 'topic' AND t.id = f.topic
JOIN dict c ON c.kind = 'category' AND c.id = cb.category
JOIN dict a ON a.kind = 'activity' AND a.id = cb.activity
JOIN dict r ON r.kind = 'region' AND r.id = f.region
JOIN dict u ON u.kind = 'unit' AND u.id = f.unit
JOIN dict sc ON sc.kind = 'scope' AND sc.id = f.scope
LEFT JOIN source_files sf ON sf.id = f.source_file
LEFT JOIN dict tb ON tb.kind = 'table' AND tb.id = f.source_table
LEFT JOIN class_sets cs ON cs.id = f.class_set;
"""


def build(
    payload: dict,
    out: Path,
    *,
    source_gas_basis: dict[str, tuple[str, str]] | None = None,
    report_kinds: dict[str, str] | None = None,
    rounding_texts: Iterable[str] = (),
    nace21: dict | None = None,
    class_linker: Callable[..., tuple[tuple[str, ...], str] | None] | None = None,
    region_codes: dict[str, str] | None = None,
    file_facts: dict[str, dict[str, Any]] | None = None,
    origin: dict[str, Any] | None = None,
    log: Callable[[str], None] = print,
) -> dict[str, Any]:
    """Write the factor library for ``payload`` (the explorer's embedded data) to ``out``.

    Args:
        payload: The explorer payload (dicts, rows, ds, dd, sources, nace, variants).
        out: Path of the SQLite file. It is written next to it first and then moved in place.
        source_gas_basis: Source id -> (gas basis, evidence), used where no row-level note records the basis.
        report_kinds: Exact "Reporting" note -> one of NEGATIVE_KINDS (from scripts/negative_values.py).
        rounding_texts: "Negative value" notes that mean rounding noise.
        class_linker: Optional (source, category, activity, Rev. 2.1 division, topic, sector code) -> (NACE Rev. 2.1
            classes, how the link was made) or None (scripts/nace_classes.py ClassLinker.link).
        nace21: Optional official NACE data (scripts/nace_rev2_1.py load()): {"nodes": Rev. 2.1 headings
            [(code, level, title, parent)], "rev2_nodes": the same for Rev. 2, "titles": [(code, language, title)],
            "notes": [(code, rule, includes, includes also, excludes)], "correspondence": Eurostat's table rows,
            "map": {rev2 division:
            [(rev2.1 division, kind, classes)]}, "rules": [(rev2 division, include regex, exclude regex,
            rev2.1 division)]}. A factor gets the first target of its division, unless a rule matches its
            category and activity text.
        region_codes: ISO 3166 alpha-2 and alpha-3 codes -> the region names the explorer uses, so searches
            can name a country by its code.
        file_facts: Source file path as the payload cites it -> {"sha256", "bytes", "modified"} of the file on
            disk (for "archive.zip!member": of the archive), stored in the source_files table (D-008).
        origin: Facts about the input (file, size, time), stored in the meta table.
        log: Progress printer.

    Returns:
        Counts of what was written.
    """
    t0 = time.time()
    source_gas_basis = source_gas_basis or {}
    report_kinds = report_kinds or {}
    rounding_texts = tuple(rounding_texts)
    d, rows, ds, dd = payload["dicts"], payload["rows"], payload["ds"], payload["dd"]
    ids, id_stats = stable_ids(payload)
    log(f"  ids: {len(ids):,} ({id_stats['duplicate_identities']:,} shared identities resolved)")

    nace21_first: dict[str, str] = {}
    rules: dict[str, list[tuple[re.Pattern, re.Pattern | None, str]]] = {}
    if nace21:
        for rev2, targets in nace21.get("map", {}).items():
            if targets:
                nace21_first[rev2] = targets[0][0]
        for rev2, inc, exc, target in nace21.get("rules", []):
            rules.setdefault(rev2, []).append((re.compile(inc, re.I), re.compile(exc, re.I) if exc else None, target))

    row_nace21 = d.get("nace21")

    def nace21_of(nace: str, category: str, activity: str) -> str | None:
        text = f"{category} {activity}"
        for inc, exc, target in rules.get(nace, []):
            if inc.search(text) and not (exc and exc.search(text)):
                return target
        return nace21_first.get(nace)

    variants = payload.get("variants") or {}
    code_of: dict[int, dict[int, str]] = {}  # src index -> activity index -> sector code (Open CEDA)
    for src_key, t in variants.items():
        if src_key in d["src"]:
            code_of[d["src"].index(src_key)] = {a: c for a, c in t["act"]}

    tmp = out.with_suffix(".sqlite.tmp")
    out.parent.mkdir(parents=True, exist_ok=True)
    if tmp.exists():
        tmp.unlink()
    con = sqlite3.connect(tmp)
    con.executescript("PRAGMA journal_mode = OFF; PRAGMA synchronous = OFF; PRAGMA page_size = 8192;")
    con.executescript(SCHEMA)

    con.executemany("INSERT INTO dict VALUES (?, ?, ?)",
                    ((kind, i, v) for kind, values in d.items() for i, v in enumerate(values)))
    con.executemany("INSERT INTO detail_schemas VALUES (?, ?)",
                    ((i, json.dumps(s, ensure_ascii=False)) for i, s in enumerate(ds)))
    con.executemany("INSERT INTO detail_texts VALUES (?, ?)", enumerate(dd))

    combos: dict[tuple[int, int], int] = {}
    stats: Counter = Counter()
    files, tables = d.get("file") or [], d.get("table") or []
    per_file: Counter = Counter()  # factors per source file

    class_sets: dict[tuple[tuple[str, ...], str], int] = {}
    class_cache: dict[tuple, int | None] = {}
    per_set: Counter = Counter()

    def class_set(r, n21: str | None, code: str | None) -> int | None:
        """The id of the factor's set of NACE classes, made on first use."""
        if class_linker is None:
            return None
        key = (r[SRC], r[CATEGORY], r[ACTIVITY], n21, r[TOPIC])
        if key not in class_cache:
            hit = class_linker(d["src"][r[SRC]], d["category"][r[CATEGORY]], d["activity"][r[ACTIVITY]], n21,
                               d["topic"][r[TOPIC]], code)
            class_cache[key] = class_sets.setdefault(hit, len(class_sets) + 1) if hit else None
        k = class_cache[key]
        if k is not None:
            per_set[k] += 1
        return k

    def factor_rows():
        for i, r in enumerate(rows):
            key = (r[CATEGORY], r[ACTIVITY])
            combo = combos.get(key)
            if combo is None:
                combo = combos[key] = len(combos)
            value = float(r[VALUE])
            detail = decode_detail(r[DETAIL], ds, dd)
            src_key = d["src"][r[SRC]]
            gases = split_gases(detail, value)
            basis = gas_basis(detail, gases, source_gas_basis.get(src_key, ("", ""))[0])
            neg = negative_kind(value, detail, report_kinds, rounding_texts)
            care = 1 if detail.get("Use with care") else 0
            nace = d["nace"][r[NACE]]
            stats["gases"] += bool(gases)
            stats["basis_" + (basis or "not recorded")] += 1
            stats["care"] += care
            if neg:
                stats["negative_" + neg] += 1
            if row_nace21 is not None and len(r) > NACE21:  # the explorer's own Rev. 2.1 code (same rules)
                n21 = row_nace21[r[NACE21]]
                n21 = None if n21 == NOT_MAPPED else n21
            else:
                n21 = nace21_of(nace, d["category"][r[CATEGORY]], d["activity"][r[ACTIVITY]]) if nace21 else None
            stats["nace21_rule"] += bool(n21 and n21 != nace21_first.get(nace))
            # where the value sits in its file (D-008); pages built before 2026-12-08 do not say
            f_id = r[SRC_FILE] if len(r) > SRC_FILE and r[SRC_FILE] is not None and files[r[SRC_FILE]] else None
            t_id = r[SRC_TABLE] if f_id is not None and r[SRC_TABLE] is not None and tables[r[SRC_TABLE]] else None
            row_no = (r[SRC_ROW] or None) if f_id is not None else None
            if f_id is not None:
                per_file[f_id] += 1
                stats["located"] += 1
            code = code_of.get(r[SRC], {}).get(r[ACTIVITY])
            yield (i + 1, ids[i], r[SRC], combo, n21, None if nace == NOT_MAPPED else nace, r[REGION], r[YEAR], r[UNIT], value,
                   r[SCOPE], r[METHOD], r[TOPIC], basis, gwp_set(detail, gases),
                   json.dumps(gases, separators=(",", ":")) if gases else None, care, neg,
                   code, r[DETAIL] or None, f_id, t_id, row_no, class_set(r, n21, code))

    con.executemany("INSERT INTO factors VALUES (" + ",".join("?" * 24) + ")", factor_rows())
    con.executemany("INSERT INTO class_sets VALUES (?, ?, ?, ?)",
                    ((k, " ".join(classes), basis, per_set[k]) for (classes, basis), k in class_sets.items()))
    con.executemany("INSERT INTO class_links VALUES (?, ?)",
                    ((c, k) for (classes, _), k in class_sets.items() for c in classes))
    stats["class_linked"] = sum(per_set.values())
    stats["classes_with_factors"] = len({c for classes, _ in class_sets for c in classes})
    file_facts = file_facts or {}
    con.executemany("INSERT INTO source_files VALUES (?, ?, ?, ?, ?, ?)",
                    ((k, files[k], file_facts.get(files[k], {}).get("sha256"), file_facts.get(files[k], {}).get("bytes"),
                      file_facts.get(files[k], {}).get("modified"), n) for k, n in sorted(per_file.items())))
    stats["source_files"] = len(per_file)
    stats["source_files_hashed"] = sum(1 for k in per_file if file_facts.get(files[k], {}).get("sha256"))
    con.executemany("INSERT INTO combos VALUES (?, ?, ?, ?)",
                    ((c, cat, act, f"{d['category'][cat]} {d['activity'][act]}".lower())
                     for (cat, act), c in combos.items()))
    log(f"  factors: {len(rows):,} rows, {len(combos):,} category/activity pairs")

    # Open CEDA price-year conversions, exactly as the explorer page makes them (DECISIONS.md D-003).
    made = 0
    for src_key, t in variants.items():
        years, base_year = t["years"], t["base_year"]
        bi = years.index(base_year)
        con.execute("INSERT INTO conversion_meta VALUES (?, ?, ?, ?)",
                    (src_key, base_year, json.dumps(years), json.dumps(t["fx_years"])))
        con.executemany("INSERT INTO price_index VALUES (?, ?, ?, ?)",
                        ((src_key, code, years[k], p) for code, ps in t["pi"].items()
                         for k, p in enumerate(ps) if p is not None))
        con.executemany("INSERT INTO exchange_rates VALUES (?, ?, ?, ?)",
                        ((src_key, cur, t["fx_years"][k], rate) for cur, rates in t["fx"].items()
                         for k, rate in enumerate(rates) if rate))
        codes = {a: c for a, c in t["act"]}

        def conversions():
            for a, b in t["ranges"]:
                for i in range(a, b):
                    p = t["pi"].get(codes.get(rows[i][ACTIVITY]))
                    if not p or not (p[bi] or 0) > 0:
                        continue
                    for k, y in enumerate(years):
                        if k != bi and (p[k] or 0) > 0:
                            yield (i + 1, y, float(rows[i][VALUE]) * p[bi] / p[k])

        before = con.total_changes
        con.executemany("INSERT INTO price_years VALUES (?, ?, ?)", conversions())
        n = con.total_changes - before
        made += n
        log(f"  {src_key}: {n:,} price-year conversions")

    counts = Counter(d["src"][r[SRC]] for r in rows)
    for src_key, t in variants.items():
        counts[src_key] += 0
    made_by_src = dict(con.execute(
        "SELECT s.value, COUNT(*) FROM price_years p JOIN factors f ON f.rowid = p.factor "
        "JOIN dict s ON s.kind = 'src' AND s.id = f.src GROUP BY s.value"))
    src_index = {k: i for i, k in enumerate(d["src"])}
    for s in payload.get("sources", []):
        basis, evidence = source_gas_basis.get(s["id"], ("", ""))
        con.execute("INSERT INTO sources VALUES (" + ",".join("?" * 15) + ")",
                    (s["id"], src_index.get(s["id"]), s.get("name"), s.get("publisher"), s.get("region"),
                     s.get("coverage"), None if s.get("year") is None else str(s.get("year")), s.get("license"),
                     s.get("link"), s.get("url"), s.get("group"), s.get("status"),
                     counts.get(s["id"], 0) + made_by_src.get(s["id"], 0), basis, evidence))

    # NACE: the official Rev. 2.1 list (all levels, 24 languages, explanatory notes) and the official Rev. 2 list,
    # with Eurostat's correspondence table between them. Without the Eurostat data, the payload's tree is kept.
    if nace21 and nace21.get("rev2_nodes"):
        con.executemany("INSERT OR IGNORE INTO nace VALUES ('2', ?, ?, ?, ?)", nace21["rev2_nodes"])
    else:
        for sec in payload.get("nace", []):
            if sec["code"] == NOT_MAPPED:
                continue
            con.execute("INSERT OR IGNORE INTO nace VALUES ('2', ?, 'section', ?, NULL)", (sec["code"], sec["title"]))
            for div in sec["divisions"]:
                con.execute("INSERT OR IGNORE INTO nace VALUES ('2', ?, 'division', ?, ?)",
                            (div["code"], div["title"], sec["code"]))
    if nace21:
        con.executemany("INSERT OR IGNORE INTO nace VALUES ('2.1', ?, ?, ?, ?)", nace21.get("nodes", []))
        con.executemany("INSERT INTO nace_map VALUES (?, ?, ?, ?)",
                        ((rev2, tgt, kind, classes) for rev2, targets in nace21.get("map", {}).items()
                         for tgt, kind, classes in targets))
        con.executemany("INSERT OR IGNORE INTO nace_titles VALUES ('2.1', ?, ?, ?)", nace21.get("titles", []))
        con.executemany("INSERT OR IGNORE INTO nace_notes VALUES ('2.1', ?, ?, ?, ?, ?)", nace21.get("notes", []))
        con.executemany("INSERT INTO nace_correspondence VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                        nace21.get("correspondence", []))

    con.executemany("INSERT OR IGNORE INTO region_codes VALUES (?, ?)", sorted((region_codes or {}).items()))

    log("  indexing ...")
    con.executescript(INDEXES)
    con.executescript(VIEW)
    summary = {
        "schema_version": SCHEMA_VERSION,
        "built_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "factors": len(rows),
        "price_year_conversions": made,
        "total": len(rows) + made,
        "sources_with_factors": len(counts),
        "nace_rev2_1": bool(nace21),
        **{f"id_{k}": v for k, v in id_stats.items()},
        **{k: v for k, v in sorted(stats.items())},
        **(origin or {}),
    }
    con.executemany("INSERT INTO meta VALUES (?, ?)",
                    ((k, v if isinstance(v, str) else json.dumps(v)) for k, v in summary.items()))
    con.commit()
    con.execute("ANALYZE")
    con.commit()
    con.close()
    tmp.replace(out)
    summary["seconds"] = round(time.time() - t0, 1)
    return summary
