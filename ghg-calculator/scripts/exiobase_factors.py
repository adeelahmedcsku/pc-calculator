#!/usr/bin/env python3
"""Turn an EXIOBASE 3 input-output zip into spend-based emission factors (kg CO2e per EUR).

EXIOBASE does not publish ready-made "per euro" factors. It publishes the economy as
matrices: A (what each product needs from every other product, per EUR of output) and
S (what is emitted directly, per EUR of output). The factor for buying one euro of a
product has to include its whole supply chain:

    total factor  M = S · (I - A)^-1          (cradle to gate, basic prices)

This is solved as (I - A)^T · M^T = S^T, which is quicker and more exact than inverting
the 9,800 x 9,800 matrix. When the zip also ships the published multipliers (impacts/M.txt),
the script compares the two and reports the difference.

Gases are kept unweighted as well (kg per EUR, supply chain), so the software can recalculate
CO2e with any GWP set (see DECISIONS.md, D-001). Which stressors the published GHG account
counts, and with what weight, is not documented in the zip, so it is recovered with an exact
least-squares fit of the account against every greenhouse-gas stressor. For EXIOBASE 3.8.2's
AR5 account the fit gives CO2 1, CH4 28, N2O 265, SF6 23,500 and HFC/PFC 1 (already CO2e), and
it also counts "CO2 - waste - biogenic - air" with weight 1, so biogenic CO2 from waste
treatment is part of that total. It gets its own column, because the GHG Protocol reports
biogenic CO2 separately. HFCs and PFCs are only published as kg CO2e, so they stay weighted.
The script stops if the weighted parts differ from the total by more than 0.5% in any row.

Output: data/free_sources/derived/exiobase_3_8_2_<pxp|ixi>_<year>.csv, one row per
product (or industry) x region.

Run (numpy and pandas only for this script):
    uv run --no-project --with numpy --with pandas python scripts/exiobase_factors.py \
        data/raw/exiobase_3_8_2_pxp/IOT_2022_pxp.zip
"""

from __future__ import annotations

import io
import os
import re
import sys
import time
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
OUT = Path(os.environ.get("EXIO_OUT") or ROOT / "data" / "free_sources" / "derived")


def member(z: zipfile.ZipFile, path: str) -> str | None:
    """A member by its path ending (the zip has a top folder such as IOT_2022_pxp/)."""
    hits = [n for n in z.namelist() if n.endswith(path)]
    return min(hits, key=len) if hits else None


def table(z: zipfile.ZipFile, path: str, header_rows: int, index_cols: int) -> pd.DataFrame:
    with z.open(member(z, path)) as f:
        return pd.read_csv(io.TextIOWrapper(f, encoding="utf-8"), sep="\t", header=list(range(header_rows)),
                           index_col=list(range(index_cols)), low_memory=False)


def names(index: pd.Index) -> list[str]:
    return [str(i[0] if isinstance(i, tuple) else i) for i in index]


# Gas groups for the output columns: (column, stressor-name pattern, unit EXIOBASE uses).
# First match wins, so biogenic CO2 is taken before the other CO2 rows.
GROUPS = [
    ("co2_biogenic", r"^CO2 - .*biogenic", "kg"),
    ("co2", r"^CO2 - ", "kg"),
    ("ch4", r"^CH4 - ", "kg"),
    ("n2o", r"^N2O - ", "kg"),
    ("sf6", r"^SF6\b", "kg"),
    ("hfc_pfc", r"^(HFC|PFC)\b", "kg CO2-eq"),
]
TOLERANCE = 0.005  # weighted parts must equal the total within 0.5% in every non-zero row


def group_of(stressor: str) -> str | None:
    return next((g for g, pat, _ in GROUPS if re.search(pat, stressor)), None)


def gwp_basis(account: str, w: dict[str, float]) -> str:
    """Name the GWP set from the account name, with the weights recovered from the data."""
    parts = [f"CH4 {w.get('ch4', 0):g}", f"N2O {w.get('n2o', 0):g}", f"SF6 {w.get('sf6', 0):,.0f}",
             "HFC and PFC as published in CO2e"]
    if w.get("co2_biogenic"):
        parts.append("includes biogenic CO2 from waste")
    weights = "; ".join([", ".join(parts[:3]), *parts[3:]])
    if re.search(r"AR5", account) and (w.get("ch4"), w.get("n2o")) == (28, 265):
        return f"AR5 ({weights})"
    if re.search(r"IPCC,? 2007|AR4", account) and (w.get("ch4"), w.get("n2o")) == (25, 298):
        return f"AR4 ({weights})"
    return f"as published in '{account}' ({weights})"


def main(zip_path: str) -> None:
    zp = Path(zip_path)
    m = re.search(r"IOT_(\d{4})_(pxp|ixi)", zp.name)
    year, kind = (int(m.group(1)), m.group(2)) if m else (None, "pxp")
    t0 = time.time()
    with zipfile.ZipFile(zp) as z:
        print("members:", sorted(n for n in z.namelist() if not n.endswith("/"))[:60], flush=True)
        A = table(z, "/A.txt", 2, 2)
        print(f"A {A.shape} read in {time.time() - t0:.0f}s", flush=True)
        x = table(z, "/x.txt", 1, 2).iloc[:, 0].to_numpy(dtype=float)

        def ext(folder: str) -> pd.DataFrame:
            if member(z, f"{folder}/S.txt"):
                df = table(z, f"{folder}/S.txt", 2, 1)
            else:  # build S from F / x
                F = table(z, f"{folder}/F.txt", 2, 1)
                df = F.div(np.where(x == 0, np.nan, x), axis=1).fillna(0.0)
            df.columns = A.columns
            return df

        S_imp, S_sat = ext("impacts"), ext("satellite")
        sat_units = {}  # stressor -> unit, e.g. "SF6 - air" -> "kg", "HFC - air" -> "kg CO2-eq"
        if member(z, "satellite/unit.txt"):
            for line in z.read(member(z, "satellite/unit.txt")).decode("utf-8").splitlines():
                parts = line.split("\t")
                if len(parts) >= 2:
                    sat_units[parts[0].strip()] = parts[-1].strip()
        M_pub = None
        if member(z, "impacts/M.txt"):
            M_pub = table(z, "impacts/M.txt", 2, 1)
            M_pub.columns = A.columns

    ghg_rows = [n for n in names(S_imp.index) if re.search(r"^GHG emissions", n, re.I)]
    print("GHG rows in impacts:", ghg_rows, flush=True)
    pref = [n for n in ghg_rows if re.search(r"AR5", n)] or [n for n in ghg_rows if re.search(r"GWP100", n)]
    if not pref:
        sys.exit("no GHG GWP100 row in impacts")
    account = pref[0]
    ghg_direct = S_imp.loc[account].to_numpy(dtype=float)
    if ghg_direct.ndim > 1:
        ghg_direct = ghg_direct[0]

    # Which stressors does the account count, and with what weight? Exact least-squares fit of the
    # account's direct row against every greenhouse-gas stressor (9,800 columns, about 20 unknowns).
    cand = [n for n in names(S_sat.index) if group_of(n)]
    for n in cand:
        unit = next(u for g, _, u in GROUPS if g == group_of(n))
        if sat_units and sat_units.get(n, "").lower() != unit.lower():
            sys.exit(f"unexpected unit for {n!r}: {sat_units.get(n)!r} (expected {unit!r})")
    X = S_sat.loc[cand].to_numpy(dtype=float)
    scale = np.abs(X).max(axis=1)
    scale[scale == 0] = 1.0
    w, *_ = np.linalg.lstsq((X / scale[:, None]).T, ghg_direct, rcond=None)
    w = w / scale
    resid = np.abs(w @ X - ghg_direct).sum() / np.abs(ghg_direct).sum()
    if resid > 1e-6:
        sys.exit(f"the greenhouse-gas stressors do not explain '{account}' (relative residual {resid:.2e})")
    weight: dict[str, float] = {}
    counted: dict[str, list[str]] = {g: [] for g, _, _ in GROUPS}
    for n, wi, row in zip(cand, w, X):
        g = group_of(n)
        if not row.any():
            continue  # an empty stressor says nothing about its weight
        if abs(wi) < 1e-6 * max(1.0, abs(wi)):
            print(f"  not counted by the account: {n}")
            continue
        wr = float(np.round(wi, 3))
        if abs(wi - round(wi)) < 1e-4 * max(1.0, abs(wi)):  # tiny SF6 amounts leave fit noise like 23,499.998
            wr = float(round(wi))
        wr = int(wr) if wr == int(wr) else wr
        if g in weight and weight[g] != wr:
            sys.exit(f"stressors of group {g} carry different weights ({weight[g]} vs {wr} for {n!r})")
        weight[g] = wr
        counted[g].append(n)
    print(f"weights recovered from '{account}' (fit residual {resid:.1e}): {weight}", flush=True)
    for g, rows in counted.items():
        print(f"  {g}: {rows}", flush=True)

    groups = [g for g, _, _ in GROUPS if counted[g]]
    parts = {g: S_sat.loc[counted[g]].to_numpy(dtype=float).sum(axis=0) for g in groups}
    direct_rebuilt = sum(weight[g] * parts[g] for g in groups)
    nz = ghg_direct != 0
    print(f"direct: weighted parts vs account, max relative difference "
          f"{(np.abs(direct_rebuilt - ghg_direct)[nz] / np.abs(ghg_direct[nz])).max():.1e}", flush=True)

    stack = np.vstack([ghg_direct, *(parts[g] for g in groups)])  # per M.EUR of output
    n = A.shape[0]
    t1 = time.time()
    lhs = (np.eye(n) - A.to_numpy(dtype=float)).T
    cols = A.columns
    del A
    M = np.linalg.solve(lhs, stack.T).T
    print(f"solved {n} x {n} in {time.time() - t1:.0f}s", flush=True)

    # The supply-chain parts, weighted, must give the supply-chain total in every non-zero row.
    total = M[0]
    rebuilt = sum(weight[g] * M[1 + i] for i, g in enumerate(groups))
    nz = total != 0
    rel = np.abs(rebuilt[nz] - total[nz]) / np.abs(total[nz])
    bad = int((rel > TOLERANCE).sum())
    print(f"supply chain: weighted parts vs total in {int(nz.sum()):,} non-zero rows: "
          f"max relative difference {rel.max():.1e}, rows over {TOLERANCE:.1%}: {bad}", flush=True)
    if bad:
        sys.exit(f"{bad} rows where the gas parts do not add up to the total; not writing the CSV")

    if M_pub is not None and account in names(M_pub.index):
        pub = M_pub.loc[account].to_numpy(dtype=float)
        pub = pub[0] if pub.ndim > 1 else pub
        ok = pub > 0
        rel = np.abs(M[0][ok] - pub[ok]) / pub[ok]
        print(f"vs published impacts/M.txt: median diff {np.median(rel):.2e}, max {rel.max():.2e}", flush=True)

    out = pd.DataFrame({"region": [c[0] for c in cols], "product": [c[1] for c in cols]})
    out["ghg_total_kg_per_eur"] = M[0] / 1e6
    out["ghg_direct_kg_per_eur"] = ghg_direct / 1e6
    for i, g in enumerate(groups):
        unit = "kgco2e" if g == "hfc_pfc" else "kg"
        out[f"{g}_{unit}_per_eur"] = M[1 + i] / 1e6
    out["output_meur"] = x
    out["ghg_account"] = account
    out["gwp_basis"] = gwp_basis(account, weight)
    out["weights"] = ", ".join(f"{g} {weight[g]:g}" for g in groups)
    OUT.mkdir(parents=True, exist_ok=True)
    dest = OUT / f"exiobase_3_8_2_{kind}_{year}.csv"
    out.to_csv(dest, index=False, float_format="%.6g")
    print(f"wrote {dest}: {len(out):,} rows ({time.time() - t0:.0f}s)")


if __name__ == "__main__":
    for p in sys.argv[1:]:
        main(p)
