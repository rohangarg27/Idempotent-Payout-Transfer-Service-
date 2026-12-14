import os
import tempfile

os.environ.setdefault("DATABASE_URL", "sqlite:///./test_boot.db")

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker
from sqlalchemy import create_engine

from app.db import Base
from app.idempotency import InMemoryStore
from app.main import create_app
from app.processor import SimulatedProcessor
from app.service import PayoutService


def build(fail_rate=0.0, max_retries=3):
    path = os.path.join(tempfile.mkdtemp(), "t.db")
    engine = create_engine(f"sqlite:///{path}", connect_args={"check_same_thread": False, "timeout": 30})
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine, expire_on_commit=False)
    proc = SimulatedProcessor(fail_rate)
    svc = PayoutService(InMemoryStore(), proc, max_retries=max_retries, backoff_base=0, sleep=lambda s: None)
    return TestClient(create_app(svc, Session)), svc, proc, Session


@pytest.fixture
def client():
    return build()[0]


@pytest.fixture
def failing():
    return build(fail_rate=1.0)


BODY = {"recipient": "acct_123", "amount_minor": 2500, "currency": "USD"}
