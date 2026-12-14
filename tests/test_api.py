from concurrent.futures import ThreadPoolExecutor

from tests.conftest import BODY, build


def post(c, key, body=BODY):
    return c.post("/payouts", json=body, headers={"Idempotency-Key": key})


def test_healthz(client):
    assert client.get("/healthz").json() == {"status": "ok"}


def test_happy_path(client):
    r = post(client, "k1")
    assert r.status_code == 201
    assert r.json()["state"] == "SETTLED"
    assert client.get(f"/payouts/{r.json()['id']}").json()["state"] == "SETTLED"


def test_duplicate_returns_original():
    c, _, proc, Session = build()
    a, b = post(c, "dup"), post(c, "dup")
    assert a.status_code == 201 and b.status_code == 200
    assert a.json()["id"] == b.json()["id"]
    assert sum(1 for op, _ in proc.calls if op == "authorize") == 1


def test_replay_burst_creates_one():
    c, _, _, Session = build()
    post(c, "burst")
    with ThreadPoolExecutor(8) as ex:
        rs = list(ex.map(lambda _: post(c, "burst"), range(50)))
    assert {r.status_code for r in rs} == {200}
    assert len({r.json()["id"] for r in rs}) == 1
    from app.db import Payout
    with Session() as s:
        assert s.query(Payout).count() == 1


def test_missing_key(client):
    assert client.post("/payouts", json=BODY).status_code == 400


def test_validation(client):
    assert post(client, "v1", {**BODY, "amount_minor": 0}).status_code == 422
    assert post(client, "v2", {**BODY, "currency": "US"}).status_code == 422
    assert post(client, "v3", {"amount_minor": 1, "currency": "USD"}).status_code == 422


def test_not_found(client):
    assert client.get("/payouts/nope").status_code == 404
    assert client.post("/payouts/nope/refund").status_code == 404


def test_refund_and_double_refund(client):
    pid = post(client, "r1").json()["id"]
    r = client.post(f"/payouts/{pid}/refund")
    assert r.status_code == 200 and r.json()["state"] == "ROLLED_BACK"
    assert client.post(f"/payouts/{pid}/refund").status_code == 409


def test_failure_rolls_back(failing):
    c, _, proc, _ = failing
    r = post(c, "f1")
    assert r.status_code == 201
    j = r.json()
    assert j["state"] == "ROLLED_BACK"
    assert j["attempts"] == 3
    assert "authorize failed" in j["failure_reason"]
    assert ("refund", j["id"]) in proc.calls


def test_retry_then_success():
    c, svc, proc, _ = build()
    n = {"i": 0}
    from app.processor import ProcessorError
    orig = proc.authorize

    def flaky(*a):
        n["i"] += 1
        if n["i"] < 3:
            raise ProcessorError("boom")
        return orig(*a)
    proc.authorize = flaky
    j = post(c, "retry").json()
    assert j["state"] == "SETTLED" and j["attempts"] == 4


def test_in_progress_conflict():
    c, svc, _, _ = build()
    svc.store.claim("busy", 60)
    assert post(c, "busy").status_code == 409


def test_metrics(client):
    post(client, "m1"); post(client, "m1")
    text = client.get("/metrics").text
    assert "payouts_total" in text
    assert "idempotent_replays_total" in text
    assert "payout_request_seconds_bucket" in text
