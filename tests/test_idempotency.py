from app.idempotency import InMemoryStore, make_store


def test_inmemory_claim_once():
    s = InMemoryStore()
    assert s.claim("a", 60) and not s.claim("a", 60)
    s.set("a", "pid", 60)
    assert s.get("a") == "pid"
    s.release("a")
    assert s.get("a") is None and s.claim("a", 60)


def test_ttl_expiry():
    s = InMemoryStore()
    s.claim("x", -1)
    assert s.claim("x", 60)


def test_make_store_default():
    assert isinstance(make_store(""), InMemoryStore)
