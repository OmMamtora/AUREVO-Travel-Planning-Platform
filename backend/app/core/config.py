from typing import Literal

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):

    # Database Configuration
    DATABASE_URL: str

    # JWT Configuration
    JWT_SECRET_KEY: str
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30

    # LLM Provider Configuration
    LLM_PROVIDER: Literal["gemini", "groq", "ollama"] = "gemini"
    LLM_FALLBACK_ENABLED: bool = True

    # Google Gemini Configuration
    GOOGLE_API_KEY: SecretStr | None = None
    GEMINI_MODEL: str = "gemini-2.5-flash"

    # Groq Configuration
    GROQ_API_KEY: SecretStr | None = None
    GROQ_MODEL: str = "openai/gpt-oss-120b"

    # Ollama Configuration
    OLLAMA_BASE_URL: str = "http://localhost:11434"
    OLLAMA_MODEL: str = "qwen2.5:7b"

    # Common LLM Configuration
    LLM_TEMPERATURE: float = Field(default=0.2, ge=0, le=1)
    LLM_TIMEOUT: int = Field(default=60, gt=0)
    LLM_MAX_RETRIES: int = Field(default=1, ge=0)

    # Environment Configuration
    model_config = SettingsConfigDict( env_file=".env", env_file_encoding="utf-8",extra="ignore")

    DESTINATION_LLM_TEMPERATURE: float = Field(default=0.7, ge=0, le=1)
    DESTINATION_CANDIDATE_POOL_SIZE:int = Field(default=12, ge=6, le=12)
    DESTINATION_MAX_REVISION_ATTEMPTS: int = Field(default=10, gt=0)
    DESTINATION_MAX_WORKFLOW_ATTEMPTS: int = Field(default=20, gt=0)
    DESTINATION_MIN_PREFERRED_BUDGET_UTILIZATION: float = Field(default=0.65,ge=0,le=1,)
    DESTINATION_MAX_PREFERRED_BUDGET_UTILIZATION: float = Field(default=0.95,ge=0,le=1,)
    DESTINATION_GENERATION_COOLDOWN_SECONDS: int = Field(default=5, ge=0)



settings = Settings()