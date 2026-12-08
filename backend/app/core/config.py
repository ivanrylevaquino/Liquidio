import logging
import secrets
from typing import List, Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

logger = logging.getLogger("liquidio.config")

# JWT secrets that were committed to the public repository at some point.
# They must never be used to sign tokens (REQ-407).
LEAKED_JWT_SECRETS = {
    "supersecret-liquidio-dost-jwt-key-2026-citu",
    "change-me-to-a-long-random-string",
}


class Settings(BaseSettings):
    """
    Application configuration loaded from environment variables and .env file.
    Pydantic v2 BaseSettings automatically parses and validates types.
    """
    DATABASE_URL: str = Field(default="sqlite:///./liquidio.db")
    JWT_SECRET: str = Field(default="")
    JWT_ALGORITHM: str = Field(default="HS256")
    ACCESS_TOKEN_EXPIRE_MINUTES: int = Field(default=60)

    # Receipt storage (REQ-204, REQ-206)
    STORAGE_MODE: Literal["local", "drive"] = Field(default="local")
    LOCAL_STORAGE_DIR: str = Field(default="backend/uploads/receipts")
    MAX_UPLOAD_MB: int = Field(default=10)

    # Google Drive (REQ-204). Either an OAuth refresh token (personal Google
    # account, free 15 GB) or a service account key (Shared Drive) is used.
    GDRIVE_FOLDER_ID: str = Field(default="")
    GDRIVE_ROOT_FOLDER_NAME: str = Field(default="Liquidio Receipts")
    GDRIVE_CLIENT_ID: str = Field(default="")
    GDRIVE_CLIENT_SECRET: str = Field(default="")
    GDRIVE_REFRESH_TOKEN: str = Field(default="")
    GDRIVE_SERVICE_ACCOUNT_FILE: str = Field(default="")

    # OCR (REQ-201, REQ-205): auto picks RapidOCR, then Tesseract, else manual entry.
    OCR_ENGINE: Literal["auto", "rapidocr", "tesseract", "none"] = Field(default="auto")
    TESSERACT_CMD: str = Field(default="")
    # Memory profile for small hosts (Render free = 512 MB): longest image side sent to OCR,
    # and the text-detector size limit (0 = RapidOCR default, detects at full image size).
    # 1600 / 960 keeps peak memory near 400 MB; 2000 / 0 is better for very small print.
    OCR_MAX_SIDE: int = Field(default=2000, ge=800, le=4000)
    OCR_DET_LIMIT: int = Field(default=0, ge=0, le=4000)
    # ONNX Runtime threads; its default (one per CPU core) roughly doubles peak memory
    OCR_THREADS: int = Field(default=2, ge=1, le=16)

    # Optional AI narrative (REQ-408). Empty key = deterministic template only.
    GEMINI_API_KEY: str = Field(default="")
    GEMINI_MODEL: str = Field(default="gemini-2.5-flash")

    # Transport security (REQ-407)
    FORCE_HTTPS: bool = Field(default=False)
    CORS_ORIGINS: str = Field(default="http://localhost:5173,http://127.0.0.1:5173")
    # e.g. https://liquidio(-[a-z0-9-]+)?\.vercel\.app to also allow Vercel preview deployments
    CORS_ORIGIN_REGEX: str = Field(default="")

    # Pydantic v2 configuration for loading from .env
    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        extra="ignore"
    )

    @field_validator("DATABASE_URL")
    @classmethod
    def _normalize_database_url(cls, value: str) -> str:
        """
        Supabase / Render / Heroku style URLs (postgres://, postgresql://) are rewritten
        to SQLAlchemy's psycopg 3 driver name.
        """
        value = value.strip()
        for prefix in ("postgres://", "postgresql://"):
            if value.startswith(prefix):
                return "postgresql+psycopg://" + value[len(prefix):]
        return value

    @property
    def is_postgres(self) -> bool:
        return self.DATABASE_URL.startswith("postgresql")

    @property
    def cors_origin_list(self) -> List[str]:
        return [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]

    @property
    def drive_configured(self) -> bool:
        has_oauth = bool(self.GDRIVE_CLIENT_ID and self.GDRIVE_CLIENT_SECRET and self.GDRIVE_REFRESH_TOKEN)
        return has_oauth or bool(self.GDRIVE_SERVICE_ACCOUNT_FILE)


settings = Settings()

if not settings.JWT_SECRET or settings.JWT_SECRET in LEAKED_JWT_SECRETS:
    # Never sign tokens with a missing or publicly known secret. A random
    # per-process secret keeps the system safe; sessions end on restart.
    logger.warning(
        "JWT_SECRET is missing or uses a value that was published in the repository. "
        "Using a random secret for this run; set a new JWT_SECRET in .env "
        "(python -c \"import secrets; print(secrets.token_urlsafe(48))\")."
    )
    settings.JWT_SECRET = secrets.token_urlsafe(48)
