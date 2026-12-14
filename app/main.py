import time
from datetime import datetime

from fastapi import Depends, FastAPI, Header, HTTPException, Request, Response
from fastapi.responses import JSONResponse
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from pydantic import BaseModel, Field

from app.config import settings
from app.db import SessionLocal, init_db
from app.idempotency import make_store
from app.metrics import IDEMPOTENT_REPLAYS, REQUEST_SECONDS
from app.processor import SimulatedProcessor
from app.service import InProgress, NotFound, PayoutService
from app.states import IllegalTransition


class PayoutIn(BaseModel):
    recipient: str = Field(min_length=1, max_length=255)
    amount_minor: int = Field(gt=0)
    currency: str = Field(min_length=3, max_length=3, pattern="^[A-Za-z]{3}$")


class PayoutOut(BaseModel):
    id: str
    idempotency_key: str
    recipient: str
    amount_minor: int
    currency: str
    state: str
    attempts: int
    failure_reason: str | None
    created_at: datetime | None
    updated_at: datetime | None

    model_config = {"from_attributes": True}


def create_app(service: PayoutService | None = None, session_factory=None) -> FastAPI:
    session_factory = session_factory or SessionLocal
    if service is None:
        init_db()
        service = PayoutService(
            store=make_store(settings.redis_url),
            processor=SimulatedProcessor(settings.processor_fail_rate),
            max_retries=settings.max_retries,
            backoff_base=settings.backoff_base_seconds,
            ttl=settings.idempotency_ttl_seconds,
        )
    app = FastAPI(title="Idempotent Payout & Transfer Service", version="1.0.0")
    app.state.service = service

    def get_db():
        db = session_factory()
        try:
            yield db
        finally:
            db.close()

    @app.middleware("http")
    async def timing(request: Request, call_next):
        start = time.perf_counter()
        resp = await call_next(request)
        route = request.scope.get("route")
        path = getattr(route, "path", request.url.path)
        REQUEST_SECONDS.labels(request.method, path).observe(time.perf_counter() - start)
        return resp

    @app.post("/payouts", response_model=PayoutOut, status_code=201)
    def create_payout(body: PayoutIn, response: Response,
                      idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
                      db=Depends(get_db)):
        if not idempotency_key or len(idempotency_key) > 255:
            raise HTTPException(400, "Idempotency-Key header is required (max 255 chars)")
        try:
            p, created = service.create(db, idempotency_key, body.recipient, body.amount_minor, body.currency)
        except InProgress:
            raise HTTPException(409, "A request with this Idempotency-Key is still in progress")
        if not created:
            IDEMPOTENT_REPLAYS.inc()
            response.status_code = 200
        return p

    @app.get("/payouts/{payout_id}", response_model=PayoutOut)
    def get_payout(payout_id: str, db=Depends(get_db)):
        try:
            return service.get(db, payout_id)
        except NotFound:
            raise HTTPException(404, "payout not found")

    @app.post("/payouts/{payout_id}/refund", response_model=PayoutOut)
    def refund_payout(payout_id: str, db=Depends(get_db)):
        try:
            return service.refund(db, payout_id)
        except NotFound:
            raise HTTPException(404, "payout not found")
        except IllegalTransition as e:
            return JSONResponse(status_code=409, content={"detail": str(e)})

    @app.get("/metrics")
    def metrics():
        return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)

    @app.get("/healthz")
    def healthz():
        return {"status": "ok"}

    return app


app = create_app()
