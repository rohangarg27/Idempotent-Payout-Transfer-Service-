import time
from typing import Callable

from sqlalchemy.orm import Session

from app.db import Payout
from app.metrics import PAYOUT_RETRIES, PAYOUTS_TOTAL
from app.processor import ProcessorError
from app.states import PayoutState, check_transition


class InProgress(Exception):
    """A duplicate arrived while the original request is still running."""


class NotFound(Exception):
    pass


class PayoutService:
    def __init__(self, store, processor, max_retries=3, backoff_base=0.05, ttl=86400,
                 sleep: Callable[[float], None] = time.sleep):
        self.store, self.processor = store, processor
        self.max_retries, self.backoff_base, self.ttl = max_retries, backoff_base, ttl
        self.sleep = sleep

    def _transition(self, db: Session, p: Payout, dst: PayoutState, reason: str | None = None):
        check_transition(PayoutState(p.state), dst)
        p.state = dst.value
        if reason:
            p.failure_reason = reason
        db.commit()
        PAYOUTS_TOTAL.labels(state=dst.value).inc()

    def _with_retry(self, step: str, p: Payout, fn):
        last = None
        for attempt in range(self.max_retries):
            p.attempts += 1
            try:
                fn()
                return
            except ProcessorError as e:
                last = e
                if attempt < self.max_retries - 1:
                    PAYOUT_RETRIES.labels(step=step).inc()
                    self.sleep(self.backoff_base * (2 ** attempt))
        raise last  # type: ignore[misc]

    def create(self, db: Session, key: str, recipient: str, amount_minor: int, currency: str):
        """Returns (payout, created)."""
        if not self.store.claim(key, self.ttl):
            existing = self.store.get(key)
            if existing is None or existing == "__pending__":
                # fall back to DB in case store was written but not yet updated
                p = db.query(Payout).filter_by(idempotency_key=key).first()
                if p is None:
                    raise InProgress(key)
                return p, False
            p = db.get(Payout, existing)
            if p is None:
                raise InProgress(key)
            return p, False

        try:
            p = Payout(idempotency_key=key, recipient=recipient, amount_minor=amount_minor,
                       currency=currency.upper(), state=PayoutState.PENDING.value, attempts=0)
            db.add(p)
            db.commit()
            PAYOUTS_TOTAL.labels(state="PENDING").inc()
        except Exception:
            db.rollback()
            self.store.release(key)
            raise
        self.store.set(key, p.id, self.ttl)

        try:
            self._with_retry("authorize", p, lambda: self.processor.authorize(p.id, amount_minor, p.currency))
            self._transition(db, p, PayoutState.AUTHORIZED)
            self._with_retry("settle", p, lambda: self.processor.settle(p.id))
            self._transition(db, p, PayoutState.SETTLED)
        except ProcessorError as e:
            self._transition(db, p, PayoutState.FAILED, reason=str(e)[:255])
            # compensating rollback: release any authorization, keep audit trail
            self.processor.refund(p.id)
            self._transition(db, p, PayoutState.ROLLED_BACK)
        return p, True

    def get(self, db: Session, payout_id: str) -> Payout:
        p = db.get(Payout, payout_id)
        if p is None:
            raise NotFound(payout_id)
        return p

    def refund(self, db: Session, payout_id: str) -> Payout:
        p = self.get(db, payout_id)
        check_transition(PayoutState(p.state), PayoutState.ROLLED_BACK)
        self.processor.refund(p.id)
        self._transition(db, p, PayoutState.ROLLED_BACK)
        return p
