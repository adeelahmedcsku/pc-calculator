---
name: gwp-configurable
description: GWP100 values (AR5 and AR6) must be configurable in the admin panel with IPCC defaults and explanations; store gas masses so CO2e can be recalculated
metadata:
  node_type: memory
  type: project
  originSessionId: a8ae257f-cd43-4b68-a0a8-ca68bcefd99b
  modified: 2026-12-06T11:04:29.817Z
---

GWP100 sets AR5 and AR6 must be configurable in the (planned) admin panel, seeded with IPCC defaults (CO2 1/1, CH4 28 / 27–29.8, N2O 265/273, HFC-134a 1,300/1,530, SF6 23,500/25,200, NF3 16,100/17,400, PFCs in the thousands), editable per gas, with an explanation for each. Every result records the set and values used. Decision D-001 in DECISIONS.md, dated 2026-12-06.

**Why:** Reporting standards and regulators differ on which IPCC assessment to use, and the user wants calculations to follow whichever one applies, with the reason visible to users.

**How to apply:** In parsers and data models, keep gases unweighted (kg CO2, kg CH4, kg N2O per unit) whenever the source provides them, and record the publisher's GWP basis when only a CO2e total exists. Don't hard-code a new GWP table. Known inconsistency to resolve: `ghg_calculator/factors/gwp.py` uses AR6 CH4 27.9, while `scripts/explorer_parsers/gov_extra.py` uses 27.0 (AR6 has fossil 29.8 and non-fossil ~27). Related: [[co2-vs-co2e]], [[decisions-log]].
