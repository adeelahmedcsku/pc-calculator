"""Write the factor library as CSV files, grouped by type of factor and topic.

One folder per type of factor (the explorer's "Method": activity-based, life-cycle, spend-based, grid
intensity, intensity per value added), and one file per topic inside it (fuels, electricity, freight
transport, ...). Every file has the same columns, so files can be joined again. Open CEDA's price-year
conversions are included as rows of their own, with ``based_on`` naming the published factor.

Files are UTF-8 with a byte-order mark, so spreadsheet programs read accents correctly. The largest file
(spend-based materials and products) stays under a spreadsheet's 1,048,576-row limit; a group that grows past
it is split by source.
"""

from __future__ import annotations

import csv
import json
import re
import sqlite3
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from .library import FactorLibrary

MAX_ROWS = 1_048_000  # spreadsheet limit (1,048,576) minus a margin for the header

COLUMNS = [
    "factor_id", "type", "topic", "nace_rev2_1_section", "nace_rev2_1_division", "nace_rev2_1_title",
    "nace_rev2_1_classes", "nace_rev2_1_classes_basis", "nace_rev2_1_other", "nace_rev2_division", "nace_rev2_title",
    "source_id", "source_name", "category", "activity", "region", "year", "kg_co2e_per_unit", "unit",
    "gas_basis", "gwp_set", "scope", "co2_kg_per_unit", "ch4_kg_per_unit", "n2o_kg_per_unit",
    "use_with_care", "negative", "negative_note", "reporting_note", "based_on", "licence",
    "source_file", "source_table", "source_row", "details",
]
COL_YEAR, COL_VALUE, COL_BASED_ON = COLUMNS.index("year"), COLUMNS.index("kg_co2e_per_unit"), COLUMNS.index("based_on")
# Detail keys that have a column of their own, or are long method texts (kept in the library and explorer).
_SKIP_DETAIL = {"Use with care", "Negative value", "Reporting", "Gases", "GWP", "GWP basis of the total",
                "GWP of the total"}
_MAX_DETAIL_TEXT = 120


def slug(text: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "_", text.lower().replace("&", "and")).strip("_")
    return s or "other"


def _short_details(detail: dict[str, Any]) -> str:
    keep = {k: v for k, v in detail.items()
            if k not in _SKIP_DETAIL and not re.search(r"\b(CO2|CH4|N2O)\b.*unweighted", k)
            and v not in (None, "") and not (isinstance(v, str) and len(v) > _MAX_DETAIL_TEXT)}
    return json.dumps(keep, ensure_ascii=False, separators=(",", ":")) if keep else ""


_QUERY = """
SELECT f.rowid, f.id, s.value AS src, f.nace_rev2, f.nace, c.value AS category, a.value AS activity, r.value AS region,
       f.year, f.value, u.value AS unit, sc.value AS scope, f.gas_basis, f.gwp_set, f.gases, f.negative, f.detail,
       {place}, {class_set}
FROM factors f
JOIN combos cb ON cb.id = f.combo
JOIN dict s ON s.kind = 'src' AND s.id = f.src
JOIN dict c ON c.kind = 'category' AND c.id = cb.category
JOIN dict a ON a.kind = 'activity' AND a.id = cb.activity
JOIN dict r ON r.kind = 'region' AND r.id = f.region
JOIN dict u ON u.kind = 'unit' AND u.id = f.unit
JOIN dict sc ON sc.kind = 'scope' AND sc.id = f.scope
{place_join}
WHERE f.method = ? AND f.topic = ? {src_filter}
ORDER BY s.value, c.value, a.value, r.value, f.year
"""


def export_csv(library: FactorLibrary, out_dir: Path, log: Callable[[str], None] = print,
               nace_list_check: list[dict] | None = None) -> dict[str, Any]:
    """Write all factors of ``library`` to ``out_dir``. Returns what was written.

    ``nace_list_check`` (rows from scripts/nace_rev2_1.py check_owner_list) is written to
    ``nace/nacecode_list_check.csv``: the project's own NACE list checked against the official lists.
    """
    t0 = time.time()
    out_dir.mkdir(parents=True, exist_ok=True)
    con: sqlite3.Connection = library._con
    d = library._dicts
    sources = library._sources
    titles = library._nace_titles
    parent = library._nace_parent
    nace_map = library._nace_map
    groups = con.execute("SELECT f.method, f.topic, COUNT(*) FROM factors f GROUP BY 1, 2").fetchall()
    conv = {(m, t): n for m, t, n in con.execute(
        "SELECT f.method, f.topic, COUNT(*) FROM price_years p JOIN factors f ON f.rowid = p.factor GROUP BY 1, 2")}
    index_rows: list[dict[str, Any]] = []
    written: set[Path] = set()
    # where each value sits in its source file (D-008); a library built before 2026-12-08 does not say
    place = "sf.path, tb.value, f.source_row" if library._has_place else "NULL, NULL, NULL"
    place_join = ("LEFT JOIN source_files sf ON sf.id = f.source_file\n"
                  "LEFT JOIN dict tb ON tb.kind = 'table' AND tb.id = f.source_table") if library._has_place else ""

    class_set = "f.class_set" if library._has_classes else "NULL"

    def write(path: Path, method: int, topic: int, src_ids: list[int] | None) -> tuple[int, set[str]]:
        n, seen = 0, set()
        src_filter = f"AND f.src IN ({','.join(str(i) for i in src_ids)})" if src_ids else ""
        with path.open("w", newline="", encoding="utf-8-sig") as fh:
            w = csv.writer(fh)
            w.writerow(COLUMNS)
            for r in con.execute(_QUERY.format(src_filter=src_filter, place=place, place_join=place_join,
                                               class_set=class_set),
                                 (method, topic)):
                detail = library._detail(r[16])
                gases = json.loads(r[14]) if r[14] else {}
                s = sources.get(r[2], {})
                rev2 = r[3] if r[3] and r[3] != "–" else ""
                n21 = r[4] or ""
                classes, classes_basis = library._class_sets.get(r[20], ([], ""))
                base = [r[1], d["method"][method], d["topic"][topic], parent.get(("2.1", n21), "") if n21 else "", n21,
                        titles.get(("2.1", n21), "") if n21 else "", " ".join(classes), classes_basis,
                        " ".join(t for t in nace_map.get(rev2, []) if t != n21), rev2,
                        titles.get(("2", rev2), "") if rev2 else "", r[2], s.get("name") or "",
                        r[5], r[6], r[7], r[8], f"{r[9]:.6g}", r[10], r[12] or "not recorded", r[13] or "", r[11],
                        gases.get("co2", ""), gases.get("ch4", ""), gases.get("n2o", ""),
                        detail.get("Use with care", ""), r[15] or "", detail.get("Negative value", ""),
                        detail.get("Reporting", ""), "", s.get("license") or "", r[17] or "", r[18] or "",
                        r[19] or "", _short_details(detail)]
                w.writerow(base)
                n += 1
                seen.add(r[2])
                for py, pv in con.execute("SELECT year, value FROM price_years WHERE factor = ? ORDER BY year", (r[0],)):
                    row = list(base)
                    row[0], row[COL_YEAR], row[COL_VALUE] = f"{r[1]}@{py}", py, f"{pv:.6g}"
                    row[COL_BASED_ON] = r[1]
                    w.writerow(row)
                    n += 1
        return n, seen

    for method, topic, n in sorted(groups, key=lambda g: (d["method"][g[0]], d["topic"][g[1]])):
        total = n + conv.get((method, topic), 0)
        folder = out_dir / slug(d["method"][method])
        folder.mkdir(exist_ok=True)
        parts: list[tuple[Path, list[int] | None]]
        if total <= MAX_ROWS:
            parts = [(folder / f"{slug(d['topic'][topic])}.csv", None)]
        else:  # too long for a spreadsheet: one file per source
            srcs = [s for (s,) in con.execute("SELECT DISTINCT src FROM factors WHERE method = ? AND topic = ?",
                                              (method, topic))]
            parts = [(folder / f"{slug(d['topic'][topic])}__{d['src'][s]}.csv", [s]) for s in srcs]
        for path, src_ids in parts:
            rows, seen = write(path, method, topic, src_ids)
            written.add(path)
            index_rows.append({"file": path.relative_to(out_dir).as_posix(), "type": d["method"][method],
                               "topic": d["topic"][topic], "factors": rows, "sources": len(seen),
                               "source_ids": " ".join(sorted(seen)), "bytes": path.stat().st_size})
            log(f"  {path.relative_to(out_dir)}: {rows:,} factors")

    nace_written = _write_nace_files(con, out_dir / "nace", log)
    if nace_written and library._has_classes:
        nace_written.add(_write_class_coverage(library, out_dir / "nace", log))
    if nace_written and nace_list_check:
        path = out_dir / "nace" / "nacecode_list_check.csv"
        with path.open("w", newline="", encoding="utf-8-sig") as fh:
            w = csv.DictWriter(fh, fieldnames=list(nace_list_check[0]))
            w.writeheader()
            w.writerows(nace_list_check)
        nace_written.add(path)
        log(f"  nace/{path.name}: {len(nace_list_check):,} codes checked")
    written |= nace_written
    for old in out_dir.glob("*/*.csv"):  # files of groups that no longer exist
        if old not in written:
            old.unlink()
    with (out_dir / "index.csv").open("w", newline="", encoding="utf-8-sig") as fh:
        w = csv.DictWriter(fh, fieldnames=list(index_rows[0]))
        w.writeheader()
        w.writerows(index_rows)
    with (out_dir / "sources.csv").open("w", newline="", encoding="utf-8-sig") as fh:
        w = csv.writer(fh)
        w.writerow(["source_id", "name", "publisher", "region", "year", "licence", "link", "factors", "gas_basis",
                    "gas_basis_evidence"])
        for key, s in sorted(sources.items()):
            if s.get("factors"):
                w.writerow([key, s.get("name"), s.get("publisher"), s.get("region"), s.get("year"), s.get("license"),
                            s.get("link"), s.get("factors"), s.get("gas_basis") or "", s.get("gas_basis_evidence") or ""])
    if library._has_place:  # every source file the factors were read from, with its SHA-256 (D-008)
        with (out_dir / "source_files.csv").open("w", newline="", encoding="utf-8-sig") as fh:
            w = csv.writer(fh)
            w.writerow(["file", "sha256", "bytes", "modified", "factors"])
            w.writerows(con.execute("SELECT path, sha256, bytes, modified, factors FROM source_files ORDER BY path"))
    total = sum(r["factors"] for r in index_rows)
    summary = {"files": len(index_rows), "factors": total, "bytes": sum(r["bytes"] for r in index_rows),
               "seconds": round(time.time() - t0, 1), "index": index_rows,
               "nace_files": sorted(p.name for p in nace_written)}
    (out_dir / "README.md").write_text(_readme(library, summary), encoding="utf-8")
    return summary


NACE_FILES = {
    "nace_rev2_1.csv": "The official NACE Rev. 2.1 list (Eurostat): every section, division, group and class, with its "
                       "level, section, parent and English and German titles. This is the NACE the factor library uses.",
    "nace_rev2_1_titles.csv": "Every NACE Rev. 2.1 heading in the 24 languages of Eurostat's file, as published.",
    "nace_rev2_1_notes.csv": "Eurostat's explanatory notes for every NACE Rev. 2.1 heading: what it includes, also "
                             "includes and excludes, and implementation rules.",
    "nace_rev2.csv": "The official NACE Rev. 2 list (used until 2024), read from Eurostat's correspondence table.",
    "nace_rev2_1_class_coverage.csv": "Each of the NACE Rev. 2.1 classes with the number of factors linked to it.",
    "nace_rev2_to_rev2_1.csv": "Eurostat's official correspondence table NACE Rev. 2 -> Rev. 2.1, every level.",
}


def _write_nace_files(con: sqlite3.Connection, folder: Path, log: Callable[[str], None]) -> set[Path]:
    """The official NACE reference tables of the library, as CSV (DECISIONS.md D-006)."""
    try:
        if not con.execute("SELECT COUNT(*) FROM nace_titles").fetchone()[0]:
            return set()
    except sqlite3.OperationalError:  # a library built before schema 2
        return set()
    folder.mkdir(parents=True, exist_ok=True)

    def section_of(rev: str) -> dict[str, str]:
        parents = dict(con.execute("SELECT code, parent FROM nace WHERE rev = ?", (rev,)))
        out = {}
        for code in parents:
            c = code
            while parents.get(c):
                c = parents[c]
            out[code] = c
        return out

    queries = {
        "nace_rev2_1.csv": (["code", "level", "section", "parent", "title_en", "title_de"],
                            "SELECT n.code, n.level, n.parent, n.title, (SELECT title FROM nace_titles t WHERE t.rev = '2.1' "
                            "AND t.code = n.code AND t.lang = 'de') FROM nace n WHERE n.rev = '2.1'", "2.1"),
        "nace_rev2_1_titles.csv": (["code", "language", "title"],
                                   "SELECT code, lang, title FROM nace_titles WHERE rev = '2.1'", None),
        "nace_rev2_1_notes.csv": (["code", "includes", "includes_also", "excludes", "implementation_rule"],
                                  "SELECT code, includes, includes_also, excludes, implementation_rule FROM nace_notes "
                                  "WHERE rev = '2.1'", None),
        "nace_rev2.csv": (["code", "level", "section", "parent", "title"],
                          "SELECT code, level, parent, title FROM nace WHERE rev = '2'", "2"),
        "nace_rev2_to_rev2_1.csv": (["level", "rev2_code", "rev2_title", "rev2_1_code", "rev2_1_title", "common_content",
                                     "rev2_1_codes_linked", "type_of_mapping", "type_of_correspondence"],
                                    "SELECT * FROM nace_correspondence", None),
    }
    order = {"section": 0, "division": 1, "group": 2, "class": 3}
    written = set()
    for name, (head, sql, rev) in queries.items():
        rows = con.execute(sql).fetchall()
        if rev:  # insert the section letter after the level
            sec = section_of(rev)
            rows = [(r[0], r[1], sec.get(r[0], ""), *r[2:]) for r in rows]
            rows.sort(key=lambda r: (r[2], order.get(r[1], 9) > 0, r[0]))
        path = folder / name
        with path.open("w", newline="", encoding="utf-8-sig") as fh:
            w = csv.writer(fh)
            w.writerow(head)
            w.writerows(rows)
        written.add(path)
        log(f"  nace/{name}: {len(rows):,} rows")
    return written


def class_coverage(library: FactorLibrary) -> list[dict[str, Any]]:
    """Every NACE Rev. 2.1 class with the number of factors that reach it, published rows only (DECISIONS.md D-014).

    ``coverage`` is "own factors" (at least one factor linked to this class alone), "shared factors" (only factors
    that cover other classes too), "division only" (the class has none, its division does) or "none".
    """
    per_set = {r["id"]: (r["classes"].split(), r["factors"]) for r in library._q("SELECT * FROM class_sets")}
    types: dict[str, set[str]] = {}
    for r in library._q("SELECT DISTINCT f.class_set AS s, d.value AS type FROM factors f JOIN dict d ON "
                        "d.kind = 'method' AND d.id = f.method WHERE f.class_set IS NOT NULL"):
        for c in per_set[r["s"]][0]:
            types.setdefault(c, set()).add(r["type"])
    divisions = {r["nace"]: r["n"] for r in library._q("SELECT nace, COUNT(*) AS n FROM factors GROUP BY nace")}
    out = []
    for r in library._q("SELECT code, title FROM nace WHERE rev = '2.1' AND level = 'class' ORDER BY code"):
        c = r["code"]
        alone = sum(n for cc, n in per_set.values() if cc == [c])
        shared = sum(n for cc, n in per_set.values() if c in cc and len(cc) > 1)
        div = divisions.get(c[:2], 0)
        out.append({"code": c, "title": r["title"],
                    "coverage": "own factors" if alone else "shared factors" if shared else "division only" if div else "none",
                    "factors_for_this_class_only": alone, "factors_shared_with_other_classes": shared,
                    "factors_in_the_division": div, "types": "; ".join(sorted(types.get(c, ())))})
    return out


def _write_class_coverage(library: FactorLibrary, folder: Path, log: Callable[[str], None]) -> Path:
    rows = class_coverage(library)
    path = folder / "nace_rev2_1_class_coverage.csv"
    with path.open("w", newline="", encoding="utf-8-sig") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]) if rows else ["code"])
        w.writeheader()
        w.writerows(rows)
    log(f"  nace/{path.name}: {len(rows):,} classes, {sum(r['coverage'] in ('own factors', 'shared factors') for r in rows):,} "
        "with linked factors")
    return path


_COLUMN_NOTES = {
    "factor_id": "Stable id. Use it as `factor_id` in an activity record. `<id>@<year>` is an Open CEDA price-year conversion.",
    "type": "Type of factor (the explorer's Method).",
    "topic": "What the factor is about (fuels, electricity, freight transport, ...).",
    "nace_rev2_1_section": "Section of the official NACE Rev. 2.1 (Eurostat), the NACE of the factor library.",
    "nace_rev2_1_division": "NACE Rev. 2.1 division (two digits); empty when no activity fits.",
    "nace_rev2_1_title": "Official title of the NACE Rev. 2.1 division.",
    "nace_rev2_1_classes": "NACE Rev. 2.1 classes (four digits) the source's own code or name points to; several when the "
                           "source covers several, empty when it is too general (DECISIONS.md D-014).",
    "nace_rev2_1_classes_basis": "How the classes were found: official tables, official tables with a reviewed choice, "
                                 "reviewed category or name, words, or the only class of the division.",
    "nace_rev2_1_other": "Other NACE Rev. 2.1 divisions that part of the factor's Rev. 2 division moved to.",
    "nace_rev2_division": "The factor's NACE Rev. 2 division (the version used until 2024).",
    "nace_rev2_title": "Official title of the NACE Rev. 2 division.",
    "source_id": "Source id; details in sources.csv.",
    "source_name": "Name of the source.",
    "category": "The source's own category path.",
    "activity": "What the factor measures.",
    "region": "Country, region or zone.",
    "year": "Year of the factor; for spend-based factors, the price year.",
    "kg_co2e_per_unit": "kg CO2e per unit (kg CO2 where gas_basis says CO2 only), 6 significant digits.",
    "unit": "The unit, as the publisher labels it.",
    "gas_basis": "CO2 only, CH4 and N2O only, CO2e, CO2e (fossil only), or not recorded (DECISIONS.md D-002).",
    "gwp_set": "GWP set of the published value, where recorded or found by checking the gas split.",
    "scope": "The scope the publisher gives.",
    "co2_kg_per_unit": "Unweighted kg CO2 per unit, where the source gives the gases and they explain the total.",
    "ch4_kg_per_unit": "Unweighted kg CH4 per unit (same condition).",
    "n2o_kg_per_unit": "Unweighted kg N2O per unit (same condition).",
    "use_with_care": "Why the factor is marked 'use with care', if it is.",
    "negative": "For negative values: removal, avoided, stage, rounding, use with care (DECISIONS.md D-004).",
    "negative_note": "Why the value is negative.",
    "reporting_note": "How to report it (removals and avoided emissions never reduce an emissions total).",
    "based_on": "For Open CEDA price-year conversions: the published factor converted.",
    "licence": "Licence of the source.",
    "source_file": "File the value was read from, relative to ghg-calculator/ (\"archive.zip!member\" for a file in a "
                   "zip archive); its SHA-256 is in source_files.csv (DECISIONS.md D-008).",
    "source_table": "Sheet of the workbook (or JSON path, or HTML table) holding the value; empty for a CSV file.",
    "source_row": "Row number a spreadsheet program shows (CSV: the line number, header = 1). Where a factor combines "
                  "several rows, this is the first or the total row and `details` lists all of them as \"Source rows\".",
    "details": "The source's other short details, as JSON.",
}


def _readme(library: FactorLibrary, summary: dict[str, Any]) -> str:
    meta = library.meta
    lines = [
        "# Emission factors as CSV, grouped by type",
        "",
        f"Every factor of the factor library: {summary['factors']:,} factors in {summary['files']} files "
        f"({summary['bytes'] / 1e6:,.0f} MB). Library built {meta.get('built_at')} from "
        f"`{meta.get('explorer_page')}`; written by `uv run ghg library export-csv` "
        "(or `scripts/export_factor_csvs.py`). Do not edit these files by hand: they are rewritten on export.",
        "",
        "- One folder per type of factor, one file per topic. All files have the same columns.",
        "- `index.csv` lists every file with its type, topic, number of factors and sources.",
        "- `sources.csv` lists the sources, with publisher, licence, link and gas basis.",
        "- `source_files.csv` lists every file the factors were read from, with its SHA-256, size and date, so "
        "anyone can check they open the same file. With `source_file`, `source_table` and `source_row` they can find "
        "each number again (DECISIONS.md D-008).",
        "- Open CEDA factors appear once per price year (rows whose `based_on` is set), as in the explorer.",
        "- Files are UTF-8 with a byte-order mark, so spreadsheet programs show accents correctly.",
        "",
        "## Files",
        "",
        "| File | Type | Topic | Factors | Sources |",
        "|---|---|---|---:|---:|",
    ]
    for r in summary["index"]:
        lines.append(f"| `{r['file']}` | {r['type']} | {r['topic']} | {r['factors']:,} | {r['sources']} |")
    if summary.get("nace_files"):
        lines += ["", "## NACE reference files (`nace/`)", "",
                  "The factor library uses the official NACE Rev. 2.1 list (Eurostat). These files hold it, with the "
                  "official Rev. 2 list and the correspondence table between them (DECISIONS.md D-006).", "",
                  "| File | What it holds |", "|---|---|"]
        lines += [f"| `nace/{k}` | {v} |" for k, v in NACE_FILES.items() if k in summary["nace_files"]]
        if "nacecode_list_check.csv" in summary["nace_files"]:
            lines += ["| `nace/nacecode_list_check.csv` | Each code of the project's own NACE list "
                      "(`data/nacecode_*.csv`) checked against the official lists, with the Rev. 2.1 code to use "
                      "where it differs. |"]
    lines += ["", "## Columns", "", "| Column | Meaning |", "|---|---|"]
    lines += [f"| `{c}` | {_COLUMN_NOTES.get(c, '')} |" for c in COLUMNS]
    lines += ["", "Licences differ by source (see `sources.csv`). Check a source's licence before you publish its "
              "factors or anything derived from them.", ""]
    return "\n".join(lines)
