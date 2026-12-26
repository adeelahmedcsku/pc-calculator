"""Link factors to NACE Rev. 2.1 classes (4 digits), where the source is detailed enough (DECISIONS.md D-014).

A factor keeps its division (scripts/nace_mapping.py, nace_rev2_1.py). This module adds the classes its source's
own code or wording points to. A factor gets one class, or several when its source covers several; nothing when the
source is too general.

Codes go through official tables only (data/raw/nace_class_links/, dates and hashes in PROVENANCE.json there):

    NAICS 2017 -> ISIC Rev. 4        US Census Bureau concordance
    ISIC Rev. 4 -> NACE Rev. 2       Annex I of Regulation (EC) No 1893/2006, which prints both codes side by side
    NACE Rev. 2 -> NACE Rev. 2.1     Eurostat's correspondence table (as in nace_rev2_1.py)

Where that chain ends at several classes, nace_class_tables.py holds the choice, made by reading the titles and
Eurostat's explanatory notes. Names (EXIOBASE, OpenIO-Canada, FAOSTAT, food, electricity by fuel, ...) use the
reviewed rules there. Every link records how it was made (its basis).
"""

from __future__ import annotations

import html
import re
from collections import defaultdict
from pathlib import Path

import nace_class_tables as tables
import nace_rev2_1

FOLDER = "nace_class_links"
CENSUS = "2017_NAICS_to_ISIC_4.xlsx"
REGULATION = "Regulation_1893_2006_NACE_Rev2.html"
MAX_CLASSES = 8  # a source sector that spreads over more classes than this says too little about any of them

BASIS_OFFICIAL = "official tables"  # the chain ends at exactly one class
BASIS_CHOSEN = "official tables, reviewed choice"  # the chain ends at several; one or more chosen
BASIS_NAME = "reviewed name"  # from the source's own name for the product, industry or fuel
BASIS_CATEGORY = "reviewed category"  # from the source's own category tree
BASIS_WORDS = "words"  # a word in the name, inside the factor's own division
BASIS_ONLY = "only class of its division"
# Bases that decide the division too: a source code or a dependable category beats the division found by words.
STRONG = {BASIS_OFFICIAL, BASIS_CHOSEN, BASIS_CATEGORY}

FOOD_SOURCES = {
    "agribalyse_3_2_synthese", "agribalyse_3_2_etapes", "concito_big_climate_database",
    "concito_big_climate_database_web", "wrap_emission_factor_database_v2", "rivm_food_lca_2024", "rivm_food_lca_2019",
    "hestia_aggregated", "su_eatable_life", "owid_poore_nemecek_food",
}


def rules(text: str) -> list[tuple[re.Pattern, tuple[str, ...]]]:
    """Compile "regex | classes" lines; "-" gives no class."""
    out = []
    for line in text.strip().splitlines():
        if not line.strip():
            continue
        rx, _, codes = line.rpartition(" | ")
        out.append((re.compile(rx, re.I), () if codes.strip() == "-" else tuple(codes.split())))
    return out


def first(rule_list, text: str) -> tuple[str, ...] | None:
    return next((codes for rx, codes in rule_list if rx.search(text)), None)


def _cells(row_html: str) -> list[str]:
    return [re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", c))).strip()
            for c in re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>", row_html, re.S)]


def load_isic_to_nace2(path: Path) -> dict[str, set[str]]:
    """ISIC Rev. 4 class -> NACE Rev. 2 classes, from Annex I of Regulation (EC) No 1893/2006."""
    out: dict[str, set[str]] = defaultdict(set)
    n = 0
    for row in re.findall(r"<tr[^>]*>(.*?)</tr>", path.read_text(encoding="utf-8"), re.S):
        c = _cells(row)
        if len(c) >= 5 and re.fullmatch(r"\d\d\.\d\d", c[2]):
            n += 1
            for isic in re.findall(r"\d{4}", c[4]):
                out[isic].add(c[2])
    if n != 615 or len(out) != 419:
        raise ValueError(f"{path.name}: {n} NACE classes and {len(out)} ISIC classes read, not 615 and 419")
    return out


def load_naics_to_isic(path: Path) -> dict[str, set[str]]:
    from python_calamine import CalamineWorkbook

    out: dict[str, set[str]] = defaultdict(set)
    for r in CalamineWorkbook.from_path(str(path)).get_sheet_by_index(0).to_python()[1:]:
        naics, isic = (re.sub(r"\.0$", "", str(r[i])).strip() for i in (1, 4))
        if re.fullmatch(r"\d{6}", naics) and re.fullmatch(r"\d{2,4}", isic):  # leading zeros are lost in the file
            out[naics].add(isic.zfill(4))
    if len(out) < 1000:
        raise ValueError(f"{path.name}: only {len(out)} NAICS codes read")
    return out


class ClassLinker:
    def __init__(self, raw: Path) -> None:
        folder = raw / FOLDER
        corr = nace_rev2_1.load_correspondence(raw / "nace_rev2_1")
        self.nace2_to_21: dict[str, set[str]] = defaultdict(set)
        for lv, a, _, b, *_ in corr:
            if lv == 4 and a and b:
                self.nace2_to_21[a].add(b)
        nodes = nace_rev2_1.load(raw / "nace_rev2_1")["nodes"]
        self.classes = {c for c, lvl, *_ in nodes if lvl == "class"}
        by_div = defaultdict(list)
        for c in sorted(self.classes):
            by_div[c[:2]].append(c)
        self.only = {d: c[0] for d, c in by_div.items() if len(c) == 1}
        isic = load_isic_to_nace2(folder / REGULATION)
        naics = load_naics_to_isic(folder / CENSUS)
        self.chain = {n: {z for i in ii for x in isic.get(i, ()) for z in self.nace2_to_21[x]} for n, ii in naics.items()}
        self.naics = self._naics_links()
        self.bea = self._bea_links()
        self.exiobase, self.canada, self.faostat, self.crops, self.made, self.chemicals = (
            rules(t) for t in (tables.EXIOBASE, tables.CANADA, tables.FAOSTAT, tables.CROPS, tables.MADE,
                               tables.CHEMICALS))
        self.categories = [(re.compile(src), rx, codes) for src, (rx, codes) in (
            (line.partition("~")[0], rules(line.partition("~")[2])[0])
            for line in tables.CATEGORIES.strip().splitlines())]
        self.processed = re.compile(tables.PROCESSED, re.I)
        self.skip, self.building = re.compile(tables.WORDS_SKIP), re.compile(tables.WORDS_BUILDING)
        self.words = {d: rules(t) for d, t in tables.DIVISION_WORDS.items()}
        self.cbam = {a: tuple(b) for a, *b in (ln.split() for ln in tables.CBAM_CN.strip().splitlines())}
        self.fossil, self.renewable = re.compile(tables.FOSSIL, re.I), re.compile(tables.RENEWABLE, re.I)
        self._check()

    # ------------------------------------------------------------ codes
    def _naics_links(self) -> dict[str, tuple[tuple[str, ...], str]]:
        out = {n: ((next(iter(c)),), BASIS_OFFICIAL) for n, c in self.chain.items() if len(c) == 1}
        self.outside: list[tuple[str, str]] = []  # choices the official chain does not contain, all marked "!"
        for line in tables.NAICS_CHOICE.strip().splitlines():
            code, *picks = line.split()
            if picks == ["-"]:
                out[code] = ((), BASIS_CHOSEN)
                continue
            clean = tuple(p.strip("!") for p in picks)
            for p, c in zip(picks, clean):
                if c not in self.chain.get(code, set()):
                    if "!" not in p:
                        raise ValueError(f"NAICS {code}: {c} is not in the official chain and is not marked '!'")
                    self.outside.append((code, c))
            out[code] = (clean, BASIS_CHOSEN)
        return out

    def naics_prefix(self, prefixes) -> tuple[tuple[str, ...], str] | None:
        """Classes of every NAICS industry under the prefixes; None when one of them is too general or unknown."""
        hits = [v for n, v in self.naics.items() if n.startswith(tuple(prefixes))]
        known = {n for n in self.chain if n.startswith(tuple(prefixes))}
        if not known or any(n not in self.naics for n in known) or any(not c for c, _ in hits):
            return None
        codes = tuple(sorted({c for cc, _ in hits for c in cc}))
        if len(codes) > MAX_CLASSES:
            return None
        return codes, BASIS_OFFICIAL if all(b == BASIS_OFFICIAL for _, b in hits) else BASIS_CHOSEN

    def _bea_links(self) -> dict[str, tuple[tuple[str, ...], str] | None]:
        out = {}
        for line in tables.BEA_CODES.strip().splitlines():
            code, _, rest = line.partition(" ")
            if rest == "-":
                out[code] = None
            elif rest.startswith("n:"):
                out[code] = self.naics_prefix(rest[2:].split())
            else:
                out[code] = (tuple(rest.split()), BASIS_CHOSEN)
        return out

    def us_code(self, code: str) -> tuple[tuple[str, ...], str] | None:
        """A NAICS code (3 to 6 digits, padded with zeros) or a BEA sector code."""
        if code in self.bea:
            return self.bea[code]
        if not code.isdigit():
            return None
        if code in self.naics:
            return self.naics[code] if self.naics[code][0] else None
        return self.naics_prefix([code.rstrip("0") or code])

    def nace2_codes(self, codes) -> tuple[tuple[str, ...], str] | None:
        """NACE Rev. 2 (= UK SIC 2007) groups or classes -> Rev. 2.1 classes, from Eurostat's table."""
        found = {z for x, zz in self.nace2_to_21.items() if x.startswith(tuple(codes)) for z in zz}
        return (tuple(sorted(found)), BASIS_OFFICIAL) if 0 < len(found) <= MAX_CLASSES else None

    # ------------------------------------------------------------ one factor
    def link(self, src: str, category: str, activity: str, division: str | None, topic: str = "",
             code: str | None = None) -> tuple[tuple[str, ...], str] | None:
        """(NACE Rev. 2.1 classes, basis) for a factor, or None when its source is too general.

        Names and words only count when they agree with the factor's division; codes and dependable categories count
        in any case, and :meth:`division` then gives the division that goes with them.
        """
        hit = self._find(src, category, activity, division, topic, code)
        if not hit or not hit[0]:
            return None
        if hit[1] in STRONG or any(c[:2] == division for c in hit[0]):
            return hit
        return None

    def division(self, src: str, category: str, activity: str, division: str | None) -> tuple[str, str] | None:
        """(Rev. 2.1 division, Rev. 2 division) that a code or a dependable category asks for, when the given
        Rev. 2.1 division is not among its classes; None when nothing has to change."""
        hit = self._find(src, category, activity, division, "", None)
        if not hit or not hit[0] or hit[1] not in STRONG or any(c[:2] == division for c in hit[0]):
            return None
        divisions = {c[:2] for c in hit[0]}
        return (divisions.pop(), self.rev2_division(hit[0])) if len(divisions) == 1 else None

    def rev2_division(self, classes) -> str:
        """The NACE Rev. 2 division these Rev. 2.1 classes come from (the most common one, then the lowest code)."""
        n: dict[str, int] = defaultdict(int)
        for a, targets in self.nace2_to_21.items():
            n[a[:2]] += len(targets & set(classes))
        return min(n, key=lambda d: (-n[d], d))

    def _find(self, src, category, activity, division, topic, code) -> tuple[tuple[str, ...], str] | None:
        text = f"{category} | {activity}"
        low = text.lower()

        def named(rule_list, s: str, basis: str = BASIS_NAME):
            hit = first(rule_list, s)
            return (hit, basis) if hit else None

        # Sources with codes: the code decides, also when it says "too general".
        if src.startswith(("open_ceda", "us_epa_supply_chain", "us_supply_chain")):
            m = re.search(r"NAICS (\d{6})", activity) or re.search(r"\(([0-9A-Z]{3,6})\)\s*$", activity)
            return self.us_code(code or (m.group(1) if m else ""))
        if src == "ca_statcan_ghg_intensity_by_industry":
            m = re.search(r"\(IOIC (?:BS|GS|NP)(\d+)\)", activity)
            return self.naics_prefix([m.group(1).rstrip("0")]) if m and not m.group(1).startswith("9") else None
        if src == "uk_defra_spend_multipliers_1997_2023":
            m = re.search(r"\(SIC (\d+)((?:\.\d+)?)(IMP)?\)\s*$", activity)
            return self.nace2_codes([f"{int(m.group(1)):02d}{m.group(2)}"]) if m else None  # not COICOP, not ranges
        if src == "eurostat_env_ac_aeint_r2":
            m = re.search(r"\(NACE [A-U](\d{2})\)", activity)
            return self.nace2_codes([m.group(1)]) if m else None
        if src == "eu_cbam_default_values_definitive":
            m = re.search(r"\(CN (\d{4})", activity)
            hit = self.cbam.get(m.group(1)) if m else None
            return (hit, BASIS_CATEGORY) if hit else None
        # Sources with a dependable category tree.
        cat = category.lower()
        for src_rx, rx, codes in self.categories:
            if src_rx.match(src) and rx.search(cat):
                return (codes, BASIS_CATEGORY) if codes else None
        # Sources with their own product or industry names.
        if src.startswith("exiobase_"):
            name = re.sub(r"\s*\(EXIOBASE (product|industry)\)$", "", activity).strip().strip('"').lower()
            return named(self.exiobase, re.sub(r"\s+", " ", name))
        if src.startswith("openio_canada"):
            return named(self.canada, re.sub(r"\s*\((?:without|with) capital goods\)$", "", activity).strip().lower())
        if src.startswith("faostat_"):
            return named(self.faostat, activity.lower())
        if src in FOOD_SOURCES or (src.startswith("fr_ademe") and division == "01"):
            name = re.sub(r" \| .*$| · stage: .*$", "", activity.lower()).strip()  # without packaging and life-cycle stage
            if division == "01":
                return None if self.processed.search(name) else named(self.crops, name)
            return named(self.made, f"{cat} | {name}")
        if src.startswith("cullen"):
            return next(((c, BASIS_NAME) for rx, c in self.chemicals if rx.match(activity)), None)
        if not division:
            return None
        if division == "35":
            return None if self.skip.match(src) and topic != "Electricity" else self._energy(low, topic)
        if division in self.only:
            return (self.only[division],), BASIS_ONLY
        if self.skip.match(src) or (self.building.match(src) and division not in tables.BUILDING_DIVISIONS):
            return None
        return named(self.words.get(division, ()), low, BASIS_WORDS)

    def _energy(self, low: str, topic: str) -> tuple[tuple[str, ...], str] | None:
        if topic == "Heat, steam & cooling":
            return ("35.30",), BASIS_NAME
        if topic == "Electricity":
            if re.search(r"t ?& ?d\b|transmission|distribution loss|grid loss|\bpertes\b|netzverlust", low):
                return ("35.13", "35.14"), BASIS_NAME
            # The names of plants and grids mislead ("Gulf Wind", "Coal Creek"), so a named fuel in the category wins.
            category = low.split(" | ", 1)[0]
            for part in (category, low):
                f, r = bool(self.fossil.search(part)), bool(self.renewable.search(part))
                if f or r:
                    return (("35.11",) if f and not r else ("35.12",) if r and not f else ("35.11", "35.12")), BASIS_NAME
            return ("35.11", "35.12"), BASIS_NAME  # a grid mix, or a fuel that is partly renewable
        if re.search(r"biogas|biomethan|bio-?cng|bio-?lng|renewable|manure|sludge|wastewater|digest|gas works gas|town gas|klärgas|landfill gas", low):
            return ("35.21",), BASIS_WORDS
        if re.search(r"natural gas\b(?!oline)|erdgas|gaz naturel|aardgas|gas natural|naturgas|\bcng\b|\blng\b", low):
            return ("35.22", "35.23"), BASIS_WORDS
        return None

    def _check(self) -> None:
        """Every class named in the tables must exist in the official Rev. 2.1 list."""
        named = {c for r in (self.exiobase, self.canada, self.faostat, self.crops, self.made, self.chemicals, *self.words.values())
                 for _, cc in r for c in cc} | {c for *_, cc in self.categories for c in cc}
        named |= {c for cc in self.cbam.values() for c in cc} | {c for cc, _ in self.naics.values() for c in cc}
        named |= {c for v in self.bea.values() if v for c in v[0]}
        if named - self.classes:
            raise ValueError(f"not NACE Rev. 2.1 classes: {sorted(named - self.classes)}")
        for d, r in self.words.items():
            bad = [c for _, cc in r for c in cc if c[:2] != d]
            if bad:
                raise ValueError(f"division {d}: rules name other divisions: {bad}")
