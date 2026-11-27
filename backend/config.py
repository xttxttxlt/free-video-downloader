import os
from dataclasses import dataclass
from urllib.parse import urlparse


def _bool(name, default=False):
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _int(name, default):
    try:
        return int(os.getenv(name, str(default)))
    except ValueError as exc:
        raise RuntimeError(f"环境变量 {name} 必须是整数") from exc


@dataclass(frozen=True)
class Settings:
    app_env: str
    app_host: str
    app_port: int
    log_level: str

    mysql_host: str
    mysql_port: int
    mysql_database: str
    mysql_user: str
    mysql_password: str
    mysql_charset: str
    mysql_pool_size: int
    mysql_max_overflow: int
    mysql_test_database: str

    session_secret: str
    session_cookie_secure: bool

    free_daily_limit: int
    max_filesize: str
    max_concurrent_downloads: int
    max_active_tasks_per_user: int

    membership_monthly_price_cents: int
    membership_monthly_days: int
    membership_yearly_price_cents: int
    membership_yearly_days: int

    payments_enabled: bool
    payment_provider: str
    alipay_env: str
    alipay_app_id: str
    alipay_app_private_key: str
    alipay_public_key: str
    alipay_seller_id: str
    app_public_url: str

    deepseek_api_key: str
    deepseek_model: str
    deepseek_base_url: str

    @classmethod
    def from_env(cls):
        return cls(
            app_env=os.getenv("APP_ENV", "development").strip().lower(),
            app_host=os.getenv("APP_HOST", "127.0.0.1").strip(),
            app_port=_int("APP_PORT", 8000),
            log_level=os.getenv("LOG_LEVEL", "INFO").strip().upper(),
            mysql_host=os.getenv("MYSQL_HOST", "127.0.0.1").strip(),
            mysql_port=_int("MYSQL_PORT", 3306),
            mysql_database=os.getenv("MYSQL_DATABASE", "flashsave").strip(),
            mysql_user=os.getenv("MYSQL_USER", "flashsave").strip(),
            mysql_password=os.getenv("MYSQL_PASSWORD", ""),
            mysql_charset=os.getenv("MYSQL_CHARSET", "utf8mb4").strip(),
            mysql_pool_size=_int("MYSQL_POOL_SIZE", 5),
            mysql_max_overflow=_int("MYSQL_MAX_OVERFLOW", 5),
            mysql_test_database=os.getenv("MYSQL_TEST_DATABASE", "flashsave_test").strip(),
            session_secret=os.getenv("SESSION_SECRET", ""),
            session_cookie_secure=_bool("SESSION_COOKIE_SECURE", False),
            free_daily_limit=_int("FREE_DAILY_LIMIT", 5),
            max_filesize=os.getenv("MAX_FILESIZE", "500M").strip(),
            max_concurrent_downloads=_int("MAX_CONCURRENT_DOWNLOADS", 3),
            max_active_tasks_per_user=_int("MAX_ACTIVE_TASKS_PER_USER", 3),
            membership_monthly_price_cents=_int("MEMBERSHIP_MONTHLY_PRICE_CENTS", 990),
            membership_monthly_days=_int("MEMBERSHIP_MONTHLY_DAYS", 30),
            membership_yearly_price_cents=_int("MEMBERSHIP_YEARLY_PRICE_CENTS", 5900),
            membership_yearly_days=_int("MEMBERSHIP_YEARLY_DAYS", 365),
            payments_enabled=_bool("PAYMENTS_ENABLED", False),
            payment_provider=os.getenv("PAYMENT_PROVIDER", "mock").strip().lower(),
            alipay_env=os.getenv("ALIPAY_ENV", "sandbox").strip().lower(),
            alipay_app_id=os.getenv("ALIPAY_APP_ID", "").strip(),
            alipay_app_private_key=os.getenv("ALIPAY_APP_PRIVATE_KEY", "").strip(),
            alipay_public_key=os.getenv("ALIPAY_PUBLIC_KEY", "").strip(),
            alipay_seller_id=os.getenv("ALIPAY_SELLER_ID", "").strip(),
            app_public_url=os.getenv("APP_PUBLIC_URL", "").strip().rstrip("/"),
            deepseek_api_key=os.getenv("DEEPSEEK_API_KEY", "").strip(),
            deepseek_model=os.getenv("DEEPSEEK_MODEL", "deepseek-chat").strip(),
            deepseek_base_url=os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com").strip().rstrip("/"),
        )

    @property
    def is_production(self):
        return self.app_env == "production"

    @property
    def mysql_url(self):
        from sqlalchemy.engine import URL

        database = self.mysql_test_database if self.app_env == "test" else self.mysql_database
        return URL.create(
            "mysql+pymysql",
            username=self.mysql_user,
            password=self.mysql_password,
            host=self.mysql_host,
            port=self.mysql_port,
            database=database,
            query={"charset": self.mysql_charset},
        )

    @property
    def alipay_gateway(self):
        if self.alipay_env == "production":
            return "https://openapi.alipay.com/gateway.do"
        return "https://openapi-sandbox.dl.alipaydev.com/gateway.do"

    @property
    def local_base_url(self):
        host = "127.0.0.1" if self.app_host in {"0.0.0.0", "::"} else self.app_host
        return f"http://{host}:{self.app_port}"

    @property
    def public_base_url(self):
        return self.app_public_url or self.local_base_url

    @property
    def payment_return_url(self):
        return f"{self.public_base_url}/api/payment/return"

    @property
    def payment_notify_url(self):
        parsed = urlparse(self.app_public_url)
        if parsed.scheme == "https" and parsed.hostname not in {None, "localhost", "127.0.0.1"}:
            return f"{self.public_base_url}/api/payment/notify"
        return None

    @property
    def plans(self):
        return [
            {
                "id": "monthly",
                "name": "月度会员",
                "price_cents": self.membership_monthly_price_cents,
                "duration_days": self.membership_monthly_days,
            },
            {
                "id": "yearly",
                "name": "年度会员",
                "price_cents": self.membership_yearly_price_cents,
                "duration_days": self.membership_yearly_days,
            },
        ]

    def validate(self):
        if self.app_env not in {"development", "test", "production"}:
            raise RuntimeError("APP_ENV 只能是 development、test 或 production")
        if self.alipay_env not in {"sandbox", "production"}:
            raise RuntimeError("ALIPAY_ENV 只能是 sandbox 或 production")
        if len(self.session_secret) < 32:
            raise RuntimeError("SESSION_SECRET 至少需要 32 个字符")
        if not self.mysql_database or not self.mysql_user:
            raise RuntimeError("MYSQL_DATABASE 和 MYSQL_USER 不能为空")
        if self.free_daily_limit < 0:
            raise RuntimeError("FREE_DAILY_LIMIT 不能小于 0")
        if self.max_active_tasks_per_user < 1:
            raise RuntimeError("MAX_ACTIVE_TASKS_PER_USER 不能小于 1")
        for plan in self.plans:
            if plan["price_cents"] < 1 or plan["duration_days"] < 1:
                raise RuntimeError("会员价格和时长必须大于 0")
        if self.payment_provider not in {"mock", "alipay"}:
            raise RuntimeError("PAYMENT_PROVIDER 只能是 mock 或 alipay")
        if self.is_production and self.payment_provider == "mock":
            raise RuntimeError("生产环境禁止使用模拟支付")
        if self.is_production and self.alipay_env != "production":
            raise RuntimeError("生产环境必须将 ALIPAY_ENV 设置为 production")
        if self.is_production and not self.session_cookie_secure:
            raise RuntimeError("生产环境必须开启 SESSION_COOKIE_SECURE")
        if self.payment_provider == "alipay":
            missing = [
                name for name, value in {
                    "ALIPAY_APP_ID": self.alipay_app_id,
                    "ALIPAY_APP_PRIVATE_KEY": self.alipay_app_private_key,
                    "ALIPAY_PUBLIC_KEY": self.alipay_public_key,
                }.items() if not value
            ]
            if missing:
                raise RuntimeError(f"支付宝配置缺失：{', '.join(missing)}")
            if self.is_production:
                if not self.alipay_seller_id:
                    raise RuntimeError("生产环境必须配置 ALIPAY_SELLER_ID")
                if not self.payment_notify_url:
                    raise RuntimeError("生产环境必须配置 HTTPS APP_PUBLIC_URL")


_settings = None


def get_settings():
    global _settings
    if _settings is None:
        _settings = Settings.from_env()
    return _settings


def reset_settings():
    global _settings
    _settings = None
