from functools import lru_cache
from pydantic import AnyHttpUrl, Field
from pydantic_settings import BaseSettings
from typing import List

class Settings(BaseSettings):
	supabase_url: AnyHttpUrl = Field(..., alias="SUPABASE_URL")
	supabase_key: str | None = Field(None, alias="SUPABASE_KEY")
	supabase_service_role_key: str = Field(..., alias="SUPABASE_SERVICE_ROLE_KEY")
	allowed_origins: List[str] = Field(default_factory=lambda: ["http://localhost:3000", "http://localhost:8081", "http://localhost:8000"])
	environment: str = Field("development", alias="ENV")
	enable_authz: bool = Field(True, alias="ENABLE_AUTHZ")
	media_bucket: str = Field("media", alias="MEDIA_BUCKET")
	profile_bucket: str = Field("profile-images", alias="PROFILE_BUCKET")
	smtp_server: str = Field("smtp.gmail.com", alias="SMTP_SERVER")
	smtp_port: int = Field(587, alias="SMTP_PORT")
	sender_email: str | None = Field(None, alias="SENDER_EMAIL")
	sender_password: str | None = Field(None, alias="SENDER_PASSWORD")
	firebase_credentials_path: str | None = Field(None, alias="FIREBASE_CREDENTIALS_PATH")
	firebase_project_id: str | None = Field(None, alias="FIREBASE_PROJECT_ID")
	# Upstash / Redis settings
	upstash_redis_url: str | None = Field(None, alias="UPSTASH_REDIS_URL")
	upstash_redis_rest_url: str | None = Field(None, alias="UPSTASH_REDIS_REST_URL")
	upstash_redis_rest_token: str | None = Field(None, alias="UPSTASH_REDIS_REST_TOKEN")
	redis_url: str | None = Field(None, alias="REDIS_URL")

	class Config:
		env_file = ".env"
		case_sensitive = False
		populate_by_name = True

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

@lru_cache
def get_settings() -> Settings:
	return Settings()  # type: ignore
