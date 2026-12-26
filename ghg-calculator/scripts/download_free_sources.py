#!/usr/bin/env python3
"""Download the free emission factor datasets listed in data/free_sources/catalog.json.

Files go to data/raw/<source id>/ and every download is recorded in
data/raw/MANIFEST.json (URL, size, sha256, licence, date). The raw files are
reference data for building factor sets later; nothing here parses or runs them.

Examples:
    python3 scripts/download_free_sources.py --list
    python3 scripts/download_free_sources.py               # all "direct" sources <= 300 MB
    python3 scripts/download_free_sources.py --only desnz_2025_full ember_yearly
    python3 scripts/download_free_sources.py --max-mb 5000  # allow large files too
    python3 scripts/download_free_sources.py --force        # re-download existing files

Entries with "auto": false (non-commercial licences, very large or low-value files)
are only fetched with --all or --only <id>.

Sources marked "landing_page_only", "registration" or "api" are not fetched:
they need a person to click through, register or call an API. --list shows them
with the page to visit.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CATALOG = ROOT / "data" / "free_sources" / "catalog.json"
RAW_DIR = ROOT / "data" / "raw"
MANIFEST = RAW_DIR / "MANIFEST.json"
USER_AGENT = "ghg-calculator-downloader/1.0 (+open data fetch)"
CHUNK = 1 << 20


def load_catalog() -> list[dict]:
    with open(CATALOG) as f:
        return json.load(f)


def load_manifest() -> dict:
    if MANIFEST.exists():
        with open(MANIFEST) as f:
            return json.load(f)
    return {}


def save_manifest(manifest: dict) -> None:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    tmp = MANIFEST.with_suffix(".tmp")
    with open(tmp, "w") as f:
        json.dump(manifest, f, indent=2, sort_keys=True)
    tmp.replace(MANIFEST)


def safe_name(name: str) -> str:
    """Keep file names plain: no path separators, no leading dots."""
    name = urllib.parse.unquote(name).split("/")[-1].split("\\")[-1]
    name = re.sub(r"[^A-Za-z0-9._-]+", "_", name).lstrip(".")
    return name[:200] or "download"


def filename_for(entry: dict, response) -> str:
    if entry.get("filename"):
        return safe_name(entry["filename"])
    cd = response.headers.get("Content-Disposition", "")
    m = re.search(r"filename\*?=(?:UTF-8'')?\"?([^\";]+)", cd)
    if m:
        return safe_name(m.group(1))
    path_name = Path(urllib.parse.urlparse(response.geturl()).path).name
    return safe_name(path_name or entry["id"])


def check_file(path: Path, size: int, length: str | None) -> str | None:
    """Catch truncated downloads and HTML error/challenge pages saved as data."""
    if length and size != int(length):
        return f"truncated: got {size} of {length} bytes"
    with open(path, "rb") as f:
        head = f.read(512)
    if head.startswith(b"PK"):
        try:
            with zipfile.ZipFile(path) as z:
                z.namelist()
        except zipfile.BadZipFile:
            return "broken zip/xlsx (incomplete download?)"
    elif b"<html" in head[:400].lower() or b"<!doctype html" in head[:400].lower():
        return "server returned an HTML page instead of the data file"
    return None


def download(entry: dict, max_bytes: int, force: bool, manifest: dict) -> str:
    url = entry["url"]
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=120) as resp:
        if url.startswith("https://") and not resp.geturl().startswith("https://"):
            return f"skipped: https redirected to plain http {resp.geturl()}"
        length = resp.headers.get("Content-Length")
        if length and int(length) > max_bytes:
            return f"skipped: {int(length) / 1e6:.0f} MB > limit (use --max-mb)"
        name = filename_for(entry, resp)
        dest_dir = RAW_DIR / entry["id"]
        dest = dest_dir / name
        prev = manifest.get(entry["id"])
        if dest.exists() and prev and not force:
            return f"exists: {dest.relative_to(ROOT)}"
        dest_dir.mkdir(parents=True, exist_ok=True)
        part = dest.with_name(dest.name + ".part")
        sha = hashlib.sha256()
        size = 0
        with open(part, "wb") as out:
            while chunk := resp.read(CHUNK):
                size += len(chunk)
                if size > max_bytes:
                    out.close()
                    part.unlink(missing_ok=True)
                    return f"skipped: over {max_bytes / 1e6:.0f} MB while downloading"
                sha.update(chunk)
                out.write(chunk)
        problem = check_file(part, size, length)
        if problem:
            part.unlink(missing_ok=True)
            raise OSError(problem)
        part.replace(dest)
        manifest[entry["id"]] = {
            "name": entry.get("name"),
            "publisher": entry.get("publisher"),
            "license": entry.get("license"),
            "url": url,
            "final_url": resp.geturl(),
            "file": dest.relative_to(ROOT).as_posix(),
            "size_bytes": size,
            "sha256": sha.hexdigest(),
            "content_type": resp.headers.get("Content-Type"),
            "downloaded_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        }
        return f"ok: {dest.relative_to(ROOT)} ({size / 1e6:.1f} MB)"


def add_manual(catalog: list[dict], source_id: str, file: str) -> int:
    """Copy a hand-downloaded file into data/raw/<id>/ and record it in the manifest."""
    import shutil

    entry = next((e for e in catalog if e["id"] == source_id), None)
    if entry is None:
        print(f"Unknown id {source_id!r}; see --list", file=sys.stderr)
        return 2
    src = Path(file).expanduser()
    if not src.is_file():
        print(f"No such file: {src}", file=sys.stderr)
        return 2
    dest_dir = RAW_DIR / source_id
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest = dest_dir / safe_name(src.name)
    shutil.copyfile(src, dest)
    problem = check_file(dest, dest.stat().st_size, None)
    if problem:
        dest.unlink()
        print(f"Not added: {problem}", file=sys.stderr)
        return 1
    sha = hashlib.sha256(dest.read_bytes()).hexdigest()
    manifest = load_manifest()
    manifest[source_id] = {
        "name": entry.get("name"), "publisher": entry.get("publisher"), "license": entry.get("license"),
        "url": entry.get("landing_url") or entry.get("url"), "final_url": None,
        "file": dest.relative_to(ROOT).as_posix(), "size_bytes": dest.stat().st_size, "sha256": sha,
        "content_type": None, "downloaded_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "added_manually": True,
    }
    save_manifest(manifest)
    print(f"Added {dest.relative_to(ROOT)}. A parser is needed before its factors show in the explorer.")
    return 0


def write_readme(catalog: list[dict], manifest: dict) -> None:
    def cell(x) -> str:
        return str(x or "").replace("|", "/").replace("\n", " ")

    def row(e: dict) -> str:
        got = manifest.get(e["id"])
        status = f"✅ {got['size_bytes'] / 1e6:.1f} MB" if got else ""
        link = e.get("url") if e.get("access") == "direct" else (e.get("landing_url") or e.get("url"))
        return (f"| `{e['id']}` | {cell(e.get('name'))} | {cell(e.get('region'))} | {cell(e.get('coverage'))} "
                f"| {cell(e.get('license'))} | {status} | [link]({link}) |")

    head = "| id | Dataset | Region | Coverage | Licence | Downloaded | Source |\n|---|---|---|---|---|---|---|"
    sections = [
        ("Downloaded automatically", lambda e: e["id"] in manifest),
        ("Direct download, opt-in only (`--only <id>` or `--all`)",
         lambda e: e["id"] not in manifest and e.get("access") == "direct"),
        ("Needs a person: registration, form, API key or JavaScript page",
         lambda e: e.get("access") in ("registration", "landing_page_only", "api")),
    ]
    out = [
        "# Free emission factor sources",
        "",
        "Generated by `python3 scripts/download_free_sources.py --readme` from",
        "[catalog.json](catalog.json) and `data/raw/MANIFEST.json`. Do not edit by hand.",
        "",
        f"{len(catalog)} datasets: {sum(1 for e in catalog if e['id'] in manifest)} downloaded to `data/raw/<id>/`.",
        "Licences are as stated by each publisher; \"unknown\" means none was published or found.",
        "Check the licence before using a dataset commercially or redistributing derived factors.",
        "",
    ]
    for title, pick in sections:
        rows = [e for e in catalog if pick(e)]
        for group, label in (("government", "Governments and agencies"), ("open_data", "Research, NGO and open-data projects")):
            sub = [e for e in rows if e.get("group") == group]
            if sub:
                out += [f"## {title}: {label} ({len(sub)})", "", head, *map(row, sub), ""]
    path = CATALOG.parent / "README.md"
    path.write_text("\n".join(out))
    print(f"Wrote {path.relative_to(ROOT)}")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--list", action="store_true", help="show the catalogue and exit")
    ap.add_argument("--only", nargs="+", metavar="ID", help="download only these source ids")
    ap.add_argument("--max-mb", type=float, default=300, help="skip files larger than this (default 300)")
    ap.add_argument("--force", action="store_true", help="re-download files already in the manifest")
    ap.add_argument("--add", nargs=2, metavar=("ID", "FILE"),
                    help="register a file you downloaded by hand (browser, after sign-up) under data/raw/ID/")
    ap.add_argument("--readme", action="store_true", help="rewrite data/free_sources/README.md from the catalogue and manifest")
    ap.add_argument("--all", action="store_true", help='include entries marked "auto": false (e.g. non-commercial licences)')
    args = ap.parse_args()

    catalog = load_catalog()
    if args.list:
        for e in catalog:
            size = f"{e['size_bytes'] / 1e6:.1f} MB" if e.get("size_bytes") else "?"
            where = e.get("url") if e.get("access") == "direct" else e.get("landing_url") or e.get("url")
            print(f"{e['id']:40s} {e.get('access', '?'):18s} {size:>10s}  {where}")
        return 0

    if args.add:
        return add_manual(catalog, *args.add)

    if args.readme:
        write_readme(catalog, load_manifest())
        return 0

    wanted = set(args.only or [])
    unknown = wanted - {e["id"] for e in catalog}
    if unknown:
        print(f"Unknown ids: {', '.join(sorted(unknown))}", file=sys.stderr)
        return 2

    manifest = load_manifest()
    max_bytes = int(args.max_mb * 1e6)
    failures = 0
    for e in catalog:
        if wanted and e["id"] not in wanted:
            continue
        if not wanted and not args.all and e.get("auto") is False:
            print(f"[{e['id']}] skipped by default: {e.get('auto_reason', 'see catalogue')} (use --only {e['id']} or --all)")
            continue
        if e.get("access") != "direct" or not e.get("url"):
            if wanted:
                print(f"[{e['id']}] not a direct download ({e.get('access')}): visit {e.get('landing_url') or e.get('url')}")
            continue
        for attempt in range(1, 4):
            try:
                result = download(e, max_bytes, args.force, manifest)
                break
            except (urllib.error.URLError, TimeoutError, OSError) as exc:
                result = f"FAILED after {attempt} tries: {exc}"
                time.sleep(2 * attempt)
        if result.startswith("FAILED"):
            failures += 1
        print(f"[{e['id']}] {result}", flush=True)
        save_manifest(manifest)
        time.sleep(0.5)  # be polite to the publishers' servers
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
