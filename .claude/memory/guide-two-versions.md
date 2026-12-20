---
name: guide-two-versions
description: The carbon footprint guide exists as CARBON_FOOTPRINT_GUIDE.md and carbon_footprint_guide.html; every guide change goes into both
metadata:
  node_type: memory
  type: feedback
  originSessionId: e16f8778-ad69-40a1-94e8-76da8388b7cb
  modified: 2026-12-14T22:46:05.934Z
---

The guide has two hand-maintained versions in the project root: `CARBON_FOOTPRINT_GUIDE.md` and the designed `carbon_footprint_guide.html`, which is the one the user reads in the browser (file:///data/PersonalCarboncalculator/carbon_footprint_guide.html). Their structure differs (the HTML has "Part N" sections, "In this project" and "Watch out" callout boxes, SVG charts), so a change is mirrored by hand, not generated from the Markdown.

**Why:** The user reads the HTML version and asked (2026-12-14) whether it gets updated too.

**How to apply:** Make every guide edit in both files in the same step, with the Edit tool rather than whole-file rewrites, and tell the user where each change landed in the HTML. Related: [[decisions-log]], [[keep-derived-data-in-sync]].
