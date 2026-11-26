"""
Centralized application configuration.

All environment-dependent values (DB connection, ingestion source paths,
API metadata) are declared here so that no other module reads os.environ
directly. This keeps infrastructure concerns swappable and testable.
"""
from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # --- App metadata ---
    APP_NAME: str = "AI-Powered Personalized Nutrition Platform"
    API_V1_PREFIX: str = "/api/v1"
    ENVIRONMENT: str = "development"
    DEBUG: bool = True

    # --- Database ---
    DATABASE_URL: str = "postgresql+psycopg://postgres:postgres@localhost:5432/nutrition_db"
    DB_POOL_SIZE: int = 10
    DB_MAX_OVERFLOW: int = 20
    DB_ECHO: bool = False

    # --- Ingestion pipeline ---
    # Local staging directory raw source files are downloaded/placed into
    # before being parsed and loaded. Kept generic so any dataset
    # (USDA, IFCT, WHO, NIH) can drop files here without code changes.
    INGESTION_RAW_DATA_DIR: str = "./data/raw"
    INGESTION_BATCH_SIZE: int = 1000

    # --- Authentication (Phase 7) ---
    # JWT_SECRET_KEY MUST be overridden with a long random value via
    # the environment in any real deployment — this default is only
    # safe for local development, where every token it signs is
    # already worthless outside this machine's own database.
    JWT_SECRET_KEY: str = "dev-only-insecure-secret-change-me"
    JWT_ALGORITHM: str = "HS256"  # app.core.security only implements HS256
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60
    # PBKDF2 iteration count for password hashing. Travels with each
    # hash (see app.core.security.hash_password), so raising this
    # later never invalidates existing users' stored hashes.
    PASSWORD_HASH_ITERATIONS: int = 260_000


@lru_cache
def get_settings() -> Settings:
    """Cached settings accessor, used as a FastAPI dependency."""
    return Settings()
