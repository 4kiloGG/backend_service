import logging
import re
from functools import lru_cache
from pydantic import AnyHttpUrl, Field, field_validator, model_validator
from pydantic_settings import BaseSettings
from typing import List

logger = logging.getLogger(__name__)


class Settings(BaseSettings):
	supabase_url: AnyHttpUrl = Field(..., alias="SUPABASE_URL")
	supabase_key: str | None = Field(None, alias="SUPABASE_KEY")
	supabase_service_role_key: str = Field(..., alias="SUPABASE_SERVICE_ROLE_KEY")
	allowed_origins: List[str] = Field(default_factory=lambda: [
		"http://localhost:3000",
		"http://localhost:8000",
		"http://localhost:8081",
		"http://127.0.0.1:8081",
		"http://localhost:19006",
		"http://127.0.0.1:19006",
	])
	environment: str = Field("development", alias="ENV")
	enable_authz: bool = Field(True, alias="ENABLE_AUTHZ")
	media_bucket: str = Field("media", alias="MEDIA_BUCKET")
	profile_bucket: str = Field("profile-images", alias="PROFILE_BUCKET")
	app_base_url: str | None = Field(None, alias="APP_BASE_URL")
	smtp_server: str = Field("smtp.gmail.com", alias="SMTP_SERVER")
	smtp_port: int = Field(587, alias="SMTP_PORT")
	smtp_timeout: int = Field(30, alias="SMTP_TIMEOUT")
	smtp_use_ssl: bool = Field(False, alias="SMTP_USE_SSL")
	sender_email: str | None = Field(None, alias="SENDER_EMAIL")
	sender_password: str | None = Field(None, alias="SENDER_PASSWORD")
	# Upstash / Redis settings
	upstash_redis_url: str | None = Field(None, alias="UPSTASH_REDIS_URL")
	upstash_redis_rest_url: str | None = Field(None, alias="UPSTASH_REDIS_REST_URL")
	upstash_redis_rest_token: str | None = Field(None, alias="UPSTASH_REDIS_REST_TOKEN")
	redis_url: str | None = Field(None, alias="REDIS_URL")
	celery_broker_url: str | None = Field(None, alias="CELERY_BROKER_URL")
	celery_result_backend_url: str | None = Field(None, alias="CELERY_RESULT_BACKEND")
	# Signs the short-lived attendance QR codes. Required in production.
	attendance_qr_secret: str | None = Field(None, alias="ATTENDANCE_QR_SECRET")
	# Optional Telegram bot configuration for course registration requests (Q29).
	telegram_bot_token: str | None = Field(None, alias="TELEGRAM_BOT_TOKEN")
	telegram_bot_username: str | None = Field(None, alias="TELEGRAM_BOT_USERNAME")
	# Secret Telegram sends with each webhook call (set with scripts/set_telegram_webhook.py).
	telegram_webhook_secret: str | None = Field(None, alias="TELEGRAM_WEBHOOK_SECRET")
	# Shared secret for the GitHub Actions scheduled-jobs cron endpoint (/internal/cron/tick).
	cron_secret: str | None = Field(None, alias="CRON_SECRET")
	# The newest APK shared on Telegram. The app shows an update notice when it is older.
	app_latest_version: str | None = Field(None, alias="APP_LATEST_VERSION")
	app_download_url: str | None = Field(None, alias="APP_DOWNLOAD_URL")

	class Config:
		env_file = ".env"
		case_sensitive = False
		populate_by_name = True

	@field_validator("environment")
	@classmethod
	def _normalize_environment(cls, value: str) -> str:
		return value.strip().lower()

	@field_validator("app_latest_version", "app_download_url")
	@classmethod
	def _ignore_mistyped_app_release(cls, value: str | None, info) -> str | None:
		"""An update notice is optional, so a typo switches it off instead of stopping the server."""
		pattern = r"\d+\.\d+\.\d+" if info.field_name == "app_latest_version" else r"https://\S+"
		value = (value or "").strip()
		if value and not re.fullmatch(pattern, value):
			logger.warning("Ignoring %s: it doesn't look right", info.field_name.upper())
			return None
		return value or None

	@model_validator(mode="after")
	def _require_production_secrets(self):
		if self.environment == "production" and not self.attendance_qr_secret:
			raise ValueError("ATTENDANCE_QR_SECRET must be set in production")
		return self

	@property
	def effective_attendance_qr_secret(self) -> str:
		"""The QR signing secret; development and tests use a fixed local default."""
		return self.attendance_qr_secret or "dev-only-attendance-qr-secret"

	@property
	def effective_supabase_key(self) -> str:
		# Prefer service role for server-side privileged operations; fallback to explicit key if provided.
		return self.supabase_service_role_key or self.supabase_key  # type: ignore

	@property
	def effective_redis_url(self) -> str | None:
		"""Return a Redis URL suitable for redis-py. Priority:
		1. UPSTASH_REDIS_URL (direct redis URI)
		2. REDIS_URL
		3. Construct from UPSTASH_REDIS_REST_URL + UPSTASH_REDIS_REST_TOKEN if provided (Upstash REST-to-redis conversion).
		"""
		if self.upstash_redis_url:
			return self.upstash_redis_url
		if self.redis_url:
			return self.redis_url
		# If only REST URL + token are provided, try to construct an equivalent wss URL for upstash.
		if self.upstash_redis_rest_url and self.upstash_redis_rest_token:
			# Upstash provides both a REST endpoint and a redis-compatible URL. If only REST variables are set
			# the REST URL cannot be used directly by redis-py. Return None to indicate no direct redis URL.
			return None
		return None

	@property
	def effective_celery_broker(self) -> str | None:
		"""Broker URL used by Celery (falls back to Redis URL)."""
		return self.celery_broker_url or self.effective_redis_url

	@property
	def effective_celery_backend(self) -> str | None:
		"""Result backend URL used by Celery."""
		if self.celery_result_backend_url:
			return self.celery_result_backend_url
		return self.effective_celery_broker

@lru_cache
def get_settings() -> Settings:
	return Settings()  # type: ignore
