"""P3 security hardening tests: throttles, SSRF guards, production config."""

from pathlib import Path

import pytest
from app.core.config import Settings
from app.core.request_throttle import InMemoryRequestThrottle
from app.main import app
from app.utils.image_validation import validate_product_image_url
from fastapi.testclient import TestClient
from pydantic import ValidationError

client = TestClient(app)


class TestRequestThrottle:
    def test_in_memory_request_throttle_limits(self):
        throttle = InMemoryRequestThrottle()

        async def scenario():
            for _ in range(3):
                assert await throttle.check_and_increment("ip:1", 3, 60) is None
            retry_after = await throttle.check_and_increment("ip:1", 3, 60)
            assert retry_after is not None and retry_after > 0

        import asyncio

        asyncio.run(scenario())


@pytest.mark.usefixtures("override_database")
class TestPublicEndpointThrottles:
    def test_contact_form_rate_limited(self, monkeypatch):
        monkeypatch.setattr("app.core.config.settings.PUBLIC_THROTTLE_CONTACT_MAX", 2)
        monkeypatch.setattr("app.core.config.settings.PUBLIC_THROTTLE_CONTACT_WINDOW", 300)
        payload = {
            "full_name": "کاربر",
            "phone": "09124444444",
            "subject": "سوال",
            "message": "پیام تست برای فرم تماس با ما",
        }
        assert client.post("/api/v1/contact", json=payload).status_code == 200
        assert client.post("/api/v1/contact", json=payload).status_code == 200
        blocked = client.post("/api/v1/contact", json=payload)
        assert blocked.status_code == 429
        assert blocked.json()["error_code"] == "RATE_LIMITED"
        assert "Retry-After" in blocked.headers

    def test_tracking_rate_limited(self, monkeypatch):
        monkeypatch.setattr("app.core.config.settings.PUBLIC_THROTTLE_TRACKING_MAX", 2)
        monkeypatch.setattr("app.core.config.settings.PUBLIC_THROTTLE_TRACKING_WINDOW", 60)
        assert client.get("/api/v1/orders/track/KZ-NOTFOUND01").status_code == 404
        assert client.get("/api/v1/orders/track/KZ-NOTFOUND02").status_code == 404
        blocked = client.get("/api/v1/orders/track/KZ-NOTFOUND03")
        assert blocked.status_code == 429

    def test_plp_search_rate_limited(self, monkeypatch):
        monkeypatch.setattr("app.core.config.settings.PUBLIC_THROTTLE_PLP_MAX", 2)
        monkeypatch.setattr("app.core.config.settings.PUBLIC_THROTTLE_PLP_WINDOW", 60)
        assert client.get("/api/v1/products/?search=TEST").status_code == 200
        assert client.get("/api/v1/products/?search=TEST2").status_code == 200
        blocked = client.get("/api/v1/products/?search=TEST3")
        assert blocked.status_code == 429


class TestImageUrlSsrfGuard:
    def test_blocks_localhost_urls(self):
        with pytest.raises(ValueError, match="internal or private"):
            validate_product_image_url("http://localhost/image.jpg", resolve_dns=False)

    def test_blocks_private_ipv4_urls(self):
        with pytest.raises(ValueError, match="internal or private"):
            validate_product_image_url("https://192.168.1.10/photo.png", resolve_dns=False)

    def test_blocks_metadata_host(self):
        with pytest.raises(ValueError, match="internal or private"):
            validate_product_image_url(
                "https://metadata.google.internal/logo.webp", resolve_dns=False
            )

    def test_allows_public_https_image(self, monkeypatch):
        monkeypatch.setattr(
            "app.utils.image_validation.socket.getaddrinfo",
            lambda *args, **kwargs: [
                (0, 0, 0, "", ("203.0.113.10", 0)),
            ],
        )
        # 203.0.113.0/24 is TEST-NET and blocked — use a public-looking address.
        monkeypatch.setattr(
            "app.utils.image_validation.socket.getaddrinfo",
            lambda *args, **kwargs: [
                (0, 0, 0, "", ("8.8.8.8", 0)),
            ],
        )
        url = validate_product_image_url("https://cdn.example.com/products/a.jpg")
        assert url.startswith("https://")

    def test_blocks_dns_rebinding_to_private(self, monkeypatch):
        monkeypatch.setattr(
            "app.utils.image_validation.socket.getaddrinfo",
            lambda *args, **kwargs: [
                (0, 0, 0, "", ("10.0.0.5", 0)),
            ],
        )
        with pytest.raises(ValueError, match="internal or private"):
            validate_product_image_url("https://evil.example.com/photo.png")

    def test_rejects_svg_extension(self):
        with pytest.raises(ValueError, match="image file"):
            validate_product_image_url(
                "https://cdn.example.com/logo.svg", resolve_dns=False
            )


@pytest.mark.usefixtures("override_database")
class TestCookieCsrfOrigin:
    def test_cookie_post_without_origin_rejected(self, monkeypatch):
        monkeypatch.setattr("app.core.security_middleware.settings.DEBUG", False)
        client.cookies.set("karzar_access", "dummy-token")
        try:
            resp = client.post(
                "/api/v1/contact",
                json={
                    "full_name": "کاربر",
                    "phone": "09125555555",
                    "subject": "سوال",
                    "message": "پیام تست برای فرم تماس با ما",
                },
            )
            assert resp.status_code == 403
            assert resp.json()["error_code"] == "FORBIDDEN"
        finally:
            client.cookies.clear()

    def test_cookie_post_with_disallowed_origin_rejected(self, monkeypatch):
        monkeypatch.setattr("app.core.security_middleware.settings.DEBUG", False)
        monkeypatch.setattr(
            "app.core.security_middleware._origin_allowed",
            lambda origin: False,
        )
        client.cookies.set("karzar_access", "dummy-token")
        try:
            resp = client.post(
                "/api/v1/contact",
                json={
                    "full_name": "کاربر",
                    "phone": "09125555556",
                    "subject": "سوال",
                    "message": "پیام تست برای فرم تماس با ما",
                },
                headers={"Origin": "https://evil.example"},
            )
            assert resp.status_code == 403
        finally:
            client.cookies.clear()

    def test_cookie_post_same_origin_passes_csrf(self, monkeypatch):
        monkeypatch.setattr("app.core.security_middleware.settings.DEBUG", False)
        client.cookies.set("karzar_access", "dummy-token")
        try:
            resp = client.post(
                "/api/v1/contact",
                json={
                    "full_name": "کاربر",
                    "phone": "09125555557",
                    "subject": "سوال",
                    "message": "پیام تست برای فرم تماس با ما",
                },
                headers={"Origin": "http://testserver"},
            )
            assert resp.status_code != 403
        finally:
            client.cookies.clear()


class TestProductionConfigGuards:
    def _base_kwargs(self) -> dict:
        return {
            "POSTGRES_USER": "test",
            "POSTGRES_PASSWORD": "test",
            "POSTGRES_SERVER": "localhost",
            "POSTGRES_DB": "test",
            "SECRET_KEY": "x" * 40,
            "ADMIN_STEP_UP_PIN": "9382746150",
            "DEBUG": False,
            "REDIS_HOST": "127.0.0.1",
            "OTP_DEV_ECHO": False,
            "CORS_ORIGINS": "https://shop.example.com",
        }

    def test_rejects_otp_dev_echo_in_production(self):
        kwargs = self._base_kwargs()
        kwargs["OTP_DEV_ECHO"] = True
        with pytest.raises(ValidationError, match="OTP_DEV_ECHO"):
            Settings(**kwargs)

    def test_rejects_wildcard_cors_in_production(self):
        kwargs = self._base_kwargs()
        kwargs["CORS_ORIGINS"] = "*"
        with pytest.raises(ValidationError, match="CORS_ORIGINS"):
            Settings(**kwargs)

    def test_requires_redis_in_production(self):
        kwargs = self._base_kwargs()
        kwargs["REDIS_HOST"] = None
        with pytest.raises(ValidationError, match="REDIS_HOST"):
            Settings(**kwargs)

    def test_rejects_debug_true_when_app_env_production(self):
        kwargs = self._base_kwargs()
        kwargs.update(
            {
                "APP_ENV": "production",
                "DEBUG": True,
                "TRUSTED_HOSTS": "api.example.com",
                "ENFORCE_HTTPS": True,
                "PAYMENT_PROVIDER": "zarinpal",
                "SMS_PROVIDER": "kavenegar",
                "SMS_KAVENEGAR_API_KEY": "test-key",
                "ENABLE_API_DOCS": False,
            }
        )
        with pytest.raises(ValidationError, match="DEBUG"):
            Settings(**kwargs)

    def test_production_requires_trusted_hosts_and_https(self):
        kwargs = self._base_kwargs()
        kwargs.update(
            {
                "APP_ENV": "production",
                "PAYMENT_PROVIDER": "zarinpal",
                "SMS_PROVIDER": "kavenegar",
                "SMS_KAVENEGAR_API_KEY": "test-key",
                "ENABLE_API_DOCS": False,
                "ENFORCE_HTTPS": True,
                "TRUSTED_HOSTS": "",
            }
        )
        with pytest.raises(ValidationError, match="TRUSTED_HOSTS"):
            Settings(**kwargs)


class TestEnvStagingExampleTemplate:
    """`.env.staging.example` must not read as production-ready SEP/Faraz config."""

    def test_staging_example_uses_fail_closed_provider_placeholders(self):
        text = Path(".env.staging.example").read_text(encoding="utf-8")
        assert "PAYMENT_PROVIDER=mock" in text
        assert "SMS_PROVIDER=console" in text
        assert "intentionally non-bootable on the live data plane" in text
        assert "PAYMENT_PROVIDER=mock is intentionally refused on live" in text
        assert "SMS_PROVIDER=console is intentionally refused on live" in text
        assert not any(
            line.strip().startswith("PAYMENT_PROVIDER=sep") for line in text.splitlines()
        )
        assert not any(
            line.strip().startswith("SMS_PROVIDER=faraz") for line in text.splitlines()
        )


class TestLivePlaneProviderGuards:
    """CR-011: inferred live plane must enforce provider side-effect guards."""

    @pytest.fixture
    def clear_inherited_data_plane(self, monkeypatch):
        """Backend CI sets KARZAR_DATA_PLANE=development; inferred-live cases need it unset."""
        monkeypatch.delenv("KARZAR_DATA_PLANE", raising=False)

    def _hardened_base(self) -> dict:
        return {
            "POSTGRES_USER": "karzar_staging",
            "POSTGRES_PASSWORD": "test",
            "POSTGRES_SERVER": "db",
            "POSTGRES_DB": "karzar_staging",
            "SECRET_KEY": "x" * 40,
            "ADMIN_STEP_UP_PIN": "9382746150",
            "DEBUG": False,
            "REDIS_HOST": "127.0.0.1",
            "OTP_DEV_ECHO": False,
            "CORS_ORIGINS": "https://www.example.com",
            "APP_ENV": "staging",
            "ENFORCE_HTTPS": True,
            "TRUSTED_HOSTS": "api.example.com",
            "ENABLE_API_DOCS": False,
        }

    def test_inferred_live_rejects_mock_payment(self, clear_inherited_data_plane):
        kwargs = self._hardened_base()
        kwargs["PAYMENT_PROVIDER"] = "mock"
        kwargs["SMS_PROVIDER"] = "faraz"
        with pytest.raises(ValidationError, match="not allowed on the live data plane"):
            Settings(_env_file=None, **kwargs)

    def test_explicit_live_rejects_mock_payment(self):
        kwargs = self._hardened_base()
        kwargs["KARZAR_DATA_PLANE"] = "live"
        kwargs["PAYMENT_PROVIDER"] = "mock"
        kwargs["SMS_PROVIDER"] = "faraz"
        with pytest.raises(ValidationError, match="not allowed on the live data plane"):
            Settings(_env_file=None, **kwargs)

    def test_inferred_live_rejects_console_sms(self, clear_inherited_data_plane):
        kwargs = self._hardened_base()
        kwargs["PAYMENT_PROVIDER"] = "zarinpal"
        kwargs["SMS_PROVIDER"] = "console"
        with pytest.raises(ValidationError, match="console is not allowed on the live data plane"):
            Settings(_env_file=None, **kwargs)

    def test_explicit_live_sep_requires_terminal(self):
        kwargs = self._hardened_base()
        kwargs["KARZAR_DATA_PLANE"] = "live"
        kwargs["PAYMENT_PROVIDER"] = "sep"
        kwargs["SMS_PROVIDER"] = "faraz"
        kwargs["SEP_TERMINAL_ID"] = ""
        with pytest.raises(ValidationError, match="SEP_TERMINAL_ID is required"):
            Settings(_env_file=None, **kwargs)

    def test_legacy_live_plane_accepts_real_providers(self):
        kwargs = self._hardened_base()
        kwargs["KARZAR_DATA_PLANE"] = "live"
        kwargs["PAYMENT_PROVIDER"] = "sep"
        kwargs["SEP_TERMINAL_ID"] = "test-terminal-fixture"
        kwargs["SMS_PROVIDER"] = "faraz"
        Settings(_env_file=None, **kwargs)

    def test_development_allows_mock_and_console(self):
        Settings(
            _env_file=None,
            POSTGRES_USER="test",
            POSTGRES_PASSWORD="test",
            POSTGRES_SERVER="localhost",
            POSTGRES_DB="karzar_db",
            SECRET_KEY="x" * 40,
            ADMIN_STEP_UP_PIN="9382746150",
            APP_ENV="development",
            KARZAR_DATA_PLANE="development",
            DEBUG=True,
            PAYMENT_PROVIDER="mock",
            SMS_PROVIDER="console",
        )

    def test_catalog_staging_allows_mock_and_console(self):
        Settings(
            _env_file=None,
            POSTGRES_USER="test",
            POSTGRES_PASSWORD="test",
            POSTGRES_SERVER="db",
            POSTGRES_DB="karzar_catalog_staging",
            SECRET_KEY="x" * 40,
            ADMIN_STEP_UP_PIN="9382746150",
            APP_ENV="staging",
            KARZAR_DATA_PLANE="catalog_staging",
            KARZAR_MEDIA_PLANE="catalog_staging",
            DEBUG=False,
            REDIS_HOST="127.0.0.1",
            OTP_DEV_ECHO=False,
            CORS_ORIGINS="http://127.0.0.1:8010",
            PAYMENT_PROVIDER="mock",
            SMS_PROVIDER="console",
        )

    def test_production_role_requires_live_plane(self):
        with pytest.raises(ValidationError, match="APP_ENV=production requires KARZAR_DATA_PLANE=live"):
            Settings(
                _env_file=None,
                POSTGRES_USER="test",
                POSTGRES_PASSWORD="test",
                POSTGRES_SERVER="db",
                POSTGRES_DB="karzar_catalog_staging",
                SECRET_KEY="x" * 40,
                ADMIN_STEP_UP_PIN="9382746150",
                APP_ENV="production",
                KARZAR_DATA_PLANE="catalog_staging",
                KARZAR_MEDIA_PLANE="catalog_staging",
                DEBUG=False,
                REDIS_HOST="127.0.0.1",
                TRUSTED_HOSTS="api.example.com",
                ENFORCE_HTTPS=True,
                ENABLE_API_DOCS=False,
                PAYMENT_PROVIDER="mock",
                SMS_PROVIDER="console",
            )

    def test_production_app_env_still_rejects_mock_on_live_plane(self, clear_inherited_data_plane):
        kwargs = {
            "POSTGRES_USER": "test",
            "POSTGRES_PASSWORD": "test",
            "POSTGRES_SERVER": "localhost",
            "POSTGRES_DB": "test",
            "SECRET_KEY": "x" * 40,
            "ADMIN_STEP_UP_PIN": "9382746150",
            "DEBUG": False,
            "REDIS_HOST": "127.0.0.1",
            "OTP_DEV_ECHO": False,
            "CORS_ORIGINS": "https://shop.example.com",
            "APP_ENV": "production",
            "TRUSTED_HOSTS": "api.example.com",
            "ENFORCE_HTTPS": True,
            "ENABLE_API_DOCS": False,
            "PAYMENT_PROVIDER": "mock",
            "SMS_PROVIDER": "kavenegar",
            "SMS_KAVENEGAR_API_KEY": "test-key",
        }
        with pytest.raises(ValidationError, match="not allowed on the live data plane"):
            Settings(_env_file=None, **kwargs)


@pytest.mark.usefixtures("override_database")
class TestLogoutRevokesAccessToken:
    def test_logout_invalidates_existing_access_token(self, monkeypatch):
        monkeypatch.setattr("app.core.config.settings.OTP_DEV_ECHO", True)
        request = client.post("/api/v1/auth/otp/request", json={"phone": "09128887777"})
        code = request.json()["dev_code"]
        verify = client.post(
            "/api/v1/auth/otp/verify",
            json={"phone": "09128887777", "code": code},
        )
        headers = {"Authorization": f"Bearer {verify.json()['access_token']}"}
        assert client.get("/api/v1/auth/me", headers=headers).status_code == 200

        logout = client.post("/api/v1/auth/logout", headers=headers)
        assert logout.status_code == 200

        assert client.get("/api/v1/auth/me", headers=headers).status_code == 401


@pytest.mark.usefixtures("override_database")
class TestRequestBodySizeLimit:
    def test_rejects_oversized_content_length(self, monkeypatch):
        monkeypatch.setattr("app.core.config.settings.MAX_REQUEST_BODY_BYTES", 32)
        response = client.post(
            "/api/v1/contact",
            json={"full_name": "x" * 100, "phone": "0912", "subject": "s", "message": "m"},
            headers={"Content-Length": "99999"},
        )
        assert response.status_code == 413
