"""RBAC-02 regression: reserved staff role cannot be used before rollout."""

import importlib.util
from pathlib import Path
from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase, TestCase
from unittest.mock import AsyncMock, Mock, patch

from app.api import deps
from app.api.endpoints import auth, users
from app.core.permissions import Permission
from app.db.models.user import UserRole
from app.schemas.user_admin import AdminUserUpdateRequest
from app.services import auth_token_service, otp_service
from fastapi import HTTPException, Response
from fastapi.security import HTTPAuthorizationCredentials


def _user(role=UserRole.CATALOG_MANAGER, *, active=True):
    return SimpleNamespace(
        id=1,
        phone_number="09120000000",
        hashed_password="unused",
        role=role,
        token_version=0,
        is_active=active,
        full_name="Before",
    )


def _db(user):
    db = AsyncMock()
    result = Mock()
    result.scalars.return_value.first.return_value = user
    db.execute.return_value = result
    return db


class DormantRoleTests(IsolatedAsyncioTestCase):
    async def test_required_and_optional_auth_reject_valid_dormant_identity(self):
        db = _db(_user())
        claims = {"sub": "09120000000", "ver": 0, "type": "access"}
        with patch.object(deps, "decode_token", return_value=claims):
            with self.assertRaises(HTTPException) as required:
                await deps.get_current_user(Mock(), token="token", access_cookie=None, db=db)
            self.assertEqual(required.exception.status_code, 403)

            for credentials, cookie in (
                (HTTPAuthorizationCredentials(scheme="Bearer", credentials="token"), None),
                (None, "token"),
            ):
                with self.assertRaises(HTTPException) as optional:
                    await deps.get_optional_current_user(
                        credentials=credentials, access_cookie=cookie, db=db
                    )
                self.assertEqual(optional.exception.status_code, 403)

    async def test_existing_role_and_inactive_guard(self):
        for role in (UserRole.SUPER_ADMIN, UserRole.B2B_CUSTOMER, UserRole.B2C_CUSTOMER):
            current_user = _user(role)
            self.assertIs(await deps.get_current_active_user(current_user), current_user)
        for current_user in (_user(), _user(UserRole.SUPER_ADMIN, active=False)):
            with self.assertRaises(HTTPException) as caught:
                await deps.get_current_active_user(current_user)
            self.assertEqual(caught.exception.status_code, 403)

    async def test_permission_guard_and_strict_sa(self):
        guard = deps.require_permission(Permission.CATALOG_CONTENT_UPDATE)
        admin = _user(UserRole.SUPER_ADMIN)
        self.assertIs(await guard(admin), admin)
        for user in (_user(), _user(UserRole.B2C_CUSTOMER), _user(UserRole.B2B_CUSTOMER),
                     _user(UserRole.SUPER_ADMIN, active=False)):
            with self.assertRaises(HTTPException) as caught:
                await guard(user)
            self.assertEqual(caught.exception.status_code, 403)
        with self.assertRaises(HTTPException) as caught:
            await deps.get_current_super_admin(_user())
        self.assertEqual(caught.exception.status_code, 403)
        self.assertFalse(deps.is_super_admin(_user()))
        with self.assertRaises(ValueError):
            deps.require_permission("catalog.*")

    async def test_token_issue_and_rotation_reject_before_storage(self):
        db = AsyncMock()
        with patch.object(auth_token_service.crud_platform, "store_refresh_token",
                          new_callable=AsyncMock) as store, patch.object(
            auth_token_service.crud_platform, "get_valid_refresh_token",
            new_callable=AsyncMock
        ) as lookup:
            with self.assertRaisesRegex(ValueError, "Role is not enabled"):
                await auth_token_service.issue_auth_tokens(db, _user())
            with self.assertRaisesRegex(ValueError, "Role is not enabled"):
                await auth_token_service.rotate_refresh_token(db, _user(), "not-a-token")
            store.assert_not_awaited()
            lookup.assert_not_awaited()

    async def test_password_login_and_otp_reject_before_token_issuance(self):
        db = _db(_user())
        form = SimpleNamespace(username="09120000000", password="unused")
        with patch.object(auth, "_check_auth_rate_limit", new_callable=AsyncMock), patch.object(
            auth, "verify_password_async", new_callable=AsyncMock, return_value=True
        ), patch.object(auth, "issue_auth_tokens", new_callable=AsyncMock) as issue:
            with self.assertRaises(HTTPException) as caught:
                await auth.login(Response(), form_data=form, db=db)
            self.assertEqual(caught.exception.status_code, 403)
            issue.assert_not_awaited()

        with patch.object(otp_service.crud_otp, "get_valid_otp",
                          new_callable=AsyncMock, return_value=object()), patch.object(
            otp_service, "issue_auth_tokens", new_callable=AsyncMock
        ) as issue, patch.object(
            otp_service.crud_otp, "delete_otp", new_callable=AsyncMock
        ) as delete:
            with self.assertRaisesRegex(ValueError, "Role is not enabled"):
                await otp_service.verify_otp(db, "09120000000", "123456")
            issue.assert_not_awaited()
            delete.assert_not_awaited()
        db.commit.assert_not_awaited()

    async def test_password_reset_does_not_mutate_dormant_account(self):
        user = _user()
        db = _db(user)
        with patch.object(otp_service.crud_otp, "create_otp_code", new_callable=AsyncMock) as create, patch.object(
            otp_service.crud_otp, "get_valid_otp", new_callable=AsyncMock, return_value=object()
        ), patch.object(
            otp_service.crud_otp, "delete_otp", new_callable=AsyncMock
        ) as delete, patch.object(
            otp_service, "get_password_hash_async", new_callable=AsyncMock
        ) as hash_password:
            with self.assertRaises(ValueError):
                await otp_service.request_password_reset(db, user.phone_number)
            with self.assertRaises(ValueError):
                await otp_service.confirm_password_reset(
                    db, phone=user.phone_number, code="123456", new_password="unused-new-password"
                )
            create.assert_not_awaited()
            delete.assert_not_awaited()
            hash_password.assert_not_awaited()
            db.commit.assert_not_awaited()

    async def test_refresh_endpoint_rejects_dormant_subject(self):
        from app.schemas.auth import RefreshTokenRequest

        db = _db(_user())
        with patch.object(
            auth_token_service.crud_platform, "get_valid_refresh_token",
            new_callable=AsyncMock, return_value=SimpleNamespace(user_id=1)
        ), patch.object(auth, "rotate_refresh_token", new_callable=AsyncMock) as rotate:
            with self.assertRaises(HTTPException) as caught:
                await auth.refresh_token(
                    Response(),
                    db=db,
                    refresh_cookie=None,
                    payload=RefreshTokenRequest(refresh_token="x" * 24),
                )
            self.assertEqual(caught.exception.status_code, 401)
            rotate.assert_not_awaited()
        db.commit.assert_not_awaited()

    async def test_super_admin_cannot_assign_or_convert_reserved_role(self):
        for old_role, new_role in (
            (UserRole.B2C_CUSTOMER, "catalog_manager"),
            (UserRole.CATALOG_MANAGER, "b2c_customer"),
        ):
            target = _user(old_role)
            db = _db(target)
            with self.assertRaises(HTTPException) as caught:
                await users.update_user(
                    user_id=1,
                    payload=AdminUserUpdateRequest(role=new_role, full_name="After"),
                    db=db,
                    admin_user=_user(UserRole.SUPER_ADMIN),
                )
            self.assertEqual(caught.exception.status_code, 403)
            self.assertEqual(target.role, old_role)
            self.assertEqual(target.full_name, "Before")
            db.commit.assert_not_awaited()


class MigrationContractTests(TestCase):
    def test_single_revision_and_guarded_downgrade_sql(self):
        path = (Path(__file__).resolve().parents[1] / "alembic" / "versions"
                / "rbac02role01_catalog_manager_role.py")
        spec = importlib.util.spec_from_file_location("rbac02_migration", path)
        migration = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(migration)
        self.assertEqual(migration.down_revision, "f03dec26img1")
        with patch.object(migration.op, "execute") as execute:
            migration.upgrade()
            execute.assert_called_once_with(
                "ALTER TYPE userrole ADD VALUE IF NOT EXISTS 'catalog_manager'"
            )
        with patch.object(migration.op, "execute") as execute:
            migration.downgrade()
            sql = [call.args[0] for call in execute.call_args_list]
            self.assertIn("LOCK TABLE users IN ACCESS EXCLUSIVE MODE", sql[0])
            self.assertIn("role::text = 'catalog_manager'", sql[1])
            self.assertIn("RAISE EXCEPTION", sql[1])
            self.assertTrue(any("SET DEFAULT 'b2c_customer'" in stmt for stmt in sql))
            self.assertFalse(any("CASCADE" in stmt for stmt in sql))
