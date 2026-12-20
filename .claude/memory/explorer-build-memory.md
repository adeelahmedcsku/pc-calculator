---
name: explorer-build-memory
description: "Full factor explorer build peaks at about 3.4 GiB RSS; a 3000M memory cap OOM-kills it, 4500M works"
metadata:
  node_type: memory
  type: project
  originSessionId: 88a6d627-124f-4363-a436-98077906e5f6
  modified: 2026-12-08T01:34:17.019Z
---

The full explorer build (`ghg-calculator/scripts/build_factor_explorer.py`, which also rebuilds the factor library
and the CSV files) peaked at 3,555,680 KB RSS (3.39 GiB) on 2026-12-08, with 1.38 million rows from 170 sources,
and at 3,649,512 KB (3.48 GiB) later that night once it also wrote file/sheet/row and ran the row check (D-008).
Under `systemd-run --user --scope -p MemoryMax=3000M -p MemorySwapMax=0` it was OOM-killed about 5 minutes in;
with `MemoryMax=4500M` it finished in 7 to 9 minutes (parse, page, library, CSVs, row check).

**Why:** the machine has no swap and little free memory, so the build must always run under a cap (house rule),
but the cap has to fit the build's real peak, which grows as sources are added.

**How to apply:** check `free -m` first (roughly 4.5 GB available), use `MemoryMax=4500M` or the latest measured
peak plus a margin, and set `PYTHONUNBUFFERED=1` so the log shows which parser was running if the build is killed.
`--reuse-data` needs about 1.2 GB but does not reclassify NACE, so NACE rule changes need the full build.
Related: [[keep-derived-data-in-sync]].
