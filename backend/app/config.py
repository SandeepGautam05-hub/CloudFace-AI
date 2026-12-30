from __future__ import annotations

from pathlib import Path
from typing import Literal

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(BASE_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    APP_NAME: str = "CloudFace AI — Face Recognition & Photo Retrieval"
    ENVIRONMENT: str = "development"
    DEBUG: bool = False

    # Server & CORS
    HOST: str = "0.0.0.0"
    PORT: int = 8000
    FRONTEND_URL: str = "http://localhost:5173"
    CORS_ORIGINS: str = "http://localhost:5173,http://127.0.0.1:5173"

    # Security / Auth
    SECRET_KEY: str = "dev-change-this-secret-key-in-production-cloudface-ai-2026"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60 * 12
    SIGNED_URL_EXPIRE_SECONDS: int = 300
    SEARCH_RATE_LIMIT_PER_MINUTE: int = 30
    MAX_UPLOAD_SIZE_MB: int = 15

    # Database (SQLite locally, PostgreSQL in production)
    DATABASE_URL: str = f"sqlite:///{(BASE_DIR / 'data' / 'cloudface.db').as_posix()}"

    # Vector Database (Qdrant local embedded path or remote URL)
    QDRANT_MODE: Literal["local", "remote"] = "local"
    QDRANT_PATH: str = str(BASE_DIR / "data" / "qdrant")
    QDRANT_URL: str = "http://localhost:6333"
    QDRANT_API_KEY: str | None = None
    QDRANT_COLLECTION: str = "face_embeddings"

    # Cloud Storage (local signed disk or AWS S3)
    STORAGE_BACKEND: Literal["local", "s3"] = "local"
    LOCAL_STORAGE_PATH: str = str(BASE_DIR / "data" / "storage")
    AWS_ACCESS_KEY_ID: str | None = None
    AWS_SECRET_ACCESS_KEY: str | None = None
    AWS_REGION: str = "us-east-1"
    AWS_S3_BUCKET: str | None = None
    AWS_S3_PREFIX: str = "collections"

    # Face Recognition Engine (InsightFace / ArcFace ONNX models)
    MODELS_DIR: str = str(BASE_DIR / "data" / "models")
    FACE_DET_MODEL_NAME: str = "det_10g.onnx"
    FACE_REC_MODEL_NAME: str = "w600k_r50.onnx"
    FACE_MODEL_PACK: str = "buffalo_l"
    EMBEDDING_DIM: int = 512
    DEFAULT_SIMILARITY_THRESHOLD: float = 0.40
    DETECTION_CONFIDENCE_THRESHOLD: float = 0.50
    MAX_SEARCH_RESULTS: int = 100

    # Indexing Worker
    INDEX_WORKER_THREADS: int = 2
    INDEX_MAX_RETRIES: int = 2

    # Demo Seed Accounts (set SEED_DEMO_DATA=false in production)
    SEED_DEMO_DATA: bool = True
    DEMO_ADMIN_EMAIL: str = "admin@cloudface.app"
    DEMO_ADMIN_PASSWORD: str = "Admin@1234"
    DEMO_USER_EMAIL: str = "user@cloudface.app"
    DEMO_USER_PASSWORD: str = "User@1234"

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip().rstrip("/") for o in self.CORS_ORIGINS.split(",") if o.strip()]

    @property
    def max_upload_bytes(self) -> int:
        return self.MAX_UPLOAD_SIZE_MB * 1024 * 1024

    @field_validator("DATABASE_URL")
    @classmethod
    def normalize_database_url(cls, value: str) -> str:
        # Normalize cloud provider postgres URLs to SQLAlchemy psycopg3 dialect
        if value.startswith("postgres://"):
            return value.replace("postgres://", "postgresql+psycopg://", 1)
        if value.startswith("postgresql://") and "+psycopg" not in value:
            return value.replace("postgresql://", "postgresql+psycopg://", 1)
        if value.startswith("sqlite:///"):
            raw = value.replace("sqlite:///", "", 1)
            if raw and raw != ":memory:":
                Path(raw).parent.mkdir(parents=True, exist_ok=True)
        return value

    def ensure_directories(self) -> None:
        Path(self.QDRANT_PATH).mkdir(parents=True, exist_ok=True)
        Path(self.LOCAL_STORAGE_PATH).mkdir(parents=True, exist_ok=True)
        Path(self.MODELS_DIR).mkdir(parents=True, exist_ok=True)


settings = Settings()
settings.ensure_directories()
