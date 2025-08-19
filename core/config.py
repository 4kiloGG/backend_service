from functools import lru_cache
from pydantic import AnyHttpUrl, Field
from pydantic_settings import BaseSettings
from typing import List

class Settings(BaseSettings):
	supabase_url: AnyHttpUrl = Field(..., alias="SUPABASE_URL")
	supabase_anon_key: str = Field(..., alias="SUPABASE_ANON_KEY")
	supabase_service_role_key: str = Field(..., alias="SUPABASE_SERVICE_ROLE_KEY")
	# Legacy key name used in code (SUPABASE_KEY). Provide fallback logic.
	supabase_key: str | None = Field(None, alias="SUPABASE_KEY")
	allowed_origins: List[str] = Field(default_factory=lambda: ["http://localhost:3000", "http://localhost:8081", "http://localhost:8000"])
	environment: str = Field("development", alias="ENV")

	class Config:
		env_file = ".env"
		case_sensitive = False
		populate_by_name = True

	@property
	def effective_supabase_key(self) -> str:
		# Prefer service role for server-side privileged operations; fallback to explicit key if provided.
		return self.supabase_service_role_key or self.supabase_key  # type: ignore

@lru_cache
def get_settings() -> Settings:
	return Settings()  # type: ignore
