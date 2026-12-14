import os
from dataclasses import dataclass


@dataclass
class Settings:
    database_url: str = os.getenv("DATABASE_URL", "sqlite:///./payouts.db")
    redis_url: str = os.getenv("REDIS_URL", "")
    processor_fail_rate: float = float(os.getenv("PROCESSOR_FAIL_RATE", "0.0"))
    max_retries: int = int(os.getenv("MAX_RETRIES", "3"))
    backoff_base_seconds: float = float(os.getenv("BACKOFF_BASE_SECONDS", "0.05"))
    idempotency_ttl_seconds: int = int(os.getenv("IDEMPOTENCY_TTL_SECONDS", "86400"))


settings = Settings()
