# Torob W3B — gated dispatch and reconciliation (issue #751)

Offline implementation candidate, NOT authorization to activate on production.
W1, W2 and W3A are prerequisites. Migration `torob04rec01` installs the
reconciliation cursor and eligible-product payload fingerprints. It preserves
W2 outbox and W3A change history. Downgrade refuses to discard scan history.

## Execution

Both workers are attached to the existing FastAPI lifespan and canceled on
shutdown. They are never started if DISABLE_BACKGROUND_WORKERS is set, or
TOROB_WORKER_ENABLED is false. Configured cycles also require API and webhook
flags, a syntactically valid nonempty token, the W3A canonical public origin
(https://www.karzartools.com), and the singleton database capture switch.
Missing/disabled controls fail closed. No activation or credentials in this patch.
Turning off a flag requires restart for environment changes. Turning off database
capture prevents new claims, not an already committed claim currently in flight.
Allow a lease to drain before changing credentials or switching rollout state.

Dispatch polls every second by default (configurable); the W2 shop-wide lease and
five-second minimum spacing still govern all processes and 100-item batches.
HTTP occurs outside DB transactions. A 200/success is upstream acceptance for
processing, not evidence that Torob has published a new price. A single isolated
price update can become eligible for its next dispatch poll quickly, but queue
backlog, rate limits, retries, pause and upstream indexing determine total latency.

The reconciliation worker uses a separate task, keyset batches of at most 200 IDs,
a singleton PostgreSQL row lock and atomic cursor progress, with a default
15-minute interval after sweep completion. Idle reconciliation polls every 30s.
It scans currently public products and prior eligible snapshots, not the whole
outbox. The snapshot contains only ID, slug and SHA256 of the public W1 payload
(excluding date_updated, avoiding self-triggered loops). First observation queues
an eligible product; a changed payload queues current and, when needed, old URL.
Removal or loss of eligibility queues the last observed URL. The W3A function
records an effective change timestamp and uses W2 revision fencing. Reconciliation
may coalesce/requeue an item once even if a normal capture already queued it; no
unchanged sweep resets retry history. Dead/paused rows require operator review.
REPEATABLE READ makes each batch snapshot-consistent; conflicting transactions
roll back and retry without advancing the cursor. Only configured worker cycles
can run automatically. The internal batch function is not a public API.

The Torob API uses a read-only REPEATABLE READ transaction, selects only required
public presenter fields, and sorts and returns date_updated using the later of
the source product timestamp and W3A/W3B change marker. No API wire shape change.

## Existing listing identity

The reviewed 2026-12-30 shop inventory has 12 nonnumeric historical
page_unique values. The immutable mapping in the Torob contract is the
shared identity source for reads, exact page_unique lookup, and webhook
serialization. All other products use their numeric database ID.
Internal numeric IDs, URL lookup, keyset cursors, capture and outbox storage
are unchanged. Never recycle database IDs or remove reserved aliases when
products become unavailable, hidden, deleted, or lose eligible images.
Changing a URL or SKU does not change the partner identity. Numeric
page_unique lookup does not expose a second identity for a mapped product.
The five initially ineligible legacy listings remain reserved; the mapping
does not bypass public or image eligibility. Before activation, confirm with
Torob how to retire those five previously listed products and review existing
availability differences. Do not silently drop old identities or send
unsolicited update notifications for pre-baseline exclusions.

## Before staging/live activation

- Verify actual restored schema and DB role grants, migration ordering, background
  worker configuration, lock behavior and latency under representative bulk writes.
- Partner confirmation: registered canonical origin/host, inbound JWT, credentials,
  outbound API response semantics, and how old or deleted URLs with the same
  page_unique are handled. Do not send live requests until authorized.
- Initial reconciliation can enqueue the entire *eligible* catalog once. It does
  not know previously published products already missing before its first baseline;
  reconcile them against a partner-provided inventory. Tests use synthetic data.
- Quiesce/coordinate writers across capture enablement and initial reconciliation.
  A gap can be recovered when the observable payload differs from the last
  snapshot. Changes that reverted before a sweep need not be notified by the
  sweep; regular DML capture covers them while enabled.
- File bytes replaced at the identical URL with unchanged materialization are
  **not** fingerprinted; explicit URL/version or approved refresh is needed. A
  change in eligibility from materialization is covered by the same presenter.
- An upstream accepted notification does not guarantee published data. Validate
  sample prices/availability end-to-end before expanding; establish actual latency.
- Never clear durable outbox/snapshot/history to pass a production downgrade.
  Keep worker/capture default off until approval; validate rollback by gating,
  draining in-flight work, and preserving data.

Read-only operational evidence to collect in staging (no credentials or payloads):
`torob_outbox` counts grouped by status, oldest due/pending timestamp, dead rows
count, dispatch gate pause reason/lease/next_send_at; capture switch and invalid
source URL count; reconciliation cursor, last_completed_at, next_scan_at and
snapshot count. Do not automatically resume paused gates or recycle dead rows.
