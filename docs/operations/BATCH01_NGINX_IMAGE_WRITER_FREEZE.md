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

## Watchdog

Independent process: `scripts/ops/nginx_batch01_freeze_watchdog.py --session-dir … --loop`.

Armed only during failed/in-progress activation. **Disarmed** on `FREEZE_ACTIVE_VERIFIED`.

Production install of systemd units is **NOT AUTHORIZED** in development; template:
`deploy/staging/systemd/karzar-nginx-freeze-watchdog.service.template`.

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
