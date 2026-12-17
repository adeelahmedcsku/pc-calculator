#!/usr/bin/env python3
"""Write data/factor_csv/: every factor of the factor library as CSV, grouped by type of factor and topic.

Run after build_factor_library.py (same as `uv run ghg library export-csv`):
    uv run python scripts/export_factor_csvs.py
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from ghg_calculator.factors.library import FactorLibrary  # noqa: E402
from ghg_calculator.factors.library_export import export_csv  # noqa: E402

OUT = ROOT / "data" / "factor_csv"


def main() -> None:
    check = None
    owner = sorted((ROOT / "data").glob("nacecode_*.csv"))
    if owner:  # the project's own NACE list, checked against the official lists (DECISIONS.md D-006)
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import nace_rev2_1

        check = nace_rev2_1.check_owner_list(ROOT / "data" / "raw" / "nace_rev2_1", owner[-1])
    summary = export_csv(FactorLibrary(), OUT, nace_list_check=check)
    print(f"Wrote {OUT.relative_to(ROOT)}: {summary['factors']:,} factors in {summary['files']} files, "
          f"{summary['bytes'] / 1e6:,.0f} MB, {summary['seconds']:.0f} s")


if __name__ == "__main__":
    main()
