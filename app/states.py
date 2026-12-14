from enum import Enum


class PayoutState(str, Enum):
    PENDING = "PENDING"
    AUTHORIZED = "AUTHORIZED"
    SETTLED = "SETTLED"
    FAILED = "FAILED"
    ROLLED_BACK = "ROLLED_BACK"


LEGAL_TRANSITIONS = {
    PayoutState.PENDING: {PayoutState.AUTHORIZED, PayoutState.FAILED},
    PayoutState.AUTHORIZED: {PayoutState.SETTLED, PayoutState.FAILED, PayoutState.ROLLED_BACK},
    PayoutState.SETTLED: {PayoutState.ROLLED_BACK},
    PayoutState.FAILED: {PayoutState.ROLLED_BACK},
    PayoutState.ROLLED_BACK: set(),
}


class IllegalTransition(Exception):
    def __init__(self, src: PayoutState, dst: PayoutState):
        super().__init__(f"illegal transition {src.value} -> {dst.value}")
        self.src, self.dst = src, dst


def can_transition(src: PayoutState, dst: PayoutState) -> bool:
    return dst in LEGAL_TRANSITIONS[src]


def check_transition(src: PayoutState, dst: PayoutState) -> None:
    if not can_transition(src, dst):
        raise IllegalTransition(src, dst)
