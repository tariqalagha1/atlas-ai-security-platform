"""Configuration loader for Atlas Platform services.

Loads configuration from environment variables with sensible defaults.
"""

import os


class Config:
    """Base configuration with common settings."""

    # Application
    APP_NAME: str = "atlas-platform"
    DEBUG: bool = os.getenv("DEBUG", "false").lower() == "true"
    ENV: str = os.getenv("ENV", "development")

    # Database (PostgreSQL)
    DB_HOST: str = os.getenv("DB_HOST", "localhost")
    DB_PORT: int = int(os.getenv("DB_PORT", "5432"))
    DB_NAME: str = os.getenv("DB_NAME", "atlas")
    DB_USER: str = os.getenv("DB_USER", "atlas")
    _db_password = os.getenv("DB_PASSWORD")
    if _db_password is None:
        if os.getenv("ENV", "development") == "production":
            raise RuntimeError(
                "DB_PASSWORD must be set via environment variable in production. "
                "No hardcoded fallback is allowed."
            )
        _db_password = "atlas"
    DB_PASSWORD: str = _db_password
    DB_POOL_MIN: int = int(os.getenv("DB_POOL_MIN", "2"))
    DB_POOL_MAX: int = int(os.getenv("DB_POOL_MAX", "10"))

    @property
    def database_url(self) -> str:
        return (
            f"postgresql://{self.DB_USER}:{self.DB_PASSWORD}"
            f"@{self.DB_HOST}:{self.DB_PORT}/{self.DB_NAME}"
        )

    # Redis
    REDIS_HOST: str = os.getenv("REDIS_HOST", "localhost")
    REDIS_PORT: int = int(os.getenv("REDIS_PORT", "6379"))
    REDIS_DB: int = int(os.getenv("REDIS_DB", "0"))
    REDIS_PASSWORD: str = os.getenv("REDIS_PASSWORD", "")

    # JWT
    # JWT_SECRET must be set via environment variable in production.
    # The fallback default is a cryptographically secure 32-byte hex key (64 hex chars)
    # for local development ONLY. Production deployments MUST set JWT_SECRET explicitly.
    _JWT_DEFAULT: str = "7e478bc6c70a88b3bd732cac15e22b55524ed00cb61e9499ae2b5c0e12647b3d"
    _jwt_secret = os.getenv("JWT_SECRET")
    if _jwt_secret is None:
        if os.getenv("ENV", "development") == "production":
            raise RuntimeError(
                "JWT_SECRET must be set via environment variable in production. "
                "No hardcoded fallback is allowed."
            )
        _jwt_secret = _JWT_DEFAULT
    JWT_SECRET: str = _jwt_secret
    # Comma-separated list of previous JWT secrets for key rotation.
    # When rotating keys, add the OLD secret here so existing tokens remain valid.
    JWT_PREVIOUS_SECRETS: list[str] = [
        s.strip() for s in os.getenv("JWT_PREVIOUS_SECRETS", "").split(",") if s.strip()
    ]
    JWT_ALGORITHM: str = os.getenv("JWT_ALGORITHM", "HS256")
    JWT_ACCESS_TOKEN_EXPIRE_MINUTES: int = int(
        os.getenv("JWT_ACCESS_TOKEN_EXPIRE_MINUTES", "30")
    )
    JWT_REFRESH_TOKEN_EXPIRE_DAYS: int = int(
        os.getenv("JWT_REFRESH_TOKEN_EXPIRE_DAYS", "7")
    )

    # Service ports
    AUTH_SERVICE_PORT: int = int(os.getenv("AUTH_SERVICE_PORT", "8001"))
    USER_SERVICE_PORT: int = int(os.getenv("USER_SERVICE_PORT", "8002"))
    ORG_SERVICE_PORT: int = int(os.getenv("ORG_SERVICE_PORT", "8003"))
    GATEWAY_PORT: int = int(os.getenv("GATEWAY_PORT", "8000"))

    # Rate limiting
    RATE_LIMIT_REQUESTS: int = int(os.getenv("RATE_LIMIT_REQUESTS", "100"))
    RATE_LIMIT_WINDOW_SECONDS: int = int(os.getenv("RATE_LIMIT_WINDOW_SECONDS", "60"))


config = Config()
