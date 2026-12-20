---
name: co2-vs-co2e
description: Every factor must record CO2-only vs CO2e basis; check the unit column of every source; CO2-only treatment configurable with explanations
metadata:
  node_type: memory
  type: project
  originSessionId: a8ae257f-cd43-4b68-a0a8-ca68bcefd99b
  modified: 2026-12-06T11:04:33.948Z
---

Each emission factor must carry its gas basis (CO2 only, CO2+CH4+N2O, or all Kyoto gases as CO2e), and how CO2-only factors are treated in calculations must be configurable (e.g. warn vs block), with explanations shown to users. Known CO2-only sources: AIB European residual mixes, UBA "CO₂-Emissionsfaktor" (German fossil fuel CO2 factors). Decision D-002 in DECISIONS.md, dated 2026-12-06.

**Why:** A CO2-only factor makes methane- and refrigerant-heavy activities look better than they are; the user wants this visible and controlled, not silently mixed with CO2e factors.

**How to apply:** Whenever adding or reviewing a factor source, check its unit column and notes ("kg CO2" vs "kg CO2e", "CO₂-Emissionsfaktor" vs "THG-Emissionsfaktor") and record the basis; never assume CO2e when the unit says CO2. Flag unclear ones as "basis unknown". Related: [[gwp-configurable]], [[decisions-log]].
