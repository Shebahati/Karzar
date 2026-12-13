# Controlled rollout — limited catalog staff

The reserved `catalog_manager` role is enabled only by backend setting
`CATALOG_MANAGER_ENABLED=true`. The safe default is `false`; this applies
to password/OTP login, token issuance and refresh, required/optional auth,
password reset, and permission checks. Existing roles are unaffected.

## Staging acceptance before production

- All backend and frontend CI jobs for this change and its dependencies pass.
- Deploy the matching API and Admin builds to staging, with migrations applied.
  Set `CATALOG_MANAGER_ENABLED=true` on all staging API processes.
- As super-admin, use the dedicated catalog-manager provisioning form
  (Customers, with step-up PIN). A new account is inactive until individually
  activated. Never convert an existing customer.
- Sign in with the test account in a separate browser profile. Confirm the
  workspace contains only catalog statistics, products/content/images and
  article drafts. No category management, knowledge base, orders, abandoned
  carts, finance, customer/user management, publishing or product price/stock/
  availability/lifecycle mutation. Ordinary public product prices remain visible.
- Exercise direct URL/API access as the limited account; protected operations
  must return 403 (not merely hide a menu). Check that content edits work and
  financial fields cannot be changed. Verify manager and customer smoke tests.
- Deactivate the test account through the dedicated action; existing access
  tokens and refresh tokens must fail. Reactivate and sign in anew.

## Production switch and emergency stop

After staging succeeds and the owner explicitly approves rollout, configure
`CATALOG_MANAGER_ENABLED=true` in the API deployment environment on every API
instance and recreate/restart them through the normal guarded release procedure.
Keep account provisioning/activation separate; activate only approved staff.
No database migration beyond the already merged role revision is introduced here.

To stop role access, set the flag back to `false` on every API instance and
recreate/restart them. This suspends role access while off, but does not itself
delete previously issued credentials: before re-enabling after an incident,
deactivate or explicitly revoke sessions for every affected staff account using
the dedicated super-admin status action (which works while the flag is off).
Then reactivate only approved accounts and require fresh logins. Do not rely on
the five-minute browser-navigation cookie as authorization for API access.

Do not use production for destructive verification. A successful merge alone
does not establish that production migration, deployment or staging acceptance
has occurred.
