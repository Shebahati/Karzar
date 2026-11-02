# Operations

Runbook for environments, backup, deploy, and incidents. Commerce/payment policy: [`COMMERCE.md`](COMMERCE.md). Hesabfa: [`HESABFA.md`](HESABFA.md). SEP: [`SEP_PAYMENT_GATEWAY.md`](SEP_PAYMENT_GATEWAY.md).

## Environments

| Env | `APP_ENV` | Compose | Notes |
|-----|-----------|---------|-------|
| Development | `development` | `docker-compose.yml` + `docker-compose.dev.yml` | Bind-mount; OTP echo OK when `DEBUG=true` |
| Staging (label) | `staging` | `docker-compose.yml` + `docker-compose.staging.yml` | No bind-mount; `DEBUG=false`; HTTPS |
| Production | `production` | `docker-compose.yml` + secrets | Redis required; runtime hardening via `APP_ENV=production` |
| Catalog staging (isolated) | `staging` + `KARZAR_DATA_PLANE=catalog_staging` | `docker-compose.catalog-staging.yml` | Separate DB + uploads; see [`CATALOG_STAGING_ISOLATION.md`](CATALOG_STAGING_ISOLATION.md) |

Templates: `.env.example`, `.env.staging.example`, `.env.catalog-staging.example`. Never commit real secrets. `.env.staging.example` documents CR-011 live plane identity with **intentionally non-bootable** mock/console provider placeholders — copy is not production-ready; live provider and callback values are operator-managed on the VPS only.

**Topology:** the historic “staging” deploy targets the **same VPS** as public traffic (`karzartools.com`). That stack is the **live** data plane (`CR-011`): `APP_ENV=staging` is a process label; default `KARZAR_DATA_PLANE` is `live`. It is **not** safe for catalog APPLY rehearsal. Use the isolated catalog-staging Compose project for that work.

**Live data-plane side effects:** `PAYMENT_PROVIDER=mock`, `SMS_PROVIDER=console`, and SEP without `SEP_TERMINAL_ID` are refused whenever the validated data plane is `live` — including the temporary CR-011 period where `APP_ENV=staging` still serves production traffic. `APP_ENV=production` adds separate runtime hardening (HTTPS, trusted hosts, docs off). Application staging (isolated) is not implemented yet ([#250](https://github.com/Shebahati/Karzar/issues/250)).

## Networking

Compose network `karzar`: Postgres `db:5432`, Redis `redis:6379`. Host maps: API `8000`, Postgres `5435`, Redis `6379`.

## Observability

- Logs: console always; file when `LOG_TO_FILE=true` (`LOG_FILE`, default `logs/app.log`, 10×10MB). Volume `karzar_logs` → `/app/logs`.
- Metrics: `GET /metrics` when `ENABLE_METRICS=true`. Nginx must restrict to loopback.
- Health: `GET /health` (liveness), `GET /ready` (DB + Redis).
- Sentry: soft-init when `SENTRY_DSN` set and `sentry-sdk` installed. Uptime: point an external monitor at `/health` and `/ready`. Until those accounts exist, watch `/metrics` + container logs for 15 minutes after every deploy.

## Backup / restore

```bash
./scripts/backup_db.sh                          # → backups/karzar_YYYYMMDD_HHMMSS.sql.gz
./scripts/restore_db.sh backups/karzar_….sql.gz
./scripts/backup_uploads.sh                     # → backups/karzar_uploads_YYYYMMDD_HHMMSS.tar.gz
./scripts/restore_uploads.sh backups/karzar_uploads_….tar.gz
./scripts/backup_offsite_sync.sh                # requires BACKUP_OFFSITE_URI (host secrets)
./scripts/backup_offsite_sync.sh --preflight    # non-mutating S3 head-bucket / rsync tooling check
./scripts/check_backup_health.sh                # read-only local + offsite evidence
```

### Upload volume permissions (product images)

**Identity (live VPS / API container `lathe_api`):**

| Item | Value |
|------|--------|
| Docker volume | `karzar_karzar_uploads` |
| Container mount | `/app/data/uploads` |
| API runtime user | `appuser` |
| Runtime UID / GID | `100` / `101` |

The named volume mount is independent of ownership set in the Docker image layer (`Dockerfile` may `chown` under `/app/data/uploads`, but the live volume hides that layer). `docker-entrypoint.sh` does **not** initialize upload permissions. Deploy/rsync excludes `data/uploads/`; backup/restore tar archives **preserve numeric UID/GID**, so a restore can reintroduce legacy ownership.

**Failure mode:** Product directories owned `1000:1000` with mode `775` are not writable by UID `100` (group `101` is not the directory group). Admin image upload then fails at `target_path.write_bytes(...)` in `app/utils/file_storage.py` (`PermissionError` → HTTP 500).

**Read-only audit** (never mutates the filesystem):

Writability is derived from POSIX owner/group/other mode bits for the configured runtime UID/GID. ACLs, extended attributes, mandatory access control, or other non-mode access controls are **not** modeled; a directory reported writable here is not a guarantee that every filesystem configuration will allow creating a new file (for example when ACLs deny write despite mode bits). Treat non-writable results as actionable; treat writable results as necessary but not sufficient where ACLs may apply.

```bash
docker compose exec app python3 scripts/ops/audit_upload_volume_permissions.py --root /app/data/uploads
docker compose exec app python3 scripts/ops/audit_upload_volume_permissions.py --root /app/data/uploads --product-id 3794
docker compose exec app python3 scripts/ops/audit_upload_volume_permissions.py --root /app/data/uploads --json
```

Exit non-zero when the uploads layout scan fails, any inspected product directory is not writable for the runtime identity, or inspection errors occur. An empty but valid `products/` directory exits zero.

**Controlled repair** (dry-run default; no whole-volume `chown`):

1. Run audit (JSON optional) and record product IDs + paths.
2. Dry-run repair for explicit IDs only; review planned metadata changes.
3. Obtain Owner authorization; take a uploads backup (`scripts/backup_uploads.sh`) before mutation when operating on production — operator responsibility, not automatic in the repair script.
4. Apply only with `--apply --confirm APPLY` after authorization.
5. Re-run read-only audit to verify writability.

```bash
python3 scripts/ops/repair_upload_product_dir_permissions.py --root /app/data/uploads --product-id 4140
python3 scripts/ops/repair_upload_product_dir_permissions.py --root /app/data/uploads --from-audit-file audit.json
python3 scripts/ops/repair_upload_product_dir_permissions.py --root /app/data/uploads --product-id 4140 --apply --confirm APPLY
```

Repairs only `products/{id}/` for explicitly selected IDs (or non-writable entries validated from an audit JSON with matching `--root`). Sets directories to `100:101` mode `775`, regular files to `100:101` mode `664`; skips symlinks; does not change file contents. No automatic repair on startup or during `restore_uploads.sh`.

**Batch apply safety (fail-fast):** With `--apply`, the repair CLI stops at the first unavailable directory, apply error, or post-apply verification failure. Later product IDs in the same invocation are not processed. Use `--continue-on-error` only when deliberately accepting partial batch mutation. Dry-run still walks all selected IDs.

**Docker capability contract (ephemeral apply container):** `fchown` to the runtime UID/GID requires **`CAP_CHOWN`**. `fchmod` after ownership is transferred away from the executor requires **`CAP_FOWNER`** in addition (verified in `tests/test_upload_volume_docker_integration.py` on a disposable volume). Do not run apply with `CAP_CHOWN` alone.

**Non-atomic metadata steps:** Each path applies `fchown` then `fchmod` on the same open file descriptor. A failure between the two leaves owner/group updated but mode unchanged; error text includes post-`fchown` stat for diagnosis. Re-run authorized apply with both capabilities to complete modes; do not assume forward repair restores prior legacy metadata.

**Targeted metadata recovery (not full volume restore):** Immediately before apply, capture a **pre-apply metadata snapshot** per Batch product ID (path, uid, gid, mode octal, size, mtime_ns for the directory and each non-symlink file). Store alongside the batch manifest hash and operator authorization record. If apply stops mid-batch or a partial `fchown`/`fchmod` is detected, **do not** rely on re-running repair to “undo” — repair is forward-only toward `100:101` / `775` / `664`. Recovery options: (1) for paths still at legacy values in the snapshot, no action; (2) for paths where only mode is wrong, authorized re-apply with `CAP_CHOWN`+`CAP_FOWNER`; (3) for paths where owner/group must revert to snapshot values, use a **separate** root-capable rollback script or manual `fchown`/`fchmod` from snapshot rows on **explicit** paths only (out of scope for the forward repair tool); (4) content is unchanged by repair — if content corruption is suspected, use tarball restore for affected files only. Full-volume restore remains a break-glass backup procedure, not the default metadata rollback.

**Admin image writer freeze (storefront/checkout unaffected):** Product image writes go through admin API → `save_product_image_upload` → `products/{id}/` on the upload volume. Browse, cart, checkout, and SEP payment flows do not require mutating those directories during a batch window. **Freeze:** communicate maintenance; optionally set an admin-only config flag or reverse-proxy rule returning **503** for `POST/PUT/PATCH/DELETE` on admin product-image routes (read-only admin catalog browsing may stay up). **Verify:** attempt a test upload in staging or monitor audit for unexpected mtime/size changes on Batch IDs during apply. **Unfreeze:** remove the flag/rule; confirm one controlled upload on a non-batch SKU; re-run read-only audit on the batch IDs. API container restart is not required for repair itself when using an ephemeral root container against the volume.

**Post-restore:** After `restore_uploads.sh`, run a full read-only audit; if legacy ownership returns, use separately authorized targeted repair — do not add automatic repair to restore.

**2026-10-31 incident record:** Product upload directories **3794** (INSIZE SKU 5024) and **4140** (SKU 5042) were repaired in production during the incident. Exclude them from future bulk repair manifests unless a new, independently verified reason exists (document exclusions in the manifest procedure — the tools do not hardcode permanent ID blocks).

### Readiness tiers (do not collapse these)

| Tier | Meaning | Current truth |
|------|---------|---------------|
| `LOCAL_BACKUP_READY` | Daily on-host DB + uploads dumps exist and can be restored onto scratch | **Proven** — DB restore drill `restore-drill-db-2026-09-22-9126775872ce` (2026-09-22) |
| `OFFSITE_SYNC_CONFIGURED` | Cron schedules offsite sync; `BACKUP_OFFSITE_URI` in host secrets | **Design in repo** — URI still operator-owned; not claimed live-configured by docs alone |
| `OFFSITE_SYNC_PROVEN` | A real offsite sync has succeeded (success marker + destination evidence) | **Not yet proven** |
| `OFFSITE_RECOVERY_PROVEN` | Restore from an offsite artifact onto scratch succeeded | **Not yet proven** |

Issue [#247](https://github.com/Shebahati/Karzar/issues/247) is **CLOSED on GitHub** while offsite sync/recovery criteria remain incomplete. Do **not** treat #247 as fully satisfied. A future Owner decision may reopen it or open a follow-up ops issue. `EXTERNAL_ALERTING` (backup failure → external monitor) is **NOT IMPLEMENTED**; `check_backup_health.sh` is the local hook an uptime/cron monitor can call later.

### Scheduled pipeline (UTC)

Installed by `deploy/staging/scripts/install-backup-cron.sh` into `/etc/cron.d/karzar-backup`:

| Time (UTC) | Job |
|------------|-----|
| 03:15 | DB dump (`backup_db.sh`) |
| 03:30 | uploads archive (`backup_uploads.sh`) |
| 03:45 | offsite sync (`backup_offsite_sync.sh`) |

Jobs are separate cron entries: offsite failure does **not** stop DB/uploads. Offsite refuses (exit non-zero) when `BACKUP_OFFSITE_URI` is unset — fail closed.

### Secrets

- Never commit `BACKUP_OFFSITE_URI`, AWS keys, SSH passwords, or tokens.
- Never put them in `/etc/cron.d/karzar-backup`.
- Cron loads env in order: repository `./.env` (if present), then `/opt/karzar/.deploy-secrets` (if present; overrides). Missing `.deploy-secrets` does not fail cron install; offsite sync fails at runtime until the URI is set.

#### S3 / S3-compatible host-secret contract (placeholders only)

```bash
# Required for any offsite destination:
BACKUP_OFFSITE_URI=s3://<bucket>/<prefix>   # or rsync://… / user@host:/path/

# S3-compatible providers (Backblaze B2, Cloudflare R2, Wasabi, etc.):
# endpoint is normally REQUIRED. Native AWS S3: endpoint optional (omit for default).
BACKUP_S3_ENDPOINT_URL=https://<provider-endpoint>
BACKUP_S3_REGION=<region>

# Standard AWS CLI credentials (never commit; never put in cron):
AWS_ACCESS_KEY_ID=<secret>
AWS_SECRET_ACCESS_KEY=<secret>
# optional:
# AWS_SESSION_TOKEN=<secret>
```

- `BACKUP_OFFSITE_URI` and `BACKUP_S3_ENDPOINT_URL` must **never** contain credentials, tokens, query secrets, or fragments (`@`, `?`, `#` are refused for S3 URI/endpoint). Do not silently rewrite; the sync fails closed.
- Credentials belong **only** in standard AWS CLI credential mechanisms (env vars, shared credentials file, or profile) — never on the `aws` process argv via URI/endpoint fields.
- `BACKUP_S3_ENDPOINT_URL` must be `https://` (http refused).
- `--preflight` is **read-only**: no success/failure markers, no lock file, no local retention, no `aws s3 sync`, no upload/delete. For S3 it may run `aws s3api head-bucket` only; for rsync it checks local tooling only.
- aws CLI is a **VPS host prerequisite** for S3 destinations (not an application Python dependency). Install only under Owner-authorized ops.

**Non-binding recommendation:** evaluate Backblaze B2 S3-compatible storage first (lifecycle, server-side encryption, Object Lock/retention). Provider setup remains Owner-side; this repo has no provider-specific SDK or account automation.


### Retention and encryption

- **Local retention:** `BACKUP_RETENTION_DAYS` (default 14) applies only under `./backups/`.
- **Remote retention:** destination-side. `BACKUP_RETENTION_DAYS` does **not** enforce remote retention. Before production activation the Owner must prove remote retention/lifecycle, at-rest encryption, and immutability/Object Lock (or equivalent) read-only — this sync script never mutates bucket lifecycle/Object Lock.
- **rsync `--delete`:** remote tree mirrors the currently retained local set; remote history beyond local retention is removed by that mirror. `--delete` runs before the script’s local retention deletion, so a file removed locally in that same run may remain remotely until the next successful sync.
- **Encryption:** transport and at-rest encryption depend on the destination/configuration (TLS/SSH, bucket SSE, disk encryption). This pipeline does **not** claim encryption-at-rest is solved.

### Media coverage

Offsite source is `<repo>/backups`, which holds both filename families from `backup_db.sh` and `backup_uploads.sh`. Future offsite recovery drills must cover DB **and** media.

On-host `./backups/` alone is **not** disaster recovery. Suggested local keep: 7 daily + 4 weekly. Tiered on-host retention and BuildKit cache hygiene: [`operations/STORAGE_HOUSEKEEPING.md`](operations/STORAGE_HOUSEKEEPING.md) (`scripts/ops/vps_storage_housekeeping.sh`, default dry-run). Cron invokes scripts via `/bin/bash` because artifact download may strip +x.

Restore onto a scratch/staging target first. Suggested RPO ≤ 24h, RTO ≤ 2h.

## Migrations

```bash
docker compose exec app alembic upgrade head
docker compose exec app alembic current
docker compose exec app alembic downgrade -1   # non-prod first
```

Never downgrade production past a column-drop without a backup. Prefer forward-fix migrations.

**Live deploy ↔ migration coupling (current architecture):** the API container
entrypoint (`docker-entrypoint.sh`) always runs `alembic upgrade head` before
starting the server. On the CR-011 live VPS compose stack this means a normal
**live deploy currently cannot be authorized independently of pending schema
migrations**: shipping a new image/tree that includes new Alembic revisions will
apply those revisions on container start. Do not assume “code-only” live deploy
is available without changing that entrypoint (out of scope unless Owner orders
a deliberate split). Review pending revisions before authorizing Deploy Staging.

## VPS bootstrap (unique host facts)

Live tree on the VPS is `/opt/karzar/Karzar`. First-time host setup:

```bash
sudo git clone https://github.com/Shebahati/Karzar.git /opt/karzar/Karzar
cd /opt/karzar/Karzar
sudo bash deploy/staging/scripts/bootstrap-vps.sh   # Docker, Nginx, Certbot, UFW 22/80/443
```

DNS A records historically used `api` / `shop` / `admin`. Public shop today is `www.karzartools.com`; API is `api.karzartools.com`. Backend env lives on the host (not in git): `TRUSTED_HOSTS`, `CORS_ORIGINS`, `SECRET_KEY`, DB password, step-up PIN. Historical step-by-step: `docs/archive/deploy/staging/STAGING_DEPLOY.md` (stale mock-payment phase — do not follow its provider advice).

## Deploy

1. CI green on `main` (required checks **`aods`**, **`lint`**, **`test`**; full pytest **coverage ≥ 68%** when the classifier runs backend heavy tier — `pyproject.toml`).
2. Update [`API_CHANGELOG.md`](API_CHANGELOG.md) if the contract changed.
3. Owner: set Actions variable `KARZAR_DEPLOY_FREEZE=false` only for the window needed.
4. Run **Deploy Staging** via GitHub Actions `workflow_dispatch` on `main` — **not** push-auto-deploy (`.github/workflows/deploy-staging.yml`).
5. Compose on the VPS: `docker compose -f docker-compose.yml -f docker-compose.staging.yml`. Entrypoint runs `alembic upgrade head` (see **Live deploy ↔ migration coupling** above — live deploy applies pending migrations).
6. Smoke: `deploy/staging/scripts/smoke-staging.sh` (`GET /ready`, admin session, checkout against the **configured** provider). Do **not** switch production/staging-live to mock to smoke.
7. Restore `KARZAR_DEPLOY_FREEZE=true` immediately.
8. Watch error rate and `/metrics` for 15 minutes.

### Staging source handoff

**Current (self-hosted local package — Prompt 85 cutover):** GitHub-hosted job enforces `main` + `KARZAR_DEPLOY_FREEZE` only. The `[self-hosted, karzar-vps]` package job fetches `/opt/karzar/mirror/Karzar.git`, checks out `github.sha` into workspace, copies tracked files into `/opt/karzar/incoming/<sha>/tree`, builds Storefront/Admin images on the VPS (`KARZAR_PACKAGE_DRY_RUN=0`), writes `deploy-manifest.sha256` + `HANDOFF_COMPLETE` (`transport=local-package`) and `FRONTEND_IMAGES_HANDOFF_COMPLETE` (`transport=local-package`). No GitHub→VPS SSH is used for source or image handoff.

The deploy job (also `karzar-vps`, `environment: staging`) verifies markers on disk, runs a **fail-closed ownership preflight** (`deploy/staging/scripts/deploy_ownership_preflight.py`) against `/opt/karzar/Karzar` + `/opt/karzar/frontend` using the incoming source tree, then live-rsyncs backend/frontend, loads the prebuilt image bundle, rebuilds/restarts via compose scripts, and smokes. Preflight failure aborts before rsync and does **not** chown/chmod. Job outputs are NOT used to carry manifest SHAs. Cleanup runs on `karzar-vps` after successful deploy only (local `cleanup-incoming-source.sh` with `SSH_HOST` unset). Failed deploys retain `/opt/karzar/incoming/<sha>` for diagnosis.

Host prep: `/opt/karzar/{incoming,workspace,mirror,logs/deploy}` and deploy-managed content under `/opt/karzar/Karzar` + `/opt/karzar/frontend` owned by `github-runner` (`prepare-self-hosted-dirs.sh`). Secrets/host config (`.env`, `/opt/karzar/.deploy-secrets`, `/etc/nginx`, certs) remain root/host-controlled and are rsync-excluded. Scripts: [`package-incoming-local.sh`](../deploy/staging/scripts/package-incoming-local.sh), [`ensure-git-mirror.sh`](../deploy/staging/scripts/ensure-git-mirror.sh), [`verify-incoming-source.sh`](../deploy/staging/scripts/verify-incoming-source.sh), [`cleanup-incoming-source.sh`](../deploy/staging/scripts/cleanup-incoming-source.sh), [`build-staging-frontend-images.sh`](../deploy/staging/scripts/build-staging-frontend-images.sh), [`load-incoming-frontend-images.sh`](../deploy/staging/scripts/load-incoming-frontend-images.sh), [`deploy_ownership_preflight.py`](../deploy/staging/scripts/deploy_ownership_preflight.py). Dry-run workflow (no live mutate): **Deploy Staging Self-Hosted Package Dry-Run**. Local selftests: `test-package-incoming-local.sh`, `test-delta-rsync-handoff.sh`, `cleanup-incoming-source.sh --selftest`, `test-prebuilt-frontend-handoff.sh`.

**Ownership invariant:** Do not create operational/ad-hoc artifacts in the live runner-owned checkout (`/opt/karzar/Karzar`) as root. Root-only work that needs a workspace must use a path outside the rsync-managed tree (for example under `/root` or `/var/tmp`, not under `audit/` / `deploy/` / `services/` in the live checkout). Deploy Staging never auto-repairs ownership.

**Legacy (retired from Deploy Staging):** GitHub-hosted delta-rsync + FE image SSH push (`push-incoming-source.sh`, `push-incoming-frontend-images.sh`) remains in-tree for reference/selftests but is not invoked by `deploy-staging.yml` after Prompt 85. Historical notes: Actions suppressed cross-job `manifest_sha` (run `34039051081`); SSH TCP timeouts (Prompts 75–77).

Production image rollback: revert the container image / previous env. **Never** set `PAYMENT_PROVIDER=mock` on production (boot validators reject it).

`KARZAR_DEPLOY_FREEZE=true` also blocks `apply` mode on live taxonomy workflows; dry-runs remain available.

## Incidents

| Severity | Examples | Actions |
|----------|----------|---------|
| SEV1 | API down, payment verify failing | Roll back image; restore DB only if schema is broken; notify gateway |
| SEV2 | Elevated 5xx, Redis down | Check `/ready`; degrade throttles if needed |
| SEV3 | Single endpoint | Env flag / hotfix / forward migration |

Capture `request-id` from headers/logs. Roll back image before rolling back the database.

### Public `502 Bad Gateway` / connection-closed diagnosis (Refs [#249](https://github.com/Shebahati/Karzar/issues/249))

Use this when **external** clients see `502`, `504`, timeouts, or “connection closed” on `www.karzartools.com`, `api.karzartools.com`, or `admin.karzartools.com`.

**Do not blindly restart or redeploy** when origin probes are healthy and evidence points to an upstream/network path (see 2026-09-02 RCA on #249).

#### Failure classes

| Class | Typical signal | First checks |
|-------|----------------|--------------|
| External/public probe failure | Monitor or user off-VPS fails; origin may be fine | Compare external `curl` vs VPS loopback (not the same network) |
| Origin nginx / reverse-proxy | 502 with nginx error log upstream timeout/refused | `nginx -t`; site error logs; upstream socket |
| Frontend container | Shop/admin 502; API may still be ready | `docker compose ps`; shop/admin logs; image tag |
| API readiness failure | `/ready` non-200 or DB/Redis down | `curl` `/ready` with trusted `Host` + `X-Forwarded-Proto: https`; app logs |
| Docker false-negative health | `lathe_api` `unhealthy` but `/ready` OK | Compose healthcheck must send proxy headers (PR #265 on `docker-compose.yml`) |
| DNS / TLS | Certificate or name resolution errors | `dig` A/AAAA; cert expiry; SNI |
| VPS resource exhaustion | OOM, full disk, high load | `df`, `free`, `dmesg`, container restart counts |
| Path-dependent / international routing | Direct path OK; VPN or distant vantage fails | Capture timestamps + paths; provider escalation (recurrence-driven) |

#### Safe diagnostic order

1. **Public probes** (from at least one external network):  
   `https://www.karzartools.com/`, `https://api.karzartools.com/ready`, `https://admin.karzartools.com/login` — record status, latency, time (UTC).
2. **API readiness** (trusted host):  
   `curl -fsS -H "Host: api.karzartools.com" -H "X-Forwarded-Proto: https" http://127.0.0.1:8000/ready` on the VPS (loopback only; not a substitute for step 1).
3. **Nginx**: config test, error log around incident window, upstream definitions for shop/api/admin.
4. **Compose state**: `docker compose ps` (API `lathe_api`, shop, admin, db, redis); note `unhealthy` vs `running`.
5. **Logs**: API, shop, admin, nginx — look for crashes, OOM, migration failures.
6. **Resources**: disk, memory, CPU; recent deploy time (`Deploy Staging` run + `DEPLOY_FE_SMOKE_OK`).
7. **DNS/TLS**: resolution and certificate validity for public hostnames.
8. **Path comparison**: if origin is healthy but external/VPN paths fail, treat as **provider/network escalation** — do not restart healthy origin as “fix”.

#### Recovery guidance

- **Origin broken** (upstream refused, `/ready` failing, container crash): follow SEV1/SEV2 — fix root cause, roll back image if needed, then redeploy only after evidence.
- **False-negative API healthcheck**: ensure deployed `docker-compose.yml` healthcheck includes `Host` + `X-Forwarded-Proto: https` to `/ready` (merged PR #265).
- **External-only failure**: document paths and timestamps; open/continue provider ticket; keep origin stable.

#### Monitoring ownership

Persistent **external uptime + alerting** is owned by [#246](https://github.com/Shebahati/Karzar/issues/246), not #249. #249 covers incident RCA, service restoration, healthcheck correctness, and this runbook.


## CI acceleration and auto-merge

- **Classifier SoT:** `scripts/ci/classify_changes.py` + `.github/ci/policy.json` (see `docs/DEVELOPMENT.md`).
- **Escape hatches (increase only):** PR label `ci:full`; workflows **Backend CI**, **Frontend CI**, and **CI Full Regression** via `workflow_dispatch`; nightly full regression (`ci-full-regression.yml`).
- **Protect main:** ruleset **Protect main** requires `aods`, `lint`, `test`, `storefront`, `admin-panel`, `storefront-e2e`, `Collaborator Scope Gate`, and `workflow-lint` (strict up-to-date). Do not remove or rename without a governance minute.
- **Auto-merge:** repository setting `allow_auto_merge` stays **off** until the Owner opts in via GitHub Settings → General → Allow auto-merge. When enabled, use native auto-merge with the required checks above (no extra tier-based restriction in repo policy).
- **Safety:** no `pull_request_target` for untrusted code execution; collaborator scope gate unchanged.
