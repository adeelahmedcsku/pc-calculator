"""NACE Rev. 2 and Rev. 2.1 from Eurostat's own files, for the explorer and the factor library.

The files are in data/raw/nace_rev2_1/ (sources, dates and SHA-256 hashes in PROVENANCE.json there):

* the NACE Rev. 2.1 structure (all levels, titles in 24 languages), and
* the official correspondence table NACE Rev. 2 -> NACE Rev. 2.1 (Eurostat ShowVoc, class level).

Factors in this project carry a NACE Rev. 2 division. NACE Rev. 2.1 (Delegated Regulation (EU) 2023/137,
used from 2025) keeps the 2-digit codes of 87 divisions and drops division 45, but 32 Rev. 2 divisions send
some of their classes to other divisions (for example 45 to 46, 47 and 95; 63 partly to 60). So each Rev. 2
division gets its main Rev. 2.1 division:

* the division with the same code, when the correspondence keeps any of its classes there (the core of the
  division stays: 63 "information services" stays 63 "computing infrastructure, data processing, hosting");
* otherwise the division that receives most of its classes (45 -> 46 and 47 with 9 classes each: the lower
  code, 46, with 47 and 95 listed as well).

The other divisions a Rev. 2 division splits into are kept too, so a factor can show them. Never join the two
versions on class codes alone: 23 class codes exist in both with a different meaning (Eurostat's manual, 2026).

The official NACE Rev. 2 structure (21 sections, 88 divisions) is read from the Rev. 2 columns of the same
correspondence table. The project's own code list (data/nacecode_*.csv, from the owner's database) mixes the two
versions: Rev. 2.1's 22 sections, titles and new classes, plus Rev. 2's division 45 and its classes. The explorer's
keyword and crosswalk rules assign divisions from that list, which at division level are Rev. 2 codes (45 included),
so they are shown under the official Rev. 2 structure and mapped to Rev. 2.1 here.
"""

from __future__ import annotations

import csv
import re
from collections import Counter, defaultdict
from pathlib import Path

STRUCTURE = "eurostat_nace_rev2_1_structure/NACE_Rev2.1_Heading_All_Languages.tsv"
CORRESPONDENCE = "eurostat_nace_rev2_to_rev2_1_correspondence/NACE_Rev.2_NACE_Rev.2.1_CorrespondenceTable.tsv"
NOTES = "eurostat_nace_rev2_1_explanatory_notes/NACE_Rev.2.1_Explanatory_Notes.tsv"


# NACE Rev. 2 division 45 (sale and repair of motor vehicles) has no division of the same code in Rev. 2.1:
# repair went to 95, retail sale to 47 and wholesale to 46. A factor whose activity names only one of these goes
# there; one that mixes them ("sale, maintenance, repair", "trade and repair") keeps the default, 46, with 47 and
# 95 listed. Rules: (Rev. 2 division, words that must appear, words that must not, Rev. 2.1 division).
ACTIVITY_RULES = [
    ("45", r"repair|maintenance|car wash|oil change|lubrication|glass replacement|修理",
     r"\bsales?\b|dealer|\btrade\b|store|retail|wholesale", "95"),
    ("45", r"dealer|\bstores?\b|retail|\bsales?\b", r"repair|maintenance|wholesale|修理", "47"),
    ("45", r"wholesale", r"repair|maintenance|retail|修理", "46"),
]


# Official NACE Rev. 2 sections by division range (Eurostat), used to check the structure read from the file.
REV2_SECTIONS = {"A": (1, 3), "B": (5, 9), "C": (10, 33), "D": (35, 35), "E": (36, 39), "F": (41, 43),
                 "G": (45, 47), "H": (49, 53), "I": (55, 56), "J": (58, 63), "K": (64, 66), "L": (68, 68),
                 "M": (69, 75), "N": (77, 82), "O": (84, 84), "P": (85, 85), "Q": (86, 88), "R": (90, 93),
                 "S": (94, 96), "T": (97, 98), "U": (99, 99)}


def level(code: str) -> str | None:
    if re.fullmatch(r"[A-Z]", code):
        return "section"
    if re.fullmatch(r"\d\d", code):
        return "division"
    if re.fullmatch(r"\d\d\.\d", code):
        return "group"
    if re.fullmatch(r"\d\d\.\d\d", code):
        return "class"
    return None


def _cell(text: str | None) -> str:
    """Eurostat's TSV files write line breaks inside a cell as a literal backslash-n (and tabs as backslash-t)."""
    return (text or "").replace("\\n", "\n").replace("\\t", "\t").strip()


def _title(text: str, lvl: str) -> str:
    text = re.sub(r"\s+", " ", text).strip()
    return text[:1] + text[1:].lower() if lvl == "section" else text  # sections are in capitals


def load(folder: Path) -> dict:
    """Structure and Rev. 2 -> Rev. 2.1 division map, in the form library_build.build() takes."""
    s, c = folder / STRUCTURE, folder / CORRESPONDENCE
    for p in (s, c):
        if not p.exists():
            raise FileNotFoundError(f"{p} is missing (see data/raw/nace_rev2_1/PROVENANCE.json)")
    nodes: list[tuple[str, str, str, str | None]] = []
    section = None
    with s.open(encoding="utf-8", newline="") as fh:
        for row in csv.DictReader(fh, delimiter="\t"):
            code = row["NACE_CODE"].strip()
            lvl = level(code)
            if lvl is None:
                continue
            if lvl == "section":
                section, parent = code, None
            else:
                parent = {"division": section, "group": code[:2], "class": code[:4]}[lvl]
            nodes.append((code, lvl, _title(row["EN_DESC"], lvl), parent))
    counts = Counter(n[1] for n in nodes)
    if (counts["section"], counts["division"], counts["group"], counts["class"]) != (22, 87, 287, 651):
        raise ValueError(f"unexpected NACE Rev. 2.1 structure counts: {dict(counts)}")

    links: dict[str, Counter] = defaultdict(Counter)
    with c.open(encoding="utf-8", newline="") as fh:
        for row in csv.DictReader(fh, delimiter="\t"):
            if (row.get("Level") or "").strip() != "4":  # class links only (the 46.89 note row has no level)
                continue
            a, b = row["NACE_Rev_2_Code"].strip(), row["NACE_Rev_2_1_Code"].strip()
            if level(a) == "class" and level(b) == "class":
                links[a[:2]][b[:2]] += 1
    if len(links) != 88:
        raise ValueError(f"the correspondence covers {len(links)} NACE Rev. 2 divisions, not 88")

    out: dict[str, list[tuple[str, str, int]]] = {}
    for div, cnt in sorted(links.items()):
        targets = sorted(cnt, key=lambda t: (t != div, -cnt[t], t))
        if len(targets) == 1:
            kind = "same" if targets[0] == div else "moved"
        else:
            kind = "same, split" if div in cnt else "split"
        out[div] = [(t, kind, cnt[t]) for t in targets]
    return {"nodes": nodes, "map": out, "rules": ACTIVITY_RULES, "rev2_nodes": load_rev2(folder),
            "titles": load_titles(folder), "notes": load_notes(folder),
            "correspondence": load_correspondence(folder)}


def load_titles(folder: Path) -> list[tuple[str, str, str]]:
    """Every NACE Rev. 2.1 heading in the 24 languages of Eurostat's structure file: (code, language, title)."""
    out = []
    with (folder / STRUCTURE).open(encoding="utf-8", newline="") as fh:
        rd = csv.DictReader(fh, delimiter="\t")
        langs = [(c, c[:-5].lower()) for c in rd.fieldnames or [] if c.endswith("_DESC")]
        for row in rd:
            code = row["NACE_CODE"].strip()
            lvl = level(code)
            if lvl is None:
                continue
            # as published (sections in capitals): case rules differ by language, e.g. German nouns
            out += [(code, lang, re.sub(r"\s+", " ", row[col]).strip()) for col, lang in langs if (row.get(col) or "").strip()]
    return out


def load_notes(folder: Path) -> list[tuple[str, str, str, str, str]]:
    """Eurostat's explanatory notes for every NACE Rev. 2.1 heading (English):
    (code, implementation rule, includes, also includes, excludes)."""
    f = folder / NOTES
    if not f.exists():
        return []
    out = []
    with f.open(encoding="utf-8", newline="") as fh:
        for row in csv.DictReader(fh, delimiter="\t"):
            code = (row.get("Code") or "").strip()
            if level(code):
                out.append((code, _cell(row.get("Implementation_Rule")), _cell(row.get("Includes")),
                            _cell(row.get("Includes_also")), _cell(row.get("Excludes"))))
    return out


def load_correspondence(folder: Path) -> list[tuple]:
    """Eurostat's official correspondence table NACE Rev. 2 -> Rev. 2.1, every level, as published:
    (level, Rev. 2 code, Rev. 2 title, Rev. 2.1 code, Rev. 2.1 title, common content, number of Rev. 2.1 codes the
    Rev. 2 code is linked to, type of mapping, type of correspondence)."""
    out = []
    with (folder / CORRESPONDENCE).open(encoding="utf-8", newline="") as fh:
        for row in csv.DictReader(fh, delimiter="\t"):
            lv = (row.get("Level") or "").strip()
            n = (row.get("NumberOfCorresponding_NACE2") or "").strip()
            out.append((int(lv) if lv.isdigit() else None, (row.get("NACE_Rev_2_Code") or "").strip() or None,
                        _cell(row.get("NACE_Rev_2_Title")) or None, (row.get("NACE_Rev_2_1_Code") or "").strip() or None,
                        _cell(row.get("NACE_Rev_2_1_Title")) or None, _cell(row.get("Common_Content")) or None,
                        int(n) if n.isdigit() else None, _cell(row.get("TypeOfMapping")) or None,
                        _cell(row.get("TypeOfCorrespondence")) or None))
    return out


def _norm_title(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", text.lower().replace("&", "and")).strip()


def check_owner_list(folder: Path, owner_csv: Path) -> list[dict]:
    """Compare the owner's NACE list (data/nacecode_*.csv) with the official NACE Rev. 2.1 and Rev. 2 lists.

    One row per code in the owner's list, with what it is officially and what to use instead. The list mixes the
    two versions (DECISIONS.md D-006), so a code is only "official Rev. 2.1" when it exists in Rev. 2.1 with the
    same title; Rev. 2 codes get the Rev. 2.1 codes that Eurostat's correspondence table links them to.
    """
    rev21 = {code: (lvl, title) for code, lvl, title, _ in load(folder)["nodes"]}
    rev2 = {code: (lvl, title) for code, lvl, title, _ in load_rev2(folder)}
    links: dict[str, list[str]] = defaultdict(list)
    for lv, a, _, b, *_ in load_correspondence(folder):
        if a and b and b not in links[a]:
            links[a].append(b)
    out = []
    with owner_csv.open(encoding="utf-8-sig", newline="") as fh:
        for row in csv.DictReader(fh):
            code, title = row["nace_code"].strip(), row["title"].strip()
            lvl = level(code)
            t21, t2 = rev21.get(code, (None, ""))[1], rev2.get(code, (None, ""))[1]
            same21 = bool(t21) and _norm_title(title) == _norm_title(t21)
            same2 = bool(t2) and _norm_title(title) == _norm_title(t2)
            if code in rev21 and (same21 or not same2):
                status = "official Rev. 2.1" if same21 else "official Rev. 2.1 code, title differs"
                use = code
            elif code in rev21:  # the code exists in both versions, and the list has its Rev. 2 title
                same_scope = links.get(code, [code]) == [code]
                status = ("official Rev. 2.1 code with its Rev. 2 title" if same_scope else
                          "Rev. 2 meaning: Eurostat links this code to other Rev. 2.1 codes")
                use = code if same_scope else " ".join(links.get(code, []))
            elif code in rev2:
                status = "Rev. 2 only (not in Rev. 2.1)"
                use = " ".join(links.get(code, []))
            else:
                status = "in neither official list"
                use = ""
            out.append({"nace_code_id": row.get("nace_code_id", ""), "nace_code": code, "level": lvl or "",
                        "title_in_list": title, "status": status, "use_rev2_1_code": use,
                        "official_rev2_1_title": t21, "official_rev2_title": t2})
    return out


def load_rev2(folder: Path) -> list[tuple[str, str, str, str | None]]:
    """The official NACE Rev. 2 structure, (code, level, title, parent), from the correspondence table.

    The table lists every Rev. 2 heading in order (a section, its divisions, their groups and classes), so a
    division belongs to the last section before it. The result is checked against Eurostat's section ranges.
    """
    c = folder / CORRESPONDENCE
    if not c.exists():
        raise FileNotFoundError(f"{c} is missing (see data/raw/nace_rev2_1/PROVENANCE.json)")
    seen: dict[str, tuple[str, str, str, str | None]] = {}
    section = None
    with c.open(encoding="utf-8", newline="") as fh:
        for row in csv.DictReader(fh, delimiter="\t"):
            code = (row.get("NACE_Rev_2_Code") or "").strip()
            lvl = level(code)
            if lvl is None:
                continue
            if lvl == "section":
                section = code
            if code in seen:
                continue
            parent = None if lvl == "section" else {"division": section, "group": code[:2], "class": code[:4]}[lvl]
            seen[code] = (code, lvl, _title(row["NACE_Rev_2_Title"], lvl), parent)
    nodes = list(seen.values())
    counts = Counter(n[1] for n in nodes)
    if (counts["section"], counts["division"], counts["group"], counts["class"]) != (21, 88, 272, 615):
        raise ValueError(f"unexpected NACE Rev. 2 structure counts: {dict(counts)}")
    for code, lvl, _, parent in nodes:
        if lvl == "division":
            lo, hi = REV2_SECTIONS[parent]
            if not lo <= int(code) <= hi:
                raise ValueError(f"NACE Rev. 2 division {code} read under section {parent}")
    return nodes


def assigner(data: dict):
    """A function (Rev. 2 division, category, activity) -> Rev. 2.1 division, from load()'s result."""
    first = {rev2: targets[0][0] for rev2, targets in data["map"].items() if targets}
    rules: dict[str, list] = defaultdict(list)
    for rev2, inc, exc, target in data.get("rules", []):
        rules[rev2].append((re.compile(inc, re.I), re.compile(exc, re.I) if exc else None, target))

    def assign(rev2: str, category: str = "", activity: str = "") -> str | None:
        text = f"{category} {activity}"
        for inc, exc, target in rules.get(rev2, ()):
            if inc.search(text) and not (exc and exc.search(text)):
                return target
        return first.get(rev2)

    return assign


if __name__ == "__main__":
    data = load(Path(__file__).resolve().parent.parent / "data" / "raw" / "nace_rev2_1")
    split = {k: v for k, v in data["map"].items() if len(v) > 1}
    print(f"{len(data['nodes'])} NACE Rev. 2.1 headings; {len(data['map'])} Rev. 2 divisions, {len(split)} split:")
    for k, v in split.items():
        print(f"  {k} -> " + ", ".join(f"{t} ({n})" for t, _, n in v))
