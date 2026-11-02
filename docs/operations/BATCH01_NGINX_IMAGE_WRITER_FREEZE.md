# Batch 01 — Nginx product-image writer freeze

Operational runbook for a **narrow, reversible** freeze on mutating HTTP routes under
`/api/v1/products/{id}/images…` on **`api.karzartools.com` only**.

**Code complete ≠ freeze verified ≠ writers quiescent ≠ Batch 01 authorized.**

Production nginx mutation requires **`KARZAR_ALLOW_PRODUCTION_NGINX_MUTATION=1`** and separate owner authorization.

## Architecture (verified live topology)

| Item | Value |
|------|--------|
| VPS SSH alias | `karzar-vps` |
| Sites file | `/etc/nginx/sites-enabled/karzar` (SHA256 baseline `f1ca02d83d51a2800c888d0d72a8ccf01324f7587896c97b416e8115f7909318` @ 2026-11-02 read-only) |
| HTTP `conf.d` include | `include /etc/nginx/conf.d/*.conf;` in `http {}` |
| API HTTPS | `server_name api.karzartools.com;` `listen 443 ssl;` `location /` → `proxy_pass http://karzar_api;` |
| Nginx version (live) | **1.28.3** (Ubuntu) |
| systemd | **259** |

### One-time include (NOT AUTHORIZED — DO NOT EXECUTE until owner approves)

Inside the **`api.karzartools.com` HTTPS `server {}` block only**, add:

```nginx
include /etc/nginx/snippets/karzar-batch01-freeze-if.conf;
```

Default snippet content when inactive:

```nginx
# karzar-batch01-freeze inactive
```

**Do not** modify port 80 redirect blocks, shop, or admin server blocks.

### Activation files (controller-managed)

| Path | Role |
|------|------|
| `/etc/nginx/conf.d/karzar-batch01-freeze.maps.conf` | `http {}` maps (created on activate, removed on deactivate) |
| `/etc/nginx/snippets/karzar-batch01-freeze-if.conf` | `if ($karzar_freeze_product_image_writes) { return 503 "…generation=…"; }` |

## Controller commands

```bash
# Preflight (read-only checks where possible)
python3 scripts/ops/nginx_batch01_freeze_controller.py preflight --api-base https://api.karzartools.com

# NOT AUTHORIZED — DO NOT EXECUTE without owner gate + env:
# export KARZAR_ALLOW_PRODUCTION_NGINX_MUTATION=1
# python3 scripts/ops/nginx_batch01_freeze_controller.py activate --api-base https://api.karzartools.com --with-watchdog
# python3 scripts/ops/nginx_batch01_freeze_controller.py deactivate --session-id <ID> --api-base https://api.karzartools.com
# python3 scripts/ops/nginx_batch01_freeze_controller.py rollback --session-id <ID> --api-base https://api.karzartools.com
```

Isolated rehearsal:

```bash
python3 scripts/ops/nginx_batch01_freeze_controller.py preflight --isolated-root /path/to/disposable/root --api-base http://127.0.0.1:PORT
```

## State machine

`BASELINE_VERIFIED` → `BACKUP_VERIFIED` → `FREEZE_PREPARED` → `FREEZE_ACTIVATING` →
`FREEZE_ACTIVE_VERIFIED` **or** `FREEZE_VERIFICATION_FAILED` → `ROLLBACK_*` →
`BASELINE_RESTORED_VERIFIED` **or** `MANUAL_RECOVERY_REQUIRED`.

Success is **runtime-verified convergence**, not `systemctl reload` exit code alone.

## Verification (non-mutating)

Anonymous JSON `POST /api/v1/products/4140/images` with body `{}`:

| Active freeze | Expect |
|---------------|--------|
| Yes | **503** + body contains `karzar-batch01-freeze generation=<session-gen>` |
| No | **401/403** + `application/json` (upstream auth) |

Also converge: PATCH/DELETE image subroutes → 503; `GET /ready` → 200; `GET` catalog/static paths proxied.

**Not a guarantee:** old keepalive connections may still hit pre-reload workers briefly (reproduced in isolated harness).

## Watchdog decision table

| Session state | `watchdog_mode` | Controller PID | Deadline | Rollback? |
|---------------|-----------------|----------------|----------|-----------|
| `FREEZE_PREPARED` / `FREEZE_ACTIVATING` | `activation` | alive | before activation deadline | **No** — activation in progress |
| `FREEZE_PREPARED` / `FREEZE_ACTIVATING` | `activation` | dead | any | **Yes** — dead controller during activation |
| `FREEZE_PREPARED` / `FREEZE_ACTIVATING` | `activation` | alive | after activation deadline | **Yes** — stalled activation |
| `FREEZE_ACTIVE_VERIFIED` | `lease` | n/a | before `freeze_lease_until_unix` (and monotonic while same boot) | **No** — supervised freeze |
| `FREEZE_ACTIVE_VERIFIED` | `lease` | n/a | after lease (`freeze_lease_until_unix`) | **Yes** — automatic lease expiry |
| `ROLLBACK_IN_PROGRESS` | any | any | flock held | **No** — active rollback |
| `ROLLBACK_IN_PROGRESS` | any | any | flock released (owner dead) | **Yes** — resume abandoned rollback |
| `DEACTIVATING` | any | any | flock held | **No** — active deactivation |
| `DEACTIVATING` | any | any | flock released (owner dead) | **Yes** — resume deactivation (`armed` stays true until baseline verified) |
| `FREEZE_VERIFICATION_FAILED` / `ROLLBACK_REQUESTED` | any | any | any | **Yes** |

**Deactivation state machine:** `FREEZE_ACTIVE_VERIFIED` → `DEACTIVATING` (armed **true**) → nginx file removal → `nginx -t` → reload → HTTP baseline convergence → `BASELINE_RESTORED_VERIFIED` (armed **false**). Never disarm before convergence.

Readiness: production `--with-watchdog` blocks until `watchdog.ready.json` matches live PID **and** `watchdog.heartbeat.json` advances twice (monitor loop alive, not spawn-only).

**Authoritative production supervisor (required for reboot-safe operation):**

1. Per-session loop: **`karzar-nginx-freeze-watchdog@SESSION_ID.service`** (enabled before activate; instance `%i` = `session_id`).
2. Post-reboot: **`karzar-nginx-freeze-boot-recovery.service`** runs `--recover-all` once — rolls back **expired** sessions, resumes abandoned `DEACTIVATING` / rollback, and **starts** systemd watchdog units for **unexpired** armed sessions (requires successful `systemctl start` **and** heartbeat verification — failures log `supervision_reattach_failed`, exit **7**, never fake `supervision_reattached`).

Unit templates use `WorkingDirectory=/opt/karzar/Karzar`, `PYTHONPATH=/opt/karzar/Karzar`, and `scripts/ops/nginx_batch01_freeze_watchdog.py` (validated offline with `systemd-analyze verify` in CI tests when available).

**Deactivation:** operator `deactivate` acquires `.rollback.lock` **before** publishing `DEACTIVATING`; lock contention returns exit **6** (`DEACTIVATE_IN_PROGRESS_EXIT`) without disarming.

The controller’s detached `--with-watchdog` child is **insufficient alone** — it dies on VPS reboot. Isolated tests use detached reattach + `--recover-all` (not live systemd install).

**Isolated mode:** `--isolated-root` must resolve to a disposable directory that does **not** overlap `/etc/nginx` or production session paths (symlinks resolved). Setting env `KARZAR_NGINX_FREEZE_ISOLATED_ROOT=/` is rejected.

Process: `scripts/ops/nginx_batch01_freeze_watchdog.py --session-dir … --loop` (isolated tests) or `--once` (systemd oneshot template).

**Armed stays true** after `FREEZE_ACTIVE_VERIFIED` until deactivate, rollback, or lease expiry (`--max-freeze-seconds`, default 4h). Lease deadline is persisted as `freeze_lease_until_unix` (reboot-safe) plus monotonic for same-boot checks. Production **requires** `--with-watchdog`. Audit: `lease_audit.jsonl`.

Production install of systemd units is **NOT AUTHORIZED** in development; templates:
`deploy/staging/systemd/karzar-nginx-freeze-watchdog.service.template`,
`deploy/staging/systemd/karzar-nginx-freeze-boot-recovery.service.template`.

## Nginx reload (production)

Exactly **one** reload per controller transition: `systemctl reload nginx` only (no duplicate `nginx -s reload`).

Isolated harness uses `nginx -s reload` with `-p`/`-c`. Reload log: `reload.log` per session (`mechanism`, return code).

Reload acceptance ≠ config loaded on all workers ≠ request convergence — verify with HTTP convergence probes.

## Rollback scope

Rollback restores **controller-owned** paths only:

- `/etc/nginx/conf.d/karzar-batch01-freeze.maps.conf`
- `/etc/nginx/snippets/karzar-batch01-freeze-if.conf`

**Does not** rewrite `/etc/nginx/sites-enabled/karzar` (symlink or file). Baseline snapshot of sites layout is stored for **drift detection** only.

Rollback is serialized via `.rollback.lock`. Failed rollback → `MANUAL_RECOVERY_REQUIRED` + operator runbook below.

### Emergency operator recovery (manual)

1. `status --session-id <ID>` — read `state`, `lease_audit.jsonl`, `rollback_*.log`.
2. If `MANUAL_RECOVERY_REQUIRED`: fix nginx files from `baseline/*.bak`, run `nginx -t`, single `systemctl reload nginx`, verify anonymous POST → 401 JSON.
3. Remove stale session only after baseline convergence proven.

## Previous rehearsal failure (20261102_081842_4075063)

| Observation | Classification |
|-------------|----------------|
| Reload OK but POST **401** during activate | **Reproduced class:** graceful reload / worker generation lag — new freeze config not yet on all workers handling **new** connections; **401** proves upstream auth path (freeze not effective for that probe). |
| POST **503** immediately after rollback reload | **Reproduced class:** inverse lag — rollback reload while some workers still served freeze config. |
| Later read-only audit: baseline SHA restored, six POST **401**, no freeze maps | **Proven:** steady-state nginx files and behavior returned to baseline (does **not** excuse failed rehearsal). |

**Unresolved:** exact worker PID mapping per probe without live `NGINX` debug connection — treat as operational risk mitigated by **convergence policy**, not single probe.

## Non-HTTP writers (operator coordination)

Nginx cannot block: `docker compose exec lathe_api python scripts/materialize_product_images.py`, mirror/watermark/restore scripts, loopback `:8000` bypass, host root on volume mount.

Document operator ban + read-only metadata observation on Batch 01 dirs (no fixed 30s/60s writer lock).

## Evidence retention

Session dir: `/var/lib/karzar/nginx-freeze-sessions/<session_id>/` — `state.json`, `baseline/*.bak`, convergence JSON, watchdog logs.
