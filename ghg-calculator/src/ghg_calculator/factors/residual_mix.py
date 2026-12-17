"""Residual mixes: the default market-based Scope 2 factor (DECISIONS.md D-010).

The GHG Protocol Scope 2 Guidance gives the market-based method an order of data: certificates (such as
Guarantees of Origin) or contracts first, then the supplier's own emission rate, then the residual mix, and the
grid average only where no residual mix exists. The residual mix is the grid once the electricity sold with
certificates to other buyers is taken out, so the same green kWh is not claimed twice.

The table holds the European residual mixes of the Association of Issuing Bodies (AIB), CO2 only, copied from
the factor library with the file, sheet and row of each value (D-008) by
``scripts/build_residual_mix_defaults.py``. The explorer build runs that script, so the table follows the
library. It ships with the package, so the default works without the library.
"""

import json
from pathlib import Path

from pydantic import BaseModel

DATA_FILE = Path(__file__).with_name("residual_mix_aib.json")

# Other codes in common use for the United Kingdom and Greece (ISO 3166-1 has GB and GR)
_ALIASES = {"UK": "GB", "EL": "GR"}

# Countries with full disclosure: suppliers back all the electricity they sell with Guarantees of Origin, so AIB
# publishes no residual mix and the supplier's mix is the market-based figure.
FULL_DISCLOSURE = {"AT": "Austria", "CH": "Switzerland"}


class ResidualMix(BaseModel):
    """One country's residual mix for one year."""

    id: str  # the factor-library id, e.g. "aib_european_residual_mix_2025:f8e184cb8810a195"
    source: str  # the factor-library source, e.g. "aib_european_residual_mix_2025"
    country: str  # ISO 3166-1 alpha-2
    country_name: str
    year: int
    kg_co2_per_kwh: float
    gas_basis: str = "CO2 only"
    source_place: str = ""  # file, sheet and row (D-008)


def country_code(country: str | None) -> str:
    code = (country or "").strip().upper()
    return _ALIASES.get(code, code)


class ResidualMixTable:
    """The residual mixes by country and year."""

    def __init__(self, mixes: list[ResidualMix], sources: dict | None = None) -> None:
        self.sources = sources or {}
        self._by_country: dict[str, dict[int, ResidualMix]] = {}
        self._names = {name.lower(): code for code, name in FULL_DISCLOSURE.items()}
        for mix in mixes:
            self._by_country.setdefault(mix.country, {})[mix.year] = mix
            self._names[mix.country_name.lower()] = mix.country

    def code(self, country: str | None) -> str:
        """The ISO code for a code, another common code ("UK") or a country name the table knows ("Germany")."""
        code = country_code(country)
        if code in self._by_country or code in FULL_DISCLOSURE:
            return code
        return self._names.get((country or "").strip().lower(), code)

    @classmethod
    def load(cls, path: Path = DATA_FILE) -> "ResidualMixTable":
        """Load the table; an empty one when the file is missing."""
        if not path.exists():
            return cls([])
        raw = json.loads(path.read_text(encoding="utf-8"))
        basis = raw.get("gas_basis", "CO2 only")
        return cls([ResidualMix(gas_basis=basis, **f) for f in raw["factors"]], raw.get("sources"))

    @property
    def countries(self) -> list[str]:
        return sorted(self._by_country)

    @property
    def years(self) -> list[int]:
        return sorted({y for years in self._by_country.values() for y in years})

    def __len__(self) -> int:
        return sum(len(years) for years in self._by_country.values())

    def find(self, country: str | None, year: int | None = None) -> tuple[ResidualMix | None, str | None]:
        """The residual mix for a country and reporting year, and a note on the year used or on why there is none.

        Each year's mixes are published together, so the year is chosen for the whole table first: the reporting
        year; the latest published year for a later or unknown year; the first year for an earlier one. A country
        without a value in that year (AIB gives "NA" where all electricity is disclosed with certificates, as for
        the Netherlands in 2025) has no residual mix then: no other year stands in. Unknown countries give
        (None, None).
        """
        years = self._by_country.get(self.code(country))
        if not years:
            return None, None
        published = self.years
        note = None
        if year is None:
            used = published[-1]
            note = f"No reporting year is given, so the latest residual mixes ({used}) are used."
        elif year > published[-1]:
            used = published[-1]
            note = (f"The {year} residual mixes are not out yet (AIB publishes each year's mixes around May of the "
                    f"next year), so the {used} mix is used.")
        elif year < published[0]:
            used = published[0]
            note = f"The residual mixes in the data start in {used}, so the {used} mix is used for {year}."
        elif year in published:
            used = year
        else:  # a release missing from the data
            used = max(y for y in published if y < year)
            note = f"There are no {year} residual mixes in the data, so the {used} mix is used."
        if used in years:
            return years[used], note
        name = next(iter(years.values())).country_name
        return None, f"AIB's {used} results give no residual mix for {name}."
