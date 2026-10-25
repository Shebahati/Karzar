# Stage 1 owner digital signature (OpenSSH Ed25519 detached)

**Status target:** `STAGE1_OWNER_DIGITAL_SIGNATURE_READY_FOR_OWNER_ACTION`

Financial manifest SHA256 values are **frozen**. Owner financial approval is already recorded in `OWNER_FINANCIAL_DECISION_STAGE1.json`.

## Commit binding (financial vs executable)

| Role | Commit | Notes |
|---|---|---|
| Financial review baseline | `65fdc144d42a9f66e9c286c4d0a23d441b4be04f` | Owner financial QA / decision evidence |
| **Executable APPLY code** | `4f8d99a5d29d45181638bac0abeec6def5852685` (or newer with **identical** manifest digests) | Set `repository_commit_sha` in acceptance record to match `git rev-parse HEAD` on APPLY host |

Manifest digests in the acceptance record stay at the approved values (`ae82e5bb…`, `7a92ad9d…`, `49f95337…`, allowlist `35938403…`).

## 1. One-time offline key (owner machine only)

```bash
ssh-keygen -t ed25519 -f ~/.ssh/karzar_owner_acceptance_ed25519 -C "karzar-owner@production"
# Private key never enters git, CI, Cursor, or VPS.
```

Send **only** the public key line to engineering to pin in `OWNER_ACCEPTANCE_ALLOWED_SIGNERS`:

```
karzar-owner@production namespaces="karzar-owner-acceptance@v1" ssh-ed25519 <BASE64_FROM_.pub>
```

## 2. Prepare acceptance JSON (off-repository)

1. Copy `OWNER_ACCEPTANCE_RECORD_UPDATE_STAGE1.template.json` to a secure path, e.g. `~/secure/OWNER_ACCEPTANCE_RECORD_UPDATE_STAGE1.json`.
2. Set fields (manifest digests **unchanged**):

   - `owner_acceptance_status` → `OWNER_MANIFEST_ACCEPTED`
   - `owner_acceptance_id` → your auth-system id
   - `owner_acceptance_at` → UTC ISO-8601
   - `owner_acceptance_by` → `karzar-owner@production` (must match allowed_signers principal)
   - `repository_commit_sha` → `4f8d99a5d29d45181638bac0abeec6def5852685` (executable commit on APPLY host)

3. Recompute digest:

```bash
cd /path/to/Karzar
PYTHONPATH=scripts python3 -c "
import json
from pathlib import Path
from catalog_target.ast_price_catalog_manifest_acceptance import acceptance_record_digest
p = Path('~/secure/OWNER_ACCEPTANCE_RECORD_UPDATE_STAGE1.json').expanduser()
r = json.loads(p.read_text())
body = {k: v for k, v in r.items() if k != 'acceptance_record_digest'}
r['acceptance_record_digest'] = acceptance_record_digest(body)
p.write_text(json.dumps(r, indent=2, ensure_ascii=False) + '\n')
print(r['acceptance_record_digest'])
"
```

## 3. Sign with OpenSSH (detached armored signature)

Namespace is fixed: `karzar-owner-acceptance@v1`

```bash
ssh-keygen -Y sign \
  -f ~/.ssh/karzar_owner_acceptance_ed25519 \
  -n "karzar-owner-acceptance@v1" \
  ~/secure/OWNER_ACCEPTANCE_RECORD_UPDATE_STAGE1.json
```

This writes `~/secure/OWNER_ACCEPTANCE_RECORD_UPDATE_STAGE1.json.sig` (armored `-----BEGIN SSH SIGNATURE-----`).

Optional local verify (same machine):

```bash
# After engineering pins your public key in OWNER_ACCEPTANCE_ALLOWED_SIGNERS
cd /path/to/Karzar
PYTHONPATH=scripts python3 -c "
from pathlib import Path
from catalog_target.ast_price_catalog_owner_acceptance_signature import assert_owner_acceptance_detached_signature
assert_owner_acceptance_detached_signature(
    record_path=Path('~/secure/OWNER_ACCEPTANCE_RECORD_UPDATE_STAGE1.json').expanduser(),
    signature_path=Path('~/secure/OWNER_ACCEPTANCE_RECORD_UPDATE_STAGE1.json.sig').expanduser(),
    allowed_signers_path=Path('audit/ast-price-and-catalog-20261024/sanitized/OWNER_ACCEPTANCE_ALLOWED_SIGNERS'),
    expected_principal='karzar-owner@production',
)
print('signature_ok')
"
```

## 4. Secure transfer to operator

Deliver **two files** via owner-controlled channel (encrypted email, password manager, HSM export, etc.):

- `OWNER_ACCEPTANCE_RECORD_UPDATE_STAGE1.json`
- `OWNER_ACCEPTANCE_RECORD_UPDATE_STAGE1.json.sig`

Do **not** commit these to git.

## 5. APPLY-time checks (engineering)

Production APPLY verifies:

1. Acceptance record digest and `OWNER_MANIFEST_ACCEPTED`
2. Manifest / stage / master / allowlist SHA256 bindings
3. `repository_commit_sha` == runtime `git rev-parse HEAD`
4. **Detached sshsig** over exact record bytes vs pinned `OWNER_ACCEPTANCE_ALLOWED_SIGNERS`

CLI:

```bash
--owner-acceptance-record-file /secure/OWNER_ACCEPTANCE_RECORD_UPDATE_STAGE1.json
--owner-acceptance-signature-file /secure/OWNER_ACCEPTANCE_RECORD_UPDATE_STAGE1.json.sig
--owner-acceptance-allowed-signers-file audit/ast-price-and-catalog-20261024/sanitized/OWNER_ACCEPTANCE_ALLOWED_SIGNERS
```

SHA256 checksum alone is **not** sufficient; cryptographic signature is required.
