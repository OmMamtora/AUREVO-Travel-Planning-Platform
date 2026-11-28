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
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore"
    )


settings = Settings()