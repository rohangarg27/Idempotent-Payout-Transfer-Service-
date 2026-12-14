from prometheus_client import Counter, Histogram

PAYOUTS_TOTAL = Counter("payouts_total", "Payouts reaching a state", ["state"])
PAYOUT_RETRIES = Counter("payout_retries_total", "Processor call retries", ["step"])
IDEMPOTENT_REPLAYS = Counter("idempotent_replays_total", "Duplicate requests served from the original payout")
REQUEST_SECONDS = Histogram("payout_request_seconds", "Request latency", ["method", "path"])
