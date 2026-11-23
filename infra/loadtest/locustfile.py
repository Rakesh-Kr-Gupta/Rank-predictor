"""Load test for the PraveshIQ API.

    locust -f infra/loadtest/locustfile.py --host http://localhost:8000 --headless -u 200 -r 40 -t 2m --csv out
Run against an isolated E2E/staging database (load_e2e_fixtures.py). Each simulated user sends its own
X-Forwarded-For address (as nginx would for distinct clients; the API trusts it only from TRUSTED_PROXIES), so
per-client rate limits behave as in production. Expect some 429s on the 30/minute rank/eligibility limits —
those are counted separately as "rate_limited", not as failures.
"""
import random

from locust import HttpUser, between, events, task

SLUGS = [f"test-medical-college-{i}" for i in range(8)]


def fake_ip() -> str:
    return f"198.18.{random.randint(0, 255)}.{random.randint(1, 254)}"  # RFC 2544 benchmarking range


class Base(HttpUser):
    abstract = True

    def on_start(self):
        self.client.headers["X-Forwarded-For"] = fake_ip()

    def post_limited(self, path, json, name):
        with self.client.post(path, json=json, name=name, catch_response=True) as r:
            if r.status_code == 429:
                r.success()
                events.request.fire(request_type="LIMIT", name=f"{name} (429 rate_limited)", response_time=r.elapsed.total_seconds() * 1000,
                                    response_length=0, exception=None, context={})


class Visitor(Base):
    """Anonymous public traffic (result-day browsing)."""
    weight = 4
    wait_time = between(0.5, 2)

    @task(4)
    def search(self):
        self.client.get("/api/v1/public/colleges", params={"page_size": 24, "state": random.choice(["", "MH", "KA"]), "sort": "name"}, name="/public/colleges")

    @task(3)
    def detail(self):
        self.client.get(f"/api/v1/public/colleges/{random.choice(SLUGS)}", name="/public/colleges/:slug")

    @task(2)
    def cutoffs(self):
        self.client.get("/api/v1/public/cutoffs", params={"page_size": 20, "sort": "closing_rank", "category": random.choice(["", "GEN", "OBC"])}, name="/public/cutoffs")

    @task(2)
    def rank(self):
        self.post_limited("/api/v1/public/rank/predict", json={"marks": random.randint(300, 700)}, name="/public/rank/predict")

    @task(1)
    def analyse(self):
        self.post_limited("/api/v1/public/eligibility/analyse", json={"rank": random.randint(1000, 30000), "domicile_state": "MH"}, name="/public/eligibility/analyse")

    @task(1)
    def reference(self):
        self.client.get("/api/v1/public/reference", name="/public/reference")


class Student(Base):
    """Signed-in students checking their dashboard and notifications."""
    weight = 1
    wait_time = between(1, 3)

    def on_start(self):
        super().on_start()
        r = self.client.post("/api/v1/auth/login", json={"identifier": "student@e2e.example.com", "password": "E2e-Passw0rd!"}, name="/auth/login")
        self.client.headers["Authorization"] = f"Bearer {r.json()['access_token']}"

    @task(3)
    def dashboard(self):
        self.client.get("/api/v1/me/dashboard", name="/me/dashboard")

    @task(2)
    def notifications(self):
        self.client.get("/api/v1/me/notifications", params={"unread": "true", "page_size": 1}, name="/me/notifications")

    @task(1)
    def profile(self):
        self.client.get("/api/v1/me/profile", name="/me/profile")
