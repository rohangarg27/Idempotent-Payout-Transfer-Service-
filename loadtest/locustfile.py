import random
import uuid

from locust import HttpUser, between, task


class PayoutUser(HttpUser):
    wait_time = between(0.01, 0.1)

    def on_start(self):
        self.keys: list[str] = []

    @task(5)
    def create(self):
        key = str(uuid.uuid4())
        self.keys.append(key)
        self.client.post("/payouts", headers={"Idempotency-Key": key},
                         json={"recipient": "acct_load", "amount_minor": random.randint(100, 100000), "currency": "USD"},
                         name="/payouts")

    @task(2)
    def replay(self):
        if self.keys:
            key = random.choice(self.keys)
            self.client.post("/payouts", headers={"Idempotency-Key": key},
                             json={"recipient": "acct_load", "amount_minor": 100, "currency": "USD"},
                             name="/payouts [replay]")
