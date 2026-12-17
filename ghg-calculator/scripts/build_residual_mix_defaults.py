"""Copy the AIB residual mixes from the factor library into the table the calculator ships (DECISIONS.md D-010).

The calculator's market-based Scope 2 line uses the country's residual mix when a record gives no certificates,
contract or supplier rate (``ghg_calculator.factors.residual_mix``). The values come from the factor library,
which read them from AIB's workbooks with the file, sheet and row of each one (D-008). This script writes them to
``src/ghg_calculator/factors/residual_mix_aib.json`` so the calculator has them without the library.

The explorer build runs it after the library (``refresh_downstream`` in build_factor_explorer.py), so a new AIB
year reaches the calculator with the next build. To run it alone:

    uv run python scripts/build_residual_mix_defaults.py
"""

import json
import sqlite3
import sys

from ghg_calculator.factors.library import library_path, place_text
from ghg_calculator.factors.residual_mix import DATA_FILE

ACTIVITY = "Residual mix (market-based, no certificates)"

# AIB's country names to ISO 3166-1 alpha-2, the codes calculator records use ("country": "DE").
# A name that is not here stops the script, so a new country is added on purpose.
ISO2 = {
    "Austria": "AT", "Belgium": "BE", "Bosnia and Herzegovina": "BA", "Bulgaria": "BG", "Croatia": "HR",
    "Cyprus": "CY", "Czechia": "CZ", "Denmark": "DK", "Estonia": "EE", "Finland": "FI", "France": "FR",
    "Georgia": "GE", "Germany": "DE", "Greece": "GR", "Hungary": "HU", "Iceland": "IS", "Ireland": "IE",
    "Italy": "IT", "Kosovo": "XK", "Latvia": "LV", "Lithuania": "LT", "Luxembourg": "LU", "Malta": "MT",
    "Moldova": "MD", "Montenegro": "ME", "Netherlands": "NL", "North Macedonia": "MK", "Norway": "NO",
    "Poland": "PL", "Portugal": "PT", "Romania": "RO", "Serbia": "RS", "Slovakia": "SK", "Slovenia": "SI",
    "Spain": "ES", "Sweden": "SE", "Switzerland": "CH", "Ukraine": "UA", "United Kingdom": "GB",
}


def main() -> int:
    path = library_path()
    if not path.exists():
        print(f"No factor library at {path}; the residual mix table is left as it is.", file=sys.stderr)
        return 1
    db = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    rows = db.execute(
        """SELECT f.id, f.source, f.region, f.year, f.kg_per_unit, f.unit, f.gas_basis,
                  f.source_file, f.source_table, f.source_row,
                  s.name, s.publisher, s.link, s.url, s.license, sf.sha256
           FROM factor_list f
           JOIN sources s ON s.key = f.source
           LEFT JOIN source_files sf ON sf.path = f.source_file
           WHERE f.source LIKE 'aib_european_residual_mix_%' AND f.activity = ?
           ORDER BY f.region, f.year""",
        (ACTIVITY,),
    ).fetchall()
    db.close()
    if not rows:
        print("The factor library has no AIB residual mixes; the table is left as it is.", file=sys.stderr)
        return 1

    problems, factors, sources, seen = [], [], {}, set()
    for (fid, src, region, year, value, unit, basis, file, table, row,
         name, publisher, link, url, license_, sha256) in rows:
        code = ISO2.get(region)
        if code is None:
            problems.append(f"{fid}: no ISO code for {region!r}: add it to ISO2")
        if unit != "kWh" or not (basis or "").startswith("CO2 only"):
            problems.append(f"{fid}: expected kg CO2 only per kWh, got {basis!r} per {unit!r}")
        if not 0 <= value < 3:  # the outlier limit for electricity (D-007)
            problems.append(f"{fid}: {value} kg per kWh is out of range")
        if (code, year) in seen:
            problems.append(f"{fid}: a second {region} {year} value")
        seen.add((code, year))
        factors.append({
            "id": fid, "source": src, "country": code, "country_name": region, "year": year,
            "kg_co2_per_kwh": value, "source_place": place_text(file, table, row),
        })
        sources[src] = {"name": name, "publisher": publisher, "link": link, "url": url,
                        "license": license_ or "not recorded", "file": file, "sha256": sha256}
    if problems:
        print("Not written:\n  " + "\n  ".join(problems), file=sys.stderr)
        return 1

    table = {
        "description": "AIB European residual mixes: the default market-based Scope 2 factor where a record gives "
                       "no certificates, contract or supplier rate (DECISIONS.md D-010). Made from the factor "
                       "library by scripts/build_residual_mix_defaults.py; do not edit by hand.",
        "activity": ACTIVITY,
        "unit": "kg CO2 per kWh",
        "gas_basis": "CO2 only",
        "sources": dict(sorted(sources.items())),
        "factors": sorted(factors, key=lambda f: (f["country"], f["year"])),
    }
    text = json.dumps(table, indent=1, ensure_ascii=False) + "\n"
    if DATA_FILE.exists() and DATA_FILE.read_text(encoding="utf-8") == text:
        print(f"Residual mix table unchanged: {len(factors)} values ({DATA_FILE.name}).")
        return 0
    DATA_FILE.write_text(text, encoding="utf-8")
    years = sorted({f["year"] for f in factors})
    print(f"Residual mix table written: {len(factors)} values, {len({f['country'] for f in factors})} countries, "
          f"{years[0]}-{years[-1]} ({DATA_FILE}).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
