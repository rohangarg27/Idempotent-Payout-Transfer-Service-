import pytest

from app.states import IllegalTransition, PayoutState as S, can_transition, check_transition


def test_legal():
    assert can_transition(S.PENDING, S.AUTHORIZED)
    assert can_transition(S.AUTHORIZED, S.SETTLED)
    assert can_transition(S.SETTLED, S.ROLLED_BACK)
    assert can_transition(S.FAILED, S.ROLLED_BACK)


@pytest.mark.parametrize("src,dst", [(S.PENDING, S.SETTLED), (S.SETTLED, S.PENDING),
                                     (S.ROLLED_BACK, S.SETTLED), (S.ROLLED_BACK, S.ROLLED_BACK),
                                     (S.SETTLED, S.FAILED)])
def test_illegal(src, dst):
    with pytest.raises(IllegalTransition):
        check_transition(src, dst)
