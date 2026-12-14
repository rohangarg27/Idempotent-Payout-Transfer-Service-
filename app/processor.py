import random


class ProcessorError(Exception):
    pass


class SimulatedProcessor:
    """Simulated downstream payment rail with configurable failure injection."""

    def __init__(self, fail_rate: float = 0.0, rng: random.Random | None = None):
        self.fail_rate = fail_rate
        self.rng = rng or random.Random()
        self.calls: list[tuple[str, str]] = []

    def _maybe_fail(self, op: str, payout_id: str):
        self.calls.append((op, payout_id))
        if self.fail_rate > 0 and self.rng.random() < self.fail_rate:
            raise ProcessorError(f"{op} failed for {payout_id}")

    def authorize(self, payout_id: str, amount_minor: int, currency: str) -> None:
        self._maybe_fail("authorize", payout_id)

    def settle(self, payout_id: str) -> None:
        self._maybe_fail("settle", payout_id)

    def refund(self, payout_id: str) -> None:
        self.calls.append(("refund", payout_id))
