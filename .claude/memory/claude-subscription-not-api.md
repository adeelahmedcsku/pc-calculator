---
name: claude-subscription-not-api
description: "User uses Claude only via a subscription, never the paid API, so API-price \"cost\" figures are not their spend"
metadata:
  node_type: memory
  type: user
  originSessionId: a8ae257f-cd43-4b68-a0a8-ca68bcefd99b
  modified: 2026-11-12T11:27:17.064Z
---

The user is on a Claude subscription plan and never uses the Anthropic API (pay-per-token).

**Why:** Tools like the claude-carbon plugin report a "Cost" in USD at API list prices (e.g. $8,762 all-time); the user pointed out this isn't money they spend.

**How to apply:** When showing token-based cost figures, label them as "API-price equivalent" or leave them out; never describe them as what the user paid. CO2 estimates from token counts are unaffected by the billing plan.
