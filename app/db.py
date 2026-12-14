import uuid
from datetime import datetime, timezone

from sqlalchemy import BigInteger, Column, DateTime, Integer, String, create_engine
from sqlalchemy.orm import declarative_base, sessionmaker

from app.config import settings

Base = declarative_base()


def _now():
    return datetime.now(timezone.utc)


class Payout(Base):
    __tablename__ = "payouts"
    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    idempotency_key = Column(String(255), unique=True, nullable=False, index=True)
    recipient = Column(String(255), nullable=False)
    amount_minor = Column(BigInteger, nullable=False)
    currency = Column(String(3), nullable=False)
    state = Column(String(20), nullable=False)
    attempts = Column(Integer, nullable=False, default=0)
    failure_reason = Column(String(255), nullable=True)
    created_at = Column(DateTime(timezone=True), default=_now)
    updated_at = Column(DateTime(timezone=True), default=_now, onupdate=_now)


def make_engine(url: str):
    kwargs = {"pool_pre_ping": True}
    if url.startswith("sqlite"):
        kwargs["connect_args"] = {"check_same_thread": False}
    return create_engine(url, **kwargs)


engine = make_engine(settings.database_url)
SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)


def init_db(bind=None, attempts: int = 30, delay: float = 2.0):
    """Create tables, retrying while the database is still starting up."""
    import time

    from sqlalchemy.exc import OperationalError

    for attempt in range(1, attempts + 1):
        try:
            Base.metadata.create_all(bind=bind or engine)
            return
        except OperationalError:
            if attempt == attempts:
                raise
            time.sleep(delay)
