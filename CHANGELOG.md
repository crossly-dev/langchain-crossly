# Changelog

## 0.1.0 (2026-11-30)

First release.

- `CrosslyToolkit` with 15 tools: search, list and get listings, create a draft, update a price, crosspost,
  delist, list inventory, adjust quantity, list and get orders, mark shipped, list and answer offers, and the
  sales summary.
- `read_only`, `include_destructive` and `selected_tools` toolkit options.
- Sync and async tools over the Crossly REST API with retries, `Retry-After` and idempotency keys on writes.
