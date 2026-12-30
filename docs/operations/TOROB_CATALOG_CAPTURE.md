# Torob W3A — transactional catalog capture (issue #750)

**Offline candidate; not an activation runbook.** Depends on W1 (#744) and W2
(#746). The migration `torob03cap01` follows `torob02outbox01`. It installs
three PostgreSQL AFTER-row triggers, a singleton control row (disabled), and a
per-product source change ledger. It does not configure credentials, run a
worker, or make network requests.

## Capture scope

- Products: insert, hard delete, and changes to public identity, title, SKU,
  current/old price, binary availability, active/soft-delete status, category,
  warranty, short description, specifications and creation date. Capture
  includes transitions into and out of storefront visibility; edits entirely
  outside that visibility do not enqueue.
- Product image row insert/delete and URL, role, primary flag, order, identity
  or parent changes. Moves notify both public parents.
- Category name changes fan out to public products in that category.
- No-op updates, only `updated_at` changes, warehouse stock counts (deprecated
  for sellable UX), full description and unrelated metadata do not enqueue.

This catches ORM, direct SQL and bulk changes in the source transaction, with
no HTTP inside a transaction. The outbox uses W2's identity constraint,
revision increment and lease invalidation. Each affected public product leaves
a source change marker with a timestamp and revision. Invalid URLs are recorded
as a latest-event diagnostic; no malformed URL is queued. A slug rename queues
both valid old and new URLs to avoid silently forgetting the old identity.
Multiple events to one product increment its marker; repeated URLs coalesce.
Products without an eligible image or whose name is invalid may be queued:
the W1 inbound reader, not the trigger, owns final export eligibility.

## Operational constraints (not yet authorized for production)

- Canonical origin is intentionally fixed to `https://www.karzartools.com`
  and matches W1's default. W3B must enforce origin agreement before
  capture/dispatch activation. A changed origin requires a reviewed migration
  and reconciliation, not merely an env change.
- The API currently uses product `updated_at`; W3B must incorporate the source
  change marker for image/category/direct SQL changes and align sorting.
- A capture switch is not a gap-free activation protocol: toggles can race
  in-flight source transactions. Enable only under a controlled rollout with
  a baseline reconciliation (including during/after the switch). Worker
  scheduling, reconciliation, dispatch stop/start controls, observability and
  partner handling of old slugs/deleted products are follow-up work.
- Ordinary DML is covered; disabled triggers, TRUNCATE, restored snapshots,
  out-of-band file replacement at an unchanged image URL, and concurrent
  source/related-row changes that cross snapshot boundaries require
  reconciliation. Do not silently claim coverage for those cases.
- Triggers are SECURITY INVOKER. Actual runtime and direct-SQL writer roles
  must have appropriate SELECT/INSERT/UPDATE grants and sequence access.
  Test the deployed privileges and catalog-write latency/deadlock behavior
  before enabling. Capture failures roll back the source mutation rather
  than lose a committed notification. Bulk transactions may hold many
  outbox row locks; PostgreSQL deadlock handling/retry and staging load tests
  remain necessary.
- Do not truncate capture or outbox history to force downgrade. Downgrade
  refuses when the capture switch is enabled or capture history exists.
  The migration uses bounded DDL lock waits; no live migration is authorized.
- The disposable test exercises the additive migrations on a narrowly
  reproduced catalog schema at the known parent revision. It is not a
  full migration-chain, restored database, production-role or live Torob test.
