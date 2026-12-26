"""The factor library: every factor of the Emission Factor Explorer, for the calculator.

``data/factor_library/factors.sqlite`` is built by ``scripts/build_factor_library.py`` from the explorer page
(see :mod:`ghg_calculator.factors.library_build`). It holds about 2.9 million factors from 170 free sources,
next to the 967 curated factors that ship with the package (:mod:`ghg_calculator.factors.registry`).

An activity record uses a library factor by naming it: ``"factor_id": "exiobase_3_8_2_pxp:1a2b..."``.
``ghg library search`` finds ids. Open CEDA factors exist for every price year of Watershed's workbook
(``<id>@2021``) and can take an amount in any of its 107 currencies (DECISIONS.md D-003).

Every factor also says where its value sits in the source file: file, sheet (or table) and row, with the
file's SHA-256 when the library was built (DECISIONS.md D-008). ``LibraryFactor.source_place`` gives it in
words, so a calculation can be repeated from the published file.

The file is found through the ``GHG_FACTOR_LIBRARY`` environment variable, or at its default place in the
project.
"""

from __future__ import annotations

import json
import os
import re
import sqlite3
from functools import cached_property
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

DEFAULT_PATH = Path(__file__).resolve().parents[3] / "data" / "factor_library" / "factors.sqlite"
ENV_VAR = "GHG_FACTOR_LIBRARY"

# Watershed's currency names (Open CEDA workbook) by ISO 4217 code, with the number of units the name stands for.
CEDA_CURRENCIES: dict[str, tuple[str, float]] = {
    "KRW": ("1000 KRW", 1000.0), "JPY": ("1000 Yen", 1000.0), "AFN": ("Afghani", 1.0), "ALL": ("Albanian Lek", 1.0),
    "DZD": ("Algerian Dinar", 1.0), "AOA": ("Angolan Kwanza", 1.0), "ARS": ("Argentine Peso", 1.0),
    "AUD": ("Australian Dollar", 1.0), "BSD": ("Bahamian Dollar", 1.0), "BHD": ("Bahraini Dinar", 1.0),
    "BDT": ("Bangladesh Taka", 1.0), "BBD": ("Barbados Dollar", 1.0), "BZD": ("Belize Dollar", 1.0),
    "BTN": ("Bhutan Ngultrum", 1.0), "BOB": ("Bolivia Boliviano", 1.0), "BRL": ("Brazilian Real", 1.0),
    "GBP": ("British pound", 1.0), "BGN": ("Bulgarian Lev", 1.0), "BIF": ("Burundi Franc", 1.0),
    "XOF": ("CFA Franc", 1.0), "XAF": ("CFA Franc", 1.0), "KHR": ("Cambodian Riel", 1.0),
    "CAD": ("Canadian Dollar", 1.0), "CLP": ("Chilean Peso", 1.0), "COP": ("Colombian Peso", 1.0),
    "CRC": ("Costa Rica Colon", 1.0), "HRK": ("Croatia Kuna", 1.0), "CZK": ("Czech Koruna", 1.0),
    "DKK": ("Danish Krone", 1.0), "MKD": ("Denar", 1.0), "DOP": ("Dominican Peso", 1.0), "XCD": ("E.C. Dollar", 1.0),
    "EGP": ("Egyptian Pound", 1.0), "ETB": ("Ethiopian Birr", 1.0), "EUR": ("Euro", 1.0), "FJD": ("Fiji Dollar", 1.0),
    "GMD": ("Gambian Dalasi", 1.0), "GTQ": ("Guatemala Quetzal(es)", 1.0), "GNF": ("Guinean Franc", 1.0),
    "HTG": ("Haiti Gourde", 1.0), "HNL": ("Honduras Lempira", 1.0), "HKD": ("HongKong Dollar", 1.0),
    "HUF": ("Hungary Forint", 1.0), "ISK": ("Iceland Krona", 1.0), "INR": ("Indian Rupee", 1.0),
    "IDR": ("Indonesia Rupiah", 1.0), "IRR": ("Iranian Rial", 1.0), "IQD": ("Iraqi Dinar", 1.0),
    "ILS": ("Israel Shekel", 1.0), "JMD": ("Jamaican Dollar", 1.0), "JOD": ("Jordanian Dinar", 1.0),
    "KZT": ("Kazakhstan Tenge", 1.0), "KES": ("Kenyan Shilling", 1.0), "PGK": ("Kina", 1.0),
    "KWD": ("Kuwaiti Dinar", 1.0), "LAK": ("Laos Kip", 1.0), "LBP": ("Lebanese Pound", 1.0),
    "LSL": ("Lesotho Loti", 1.0), "SZL": ("Lilangeni", 1.0), "MWK": ("Malawi Kwacha", 1.0),
    "MYR": ("Malaysia Ringgit", 1.0), "MVR": ("Maldives Rufiyaa", 1.0), "MUR": ("Mauritius Rupee", 1.0),
    "MXN": ("Mexican Peso", 1.0), "MDL": ("Moldovan Leu", 1.0), "MNT": ("Mongolia Tugrik", 1.0),
    "MAD": ("Morocco Dirham", 1.0), "MMK": ("Myanmar Kyat", 1.0), "NAD": ("Namibia Dollar", 1.0),
    "NPR": ("Nepalese Rupee", 1.0), "TWD": ("New Taiwan Dollar", 1.0), "NZD": ("New Zealand Dollar", 1.0),
    "NIO": ("Nicaragua Cordoba Oro", 1.0), "NGN": ("Nigeria Naira", 1.0), "NOK": ("Norwegian Krone", 1.0),
    "OMR": ("Oman Rial", 1.0), "PKR": ("Pakistani Rupee", 1.0), "PYG": ("Paraguay Guarani", 1.0),
    "PHP": ("Philippine Peso", 1.0), "PLN": ("Poland Zloty", 1.0), "QAR": ("Qatari Rial", 1.0), "CNY": ("RMB", 1.0),
    "RON": ("Romanian Leu", 1.0), "RUB": ("Russian Rouble", 1.0), "RWF": ("Rwanda Franc", 1.0),
    "WST": ("Samoa Tala", 1.0), "SAR": ("Saudi Riyal", 1.0), "SCR": ("Seychelles Rupee", 1.0),
    "SGD": ("Singapore Dollar", 1.0), "PEN": ("Sol", 1.0), "SBD": ("Solomon Is. Dollar", 1.0),
    "ZAR": ("South Africa Rand", 1.0), "LKR": ("Sri Lanka Rupee", 1.0), "SEK": ("Swedish Krona", 1.0),
    "CHF": ("Swiss Franc", 1.0), "TZS": ("Tanzania Shilling", 1.0), "THB": ("Thai Baht", 1.0),
    "TTD": ("Trinidad and Tobago Dollar", 1.0), "TND": ("Tunisian Dinar", 1.0), "TRY": ("Turkish Lira", 1.0),
    "USD": ("US Dollar", 1.0), "UGX": ("Uganda Shilling", 1.0), "UAH": ("Ukraine Hryvnia", 1.0),
    "AED": ("United Arab Emirates Dirham", 1.0), "UYU": ("Uruguay Peso", 1.0), "VUV": ("Vanuatu Vatu", 1.0),
    "VND": ("Viet Nam Dong", 1.0),
}


class LibraryNotFoundError(FileNotFoundError):
    """The factor library file does not exist (build it with scripts/build_factor_library.py)."""


_DATA_EXT = re.compile(r"\.(csv|tsv|txt|json|html?|parquet|xml)$", re.I)


def place_text(file: str | None, table: str | None = None, row: int | None = None) -> str:
    """Where a value sits, in words: 'data/raw/x.xlsx, sheet "CO2", row 14', 'data/raw/y.csv, line 8' (D-008)."""
    if not file:
        return ""
    name = file.rsplit("!", 1)[-1]
    parts = [file]
    if table:
        parts.append(table if _DATA_EXT.search(name) else f'sheet "{table}"')
    if row:
        if re.search(r"\.(csv|tsv|txt)$", name, re.I):
            parts.append(f"line {row}")
        elif table and name.lower().endswith(".json"):
            parts.append(f"record {row}")
        else:
            parts.append(f"row {row}")
    return ", ".join(parts)


class LibraryFactor(BaseModel):
    """One factor of the library, with everything needed to use and cite it."""

    id: str
    source: str = Field(description="Source id in the explorer's catalogue")
    source_name: str | None = None
    publisher: str | None = None
    license: str | None = None
    link: str | None = None
    type: str = Field(description="Activity-based, Life-cycle (LCA), Spend-based, Grid intensity or Intensity per value added")
    topic: str = ""
    nace: str | None = Field(None, description="Official NACE Rev. 2.1 division (Eurostat), e.g. '23'")
    nace_title: str | None = None
    nace_classes: list[str] = Field(
        default_factory=list,
        description="NACE Rev. 2.1 classes (4 digits) the source's own code or name points to; several when the source "
                    "covers several, empty when it is too general (DECISIONS.md D-014)")
    nace_classes_basis: str | None = Field(None, description="How the classes were found, e.g. 'official tables'")
    nace_section: str | None = Field(None, description="NACE Rev. 2.1 section letter, e.g. 'C'")
    nace_section_title: str | None = None
    nace_other: list[str] = Field(
        default_factory=list,
        description="Other NACE Rev. 2.1 divisions that part of the factor's Rev. 2 division moved to")
    nace_rev2: str | None = Field(None, description="NACE Rev. 2 division (used until 2024)")
    nace_rev2_title: str | None = None
    category: str = ""
    activity: str = ""
    region: str = ""
    year: int | None = None
    unit: str = Field(description="The factor is per one of this unit, as the publisher labels it")
    value: float = Field(description="kg per unit: CO2e, or CO2 alone where gas_basis says CO2 only")
    scope: str = Field("", description="The scope the publisher gives, as text")
    gas_basis: str = Field("", description="CO2 only, CH4 and N2O only, CO2e, ...; empty if not recorded")
    gwp_set: str = Field("", description="The GWP set the publisher used, if recorded")
    gases: dict[str, Any] | None = Field(None, description="Unweighted gases per unit, checked against the value")
    use_with_care: str | None = None
    negative: str | None = Field(None, description="removal, avoided, stage, rounding, use with care, unexplained")
    negative_note: str | None = None
    reporting_note: str | None = None
    detail: dict[str, Any] = Field(default_factory=dict)
    code: str | None = Field(None, description="The source's own sector code (Open CEDA)")
    # Where the value sits in the source file (DECISIONS.md D-008)
    source_file: str | None = Field(
        None, description="File the value was read from, relative to ghg-calculator/ ('archive.zip!member' for a "
                          "file inside a zip archive)")
    source_table: str | None = Field(None, description="Sheet of a workbook, JSON path or table; none for a CSV file")
    source_row: int | None = Field(
        None, description="Row number a spreadsheet program shows (CSV: line number, header = 1; JSON: record)")
    source_file_sha256: str | None = Field(
        None, description="SHA-256 of the file on disk when the library was built (of the archive for a member)")
    # Price-year conversions (Open CEDA, DECISIONS.md D-003)
    based_on: str | None = Field(None, description="Id of the published factor this one converts")
    published_value: float | None = None
    published_year: int | None = None
    price_index: dict[str, float] | None = None

    @property
    def is_converted(self) -> bool:
        return self.based_on is not None

    @property
    def source_place(self) -> str:
        """Where the published value sits, e.g. 'data/raw/x.xlsx, sheet "CO2", row 14'; empty if not recorded."""
        return place_text(self.source_file, self.source_table, self.source_row)


def library_path(path: str | Path | None = None) -> Path:
    if path is not None:
        return Path(path)
    env = os.environ.get(ENV_VAR)
    return Path(env) if env else DEFAULT_PATH


class FactorLibrary:
    """Read-only access to the factor library file."""

    def __init__(self, path: str | Path | None = None) -> None:
        self.path = library_path(path)
        if not self.path.exists():
            raise LibraryNotFoundError(
                f"Factor library not found at {self.path}. Build it with "
                "`uv run python scripts/build_factor_library.py` (after build_factor_explorer.py), "
                f"or point {ENV_VAR} to the file.")
        self._con = sqlite3.connect(f"file:{self.path}?mode=ro", uri=True, check_same_thread=False)
        self._con.row_factory = sqlite3.Row

    @classmethod
    def open(cls, path: str | Path | None = None) -> FactorLibrary:
        return cls(path)

    def close(self) -> None:
        self._con.close()

    def _q(self, sql: str, args: tuple | list = ()) -> list[sqlite3.Row]:
        return self._con.execute(sql, args).fetchall()

    # ----------------------------------------------------------------- lookups and caches
    @cached_property
    def meta(self) -> dict[str, Any]:
        out: dict[str, Any] = {}
        for r in self._q("SELECT key, value FROM meta"):
            try:
                out[r["key"]] = json.loads(r["value"])
            except (TypeError, ValueError):
                out[r["key"]] = r["value"]
        return out

    @cached_property
    def _dicts(self) -> dict[str, list[str]]:
        out: dict[str, list[str]] = {}
        for r in self._q("SELECT kind, id, value FROM dict ORDER BY kind, id"):
            out.setdefault(r["kind"], []).append(r["value"])
        return out

    def _index(self, kind: str, value: str, *, ci: bool = True) -> list[int]:
        values = self._dicts.get(kind, [])
        if ci:
            v = value.strip().lower()
            return [i for i, x in enumerate(values) if x.lower() == v]
        return [i for i, x in enumerate(values) if x == value]

    @cached_property
    def _sources(self) -> dict[str, dict[str, Any]]:
        return {r["key"]: dict(r) for r in self._q("SELECT * FROM sources")}

    @cached_property
    def _has_place(self) -> bool:
        """Whether the file records where each value sits (schema 3, D-008); older files do not."""
        return any(r["name"] == "source_file" for r in self._q("PRAGMA table_info(factors)"))

    @cached_property
    def _select(self) -> str:
        if self._has_classes:
            return _SELECT.replace("f.code, ", "f.code, f.class_set, ")
        if self._has_place:
            return _SELECT
        return _SELECT.replace(_PLACE_COLS, "NULL AS source_file, NULL AS source_table, NULL AS source_row, ")

    def _classes_of(self, r: sqlite3.Row) -> tuple[list[str], str | None]:
        return self._class_sets.get(r["class_set"], ([], None)) if self._has_classes else ([], None)

    @cached_property
    def _files(self) -> dict[int, tuple[str, str | None]]:
        """source_files id -> (path, SHA-256)."""
        if not self._has_place:
            return {}
        return {r["id"]: (r["path"], r["sha256"]) for r in self._q("SELECT id, path, sha256 FROM source_files")}

    @cached_property
    def _nace_titles(self) -> dict[tuple[str, str], str]:
        return {(r["rev"], r["code"]): r["title"] for r in self._q("SELECT rev, code, title FROM nace")}

    @cached_property
    def _nace_parent(self) -> dict[tuple[str, str], str]:
        return {(r["rev"], r["code"]): r["parent"] for r in self._q("SELECT rev, code, parent FROM nace") if r["parent"]}

    def nace_heading(self, code: str, rev: str = "2.1") -> dict[str, Any] | None:
        """One official NACE heading: level, parent, title in every language, Eurostat's explanatory notes,
        its links in the Rev. 2 <-> Rev. 2.1 correspondence table, and how many factors it has: a division's
        factors, or the factors linked to a Rev. 2.1 group or class (``factors_only_here``: linked to nothing else)."""
        c = code.strip().upper()
        if re.fullmatch(r"[A-V]\d{2}.*", c):
            c = c[1:]
        rows = self._q("SELECT code, level, title, parent FROM nace WHERE rev = ? AND code = ?", (rev, c))
        if not rows:
            return None
        h: dict[str, Any] = dict(rows[0])
        h["rev"] = rev
        h["children"] = [dict(r) for r in self._q("SELECT code, title FROM nace WHERE rev = ? AND parent = ? ORDER BY code",
                                                  (rev, c))]
        try:
            h["titles"] = {r["lang"]: r["title"] for r in self._q(
                "SELECT lang, title FROM nace_titles WHERE rev = ? AND code = ? ORDER BY lang", (rev, c))}
            notes = self._q("SELECT implementation_rule, includes, includes_also, excludes FROM nace_notes "
                            "WHERE rev = ? AND code = ?", (rev, c))
            h["notes"] = {k: v for k, v in dict(notes[0]).items() if v} if notes else {}
            col = "rev21_code" if rev == "2.1" else "rev2_code"
            h["correspondence"] = [dict(r) for r in self._q(
                f"SELECT rev2_code, rev2_title, rev21_code, rev21_title, common_content, correspondence "
                f"FROM nace_correspondence WHERE {col} = ?", (c,))]
        except sqlite3.OperationalError:  # a library built before schema 2
            h.update(titles={}, notes={}, correspondence=[])
        if h["level"] == "division":
            col = "nace" if rev == "2.1" else "nace_rev2"
            h["factors"] = self._q(f"SELECT COUNT(*) AS n FROM factors WHERE {col} = ?", (c,))[0]["n"]
        elif h["level"] in ("group", "class") and rev == "2.1" and self._has_classes:
            sets = self.class_sets(c)
            h["factors"] = sum(n for _, n, _ in sets)
            h["factors_only_here"] = sum(n for _, n, only in sets if only)
        return h

    @cached_property
    def _has_classes(self) -> bool:  # a library built before schema 4 has no class links
        return bool(self._q("SELECT 1 FROM sqlite_master WHERE name = 'class_links'"))

    @cached_property
    def _class_sets(self) -> dict[int, tuple[list[str], str]]:
        if not self._has_classes:
            return {}
        return {r["id"]: (r["classes"].split(), r["basis"]) for r in self._q("SELECT id, classes, basis FROM class_sets")}

    def class_sets(self, code: str) -> list[tuple[int, int, bool]]:
        """Sets of classes that touch a Rev. 2.1 group ("23.5") or class ("23.51"): (id, factors, only this code)."""
        return [(r["id"], r["factors"], all(c.startswith(code) for c in r["classes"].split())) for r in self._q(
            "SELECT id, classes, factors FROM class_sets WHERE id IN (SELECT class_set FROM class_links WHERE class LIKE ?)",
            (code + "%",))]

    @cached_property
    def _nace_map(self) -> dict[str, list[str]]:
        out: dict[str, list[str]] = {}
        for r in self._q("SELECT rev2, rev21 FROM nace_map ORDER BY rev2, classes DESC, rev21"):
            out.setdefault(r["rev2"], []).append(r["rev21"])
        return out

    @cached_property
    def _schemas(self) -> list[list]:
        return [json.loads(r["keys"]) for r in self._q("SELECT keys FROM detail_schemas ORDER BY id")]

    @cached_property
    def _texts(self) -> list[str]:  # detail texts shared by many factors (about 80,000, 2 MB)
        return [r["value"] for r in self._q("SELECT value FROM detail_texts ORDER BY id")]

    def _text(self, i: int) -> str:
        return self._texts[i] if 0 <= i < len(self._texts) else ""

    def _detail(self, packed: str | None) -> dict[str, Any]:
        if not packed:
            return {}
        arr = json.loads(packed)
        return {k: (self._text(v) if kind == 1 else v) for (k, kind), v in zip(self._schemas[arr[0]], arr[1:])}

    # ----------------------------------------------------------------- public API
    def get(self, factor_id: str) -> LibraryFactor | None:
        """A factor by id; ``<id>@<year>`` gives an Open CEDA factor converted to that price year."""
        base_id, _, year = factor_id.strip().partition("@")
        rows = self._q(self._select + " WHERE f.id = ?", (base_id,))
        if not rows:
            return None
        row = rows[0]
        if not year:
            return self._factor(row)
        try:
            y = int(year)
        except ValueError:
            return None
        p = self._q("SELECT value FROM price_years WHERE factor = ? AND year = ?", (row["rowid"], y))
        if not p:
            return None
        return self._factor(row, price_year=y, converted_value=p[0]["value"])

    def search(
        self,
        query: str = "",
        *,
        source: str | None = None,
        region: str | None = None,
        year: int | None = None,
        type: str | None = None,
        topic: str | None = None,
        nace: str | None = None,
        nace_rev2: str | None = None,
        unit: str | None = None,
        gas_basis: str | None = None,
        price_years: bool = False,
        limit: int = 50,
    ) -> list[LibraryFactor]:
        """Find factors. Every word of ``query`` must appear in the category or activity name.

        ``year`` also finds Open CEDA factors converted to that price year. ``price_years=True`` lists all the
        conversions of the matching Open CEDA factors as well. Filters are case-insensitive and exact, except
        ``source`` and ``type``, which also match a prefix ("open_ceda", "spend").

        ``nace`` takes a section, division, group or class. A group ("23.5") or class ("23.51") finds the factors
        linked to it (DECISIONS.md D-014); factors linked to that code only come before those that cover more.
        ``nace_rev2`` stops at divisions.
        """
        where, args = [], []
        for word in query.lower().split():
            where.append("cb.text LIKE ?")
            args.append(f"%{word}%")

        def ids_for(kind: str, value: str, prefix: bool = False) -> list[int]:
            v = value.strip().lower()
            vals = self._dicts.get(kind, [])
            return [i for i, x in enumerate(vals) if x.lower() == v or (prefix and x.lower().startswith(v))]

        for kind, value, col, prefix in (("src", source, "f.src", True), ("method", type, "f.method", True),
                                         ("topic", topic, "f.topic", False), ("unit", unit, "f.unit", False)):
            if value:
                ids = ids_for(kind, value, prefix)
                if not ids:
                    return []
                where.append(f"{col} IN ({','.join('?' * len(ids))})")
                args += ids
        if region:
            ids = self.region_ids(region)
            if not ids:
                return []
            where.append(f"f.region IN ({','.join('?' * len(ids))})")
            args += ids
        only_here: list[int] = []
        m = re.fullmatch(r"[A-V]?(\d{2}\.\d{1,2})", nace.strip().upper()) if nace else None
        if m and self._has_classes:
            sets = self.class_sets(m.group(1))
            if not sets:
                return []
            where.append(f"f.class_set IN ({','.join(str(k) for k, _, _ in sets)})")
            only_here = [k for k, _, only in sets if only]
            nace = None
        for rev, value, col in (("2.1", nace, "f.nace"), ("2", nace_rev2, "f.nace_rev2")):
            if value:
                codes = self.nace_divisions(value, rev)
                if not codes:
                    return []
                where.append(f"{col} IN ({','.join('?' * len(codes))})")
                args += codes
        if gas_basis:
            where.append("lower(f.gas_basis) = ?")
            args.append(gas_basis.strip().lower())
        base = " AND ".join(where) or "1"
        # Best matches first: words that start a word of the name ("diesel" before "biodiesel"), then short names.
        words = query.lower().split()
        rank = " + ".join("(instr(' ' || translate_text, ' ' || ?) > 0)" for _ in words)
        rank = rank.replace("translate_text", "replace(replace(replace(cb.text, '>', ' '), '(', ' '), ',', ' ')")
        # (a bare constant in ORDER BY would be read as a column number, so no rank term without words)
        first = f"(f.class_set IN ({','.join(map(str, only_here))})) DESC, " if only_here else ""
        order = " ORDER BY " + first + (f"({rank}) DESC, " if words else "") + "length(cb.text), f.src, f.region, f.year DESC"
        out: list[LibraryFactor] = []
        sql = self._select + f" WHERE {base}" + (" AND f.year = ?" if year is not None else "") + order + " LIMIT ?"
        for r in self._q(sql, args + ([year] if year is not None else []) + words + [limit]):
            out.append(self._factor(r))
        if (year is not None or price_years) and len(out) < limit:
            sql = (self._select.replace("SELECT ", "SELECT p.year AS p_year, p.value AS p_value, ", 1)
                   .replace("FROM factors f", "FROM price_years p JOIN factors f ON f.rowid = p.factor", 1)
                   + f" WHERE {base}" + (" AND p.year = ?" if year is not None else "") + order + ", p.year LIMIT ?")
            for r in self._q(sql, args + ([year] if year is not None else []) + words + [limit - len(out)]):
                out.append(self._factor(r, price_year=r["p_year"], converted_value=r["p_value"]))
        return out

    @cached_property
    def _region_codes(self) -> dict[str, str]:
        try:
            return {r["code"]: r["name"] for r in self._q("SELECT code, name FROM region_codes")}
        except sqlite3.OperationalError:  # a library built before region codes were added
            return {}

    def region_ids(self, region: str) -> list[int]:
        """Region indexes for a name ("Germany"), an ISO code ("DE", "DEU", "US-CA") or a prefix ("United States*")."""
        names = self._dicts.get("region", [])
        v = region.strip()
        if v.endswith("*"):
            p = v[:-1].lower()
            return [i for i, x in enumerate(names) if x.lower().startswith(p)]
        wanted = {v.lower()}
        code = v.upper()
        m = re.fullmatch(r"([A-Z]{2})-([A-Z0-9-]+)", code)
        if code in self._region_codes:
            wanted.add(self._region_codes[code].lower())
        elif m and m.group(1) in self._region_codes:
            wanted.add(f"{self._region_codes[m.group(1)]} ({m.group(2)})".lower())
        return [i for i, x in enumerate(names) if x.lower() in wanted]

    def nace_divisions(self, code: str, rev: str = "2.1") -> list[str]:
        """Division codes for a division ("20", "C20") or a whole section ("C"), in NACE Rev. 2.1 or Rev. 2."""
        c = code.strip().upper()
        if re.fullmatch(r"[A-V]", c):
            return [r["code"] for r in self._q("SELECT code FROM nace WHERE rev = ? AND parent = ?", (rev, c))]
        m = re.fullmatch(r"[A-V]?(\d{2})(?:[.\d]*)", c)
        return [m.group(1)] if m else []

    def exchange_rate(self, source: str, currency: str, year: int) -> tuple[float, str] | None:
        """Units of ``currency`` per USD in ``year``, from the source's own table (Open CEDA), and its name there.

        ``currency`` is an ISO 4217 code or Watershed's own name ("Euro", "1000 Yen").
        """
        name, units = CEDA_CURRENCIES.get(currency.upper(), (currency, 1.0))
        r = self._q("SELECT per_usd FROM exchange_rates WHERE source = ? AND currency = ? AND year = ?",
                    (source, name, year))
        return (r[0]["per_usd"] * units, name) if r else None

    def currencies(self, source: str) -> list[str]:
        return [r["currency"] for r in self._q("SELECT DISTINCT currency FROM exchange_rates WHERE source = ? "
                                                 "ORDER BY currency", (source,))]

    def stats(self) -> dict[str, Any]:
        by_type = {r["type"]: r["n"] for r in self._q(
            "SELECT d.value AS type, COUNT(*) AS n FROM factors f JOIN dict d ON d.kind = 'method' AND d.id = f.method "
            "GROUP BY d.value ORDER BY n DESC")}
        conv = {r["type"]: r["n"] for r in self._q(
            "SELECT d.value AS type, COUNT(*) AS n FROM price_years p JOIN factors f ON f.rowid = p.factor "
            "JOIN dict d ON d.kind = 'method' AND d.id = f.method GROUP BY d.value")}
        by_source = {r["source"]: r["n"] for r in self._q(
            "SELECT d.value AS source, COUNT(*) AS n FROM factors f JOIN dict d ON d.kind = 'src' AND d.id = f.src "
            "GROUP BY d.value ORDER BY n DESC")}
        for r in self._q("SELECT d.value AS source, COUNT(*) AS n FROM price_years p JOIN factors f ON f.rowid = p.factor "
                         "JOIN dict d ON d.kind = 'src' AND d.id = f.src GROUP BY d.value"):
            by_source[r["source"]] = by_source.get(r["source"], 0) + r["n"]
        total = sum(by_type.values()) + sum(conv.values())
        return {"path": str(self.path), "total": total, "published": sum(by_type.values()),
                "price_year_conversions": sum(conv.values()),
                "by_type": {k: by_type.get(k, 0) + conv.get(k, 0) for k in by_type},
                "by_source": dict(sorted(by_source.items(), key=lambda kv: -kv[1])),
                "built_at": self.meta.get("built_at"), "nace_rev2_1": self.meta.get("nace_rev2_1")}

    # ----------------------------------------------------------------- row -> model
    def _factor(self, r: sqlite3.Row, *, price_year: int | None = None,
                converted_value: float | None = None) -> LibraryFactor:
        d = self._dicts
        src = d["src"][r["src"]]
        s = self._sources.get(src, {})
        detail = self._detail(r["detail"])
        nace, rev2 = r["nace"], r["nace_rev2"] if r["nace_rev2"] and r["nace_rev2"] != "–" else None
        section = self._nace_parent.get(("2.1", nace)) if nace else None
        file, sha = self._files.get(r["source_file"], (None, None)) if r["source_file"] is not None else (None, None)
        classes, classes_basis = self._classes_of(r)
        f = LibraryFactor(
            id=r["id"], source=src, source_name=s.get("name"), publisher=s.get("publisher"), license=s.get("license"),
            link=s.get("link"), type=d["method"][r["method"]], topic=d["topic"][r["topic"]], nace=nace,
            nace_title=self._nace_titles.get(("2.1", nace)) if nace else None, nace_section=section,
            nace_classes=classes, nace_classes_basis=classes_basis,
            nace_section_title=self._nace_titles.get(("2.1", section)) if section else None,
            nace_other=[t for t in self._nace_map.get(rev2 or "", []) if t != nace],
            nace_rev2=rev2, nace_rev2_title=self._nace_titles.get(("2", rev2)) if rev2 else None,
            category=d["category"][r["category"]], activity=d["activity"][r["activity"]],
            region=d["region"][r["region"]], year=r["year"], unit=d["unit"][r["unit"]], value=r["value"],
            scope=d["scope"][r["scope"]], gas_basis=r["gas_basis"] or "", gwp_set=r["gwp_set"] or "",
            gases=json.loads(r["gases"]) if r["gases"] else None,
            use_with_care=detail.get("Use with care") or None, negative=r["negative"],
            negative_note=detail.get("Negative value") or None, reporting_note=detail.get("Reporting") or None,
            detail=detail, code=r["code"], source_file=file, source_table=self._dicts.get("table", [None])[
                r["source_table"]] if file and r["source_table"] is not None else None,
            source_row=r["source_row"] if file else None, source_file_sha256=sha)
        if price_year is None:
            return f
        pi = self._q("SELECT year, value FROM price_index WHERE source = ? AND code = ? AND year IN (?, ?)",
                     (src, r["code"], r["year"], price_year))
        ratio = None
        if f.gases and converted_value is not None and f.value:
            ratio = converted_value / f.value
        return f.model_copy(update={
            "id": f"{f.id}@{price_year}", "based_on": f.id, "published_value": f.value, "published_year": f.year,
            "year": price_year, "value": converted_value,
            "gases": ({k: (v * ratio if isinstance(v, (int, float)) else v) for k, v in f.gases.items()}
                      if ratio is not None and f.gases else f.gases),
            "price_index": {str(p["year"]): p["value"] for p in pi} or None,
        })


_PLACE_COLS = "f.source_file, f.source_table, f.source_row, "
_SELECT = ("SELECT f.rowid AS rowid, f.id, f.src, cb.category, cb.activity, f.nace, f.nace_rev2, f.region, f.year, "
           "f.unit, f.value, f.scope, f.method, f.topic, f.gas_basis, f.gwp_set, f.gases, f.care, f.negative, "
           + _PLACE_COLS + "f.code, f.detail FROM factors f JOIN combos cb ON cb.id = f.combo")
