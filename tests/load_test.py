"""Locust load test for KEYRA V3 — simulates 50 staff + 100 portal users."""
from __future__ import annotations

import random
import json
import uuid
from locust import HttpUser, task, between, events
from locust.exception import RescheduleTask

BASE_URL = "http://127.0.0.1:8031"

# Staff credentials (seeded demo accounts)
STAFF_ACCOUNTS = [
    ("aliff.firdaus@glenmarieproperties.com", "Admin@12345", "super_admin"),
    ("pmo@glenmarieproperties.com", "PAC#2026", "pmo_manager"),
    ("leasing@glenmarieproperties.com", "PAC#2026", "leasing_officer"),
    ("maint@glenmarieproperties.com", "PAC#2026", "maintenance_tech"),
    ("finance@glenmarieproperties.com", "PAC#2026", "finance_officer"),
    ("desk@glenmarieproperties.com", "PAC#2026", "front_desk"),
]

# Unit codes for portal testing (must exist in DB)
PORTAL_UNIT_CODES = ["A-12-08", "B-05-03", "C-10-01", "D-01-01", "E-07-02"]


class StaffUser(HttpUser):
    """Authenticated staff user performing typical dashboard/copilot/property/lease actions."""
    wait_time = between(2, 8)
    host = BASE_URL

    def on_start(self):
        email, password, role = random.choice(STAFF_ACCOUNTS)
        self.email = email
        self.role = role
        self.csrf_token = None
        self.session_cookie = None
        self._login(password)

    def _login(self, password: str):
        resp = self.client.post(
            "/api/auth/login",
            json={"email": self.email, "password": password},
            name="/api/auth/login",
        )
        if resp.status_code != 200:
            raise RescheduleTask()
        # Extract CSRF token from cookie
        for cookie in resp.cookies:
            if cookie.name == "keyra_v3_csrf":
                self.csrf_token = cookie.value
                break
        self.session_cookie = resp.cookies.get("keyra_v3_session")

    def _headers(self) -> dict:
        h = {"Content-Type": "application/json"}
        if self.csrf_token:
            h["X-CSRF-Token"] = self.csrf_token
        return h

    @task(5)
    def dashboard(self):
        self.client.get("/api/dashboard/summary", headers=self._headers(), name="/api/dashboard/summary")

    @task(3)
    def properties_list(self):
        self.client.get("/api/properties", headers=self._headers(), name="/api/properties")

    @task(3)
    def units_list(self):
        self.client.get("/api/units", headers=self._headers(), name="/api/units")

    @task(2)
    def leases_list(self):
        self.client.get("/api/leases", headers=self._headers(), name="/api/leases")

    @task(2)
    def work_orders_list(self):
        self.client.get("/api/work-orders", headers=self._headers(), name="/api/work-orders")

    @task(2)
    def finance_invoices(self):
        self.client.get("/api/finance/invoices", headers=self._headers(), name="/api/finance/invoices")

    @task(1)
    def copilot_query(self):
        payload = {
            "prompt": f"Show me arrears for {random.choice(['this month', 'last month', 'Q4'])}",
            "model": "qwen3:8b",
            "mode": "grounded_rag",
        }
        self.client.post("/api/copilot/chat", json=payload, headers=self._headers(), name="/api/copilot/chat")

    @task(1)
    def analytics_bi(self):
        self.client.get("/api/analytics/bi-dataset", headers=self._headers(), name="/api/analytics/bi-dataset")

    @task(1)
    def war_room(self):
        self.client.get("/api/war-room/diagnostics", headers=self._headers(), name="/api/war-room/diagnostics")


class PortalUser(HttpUser):
    """Unauthenticated tenant/visitor submitting defect reports and pre-registrations."""
    wait_time = between(5, 15)
    host = BASE_URL

    def on_start(self):
        self.unit_code = random.choice(PORTAL_UNIT_CODES)

    @task(4)
    def view_portal(self):
        self.client.get(f"/portal/{self.unit_code}", name="/portal/:unitCode")

    @task(3)
    def submit_defect(self):
        payload = {
            "unit_code": self.unit_code,
            "title": f"Defect {uuid.uuid4().hex[:8]}",
            "description": "Test defect from load test",
            "category": random.choice(["plumbing", "electrical", "hvac", "carpentry", "general"]),
            "priority": random.choice(["low", "medium", "high"]),
        }
        self.client.post(
            "/api/public/report-defect",
            json=payload,
            name="/api/public/report-defect",
        )

    @task(2)
    def pre_register_visitor(self):
        payload = {
            "unit_code": self.unit_code,
            "visitor_name": f"Visitor {uuid.uuid4().hex[:6]}",
            "visitor_ic": f"{random.randint(100000, 999999)}-{random.randint(10, 99)}-{random.randint(1000, 9999)}",
            "vehicle_plate": f"ABC{random.randint(1000, 9999)}",
            "purpose": "Delivery",
            "expected_arrival": "2026-12-12T14:00:00",
        }
        self.client.post(
            "/api/public/visitor-prereg",
            json=payload,
            name="/api/public/visitor-prereg",
        )

    @task(1)
    def submit_feedback(self):
        # No feedback endpoint; skip
        pass


@events.test_start.add_listener
def on_test_start(environment, **kwargs):
    print(f"Load test starting against {BASE_URL}")
    print(f"   Staff users: ~50 | Portal users: ~100")


@events.test_stop.add_listener
def on_test_stop(environment, **kwargs):
    stats = environment.stats.total
    print(f"Load test finished")
    print(f"   Total requests: {stats.num_requests}")
    print(f"   Failures: {stats.num_failures} ({stats.fail_ratio:.2%})")
    print(f"   Median response time: {stats.median_response_time:.0f}ms")
    print(f"   95th percentile: {stats.get_response_time_percentile(0.95):.0f}ms")
    print(f"   Max response time: {stats.max_response_time:.0f}ms")