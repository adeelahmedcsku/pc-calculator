#!/usr/bin/env python3
"""Re-open the cited row of a sample of factors from every source and check the value really comes from it.

Every factor of the library records where its value sits in the source file: file, sheet (or table) and row
(DECISIONS.md D-008). This script reads data/factor_library/factors.sqlite, picks up to --per-source factors of
each source (the same ones every run), re-opens the cited rows and writes data/factor_library/row_check.json and
row_check.csv. It never changes the library.

A sampled factor passes when its cited row holds
  value     the factor's value, directly or after a usual unit conversion (any power of ten, pounds, miles,
            gallons, short tons, BTU, cubic feet, kWh/MJ);
  detail    a number the factor records in its details, e.g. the CH4 and N2O rates a CO2e value is computed
            from, or the emissions and output a per-unit value divides;
  activity  words of the factor's activity name (compared on their first six letters, so "fertiliser" finds
            "fertilizers").
Weaker or failed results: "category" (only words of the publisher's category, which other rows of the same table
have too), "mismatch", and "error" (the file, sheet or row could not be read). "not checkable" means a format the
script does not re-open (ILCD XML, a JSON object without rows); it is reported but not counted. A source is
flagged when fewer than 90% of its checkable samples pass, or when many samples cite the same row and that row
does not hold their values (a parser that read the whole table before building its factors cites the last row it
read; a table with one column per year legitimately cites one row for many factors).

Run after build_factor_library.py (the readers are pulled in on the fly; the explorer build runs it for you):
    uv run --no-project --with openpyxl --with pyarrow --with python-calamine python scripts/check_factor_rows.py
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import math
import re
import sqlite3
import time
import zipfile
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LIBRARY = ROOT / "data" / "factor_library" / "factors.sqlite"
OUT_JSON = ROOT / "data" / "factor_library" / "row_check.json"
OUT_CSV = ROOT / "data" / "factor_library" / "row_check.csv"

# Mantissas (1 <= m < 10) of the conversion constants the parsers use, besides plain powers of ten
_CONST = [1.0, 4.5359237, 2.20462262, 1.609344, 6.21371192, 3.785411784, 2.64172052, 9.0718474, 1.10231131,
          3.6, 2.77777778, 1.05505585, 9.47817120, 3.41214163, 2.93071070, 2.83168466, 3.53146667, 1.016046909,
          9.84206528, 4.1868, 2.38845897]
PASS = ("value", "detail", "activity")


def _mantissa(x: float) -> float:
    x = abs(x)
    return x / 10 ** math.floor(math.log10(x))


_MANT = sorted({round(_mantissa(c), 9) for c in _CONST} | {round(_mantissa(1 / c), 9) for c in _CONST})


def _num(c):
    if isinstance(c, bool) or c is None:
        return None
    if isinstance(c, (int, float)):
        return float(c) if math.isfinite(c) else None
    s = str(c).strip().replace("−", "-").replace("\xa0", "").replace(" ", "")
    if not s:
        return None
    if re.fullmatch(r"-?\d{1,3}(\.\d{3})+,\d+", s):
        s = s.replace(".", "").replace(",", ".")
    elif re.fullmatch(r"-?\d+,\d+", s):
        s = s.replace(",", ".")
    else:
        s = s.replace(",", "")
    try:
        v = float(s)
    except ValueError:
        return None
    return v if math.isfinite(v) else None


def _nums(c) -> list[float]:
    n = _num(c)
    if n is not None:
        return [n]
    if isinstance(c, str):
        return [x for t in re.findall(r"-?\d+(?:[.,]\d+)*(?:[eE][-+]?\d+)?", c) if (x := _num(t)) is not None]
    return []


def value_match(v, nums: list[float]) -> bool:
    if v is None:
        return False
    if v == 0:
        return any(n == 0 for n in nums)
    for n in nums:
        if n == 0:
            continue
        m = _mantissa(v / n)
        if any(abs(m - k) / k < 2e-3 for k in _MANT) or abs(m - 10) < 2e-2:
            return True
    return False


def text_match(text: str, cells) -> bool:
    row = " ".join(str(c) for c in cells if c not in (None, "")).lower()
    words = re.findall(r"[a-zà-ÿ]{4,}", (text or "").lower())
    return bool(words) and sum(1 for w in words if w[:6] in row) >= max(1, len(words) // 2)


def _text_stream(raw_open):
    """A text stream over a CSV file, with the encoding guessed from its first 64 kB."""
    head = raw_open().read(65536)
    enc = "latin-1"
    for e in ("utf-8-sig", "cp1252"):
        try:
            head.decode(e)
            enc = e
            break
        except UnicodeDecodeError:
            continue
    first = head.decode(enc, "replace").split("\n", 1)[0]
    delim = max((";", ",", "\t", "|"), key=first.count)
    return io.TextIOWrapper(raw_open(), encoding=enc, errors="replace", newline=""), delim


def _json_node(data, path: str):
    node = data
    for part in re.findall(r"[^.\[\]]+|\[\d+\]", path or ""):
        node = node[int(part[1:-1])] if part.startswith("[") else node[part]
    return node


def _flat(x, out: list) -> list:
    if isinstance(x, dict):
        for v in x.values():
            _flat(v, out)
    elif isinstance(x, list):
        for v in x:
            _flat(v, out)
    else:
        out.append(x)
    return out


def fetch(places) -> dict:
    """Cells of every (file, table, row), reading each file once and keeping only the rows asked for."""
    by_file: dict = defaultdict(set)
    for f, t, r in places:
        by_file[f].add((t, r))
    out: dict = {}
    for file, wanted in by_file.items():
        path, _, member = file.partition("!")
        disk = ROOT / path
        ext = Path(member or path).suffix.lower()
        if not member and ext not in (".xlsx", ".xlsm", ".xls", ".ods", ".csv", ".txt", ".tsv", ".html", ".htm",
                                      ".json", ".parquet"):
            head = disk.read_bytes()[:8]  # a workbook saved without extension
            ext = ".xlsx" if head.startswith(b"PK") else ".xls" if head.startswith(b"\xd0\xcf") else ext
        try:
            if ext in (".xlsx", ".xlsm") and not member:
                import openpyxl

                with disk.open("rb") as fh:  # a file object: openpyxl refuses names without .xlsx
                    wb = openpyxl.load_workbook(fh, read_only=True, data_only=True)
                    for sheet in {t for t, _ in wanted}:
                        rows = {r for t, r in wanted if t == sheet and r}
                        for i, cells in enumerate(wb[sheet].iter_rows(values_only=True), start=1):
                            if i in rows:
                                out[(file, sheet, i)] = list(cells)
                            if i >= max(rows, default=0):
                                break
                    wb.close()
            elif ext in (".xls", ".xlsx", ".xlsm", ".ods"):
                from python_calamine import CalamineWorkbook

                wb = (CalamineWorkbook.from_filelike(io.BytesIO(zipfile.ZipFile(disk).read(member))) if member
                      else CalamineWorkbook.from_path(str(disk)))
                for sheet in {t for t, _ in wanted}:
                    rows = wb.get_sheet_by_name(sheet).to_python(skip_empty_area=False)
                    for t, r in wanted:
                        if t == sheet and r and r <= len(rows):
                            out[(file, sheet, r)] = list(rows[r - 1])
                    del rows
            elif ext == ".parquet":
                import pyarrow.parquet as pq

                pf = pq.ParquetFile(disk)
                rows = sorted({r for _, r in wanted if r})
                start = 0
                for b in range(pf.num_row_groups):
                    n = pf.metadata.row_group(b).num_rows
                    hit = [r for r in rows if start < r <= start + n]
                    if hit:
                        recs = pf.read_row_group(b).to_pylist()
                        for t, r in wanted:
                            if r in hit:
                                out[(file, t, r)] = list(recs[r - start - 1].values())
                        del recs
                    start += n
            elif ext in (".html", ".htm"):
                page = disk.read_text(encoding="utf-8", errors="replace")
                trs = re.findall(r"<tr[^>]*>(.*?)</tr>", page, re.S)
                for t, r in wanted:
                    if r and r <= len(trs):
                        out[(file, t, r)] = [re.sub(r"<[^>]+>", "", td).strip()
                                             for td in re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>", trs[r - 1], re.S)]
            elif ext == ".json":
                data = json.loads((zipfile.ZipFile(disk).read(member) if member else disk.read_bytes()).decode("utf-8-sig"))
                for t, r in wanted:
                    node = _json_node(data, t)
                    out[(file, t, r)] = _flat(node[r - 1] if r else node, [])
            elif ext in (".csv", ".txt", ".tsv", ""):
                z = zipfile.ZipFile(disk) if member else None
                stream, delim = _text_stream((lambda: z.open(member)) if z else (lambda: disk.open("rb")))
                rows = {r for _, r in wanted if r}
                last = max(rows, default=0)
                rd = csv.reader(stream, delimiter=delim)
                for rec in rd:
                    if rd.line_num in rows:
                        out[(file, None, rd.line_num)] = rec
                    if rd.line_num >= last:
                        break
                stream.close()
        except Exception as exc:  # noqa: BLE001 - reported per row as "not checkable"
            for t, r in wanted:
                out[(file, t, r)] = ["<error: " + repr(exc)[:120] + ">"]
        for t, r in wanted:  # a row past the end of its table
            if r and (file, t, r) not in out and ext in (".xlsx", ".xlsm", ".xls", ".ods", ".csv", ".txt", ".tsv", "",
                                                         ".parquet", ".html", ".htm"):
                out[(file, t, r)] = ["<error: row not found>"]
    return out


def check(item: dict, cells) -> str:
    if cells is None:
        return "not checkable"
    if len(cells) == 1 and str(cells[0]).startswith("<error"):
        return "error"
    nums = [n for c in cells for n in _nums(c)]
    if value_match(item["value"], nums):
        return "value"
    if any(value_match(d, nums) for d in item["detail_numbers"]):
        return "detail"
    if text_match(item["activity"], cells):
        return "activity"
    if text_match(item["category"], cells):
        return "category"
    return "mismatch"


def _detail_numbers(packed, schemas, texts) -> list[float]:
    """Numbers a factor records in its details (gas rates, totals it divides), without years and small integers."""
    if not packed:
        return []
    arr = json.loads(packed)
    out = []
    for (key, kind), v in zip(schemas[arr[0]], arr[1:]):
        if kind == 1 or isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v):
            continue
        if float(v).is_integer() and abs(v) <= 2100:
            continue  # years, table numbers, counts: they would match too easily
        out.append(float(v))
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--per-source", type=int, default=100, help="factors checked per source (default 100)")
    ap.add_argument("--library", type=Path, default=LIBRARY)
    args = ap.parse_args()
    t0 = time.time()
    con = sqlite3.connect(f"file:{args.library}?mode=ro", uri=True)
    if not any(r[1] == "source_file" for r in con.execute("PRAGMA table_info(factors)")):
        raise SystemExit(f"{args.library} records no source rows (schema before 3): rebuild it")
    schemas = [[tuple(p) for p in json.loads(k)] for (k,) in con.execute("SELECT keys FROM detail_schemas ORDER BY id")]
    texts = [v for (v,) in con.execute("SELECT value FROM detail_texts ORDER BY id")]
    sources = con.execute("SELECT d.id, d.value, COUNT(*), SUM(f.source_file IS NOT NULL) FROM factors f "
                          "JOIN dict d ON d.kind = 'src' AND d.id = f.src GROUP BY f.src ORDER BY d.value").fetchall()
    query = """
        SELECT f.id, sf.path, tb.value, f.source_row, f.value, a.value, c.value, f.detail
        FROM factors f
        JOIN combos cb ON cb.id = f.combo
        JOIN dict a ON a.kind = 'activity' AND a.id = cb.activity
        JOIN dict c ON c.kind = 'category' AND c.id = cb.category
        JOIN source_files sf ON sf.id = f.source_file
        LEFT JOIN dict tb ON tb.kind = 'table' AND tb.id = f.source_table
        WHERE f.src = ?
        ORDER BY (f.rowid * 2654435761) % 4294967296
        LIMIT ?"""
    report, totals = [], Counter()
    for src_id, src, n, located in sources:
        items = [{"id": fid, "place": (path, table, row), "value": value, "activity": act, "category": cat,
                  "detail_numbers": _detail_numbers(det, schemas, texts)}
                 for fid, path, table, row, value, act, cat, det in con.execute(query, (src_id, args.per_source))]
        cells = fetch({i["place"] for i in items})
        res: Counter = Counter()
        examples = []
        for i in items:
            got = cells.get(i["place"])
            c = i["result"] = check(i, got)
            res[c] += 1
            if c not in PASS and len(examples) < 5:
                examples.append({"factor": i["id"], "place": i["place"], "value": i["value"], "activity": i["activity"],
                                 "result": c, "cells": [str(x)[:40] for x in (got or []) if x not in (None, "")][:15]})
        del cells
        k = len(items)
        top = Counter(i["place"] for i in items).most_common(1)
        distinct = len({i["place"] for i in items})
        flags = []
        if located < n:
            flags.append(f"{n - located:,} factors without a source file")
        if k >= 20 and top and top[0][1] / k > 0.05 and distinct < 0.8 * k:
            same = [i for i in items if i["place"] == top[0][0]]
            if sum(1 for i in same if i["result"] == "value") < 0.9 * len(same):
                flags.append(f"{len(same)} of {k} samples cite the same row ({top[0][0][1] or ''} row {top[0][0][2]}) "
                             "and it does not hold their values")
        passed = sum(res[x] for x in PASS)
        checkable = k - res["not checkable"]
        if checkable and passed < 0.9 * checkable:
            flags.append(f"{passed} of {checkable} checkable samples pass")
        totals.update(res)
        totals["factors"] += n
        totals["located"] += located
        report.append({"source": src, "factors": n, "located": located, "checked": k, "distinct_rows": distinct,
                       **{x: res.get(x, 0) for x in ("value", "detail", "activity", "category", "mismatch", "error",
                                                     "not checkable")},
                       "flags": flags, "examples": examples})
        print(f"  {src:52} {n:>9,}  {dict(res)}" + (f"  FLAG: {'; '.join(flags)}" if flags else ""), flush=True)
    checked = sum(r["checked"] for r in report)
    summary = {"checked_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "library": args.library.relative_to(ROOT).as_posix()
               if args.library.is_relative_to(ROOT) else str(args.library),
               "library_built_at": dict(con.execute("SELECT key, value FROM meta")).get("built_at"),
               "sources": len(report), "factors": totals["factors"], "located": totals["located"],
               "with_row": con.execute("SELECT COUNT(*) FROM factors WHERE source_row IS NOT NULL").fetchone()[0],
               "checked": checked, **{x: totals[x] for x in ("value", "detail", "activity", "category", "mismatch",
                                                             "error", "not checkable")},
               "flagged": [r["source"] for r in report if r["flags"]], "seconds": round(time.time() - t0)}
    OUT_JSON.write_text(json.dumps({"summary": summary, "sources": report}, indent=1, ensure_ascii=False, default=str))
    with OUT_CSV.open("w", newline="", encoding="utf-8-sig") as fh:
        w = csv.writer(fh)
        cols = ["source", "factors", "located", "checked", "distinct_rows", "value", "detail", "activity", "category",
                "mismatch", "error", "not checkable", "flags"]
        w.writerow(cols)
        for r in report:
            w.writerow([r[c] if c != "flags" else "; ".join(r["flags"]) for c in cols])
    ok = sum(totals[x] for x in PASS)
    print(f"Wrote {OUT_JSON.relative_to(ROOT)} and {OUT_CSV.name}: {totals['located']:,} of {totals['factors']:,} "
          f"factors name their source file ({summary['with_row']:,} with a row number); {ok:,} of "
          f"{checked - totals['not checkable']:,} checkable rows hold the value, a recorded detail or the activity "
          f"({totals['value']:,} the value itself; {totals['not checkable']:,} not checkable); "
          f"{len(summary['flagged'])} sources flagged, {summary['seconds']} s")


if __name__ == "__main__":
    main()
