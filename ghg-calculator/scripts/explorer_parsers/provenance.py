"""Where each factor comes from in its file: file, sheet (or table) and row (DECISIONS.md D-008).

The explorer's parsers read rows with openpyxl and the csv module. install() makes those readers hand out rows
that know their place (file, sheet, row number as shown in a spreadsheet program; for CSV files the line
number). Reading a value from such a row makes it the current row, and stamp() gives a factor the place of the
current row. A parser that reads a source row and builds a factor from it so gets that row's place without any
bookkeeping of its own. Parsers that read JSON, Parquet, xlrd or pandas data set the place themselves with
here(); python-calamine workbooks (old .xls files) are wrapped with calamine() because their classes cannot be
patched.

A place is (file, table, row):
* file: the path relative to ghg-calculator/, with "!member" for a file inside a zip archive;
* table: the sheet name of a workbook, a JSON path (e.g. "Resources"), or None for a CSV file;
* row: the row number a spreadsheet program shows (CSV: the line number, header = 1), or the record number
  (1-based) in a JSON list or a Parquet file; None when the table names a single JSON object.

build_factor_explorer.py resets the current place before each parser and stamps every factor when the parser
yields it (row() in gov_extra.py stamps it when the factor is made, which also covers parsers that collect
their factors before yielding them). check_refs.py re-opens every cited row and checks it.
"""

from __future__ import annotations

import builtins
import csv
import io
import os
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]  # ghg-calculator/
_ROOTS = tuple(dict.fromkeys((str(ROOT) + os.sep, str((ROOT / "data").resolve().parent) + os.sep)))
_DATA = tuple(r + "data" + os.sep for r in _ROOTS)

_current: tuple | None = None  # (file, sheet, row) of the last source row touched
_last_file: str | None = None  # the last data file opened, for readers that are not told their file


def rel(path) -> str:
    """A data file's path relative to ghg-calculator/, with "!" before a member of a zip archive.

    Always with forward slashes, so a build on Windows cites the same paths as one on Linux.
    """
    s = str(path)
    for root in _ROOTS:
        if s.startswith(root):
            return s[len(root):].replace(os.sep, "/")
    return s


def reset() -> None:
    global _current, _last_file
    _current = None
    _last_file = None


def current() -> tuple | None:
    return _current


def here(file, sheet=None, row=None) -> None:
    """Set the current place by hand (for JSON, Parquet, pandas or computed tables)."""
    global _current
    _current = (rel(file) if file is not None else None, sheet, row)


class _CalamineSheet:
    """A python-calamine sheet whose to_python() rows know their place."""

    def __init__(self, sheet, file):
        self._s, self._file = sheet, file

    def to_python(self, *a, **k):
        rows = self._s.to_python(*a, **k)
        skip = k.get("skip_empty_area", a[0] if a else True)
        start = self._s.start[0] if skip and self._s.start else 0
        return [TrackedList(r, (self._file, self._s.name, start + i + 1)) for i, r in enumerate(rows)]

    def __getattr__(self, name):
        return getattr(self._s, name)


class _CalamineWorkbook:
    def __init__(self, wb, file):
        self._wb, self._file = wb, file

    def get_sheet_by_name(self, name):
        return _CalamineSheet(self._wb.get_sheet_by_name(name), self._file)

    def get_sheet_by_index(self, i):
        return _CalamineSheet(self._wb.get_sheet_by_index(i), self._file)

    def __getattr__(self, name):
        return getattr(self._wb, name)


def calamine(wb, file=None):
    """Wrap a python_calamine.CalamineWorkbook so its sheets' rows know their place (file: path, or the data
    file opened last, e.g. a zip member read into memory)."""
    return _CalamineWorkbook(wb, rel(file) if file is not None else _last_file)


def ref_of(row) -> tuple | None:
    """The place of a tracked row, to keep with data a parser collects before it builds its factors."""
    return getattr(row, "ref", None)


def at(ref) -> None:
    """Make a place kept with ref_of() the current one again (just before building the factor)."""
    global _current
    if ref:
        _current = tuple(ref)


def span(rows) -> str | None:
    """Row numbers of the rows a factor combines (same file and table), e.g. "1581-1584" or "12, 40, 41"."""
    nums = sorted({r[2] if isinstance(r, tuple) else r for r in rows if r and (r[2] if isinstance(r, tuple) else r)})
    if len(nums) < 2:
        return None
    out, start, prev = [], nums[0], nums[0]
    for x in nums[1:] + [None]:
        if x is not None and x == prev + 1:
            prev = x
            continue
        out.append(str(start) if start == prev else f"{start}-{prev}")
        if x is not None:
            start = prev = x
    return ", ".join(out)


def stamp(factor: dict) -> dict:
    """Give a factor the current place, unless it already has one."""
    if "ref" not in factor and _current is not None:
        factor["ref"] = _current
    return factor


def _touch(ref) -> None:
    global _current
    _current = ref


class TrackedRow(tuple):
    """A row of values (openpyxl, values_only) that knows its place."""

    def __new__(cls, values, ref):
        obj = tuple.__new__(cls, values)
        obj.ref = ref
        return obj

    def __getitem__(self, i):
        _touch(self.ref)
        return tuple.__getitem__(self, i)

    def __iter__(self):
        _touch(self.ref)
        return tuple.__iter__(self)


class TrackedList(list):
    """A csv.reader row that knows its place."""

    def __init__(self, values, ref):
        list.__init__(self, values)
        self.ref = ref

    def __getitem__(self, i):
        _touch(self.ref)
        return list.__getitem__(self, i)

    def __iter__(self):
        _touch(self.ref)
        return list.__iter__(self)


class TrackedDict(dict):
    """A csv.DictReader row that knows its place."""

    def __init__(self, values, ref):
        dict.__init__(self, values)
        self.ref = ref

    def __getitem__(self, k):
        _touch(self.ref)
        return dict.__getitem__(self, k)

    def get(self, k, default=None):
        _touch(self.ref)
        return dict.get(self, k, default)

    def items(self):
        _touch(self.ref)
        return dict.items(self)

    def values(self):
        _touch(self.ref)
        return dict.values(self)


_orig = {}


def _remember(path) -> None:
    global _last_file
    s = str(path)
    if s.startswith(_DATA) or "!" in s:
        _last_file = rel(path)


def install() -> None:
    """Patch openpyxl, csv and file opening for the rest of this process (the explorer build only)."""
    if _orig:
        return
    import openpyxl
    from openpyxl.worksheet import _read_only
    from openpyxl.worksheet import worksheet as _ws

    _orig["load_workbook"] = openpyxl.load_workbook
    _orig["ws_iter_rows"] = _ws.Worksheet.iter_rows
    _orig["ro_iter_rows"] = _read_only.ReadOnlyWorksheet.iter_rows
    _orig["DictReader"] = csv.DictReader
    _orig["reader"] = csv.reader
    _orig["open"] = builtins.open
    _orig["read_text"] = Path.read_text
    _orig["read_bytes"] = Path.read_bytes
    _orig["path_open"] = Path.open
    _orig["zip_open"] = zipfile.ZipFile.open
    _orig["zip_read"] = zipfile.ZipFile.read

    def load_workbook(filename, *a, **k):
        wb = _orig["load_workbook"](filename, *a, **k)
        try:
            wb._prov_file = rel(filename) if isinstance(filename, (str, os.PathLike)) else _last_file
        except AttributeError:
            pass
        return wb

    def tracked_iter_rows(orig):
        def iter_rows(self, min_row=None, max_row=None, min_col=None, max_col=None, values_only=False):
            rows = orig(self, min_row, max_row, min_col, max_col, values_only)
            if not values_only:
                return rows
            file = getattr(self.parent, "_prov_file", None)
            return (TrackedRow(r, (file, self.title, i)) for i, r in enumerate(rows, start=min_row or 1))
        return iter_rows

    class DictReader(_orig["DictReader"]):
        def __init__(self, f, *a, **k):
            super().__init__(f, *a, **k)
            self._prov_file = _last_file

        def __next__(self):
            row = super().__next__()
            return TrackedDict(row, (self._prov_file, None, self.line_num))

    class _Reader:
        def __init__(self, inner, file):
            self._inner, self._prov_file = inner, file

        def __iter__(self):
            return self

        def __next__(self):
            row = next(self._inner)
            return TrackedList(row, (self._prov_file, None, self._inner.line_num))

        @property
        def line_num(self):
            return self._inner.line_num

        @property
        def dialect(self):
            return self._inner.dialect

    def reader(*a, **k):
        return _Reader(_orig["reader"](*a, **k), _last_file)

    def _open(file, *a, **k):
        if isinstance(file, (str, os.PathLike)):
            _remember(file)
        return _orig["open"](file, *a, **k)

    def read_text(self, *a, **k):
        _remember(self)
        return _orig["read_text"](self, *a, **k)

    def read_bytes(self, *a, **k):
        _remember(self)
        return _orig["read_bytes"](self, *a, **k)

    def path_open(self, *a, **k):
        _remember(self)
        return _orig["path_open"](self, *a, **k)

    def _member(z, name) -> None:
        zf = str(getattr(z, "filename", "") or "")
        if zf.lower().endswith((".xlsx", ".xlsm")):  # openpyxl reading a workbook's own parts
            return
        n = name.filename if isinstance(name, zipfile.ZipInfo) else str(name)
        _remember(f"{zf}!{n}")

    def zip_open(self, name, *a, **k):
        _member(self, name)
        return _orig["zip_open"](self, name, *a, **k)

    def zip_read(self, name, *a, **k):
        _member(self, name)
        return _orig["zip_read"](self, name, *a, **k)

    openpyxl.load_workbook = load_workbook
    _ws.Worksheet.iter_rows = tracked_iter_rows(_orig["ws_iter_rows"])
    _read_only.ReadOnlyWorksheet.iter_rows = tracked_iter_rows(_orig["ro_iter_rows"])
    csv.DictReader = DictReader
    csv.reader = reader
    builtins.open = _open
    Path.read_text = read_text
    Path.read_bytes = read_bytes
    Path.open = path_open
    zipfile.ZipFile.open = zip_open
    zipfile.ZipFile.read = zip_read
    _ = io  # (kept for readers that wrap zip members in io.TextIOWrapper: the member was remembered on open)
