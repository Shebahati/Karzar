# Stage 1 owner digital signature (OpenSSH Ed25519 detached)

**Status target:** `STAGE1_SIGNATURE_SECURITY_HARDENED_READY_FOR_OWNER_KEY_PINNING`

Owner **financial approval is final** (`OWNER_FINANCIAL_DECISION_STAGE1.json`). Manifest SHA256 values below are **frozen**.

## Executable commit for signing

After engineering completes security hardening, sign the acceptance record with:

`repository_commit_sha` = **`git rev-parse HEAD`** on the APPLY host at signing time.

Use the exact commit SHA published in the PR handoff (`STAGE1_EXECUTABLE_COMMIT_SHA`). Do **not** reuse older review commits (`65fdc144…`) unless that exact tree is checked out.

Financial review reference (not executable binding): `65fdc144d42a9f66e9c286c4d0a23d441b4be04f`.

## Frozen manifest bindings

| Field | SHA256 |
|---|---|
| Stage 1 manifest | `ae82e5bb9ebed1508df97797795f6df5440944663a4e891618b7fa8ad0f1abb2` |
| Master UPDATE | `7a92ad9d458c9faec7365261b4ac19511900a40e7ba71459cb83283c2eb23379` |
| Owner bundle | `49f953370267ae4bd647dba47420b7d1738710d9ce7cf645658aa313dce2ab92` |
| Product allowlist | `35938403625ba747ae4b9909f330f335a68efcad0b5bddd5eed4bf0c6ebfe0da` |
| Product IDs | `1067, 1078, 1168, 1176, 1680` |

## Trust anchor (operator cannot substitute keys)

1. Owner generates Ed25519 key **offline** (`ssh-keygen -t ed25519 …`). **Never** share the private key.
2. Owner sends **public key only** to engineering.
3. Engineering adds one line to `OWNER_ACCEPTANCE_ALLOWED_SIGNERS` and updates `OWNER_ACCEPTANCE_TRUST_ANCHOR.json` (`allowed_signers_sha256`) in a **separate owner-approved pinning commit**.
4. APPLY reads **only** the canonical path `audit/.../sanitized/OWNER_ACCEPTANCE_ALLOWED_SIGNERS` and verifies it matches the trust anchor. CLI **cannot** override the allowed-signers file.

Allowed signers line format:

```
karzar-owner@production namespaces="karzar-owner-acceptance@v1" ssh-ed25519 <BASE64>
```

Principal must equal `owner_acceptance_by` in the acceptance JSON.

## Sign the acceptance record (off-repository)

1. Copy `OWNER_ACCEPTANCE_RECORD_UPDATE_STAGE1.template.json` to `~/secure/OWNER_ACCEPTANCE_RECORD_UPDATE_STAGE1.json`.
2. Set `OWNER_MANIFEST_ACCEPTED`, ids, timestamps, `owner_acceptance_by`, and **`repository_commit_sha`** (executable HEAD from handoff).
3. Recompute `acceptance_record_digest` (see prior handoff).
4. Sign:

```bash
ssh-keygen -Y sign \
  -f ~/.ssh/karzar_owner_acceptance_ed25519 \
  -n "karzar-owner-acceptance@v1" \
  ~/secure/OWNER_ACCEPTANCE_RECORD_UPDATE_STAGE1.json
```

5. Transfer `*.json` and `*.json.sig` securely to the operator. **Do not commit.**

APPLY verifies **cryptographic sshsig** over the full record file plus all material Stage 1 fields and pinned trust anchor — not JSON SHA256 alone.
