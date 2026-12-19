"""Pytest session defaults.

The pre-existing tests assert the original (legacy) over-labelled metrics, so the whole session
runs under TELEMETRY_PROFILE=legacy. Tests that need the optimized profile either build their own
metric set with ``build_metrics("optimized", registry=CollectorRegistry())`` or run the app in a
subprocess with an explicit environment, so the two profiles never share a registry.
"""

from __future__ import annotations

import os

os.environ["TELEMETRY_PROFILE"] = "legacy"
os.environ.setdefault("DISABLE_OTLP_EXPORT", "true")
os.environ.setdefault("DISABLE_HEARTBEAT", "true")


import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from prometheus_client import REGISTRY  # noqa: E402


def metric_sum(name: str, **label_filter: str) -> float:
    """Sum of a counter's samples in the default registry, optionally filtered by label values."""
    total = 0.0
    for family in REGISTRY.collect():
        for sample in family.samples:
            if sample.name == name and all(sample.labels.get(k) == v for k, v in label_filter.items()):
                total += sample.value
    return total


class _InProcessAsyncClient:
    """Routes payment-gateway httpx calls in-process to fraud-check and ledger-service."""

    def __init__(self, *args, **kwargs) -> None:
        from services.fraud_check.app import app as fraud_app
        from services.ledger_service.app import app as ledger_app

        self._fraud = TestClient(fraud_app)
        self._ledger = TestClient(ledger_app)

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return False

    async def post(self, url: str, json: dict, **kwargs):
        if "/fraud/score" in url:
            return self._fraud.post("/fraud/score", json=json)
        if "/ledger/record" in url:
            return self._ledger.post("/ledger/record", json=json)
        raise AssertionError(f"Unexpected URL: {url}")


@pytest.fixture
def gateway(monkeypatch):
    """The payment gateway TestClient with fraud-check and ledger wired in-process."""
    from services.payment_gateway import app as pg_module

    monkeypatch.setattr(pg_module.httpx, "AsyncClient", _InProcessAsyncClient)
    client = TestClient(pg_module.app)
    client.post("/admin/fault", json={"mode": "normal"})
    yield client
    client.post("/admin/fault", json={"mode": "normal"})
