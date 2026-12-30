"""Application settings loaded from environment variables via Pydantic Settings."""

from typing import Self

from pydantic import Field, SecretStr, computed_field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Validated runtime configuration; fails fast on missing or weak secrets."""

    PROJECT_NAME: str = "Industrial Lathe Tools API"
    VERSION: str = "1.0.0"
    DEBUG: bool = False
    ENABLE_API_DOCS: bool = False
    # When true, public catalog also requires the image file on local disk (no HTTP probe).
    STOREFRONT_REQUIRE_MATERIALIZED_IMAGES: bool | None = None

    POSTGRES_USER: str
    POSTGRES_PASSWORD: str
    POSTGRES_SERVER: str
    POSTGRES_PORT: int = 5432
    POSTGRES_DB: str

    REDIS_HOST: str | None = None
    REDIS_PORT: int = 6379

    SECRET_KEY: str
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    STEP_UP_TOKEN_EXPIRE_MINUTES: int = 5
    STEP_UP_MAX_ATTEMPTS: int = Field(default=5, ge=1, le=20)
    STEP_UP_ATTEMPT_WINDOW_SECONDS: int = Field(default=300, ge=30, le=3600)
    AUTH_MAX_ATTEMPTS: int = Field(default=10, ge=1, le=100)
    AUTH_ATTEMPT_WINDOW_SECONDS: int = Field(default=300, ge=30, le=3600)
    # Rollout/kill switch for the restricted admin role. Account activation is separate.
    CATALOG_MANAGER_ENABLED: bool = False
    OTP_EXPIRE_SECONDS: int = Field(default=120, ge=60, le=600)
    OTP_DEV_ECHO: bool = False
    OTP_MESSAGE_TEMPLATE: str = "کد ورود شما به کارزار: {code}"

    # SMS delivery: "console" | "kavenegar" | "faraz" (IranPayamak / FarazSMS).
    SMS_PROVIDER: str = "console"
    SMS_KAVENEGAR_API_KEY: str | None = None
    SMS_KAVENEGAR_SENDER: str | None = None
    SMS_KAVENEGAR_OTP_TEMPLATE: str | None = None
    # FarazSMS / IranPayamak — docs: https://docs.iranpayamak.com / https://docs.farazsms.com
    SMS_FARAZ_API_KEY: str | None = None
    SMS_FARAZ_LINE_NUMBER: str | None = None
    # Auth OTP patterns. Order/inquiry SMS must not use these.
    SMS_FARAZ_LOGIN_OTP_PATTERN_CODE: str | None = None
    SMS_FARAZ_PASSWORD_RESET_PATTERN_CODE: str | None = None
    # Deprecated auth-only fallback. Used for login, then password reset, when the
    # event-specific code above is empty. Never used for transactional SMS.
    SMS_FARAZ_OTP_PATTERN_CODE: str | None = None
    SMS_FARAZ_OTP_ATTR: str = "code"
    # Faraz transactional patterns (never auth OTP patterns). Required for ORDER_PAID
    # when any auth OTP pattern is configured.
    SMS_FARAZ_ORDER_PAID_PATTERN_CODE: str | None = None
    SMS_FARAZ_INTERNAL_ORDER_PAID_PATTERN_CODE: str | None = None
    SMS_FARAZ_ORDER_TRACKING_ATTR: str = "tracking_code"
    # Comma-separated operational mobiles for internal paid-order alerts (no bootstrap default).
    SMS_INTERNAL_ORDER_ALERT_RECIPIENTS: str = ""
    SMS_FARAZ_BASE_URL: str = "https://api.iranpayamak.com"
    SMS_TIMEOUT_SECONDS: float = Field(default=10.0, ge=1.0, le=60.0)

    # Purchase checkout kill switch. Safe default is OFF — missing env must not
    # silently enable real purchase checkout. Inquiry checkout is unaffected.
    # Set PURCHASE_CHECKOUT_ENABLED=true only when SEP merchant domain is ready.
    PURCHASE_CHECKOUT_ENABLED: bool = False
    # Payment provider: "mock" | "zarinpal" | "sep" (Saman Kish OnlinePG).
    PAYMENT_PROVIDER: str = "mock"
    # Callback URL registered with the gateway (storefront or backend callback endpoint).
    # For SEP use the backend POST callback: .../api/v1/payments/callback/sep
    PAYMENT_CALLBACK_URL: str | None = None
    PAYMENT_SUCCESS_REDIRECT_URL: str = "http://localhost:3000/checkout/success"
    PAYMENT_FAILURE_REDIRECT_URL: str = "http://localhost:3000/checkout/payment/failed"
    ZARINPAL_MERCHANT_ID: str | None = None
    ZARINPAL_REQUEST_URL: str = "https://payment.zarinpal.com/pg/v4/payment/request.json"
    ZARINPAL_VERIFY_URL: str = "https://payment.zarinpal.com/pg/v4/payment/verify.json"
    PAYMENT_TIMEOUT_SECONDS: float = Field(default=12.0, ge=1.0, le=60.0)
    # SEP (Saman Kish) — Terminal ID is secret/ops; never commit real values.
    SEP_TERMINAL_ID: str | None = None
    SEP_TOKEN_URL: str = "https://sep.shaparak.ir/OnlinePG/OnlinePG"
    SEP_SEND_TOKEN_URL: str = "https://sep.shaparak.ir/OnlinePG/SendToken"
    # Prefer PDF/Python spelling VerifyTransaction (not Postman typo VerifyTranscation).
    SEP_VERIFY_URL: str = "https://sep.shaparak.ir/verifyTxnRandomSessionkey/ipg/VerifyTransaction"
    SEP_REVERSE_URL: str = (
        "https://sep.shaparak.ir/verifyTxnRandomSessionkey/ipg/ReverseTransaction"
    )
    SEP_TOKEN_EXPIRY_MINUTES: int = Field(default=30, ge=20, le=3600)
    # DB-backed retry for SEP verify after callback when gateway times out (~30 min window).
    SEP_VERIFY_RETRY_INTERVAL_SECONDS: int = Field(default=15, ge=5, le=120)
    SEP_VERIFY_DEADLINE_MINUTES: int = Field(default=30, ge=5, le=60)

    # Hesabfa (حسابفا) accounting integration — secrets only via env / VPS.
    # Disabled by default; enable after apiKey + loginToken are set on the server.
    HESABFA_ENABLED: bool = False
    HESABFA_API_KEY: str | None = None
    HESABFA_LOGIN_TOKEN: str | None = None
    # Optional legacy auth (prefer loginToken alone).
    HESABFA_USER_ID: str | None = None
    HESABFA_PASSWORD: str | None = None
    HESABFA_BASE_URL: str = "https://api.hesabfa.com/v1"
    # When true, invoice creation is skipped (safe sandbox). Item push still runs.
    HESABFA_TEST_MODE: bool = True
    HESABFA_TIMEOUT_SECONDS: float = Field(default=15.0, ge=1.0, le=120.0)
    HESABFA_WAREHOUSE_CODE: int | None = None
    # Legacy / unused — Hesabfa→site quantity pull is disabled.
    HESABFA_STOCK_SYNC_INTERVAL_SECONDS: int = Field(default=3600, ge=60, le=86400)
    # Admin must never display Hesabfa-sourced metrics (sales totals, stock, etc.).
    # Invoice-after-payment + site→Hesabfa item push remain gated by HESABFA_ENABLED.
    HESABFA_ADMIN_READS_ENABLED: bool = False
    # Hesabfa monetary unit for invoice unitPrice. Site stores Tomans.
    # "rial" multiplies site Tomans by TOMAN_TO_RIAL; "toman" sends as-is.
    HESABFA_CURRENCY_UNIT: str = "rial"
    HESABFA_CURRENCY_CODE: str = "IRR"

    # Postex parcel logistics. Safe default OFF — never enable without Owner authorization.
    POSTEX_ENABLED: bool = False
    POSTEX_API_KEY: str | None = None
    POSTEX_BASE_URL: str = "https://api.postex.ir/api/v1"
    POSTEX_TIMEOUT_SECONDS: float = Field(default=20.0, ge=1.0, le=60.0)
    POSTEX_QUOTE_TTL_SECONDS: int = Field(default=600, ge=60, le=3600)
    POSTEX_TRACKING_SYNC_INTERVAL_SECONDS: int = Field(default=120, ge=30, le=3600)
    POSTEX_BOOKING_INTERVAL_SECONDS: int = Field(default=20, ge=5, le=600)
    POSTEX_REFERENCE_CACHE_SECONDS: int = Field(default=3600, ge=60, le=86400)
    POSTEX_COLLECTION_TYPE: str = "pick_up"
    # Legacy Postex string. Prefer POSTEX_SHIPPING_PAYMENT_MODE (provider-neutral).
    # Normalized once into sender_prepaid / receiver_due — do not set both to disagree.
    POSTEX_DEFAULT_PAYMENT_TYPE: str = "SENDER"
    # Provider-neutral shipping payment mode. Empty → derive from POSTEX_DEFAULT_PAYMENT_TYPE.
    # Values: sender_prepaid | receiver_due. COD is never accepted.
    POSTEX_SHIPPING_PAYMENT_MODE: str = ""
    # Separate write gate: parcel create / mark-ready / cancel / edit. Default safe-off.
    # Reference/read/quote may run when POSTEX_ENABLED without this flag.
    POSTEX_BOOKING_ENABLED: bool = False
    # api = automated quote/book/tracking; manual_portal = staff registers parcels in Postex UI.
    POSTEX_FULFILLMENT_MODE: str = "api"
    # Postex provider quote allowlist: comma-separated COURIER:SERVICE (live-verified v1 default).
    POSTEX_QUOTE_SERVICES: str = "IR_POST:EXPRESS"
    POSTEX_ORIGIN_CITY_CODE: int | None = None
    POSTEX_ORIGIN_CITY_NAME: str | None = None
    POSTEX_ORIGIN_POSTAL_CODE: str | None = None
    POSTEX_ORIGIN_ADDRESS: str | None = None
    POSTEX_ORIGIN_FIRST_NAME: str | None = None
    POSTEX_ORIGIN_LAST_NAME: str | None = None
    POSTEX_ORIGIN_MOBILE: str | None = None
    POSTEX_ORIGIN_COMPANY_NAME: str = "Karzar Tools"
    POSTEX_ORIGIN_LAT: str | None = None
    POSTEX_ORIGIN_LON: str | None = None

    # Active storefront carriers (receiver-due / manual fulfillment). Safe default OFF.
    SHIPPING_TIPAX_ENABLED: bool = False
    SHIPPING_CHAPAR_ENABLED: bool = False
    SHIPPING_POST_PISHTAZ_ENABLED: bool = False
    SHIPPING_TEHRAN_MOTORCYCLE_48H_ENABLED: bool = False
    SHIPPING_TEHRAN_EXPRESS_3H_ENABLED: bool = False
    # Explicit opt-in for legacy Postex quote checkout (never implied by POSTEX_ENABLED alone).
    SHIPPING_POSTEX_CHECKOUT_ENABLED: bool = False

    PENDING_PAYMENT_EXPIRE_MINUTES: int = Field(default=30, ge=5, le=1440)
    ORDER_EXPIRY_SWEEP_INTERVAL_SECONDS: int = Field(default=60, ge=10, le=600)
    # Feature D: brand bulk base_price apply kill switch (preview/confirm always allowed).
    BRAND_BULK_PRICE_APPLY_ENABLED: bool = False

    ADMIN_STEP_UP_PIN: str = Field(
        ...,
        min_length=6,
        max_length=12,
        description="Admin PIN for destructive actions",
    )
    ALLOW_PUBLIC_REGISTER: bool = False
    REFRESH_TOKEN_EXPIRE_DAYS: int = Field(default=7, ge=1, le=90)
    IDEMPOTENCY_TTL_HOURS: int = Field(default=24, ge=1, le=168)

    # Hero Studio PR1 — API publish/rollback disabled by default (Issue #550).
    HERO_STUDIO_API_PUBLISH: bool = False

    APP_ENV: str = "development"
    # Mutable data-plane identity (independent of APP_ENV label). See
    # app/core/data_plane.py and docs/CATALOG_STAGING_ISOLATION.md.
    # Unset → inferred: development→development; staging|production→live.
    KARZAR_DATA_PLANE: str | None = None
    KARZAR_MEDIA_PLANE: str | None = None
    # Expected POSTGRES_DB when KARZAR_DATA_PLANE=catalog_staging.
    KARZAR_CATALOG_STAGING_DB_NAME: str = "karzar_catalog_staging"
    # Comma-separated extra live DB names that catalog_staging must never use.
    KARZAR_LIVE_DB_DENYLIST: str = ""
    LOG_TO_FILE: bool = True
    LOG_FILE: str = "logs/app.log"
    ENABLE_METRICS: bool = False

    # Optional error tracking (OPS-07). Leave empty until Sentry project exists.
    SENTRY_DSN: str | None = None
    SENTRY_TRACES_SAMPLE_RATE: float = Field(default=0.0, ge=0.0, le=1.0)
    # Optional external uptime check URL documented for operators (not called by app).
    UPTIME_CHECK_URL: str | None = None

    # Public endpoint throttles (per client IP)
    PUBLIC_THROTTLE_CONTACT_MAX: int = Field(default=5, ge=1, le=1000)
    PUBLIC_THROTTLE_CONTACT_WINDOW: int = Field(default=300, ge=30, le=3600)
    PUBLIC_THROTTLE_CHECKOUT_MAX: int = Field(default=10, ge=1, le=1000)
    PUBLIC_THROTTLE_CHECKOUT_WINDOW: int = Field(default=300, ge=30, le=3600)
    PUBLIC_THROTTLE_TRACKING_MAX: int = Field(default=30, ge=1, le=1000)
    PUBLIC_THROTTLE_TRACKING_WINDOW: int = Field(default=60, ge=10, le=3600)
    PUBLIC_THROTTLE_PLP_MAX: int = Field(default=120, ge=1, le=5000)
    PUBLIC_THROTTLE_PLP_WINDOW: int = Field(default=60, ge=10, le=3600)
    # Emalls crawl budget: enough for paginated full-catalog sync, not anonymous scrape.
    PUBLIC_THROTTLE_EMALLS_MAX: int = Field(default=120, ge=1, le=5000)
    PUBLIC_THROTTLE_EMALLS_WINDOW: int = Field(default=60, ge=10, le=3600)

    # Emalls read-only product extraction adapter (no catalog mutation).
    EMALLS_VALIDATION_URL: str = "https://emalls.ir/swservice/wp_plugin.ashx"
    EMALLS_TOKEN_CACHE_TTL_SECONDS: int = Field(default=3600, ge=60, le=86400)
    EMALLS_SHOP_DOMAIN: str = "karzartools.com"
    EMALLS_PUBLIC_SITE_ORIGIN: str = "https://www.karzartools.com"
    EMALLS_HTTP_TIMEOUT_SECONDS: float = Field(default=8.0, ge=1.0, le=30.0)
    # Protocol version sent to Emalls wp_plugin.ashx (official plugin = 1.3.0).
    EMALLS_COMPAT_VERSION: str = "1.3.0"
    # Internal Karzar adapter software version (logs/docs only — not the validator).
    EMALLS_ADAPTER_SOFTWARE_VERSION: str = "1.0.0"

    # Torob Product API v3 (read only; activation requires explicit approval).
    TOROB_API_ENABLED: bool = False
    TOROB_API_AUDIENCE: str = "api.karzartools.com"
    TOROB_PUBLIC_SITE_ORIGIN: str = "https://www.karzartools.com"
    # W2: no runtime scheduling until change capture and rollout are approved.
    TOROB_WEBHOOK_ENABLED: bool = False
    TOROB_WEBHOOK_TOKEN: SecretStr | None = None
    TOROB_WEBHOOK_TIMEOUT_SECONDS: float = Field(default=10.0, ge=1.0, le=20.0)
    TOROB_WORKER_ENABLED: bool = False
    TOROB_WORKER_POLL_SECONDS: float = Field(default=1.0, ge=1.0, le=30.0)
    TOROB_RECONCILE_INTERVAL_SECONDS: int = Field(default=900, ge=300, le=86400)
    PUBLIC_THROTTLE_TOROB_MAX: int = Field(default=120, ge=1, le=5000)
    PUBLIC_THROTTLE_TOROB_WINDOW: int = Field(default=60, ge=10, le=3600)

    # Security middleware
    MAX_REQUEST_BODY_BYTES: int = Field(default=1_048_576, ge=1024, le=10_485_760)
    TRUSTED_HOSTS: str = ""
    TRUSTED_PROXIES: str = ""
    ENFORCE_HTTPS: bool = False
    # Absolute origin for /static upload URLs in API responses (e.g. https://api.example.com)
    PUBLIC_ASSET_BASE: str = ""

    CORS_ORIGINS: str = "http://localhost:3000,http://localhost:3001"

    # Browser auth cookies (HttpOnly). None for SECURE → derive from ENFORCE_HTTPS / APP_ENV.
    AUTH_COOKIE_SECURE: bool | None = None
    AUTH_COOKIE_SAMESITE: str = "lax"
    AUTH_COOKIE_DOMAIN: str | None = None

    INITIAL_SUPER_ADMIN_PHONE: str | None = None
    INITIAL_SUPER_ADMIN_PASSWORD: str | None = None
    INITIAL_SUPER_ADMIN_NAME: str | None = "Super Admin"

    @field_validator("POSTGRES_PORT")
    @classmethod
    def validate_port(cls, v: int) -> int:
        if not (1 <= v <= 65535):
            raise ValueError("Port must be between 1 and 65535")
        return v

    @field_validator("SECRET_KEY")
    @classmethod
    def validate_secret_key(cls, v: str) -> str:
        if not v or len(v) < 32:
            raise ValueError("SECRET_KEY must be at least 32 characters long and not empty")
        weak_placeholders = {
            "your-secret-key-change-in-production",
            "change-me-to-a-random-secret-key-at-least-32-chars",
            "replace-with-a-random-secret-key-at-least-32-chars",
        }
        if v in weak_placeholders:
            raise ValueError("SECRET_KEY must be changed from default placeholder")
        return v

    @field_validator("SMS_PROVIDER")
    @classmethod
    def validate_sms_provider(cls, v: str) -> str:
        normalized = v.strip().lower()
        if normalized not in {"console", "kavenegar", "faraz"}:
            raise ValueError("SMS_PROVIDER must be one of: console, kavenegar, faraz")
        return normalized

    @field_validator("PAYMENT_PROVIDER")
    @classmethod
    def validate_payment_provider(cls, v: str) -> str:
        normalized = v.strip().lower()
        if normalized not in {"mock", "zarinpal", "sep"}:
            raise ValueError("PAYMENT_PROVIDER must be one of: mock, zarinpal, sep")
        return normalized

    @field_validator("HESABFA_CURRENCY_UNIT")
    @classmethod
    def validate_hesabfa_currency_unit(cls, v: str) -> str:
        normalized = v.strip().lower()
        if normalized not in {"rial", "toman"}:
            raise ValueError("HESABFA_CURRENCY_UNIT must be either 'rial' or 'toman'")
        return normalized

    @field_validator("APP_ENV")
    @classmethod
    def validate_app_env(cls, v: str) -> str:
        normalized = v.strip().lower()
        allowed = {"development", "staging", "production"}
        if normalized not in allowed:
            raise ValueError(f"APP_ENV must be one of: {', '.join(sorted(allowed))}")
        return normalized

    @field_validator("POSTEX_COLLECTION_TYPE")
    @classmethod
    def validate_postex_collection_type(cls, v: str) -> str:
        normalized = v.strip()
        allowed = {"pick_up", "courier_drop_off", "postex_drop_off"}
        if normalized not in allowed:
            raise ValueError(
                "POSTEX_COLLECTION_TYPE must be one of: pick_up, courier_drop_off, postex_drop_off"
            )
        return normalized

    @field_validator("POSTEX_DEFAULT_PAYMENT_TYPE")
    @classmethod
    def validate_postex_payment_type(cls, v: str) -> str:
        from app.services.logistics.shipping_payment import normalize_postex_payment_type

        return normalize_postex_payment_type(v)

    @field_validator("POSTEX_SHIPPING_PAYMENT_MODE")
    @classmethod
    def validate_postex_shipping_payment_mode(cls, v: str) -> str:
        normalized = (v or "").strip().lower()
        if not normalized:
            return ""
        allowed = {"sender_prepaid", "receiver_due"}
        if normalized not in allowed:
            raise ValueError(
                "POSTEX_SHIPPING_PAYMENT_MODE must be empty, sender_prepaid, or receiver_due "
                "(COD is not supported)"
            )
        return normalized

    @field_validator("POSTEX_FULFILLMENT_MODE")
    @classmethod
    def validate_postex_fulfillment_mode(cls, v: str) -> str:
        normalized = (v or "api").strip().lower()
        allowed = {"api", "manual_portal"}
        if normalized not in allowed:
            raise ValueError("POSTEX_FULFILLMENT_MODE must be api or manual_portal")
        return normalized

    @field_validator("POSTEX_QUOTE_SERVICES")
    @classmethod
    def validate_postex_quote_services(cls, v: str) -> str:
        from app.services.logistics.postex.couriers import parse_quote_services_config

        parse_quote_services_config(v)
        return v.strip()

    @field_validator("POSTEX_BASE_URL")
    @classmethod
    def validate_postex_base_url(cls, v: str) -> str:
        return v.rstrip("/")

    @model_validator(mode="after")
    def validate_production_security(self) -> Self:
        """Reject weak security settings for non-debug and production runtimes."""
        from app.core.data_plane import validate_data_plane

        # Fail closed when a claimed catalog-staging plane resolves to a live DB.
        identity = validate_data_plane(
            app_env=self.APP_ENV,
            data_plane_explicit=self.KARZAR_DATA_PLANE,
            postgres_db=self.POSTGRES_DB,
            postgres_server=self.POSTGRES_SERVER,
            media_plane=self.KARZAR_MEDIA_PLANE,
            catalog_staging_db_name=self.KARZAR_CATALOG_STAGING_DB_NAME,
            extra_live_db_names=self.KARZAR_LIVE_DB_DENYLIST or None,
        )
        is_live_plane = identity.data_plane == "live"

        weak_pins = {
            "000000",
            "123456",
            "111111",
            "121212",
            "654321",
            "84729101",
            "8472916350",  # former .env.example footgun (SEC-28)
            "change-me-admin-pin",
            "replace-with-strong-pin",
            "replace-with-strong-pin-min-8-digits",
            "replace-me-with-unique-strong-pin",
        }
        is_production = self.APP_ENV == "production"
        harden = (not self.DEBUG) or is_production

        if is_production and not is_live_plane:
            raise ValueError(
                "APP_ENV=production requires KARZAR_DATA_PLANE=live "
                f"(validated data plane is {identity.data_plane!r})"
            )

        if is_production:
            if self.DEBUG:
                raise ValueError("DEBUG must be False when APP_ENV=production")
            if not self.TRUSTED_HOSTS.strip():
                raise ValueError("TRUSTED_HOSTS is required when APP_ENV=production")
            if not self.ENFORCE_HTTPS:
                raise ValueError("ENFORCE_HTTPS must be True when APP_ENV=production")
            if self.ENABLE_API_DOCS:
                raise ValueError("ENABLE_API_DOCS must be False when APP_ENV=production")

        if is_live_plane:
            if self.PAYMENT_PROVIDER == "mock":
                raise ValueError(
                    "PAYMENT_PROVIDER=mock is not allowed on the live data plane"
                )
            if self.PAYMENT_PROVIDER == "sep" and not (self.SEP_TERMINAL_ID or "").strip():
                raise ValueError(
                    "SEP_TERMINAL_ID is required when PAYMENT_PROVIDER=sep on the live data plane"
                )
            if self.SMS_PROVIDER == "console":
                raise ValueError("SMS_PROVIDER=console is not allowed on the live data plane")

        if self.PAYMENT_PROVIDER == "sep":
            from urllib.parse import urlparse

            for label, url in (
                ("SEP_TOKEN_URL", self.SEP_TOKEN_URL),
                ("SEP_SEND_TOKEN_URL", self.SEP_SEND_TOKEN_URL),
                ("SEP_VERIFY_URL", self.SEP_VERIFY_URL),
                ("SEP_REVERSE_URL", self.SEP_REVERSE_URL),
            ):
                parsed = urlparse(url)
                host = (parsed.hostname or "").lower()
                if parsed.scheme != "https" or host != "sep.shaparak.ir":
                    if self.APP_ENV == "development" and host in {"localhost", "127.0.0.1"}:
                        continue
                    raise ValueError(f"{label} must be https://sep.shaparak.ir/…")

        from app.services.logistics.shipping_payment import (
            ShippingPaymentMode,
            effective_shipping_payment_mode,
        )

        fulfillment = (self.POSTEX_FULFILLMENT_MODE or "api").strip().lower()
        if fulfillment == "manual_portal":
            mode = effective_shipping_payment_mode(
                postex_shipping_payment_mode=self.POSTEX_SHIPPING_PAYMENT_MODE or "",
                postex_default_payment_type=self.POSTEX_DEFAULT_PAYMENT_TYPE or "",
            )
            if mode != ShippingPaymentMode.RECEIVER_DUE:
                raise ValueError(
                    "POSTEX_FULFILLMENT_MODE=manual_portal requires "
                    "POSTEX_SHIPPING_PAYMENT_MODE=receiver_due (or POSTEX_DEFAULT_PAYMENT_TYPE=RECEIVER)"
                )

        if self.POSTEX_ENABLED:
            required = {
                "POSTEX_API_KEY": self.POSTEX_API_KEY,
                "POSTEX_ORIGIN_CITY_CODE": self.POSTEX_ORIGIN_CITY_CODE,
                "POSTEX_ORIGIN_CITY_NAME": self.POSTEX_ORIGIN_CITY_NAME,
                "POSTEX_ORIGIN_POSTAL_CODE": self.POSTEX_ORIGIN_POSTAL_CODE,
                "POSTEX_ORIGIN_ADDRESS": self.POSTEX_ORIGIN_ADDRESS,
                "POSTEX_ORIGIN_FIRST_NAME": self.POSTEX_ORIGIN_FIRST_NAME,
                "POSTEX_ORIGIN_LAST_NAME": self.POSTEX_ORIGIN_LAST_NAME,
                "POSTEX_ORIGIN_MOBILE": self.POSTEX_ORIGIN_MOBILE,
            }
            missing = [name for name, value in required.items() if value in (None, "")]
            if missing:
                raise ValueError("POSTEX_ENABLED=true requires: " + ", ".join(missing))
            from urllib.parse import urlparse

            parsed = urlparse(self.POSTEX_BASE_URL)
            host = (parsed.hostname or "").lower()
            if parsed.scheme != "https" or host != "api.postex.ir":
                if self.APP_ENV == "development" and host in {"localhost", "127.0.0.1"}:
                    pass
                else:
                    raise ValueError("POSTEX_BASE_URL must be https://api.postex.ir/…")

        if harden:
            if self.ADMIN_STEP_UP_PIN in weak_pins:
                raise ValueError(
                    "ADMIN_STEP_UP_PIN must be changed from default/weak value "
                    "when DEBUG=False or APP_ENV=production"
                )
            if self.OTP_DEV_ECHO:
                raise ValueError(
                    "OTP_DEV_ECHO must be False when DEBUG=False or APP_ENV=production"
                )
            if self.CORS_ORIGINS.strip() == "*":
                raise ValueError(
                    "CORS_ORIGINS cannot be '*' when DEBUG=False or APP_ENV=production"
                )
            if not self.REDIS_HOST:
                raise ValueError(
                    "REDIS_HOST is required when DEBUG=False or APP_ENV=production "
                    "so rate limits are shared across workers"
                )
        if self.STOREFRONT_REQUIRE_MATERIALIZED_IMAGES is None:
            self.STOREFRONT_REQUIRE_MATERIALIZED_IMAGES = self.DEBUG
        return self

    @computed_field
    @property
    def ASYNC_DATABASE_URI(self) -> str:
        return (
            f"postgresql+asyncpg://{self.POSTGRES_USER}:{self.POSTGRES_PASSWORD}"
            f"@{self.POSTGRES_SERVER}:{self.POSTGRES_PORT}/{self.POSTGRES_DB}"
        )

    @computed_field
    @property
    def trusted_hosts_list(self) -> list[str]:
        if not self.TRUSTED_HOSTS.strip():
            return []
        return [host.strip() for host in self.TRUSTED_HOSTS.split(",") if host.strip()]

    @computed_field
    @property
    def trusted_proxies_list(self) -> list[str]:
        if not self.TRUSTED_PROXIES.strip():
            return []
        return [proxy.strip() for proxy in self.TRUSTED_PROXIES.split(",") if proxy.strip()]

    @computed_field
    @property
    def cors_origins_list(self) -> list[str]:
        if self.CORS_ORIGINS.strip() == "*":
            return ["*"]
        return [origin.strip() for origin in self.CORS_ORIGINS.split(",") if origin.strip()]

    @computed_field
    @property
    def redis_enabled(self) -> bool:
        return bool(self.REDIS_HOST)

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


settings = Settings()
