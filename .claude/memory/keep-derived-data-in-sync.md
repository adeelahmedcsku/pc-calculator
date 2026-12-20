---
name: keep-derived-data-in-sync
description: "Whenever factor data, the explorer or its database/files change, regenerate everything derived from them (factor library SQLite, CSV exports) in the same step"
metadata:
  node_type: memory
  type: feedback
  originSessionId: e16f8778-ad69-40a1-94e8-76da8388b7cb
  modified: 2026-12-12T22:27:02.986Z
---

When the emission-factor data changes (explorer rebuild, new source, parser fix, NACE files), also rebuild everything made from it: `ghg-calculator/data/factor_library/factors.sqlite` (scripts/build_factor_library.py) and `ghg-calculator/data/factor_csv/` (scripts/export_factor_csvs.py). Never leave them as stale snapshots. Since 2026-12-08, `build_factor_explorer.py` does this itself at the end (opt out only with `--no-downstream` while iterating), and `--reuse-data` re-embeds the page data without re-parsing.

**Why:** The user said (2026-12-08) "whenever the database or files get updated you do it ... as in future i will convert these things into a database and software". The factor library and CSVs are the seed of that future database, so they must always match the explorer.

**How to apply:** After any change that touches factor data, check that the downstream rebuild ran (library meta `explorer_page_sha256` matches the page, CSV README build time) and report it. Keep the library schema and stable factor ids backward compatible, since software will build on them. Recorded in DECISIONS.md D-005; see [[decisions-log]], [[co2-vs-co2e]], [[gwp-configurable]].

Since 2026-12-12 the chain also runs `scripts/build_residual_mix_defaults.py` right after the library (D-010): it copies the AIB residual mixes into `src/ghg_calculator/factors/residual_mix_aib.json`, the calculator's default market-based factor, and `tests/unit/test_residual_mix.py` fails if that table and the library disagree.

Since 2026-12-08 the downstream chain also runs `scripts/check_factor_rows.py` (D-008): every factor must record its file, sheet and row, so a new or changed parser must read rows through the tracked readers or call `provenance.here()`/`at()` (scripts/explorer_parsers/provenance.py), and the row check's `data/factor_library/row_check.json` should show no flagged source afterwards.
