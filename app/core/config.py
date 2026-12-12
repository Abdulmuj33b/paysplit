from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    APP_NAME: str = "PaySplit"
    APP_ENV: str = "development"

    DATABASE_URL: str

    SUPABASE_URL: str
    SUPABASE_ANON_KEY: str
    RESET_REDIRECT_URL: str = "http://127.0.0.1:8001/api/v1/auth/reset-password/callback"

    DOJAH_BASE_URL: str = "https://sandbox.dojah.io"
    DOJAH_APP_ID: str
    DOJAH_SECRET_KEY: str
    DOJAH_FLOW_URL: str | None = None
    DOJAH_WEBHOOK_SECRET: str | None = None

    # Payment provider configuration
    PAYMENT_PROVIDER: str = "flutterwave"
    AUTOMATIC_PAYOUTS_ENABLED: bool = False
    FLW_BASE_URL: str = "https://api.flutterwave.com/v3"
    FLW_SECRET_KEY: str
    FLW_PUBLIC_KEY: str
    FLW_ENCRYPTION_KEY: str
    FLW_SECRET_HASH: str

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore"
    )


settings = Settings()
