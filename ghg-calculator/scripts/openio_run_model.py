#!/usr/bin/env python3
"""Run CIRAIG's OpenIO-Canada model (v2.12) for one reference year and save its GHG factors per CAD.

CIRAIG publishes ready-made factor files only for its latest year (2022 in v2.11, 2023 in v2.12). The model itself
(Zenodo record 24294030, CC BY 4.0, unpacked under data/raw/openio_canada_model_v2_12/unpacked/) covers 2014-2023
and needs two inputs per year:
  * Statistics Canada's supply-use workbooks, detail level (catalogue 15-602-X, XLSX), one file per province plus
    the interprovincial trade-flow file, in a folder whose name contains "level" (the model reads it from the path);
  * an EXIOBASE product-by-product table of the same year for imports. EXIOBASE 3.8.2 is used (CC BY-SA 4.0): the
    model supports it (its "3.8" branch), while 3.9 and later are non-commercial (DECISIONS.md).

Output: data/free_sources/derived/openio_canada_v2_12_run_<year>_<endo|noendo>.csv with, per province and
commodity, the purchaser-price factor (what CIRAIG's factor files give) and the basic-price factor, both
"Climate change, short term" (IMPACT World+, GWP100) in kg CO2e per CAD of that year.

Run (about 45 minutes and several GB of memory per year and variant):
    uv run --no-project --python 3.13 --with numpy==2.5.4 --with pandas==3.1.1 --with pymrio==0.7.0 \
        --with scipy==1.18.1 --with country_converter==0.7.4 --with openpyxl==3.1.5 --with fsspec --with regex \
        python scripts/openio_run_model.py 2022 --variant endo
"""

from __future__ import annotations

import argparse
import csv
import logging
import resource
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MODEL = ROOT / "data" / "raw" / "openio_canada_model_v2_12" / "unpacked" / "CIRAIG-OpenIO-Canada-4cf20f6"
SUT = ROOT / "data" / "raw" / "statcan_sut"
EXIO = ROOT / "data" / "raw" / "exiobase_3_8_2_pxp"
OUT = ROOT / "data" / "free_sources" / "derived"


def climate_row(df):
    """The 'Climate change, short term' (kg CO2 eq) row of an impacts x sectors table."""
    hits = [i for i in df.index if "Climate change, short term" in str(i)]
    if len(hits) != 1:
        sys.exit(f"expected one 'Climate change, short term' row, found {hits}")
    return hits[0], df.loc[hits[0]]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("year", type=int)
    ap.add_argument("--variant", choices=("endo", "noendo"), default="endo",
                    help="endo: capital goods endogenized (CIRAIG's default); noendo: without capital goods")
    ap.add_argument("--sut", type=Path, help="folder with the year's StatCan workbooks (default: statcan_sut/<year>/Detail level)")
    ap.add_argument("--exio", type=Path, help="EXIOBASE zip (default: exiobase_3_8_2_pxp/IOT_<year>_pxp.zip)")
    a = ap.parse_args()
    sut = a.sut or SUT / str(a.year) / "Detail level"
    exio = a.exio or EXIO / f"IOT_{a.year}_pxp.zip"
    for p in (sut, exio, MODEL / "openIO.py"):
        if not p.exists():
            sys.exit(f"missing: {p}")

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s", stream=sys.stdout)
    sys.path.insert(0, str(MODEL))
    import openIO  # noqa: E402 (CIRAIG's model module)

    t0 = time.time()
    tables = openIO.IOTables(folder_path=str(sut) + "/", exiobase_folder=str(exio),
                             endogenizing_capitals=a.variant == "endo")
    if tables.year != a.year:
        sys.exit(f"the workbooks are for {tables.year}, not {a.year}")
    tables.calc()
    print(f"calc done in {(time.time() - t0) / 60:.0f} min", flush=True)
    basic = tables.get_emission_factors_basic_price()
    purchaser = tables.get_emission_factors_purchaser_price()
    name, b = climate_row(basic)
    _, p = climate_row(purchaser)
    print(f"indicator {name}; {len(p):,} purchaser-price and {len(b):,} basic-price factors", flush=True)

    OUT.mkdir(parents=True, exist_ok=True)
    dest = OUT / f"openio_canada_v2_12_run_{a.year}_{a.variant}.csv"
    with dest.open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["province", "commodity", "purchaser_kg_per_cad", "basic_kg_per_cad", "year", "variant",
                    "exiobase", "indicator"])
        for key, v in p.items():
            prov, com = key if isinstance(key, tuple) else (None, key)
            w.writerow([prov, com, f"{float(v):.6g}", f"{float(b.get(key, float('nan'))):.6g}", a.year, a.variant,
                        exio.name, str(name)])
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1e6
    print(f"wrote {dest}: {len(p):,} rows in {(time.time() - t0) / 60:.0f} min, peak memory {peak:.1f} GB", flush=True)


if __name__ == "__main__":
    main()
