#!/usr/bin/env python3
"""Spend-based factors (kg CO2e per CAD) from the OpenIO-Canada v2.1 tables for 2016 and 2017.

CIRAIG published these two years only as model matrices (Zenodo record 5553377, CC BY 4.0), not as ready-made
factors: A (what each province-commodity buys from every other, per CAD of output), S (direct emissions per CAD)
and C (IMPACT World+ characterisation). As with EXIOBASE (scripts/exiobase_factors.py), the factor for buying one
CAD of a commodity includes its whole supply chain:

    total factor  M = C · S · (I - A)^-1          (basic prices, CAD of the table's year)

solved as (I - A)^T · M^T = (C · S)^T. CO2, CH4 and N2O are also kept unweighted (kg per CAD, supply chain), so
CO2e can be recalculated with another GWP set (DECISIONS.md, D-001). The script stops if the weighted gases differ
from the total by more than 0.5% in any row.

What v2.1 is (and how it differs from the v2.11 and v2.12 factor files):
  * basic prices (the published v2.11/v2.12 files are purchaser prices, with average trade and transport margins);
  * no capital goods (no endogenization);
  * international imports are modelled with Canadian technology (EXIOBASE linking came with v2.2);
  * IMPACT World+ midpoint v1.30, "Climate change, short term" (GWP100).

Output: data/free_sources/derived/openio_canada_v2_1_<year>.csv, one row per province x commodity.

Run (numpy and python-calamine only):
    uv run --no-project --with numpy --with python-calamine python -I scripts/openio_v21_factors.py \
        data/raw/openio_canada_v2_1/openIO2016.xlsx data/raw/openio_canada_v2_1/openIO2017.xlsx
"""

from __future__ import annotations

import ast
import csv
import os
import re
import sys
import time
from pathlib import Path

import numpy as np
from python_calamine import CalamineWorkbook

ROOT = Path(__file__).resolve().parent.parent
OUT = Path(os.environ.get("OPENIO_OUT") or ROOT / "data" / "free_sources" / "derived")
CLIMATE = ("Climate change, short term", "kg CO2 eq (short)")
GASES = {"Carbon dioxide": "co2", "Methane": "ch4", "Dinitrogen monoxide": "n2o"}
TOLERANCE = 0.005


def label(s) -> tuple:
    return tuple(ast.literal_eval(str(s)))


def num(x) -> float:
    return float(x) if isinstance(x, (int, float)) and not isinstance(x, bool) else 0.0


def main(path: str) -> None:
    t0 = time.time()
    wb = CalamineWorkbook.from_path(path)
    meta = {str(r[0]).strip(): r[1] for r in wb.get_sheet_by_name("metadata").to_python() if r and str(r[0]).strip()}
    year = int(float(meta["year"]))
    ghg_year = int(float(meta.get("GHG accounts", year)))

    # A: square, rows and columns are (province, commodity)
    rows = wb.get_sheet_by_name("A").iter_rows()
    cols = [label(c) for c in next(rows)[1:]]
    n = len(cols)
    A = np.zeros((n, n))
    for i, r in enumerate(rows):
        if label(r[0]) != cols[i]:
            sys.exit(f"A: row {i} is {r[0]!r}, expected {cols[i]!r}")
        A[i] = [num(x) for x in r[1:n + 1]]
    print(f"A {A.shape} read in {time.time() - t0:.0f}s", flush=True)

    # C: the climate row, with its factor for every stressor that has one
    crow = wb.get_sheet_by_name("C").to_python()
    stressors = [label(c) for c in crow[0][1:]]
    clim = next(r for r in crow[1:] if label(r[0]) == CLIMATE)
    cf = {s: num(v) for s, v in zip(stressors, clim[1:]) if num(v)}
    gases_cf, others = {}, {}
    for (prov, name, comp), v in cf.items():
        g = GASES.get(name) if comp == "Air" else None
        if g is None:  # NPRI halocarbons and the like: kept as one part, already weighted (kg CO2e)
            others[name] = v
            continue
        if gases_cf.setdefault(g, v) != v:
            sys.exit(f"{g} has different climate factors by province ({gases_cf[g]} vs {v})")
    print("climate factors (kg CO2 eq per kg):", gases_cf, f"plus {len(others)} other substances", flush=True)

    # S: only the stressors with a climate factor
    rows = wb.get_sheet_by_name("S").iter_rows()
    if [label(c) for c in next(rows)[1:]] != cols:
        sys.exit("S columns differ from A")
    parts = {g: np.zeros(n) for g in gases_cf}
    other = np.zeros(n)
    other_share: dict[str, float] = {}
    for r in rows:
        s = label(r[0])
        if s not in cf:
            continue
        v = np.array([num(x) for x in r[1:n + 1]])
        g = GASES.get(s[1]) if s[2] == "Air" else None
        if g:
            parts[g] += v
        else:
            other += cf[s] * v
            other_share[s[1]] = other_share.get(s[1], 0.0) + float((cf[s] * v).sum())
    direct = sum(gases_cf[g] * parts[g] for g in parts) + other
    top = sorted(other_share.items(), key=lambda kv: -abs(kv[1]))[:5]
    print(f"other substances: {float(other.sum()) / float(direct.sum()):.2%} of the summed direct intensities; "
          f"largest {[(k, round(v, 3)) for k, v in top]}", flush=True)
    parts["other"] = other
    gases_cf["other"] = 1.0

    # Y: total final demand per row, for each commodity's output (to drop cells with no production)
    rows = wb.get_sheet_by_name("Y").iter_rows()
    next(rows)
    y = np.zeros(n)
    for i, r in enumerate(rows):
        if label(r[0]) != cols[i]:
            sys.exit(f"Y: row {i} is {r[0]!r}, expected {cols[i]!r}")
        y[i] = sum(num(x) for x in r[1:])

    lhs = np.eye(n) - A
    x = np.linalg.solve(lhs, y)
    groups = list(parts)
    stack = np.vstack([direct, *(parts[g] for g in groups)])
    M = np.linalg.solve(lhs.T, stack.T).T
    print(f"solved {n} x {n} in {time.time() - t0:.0f}s", flush=True)

    total = M[0]
    rebuilt = sum(gases_cf[g] * M[1 + k] for k, g in enumerate(groups))
    nz = total != 0
    rel = np.abs(rebuilt[nz] - total[nz]) / np.abs(total[nz])
    bad = int((rel > TOLERANCE).sum())
    print(f"weighted gases vs total in {int(nz.sum()):,} non-zero rows: max relative difference {rel.max():.1e}", flush=True)
    if bad:
        sys.exit(f"{bad} rows where the gases do not add up to the total; not writing the CSV")

    OUT.mkdir(parents=True, exist_ok=True)
    dest = OUT / f"openio_canada_v2_1_{year}.csv"
    with dest.open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["province", "commodity", "ghg_total_kg_per_cad", "ghg_direct_kg_per_cad",
                    *[f"{g}_kgco2e_per_cad" if g == "other" else f"{g}_kg_per_cad" for g in groups],
                    "output_cad", "year", "ghg_accounts_year", "climate_factors"])
        cf_text = ", ".join(f"{g.upper()} {gases_cf[g]:g}" for g in groups if g != "other") + \
            f"; {len(others)} other substances (halocarbons from NPRI) as published in CO2e"
        for k, (prov, com) in enumerate(cols):
            w.writerow([prov, com, f"{total[k]:.6g}", f"{direct[k]:.6g}", *[f"{M[1 + j][k]:.6g}" for j in range(len(groups))],
                        f"{x[k]:.6g}", year, ghg_year, cf_text])
    print(f"wrote {dest}: {n:,} rows ({time.time() - t0:.0f}s)")


if __name__ == "__main__":
    for p in sys.argv[1:]:
        main(p)
