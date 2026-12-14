# Idempotent Payout & Transfer Service

A payments-backend project: a payout API that is **safe to retry**, recovers from downstream failures with
**compensating rollback**, and is **observable** with Prometheus and Grafana.

![CI](https://github.com/rohangarg27/Idempotent-Payout-Transfer-Service-/actions/workflows/ci.yml/badge.svg)

## Features
- **3 core REST endpoints**: `POST /payouts`, `GET /payouts/{id}`, `POST /payouts/{id}/refund` (plus `/metrics` and `/healthz`)
- **Idempotency**: `Idempotency-Key` header claimed atomically in Redis (`SET NX`); a duplicate request returns the original payout and creates nothing
- **5-state payout state machine** with explicit legal transitions; illegal transitions are rejected
- **Compensating rollback**: a failure after retries moves `FAILED -> ROLLED_BACK`, so no payout is left half-done
- **Retries with exponential backoff** against a simulated processor with configurable failure injection
- **Observability**: Prometheus metrics (payouts by state, retries, idempotent replays, request latency) visualised in Grafana
- **Quality gates**: pytest suite (unit, integration, failure-injection), coverage threshold, GitHub Actions CI

## Architecture

```mermaid
flowchart LR
    C[Client] -->|POST /payouts<br/>Idempotency-Key| API[FastAPI service]

    subgraph Service
        API --> IDEM{Key already<br/>claimed?}
        IDEM -->|yes| REPLAY[Return original payout<br/>no new record]
        IDEM -->|no| SM[Payout state machine<br/>+ retry/backoff]
        SM --> PROC[Payment processor<br/>simulated, failure-injectable]
    end

    IDEM <-->|SET NX| REDIS[(Redis<br/>idempotency keys)]
    SM <-->|read/write state| DB[(MySQL<br/>payouts)]
    REPLAY --> DB

    API -->|/metrics| PROM[Prometheus]
    PROM --> GRAF[Grafana dashboards]
```

| Component | Role |
|---|---|
| **FastAPI** | HTTP layer, validation, routing |
| **Redis** | Atomic idempotency-key claim (`SET NX` with TTL) |
| **MySQL** | Durable payout records and state (SQLite in tests) |
| **State machine** | Enforces legal transitions; drives authorize -> settle |
| **Processor (simulated)** | Downstream payment rail; failure rate is configurable for testing |
| **Prometheus + Grafana** | Metrics scraping and dashboards |

### Request flow

```mermaid
sequenceDiagram
    participant C as Client
    participant A as API
    participant R as Redis
    participant D as MySQL
    participant P as Processor

    C->>A: POST /payouts (Idempotency-Key: k1)
    A->>R: SET idem:k1 NX
    alt key is new
        R-->>A: claimed
        A->>D: insert payout (PENDING)
        A->>P: authorize (retry w/ backoff)
        P-->>A: ok
        A->>D: state = AUTHORIZED
        A->>P: settle (retry w/ backoff)
        P-->>A: ok
        A->>D: state = SETTLED
        A-->>C: 201 payout (SETTLED)
    else key already used (duplicate request)
        R-->>A: existing payout id
        A->>D: read payout
        A-->>C: 200 original payout (nothing new created)
    end
```

### Payout state machine

```mermaid
stateDiagram-v2
    [*] --> PENDING
    PENDING --> AUTHORIZED: authorize ok
    PENDING --> FAILED: retries exhausted
    AUTHORIZED --> SETTLED: settle ok
    AUTHORIZED --> FAILED: retries exhausted
    AUTHORIZED --> ROLLED_BACK: refund
    SETTLED --> ROLLED_BACK: refund
    FAILED --> ROLLED_BACK: compensating rollback
    ROLLED_BACK --> [*]
```

## Quick start

```bash
docker compose up --build        # API :8000, Prometheus :9090, Grafana :3000
```

```bash
# create a payout
curl -X POST localhost:8000/payouts \
  -H 'Idempotency-Key: demo-1' -H 'Content-Type: application/json' \
  -d '{"recipient":"acct_123","amount_minor":2500,"currency":"USD"}'

# run it again: same payout id comes back (HTTP 200), nothing new is created

# refund it
curl -X POST localhost:8000/payouts/<id>/refund
```

## API

| Method | Path | Description |
|---|---|---|
| POST | `/payouts` | Create a payout. Requires `Idempotency-Key`. `201` new, `200` replay |
| GET | `/payouts/{id}` | Fetch a payout and its current state |
| POST | `/payouts/{id}/refund` | Roll back a payout. `409` if the transition is illegal |
| GET | `/metrics` | Prometheus metrics |
| GET | `/healthz` | Liveness check |

Amounts are integers in minor units (cents/paise) to avoid floating-point error.

## Configuration

| Env var | Default | Purpose |
|---|---|---|
| `DATABASE_URL` | `sqlite:///./payouts.db` | SQLAlchemy URL (MySQL in Docker Compose) |
| `REDIS_URL` | _(empty)_ | Empty uses an in-memory store (dev/tests only) |
| `PROCESSOR_FAIL_RATE` | `0.0` | Probability a processor call fails (failure injection) |
| `MAX_RETRIES` | `3` | Attempts per processor step |
| `BACKOFF_BASE_SECONDS` | `0.05` | Exponential backoff base |
| `IDEMPOTENCY_TTL_SECONDS` | `86400` | How long a key is remembered |

## Testing

```bash
pip install -r requirements.txt
pytest --cov=app --cov-report=term-missing
```

The suite covers the happy path, duplicate and replay-burst requests, validation errors, processor failure with
rollback, refunds, double refunds, illegal state transitions and metrics exposure. CI runs it on every push and
fails below the coverage threshold.

## Load test and observability

```bash
locust -f loadtest/locustfile.py --host http://localhost:8000
```

In Grafana, add Prometheus (`http://prometheus:9090`) as a data source and graph:
`rate(payouts_total[1m])`, `payout_retries_total`, `idempotent_replays_total`,
`histogram_quantile(0.99, rate(payout_request_seconds_bucket[1m]))`.

### Results

| Metric | Result |
|---|---|
| Sustained throughput | _TODO_ req/s |
| p99 latency | _TODO_ ms |
| Duplicate payouts across replayed requests | _TODO_ |
| Tests / coverage | 21 tests, ~96% coverage |

## Project structure

```
app/
  main.py          FastAPI routes
  service.py       payout orchestration, retries, rollback
  states.py        state machine and legal transitions
  idempotency.py   Redis / in-memory key store
  processor.py     simulated processor with failure injection
  db.py            SQLAlchemy models
  metrics.py       Prometheus metrics
tests/             pytest suite
loadtest/          Locust scenarios
monitoring/        Prometheus config
.github/workflows/ CI
```

## Design notes
- A key is claimed **before** work starts, so concurrent duplicates cannot both create a payout; a duplicate that arrives while the first is still running gets `409`.
- The in-memory idempotency store exists for tests; use Redis for any multi-instance deployment.
- Rollback is a compensating transition rather than a delete, so the audit trail is preserved.

## How to run

**Option A — Docker (full stack):** install Docker Desktop, then from the project folder run `docker compose up --build`.
API: http://localhost:8000/docs · Prometheus: http://localhost:9090 · Grafana: http://localhost:3000 (admin/admin, Prometheus datasource preprovisioned).

**Option B — local Python (no Docker):**
```bash
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
uvicorn app.main:app --reload                       # uses SQLite + in-memory idempotency store
pytest
```

**Deploy:** the Dockerfile runs on any container host (Render, Railway, Fly.io, AWS ECS, Cloud Run).
Set `DATABASE_URL` (e.g. `mysql+pymysql://user:pass@host:3306/payouts`) and `REDIS_URL`; the app listens on `$PORT`.
