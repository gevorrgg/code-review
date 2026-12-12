from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """
    @brief Application configuration, loaded from environment variables and the .env file.

    @note Environment variables take precedence over values in .env,
          so any setting can be overridden for a single run: PORT=9000 ./run.sh
    """

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # --- Application ---
    PROJECT_NAME: str = "Commit Review Service"
    VERSION: str = "0.1.0"
    DEBUG: bool = False
    API_PREFIX: str = "/api/v1"
    CORS_ORIGINS: list[str] = ["*"]

    # --- Server (uvicorn) ---
    HOST: str = "0.0.0.0"
    PORT: int = 8000
    RELOAD: bool = False          # auto-reload on code changes (development only)
    WORKERS: int = 1              # number of processes; ignored when RELOAD=true
    LOG_LEVEL: Literal["critical", "error", "warning", "info", "debug", "trace"] = "info"
    ACCESS_LOG: bool = True
    PROXY_HEADERS: bool = True    # trust X-Forwarded-* headers (behind nginx / a load balancer)
    FORWARDED_ALLOW_IPS: str = "127.0.0.1"
    TIMEOUT_KEEP_ALIVE: int = 5   # seconds
    SSL_KEYFILE: str | None = None
    SSL_CERTFILE: str | None = None

    # --- MongoDB ---
    MONGODB_URL: str = "mongodb://localhost:27017"
    MONGODB_DATABASE: str = "commit_review"

    # --- Language model (see app/llm/model.py) ---
    LLM_PROVIDER: Literal["ollama", "claude"] = "ollama"
    LLM_MODEL: str = ""                          # empty = provider default (qwen3:8b / claude-opus-5-5)
    OLLAMA_URL: str = "http://localhost:11434"
    CLAUDE_EFFORT: Literal["low", "medium", "high", "xhigh", "max"] = "high"

    # --- Commit evaluation ---
    # how many previous evaluations are shown to the model to prevent double-counting
    EVALUATION_HISTORY_SIZE: int = 20
    # how many engineering decisions are kept in a project's long-term context
    MAX_RECORDED_ENGINEERING_DECISIONS: int = 50


settings = Settings()
