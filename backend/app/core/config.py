"""Application configuration loaded from environment variables (see .env.example)."""
from __future__ import annotations

import json
from functools import lru_cache
from typing import Annotated, Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # --- App ---
    app_name: str = "PraveshIQ"
    environment: Literal["development", "test", "staging", "production"] = "development"
    debug: bool = False
    api_prefix: str = "/api/v1"
    public_web_url: str = "http://localhost:5173"
    # NoDecode: the env value is a comma-separated string (see .env.example), split by _split_origins, not JSON.
    cors_origins: Annotated[list[str], NoDecode] = Field(default_factory=lambda: ["http://localhost:5173"])

    # --- Security ---
    secret_key: str = Field(default="dev-insecure-change-me-dev-insecure-change-me", min_length=32)
    # Fernet key (urlsafe base64, 32 bytes) used for field-level encryption at rest.
    data_encryption_key: str = ""
    access_token_minutes: int = 15
    refresh_token_days: int = 30
    otp_ttl_seconds: int = 300
    otp_max_attempts: int = 5
    password_min_length: int = 10
    # Exposes OTP codes in API responses ONLY when no SMS/email provider is configured
    # AND environment is development/test. Never honoured in staging/production.
    dev_expose_otp: bool = True

    # --- Database / cache ---
    database_url: str = "postgresql+psycopg://postgres@localhost:5432/praveshiq"
    db_pool_size: int = 10
    db_max_overflow: int = 20
    redis_url: str = "redis://localhost:6379/0"

    # --- Storage ---
    storage_backend: Literal["local", "s3"] = "local"
    storage_local_path: str = "./var/storage"
    s3_bucket: str = ""
    s3_region: str = "ap-south-1"
    s3_endpoint_url: str = ""
    max_upload_mb: int = 10

    # --- Rate limiting ---
    # Peers whose X-Forwarded-For header is trusted (the reverse proxy). Comma-separated IPs/CIDRs.
    trusted_proxies: str = "127.0.0.1,::1,10.0.0.0/8,172.16.0.0/12,192.168.0.0/16"
    rate_limit_default: str = "120/minute"
    rate_limit_auth: str = "10/minute"
    rate_limit_ai: str = "20/minute"

    # --- AI ---
    gemini_api_key: str = ""
    gemini_default_model: str = "gemini-3.5-flash-lite"
    anthropic_api_key: str = ""
    ai_default_model: str = "claude-opus-5-5"
    ai_max_tool_steps: int = 6
    ai_max_output_tokens: int = 4000

    # --- Payments (Razorpay) ---
    razorpay_key_id: str = ""
    razorpay_key_secret: str = ""
    razorpay_webhook_secret: str = ""

    # --- Business / GST ---
    company_legal_name: str = ""
    company_gstin: str = ""
    company_state_code: str = ""  # 2-letter state code used to decide CGST+SGST vs IGST
    invoice_prefix: str = "PIQ"

    # --- Notifications ---
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_from: str = ""
    sms_provider: Literal["", "msg91", "twilio"] = ""
    msg91_auth_key: str = ""
    msg91_otp_template_id: str = ""
    twilio_account_sid: str = ""
    twilio_auth_token: str = ""
    twilio_from: str = ""
    whatsapp_provider: Literal["", "meta"] = ""
    whatsapp_token: str = ""
    whatsapp_phone_number_id: str = ""
    fcm_project_id: str = ""
    fcm_service_account_json: str = ""

    # --- Observability ---
    sentry_dsn: str = ""
    log_level: str = "INFO"

    # --- Data collection ---
    collector_user_agent: str = "PraveshIQ-DataCollector/1.0"
    collector_timeout_seconds: int = 30

    @field_validator("cors_origins", mode="before")
    @classmethod
    def _split_origins(cls, v):
        if isinstance(v, str):
            if v.strip().startswith("["):  # JSON list form is accepted too
                return json.loads(v)
            return [o.strip() for o in v.split(",") if o.strip()]
        return v

    @property
    def is_production_like(self) -> bool:
        return self.environment in ("staging", "production")

    def validate_for_production(self) -> list[str]:
        """Return a list of fatal misconfigurations for staging/production."""
        problems = []
        if self.secret_key.startswith("dev-insecure"):
            problems.append("SECRET_KEY must be set to a strong random value")
        if not self.data_encryption_key:
            problems.append("DATA_ENCRYPTION_KEY must be set (Fernet key)")
        if self.debug:
            problems.append("DEBUG must be false")
        return problems


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
