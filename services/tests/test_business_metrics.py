"""Business accuracy: settled INR, mismatch counter, pre-initialized series, bounded dimensions."""

from __future__ import annotations

import os
import subprocess
import sys

from conftest import metric_sum
from prometheus_client import CollectorRegistry, generate_latest

from services.common.telemetry import (
    CORRIDORS,
    build_metrics,
    preinit_metrics,
    record_high_cardinality_metric,
    record_settlement,
    record_silent_mismatch,
)

PAY = {"user_id": "usr_00001", "amount_inr": 1000.0, "corridor": "upi_qr", "merchant_tier": "retail"}


def _volume_ok() -> float:
    return metric_sum("fintech_payment_volume_inr_total", status="ok")


def _settled() -> float:
    return metric_sum("fintech_payment_settled_inr_total")


def test_settled_equals_charged_in_normal_mode(gateway) -> None:
    before_volume, before_settled = _volume_ok(), _settled()
    for _ in range(3):
        assert gateway.post("/pay", json=PAY).status_code == 200
    assert _volume_ok() - before_volume == 3000.0
    assert _settled() - before_settled == 3000.0


def test_settled_is_lower_than_charged_in_silent_mismatch_mode(gateway) -> None:
    gateway.post("/admin/fault", json={"mode": "silent_mismatch"})
    before_volume, before_settled = _volume_ok(), _settled()
    before_mismatch = metric_sum("fintech_silent_settlement_mismatch_total", corridor="upi_qr")
    resp = gateway.post("/pay", json=PAY)
    assert resp.status_code == 200  # the whole point: HTTP 200 while the ledger settles less
    assert _volume_ok() - before_volume == 1000.0
    assert _settled() - before_settled == 100.0  # 10% of the charge
    assert metric_sum("fintech_silent_settlement_mismatch_total", corridor="upi_qr") - before_mismatch == 1.0


def test_failed_payment_is_not_counted_as_settled(gateway) -> None:
    gateway.post("/admin/fault", json={"mode": "gateway_503"})
    before = _settled()
    results = [gateway.post("/pay", json=PAY).status_code for _ in range(40)]
    assert 503 in results, "the fault should reject some payments"
    # Exactly the payments that returned 200 settled INR 1000 each; the 503s settled nothing.
    assert _settled() - before == 1000.0 * results.count(200)


def test_unknown_corridor_and_tier_are_bounded_to_na() -> None:
    registry = CollectorRegistry()
    m = build_metrics("optimized", registry=registry)
    record_high_cardinality_metric(
        metrics=m,
        service="payment-gateway",
        endpoint="/pay",
        status_code=200,
        user_id="u",
        tx_id="t",
        request_id="r",
        duration_s=0.01,
        amount_inr=10.0,
        merchant_tier="whatever-123",
        corridor="made-up-corridor",
    )
    record_settlement(
        service="payment-gateway", corridor="x1", merchant_tier="x2", settled_inr=10.0, metrics=m
    )
    record_silent_mismatch(service="payment-gateway", corridor="x3", metrics=m)
    text = generate_latest(registry).decode()
    for junk in ("whatever-123", "made-up-corridor", "x1", "x2", "x3"):
        assert junk not in text
    assert 'corridor="na"' in text


def test_preinit_creates_known_series_at_zero_for_optimized_only() -> None:
    reg_opt, reg_leg = CollectorRegistry(), CollectorRegistry()
    opt, leg = build_metrics("optimized", registry=reg_opt), build_metrics("legacy", registry=reg_leg)
    for m in (opt, leg):
        preinit_metrics(
            service="payment-gateway",
            endpoint="/pay",
            status_codes=(200, 503),
            corridors=CORRIDORS,
            mismatch=True,
            metrics=m,
        )
    text = generate_latest(reg_opt).decode()
    for corridor in CORRIDORS:
        assert f'fintech_silent_settlement_mismatch_total{{corridor="{corridor}",service="payment-gateway"}} 0.0' in text
    assert 'status_code="503"' in text
    assert "fintech_silent_settlement_mismatch_total{" not in generate_latest(reg_leg).decode()


def test_optimized_app_exposes_preinitialized_series_and_no_banned_labels() -> None:
    """Start the real apps under TELEMETRY_PROFILE=optimized in a clean process and read /metrics."""
    code = (
        "from fastapi.testclient import TestClient\n"
        "from services.payment_gateway.app import app\n"
        "import services.ledger_service.app, services.fraud_check.app\n"
        "print(TestClient(app).get('/metrics').text)\n"
    )
    env = {**os.environ, "TELEMETRY_PROFILE": "optimized", "DISABLE_OTLP_EXPORT": "true", "DISABLE_HEARTBEAT": "true"}
    out = subprocess.run([sys.executable, "-c", code], env=env, capture_output=True, text=True, check=True).stdout
    for label in ("user_id=", "tx_id=", "request_id=", "instance_ip="):
        assert label not in out
    for corridor in CORRIDORS:
        assert f'fintech_silent_settlement_mismatch_total{{corridor="{corridor}",service="payment-gateway"}} 0.0' in out
    assert 'fintech_http_requests_total{corridor="upi_qr",endpoint="/pay",merchant_tier="retail",service="payment-gateway",status_class="5xx",status_code="503"} 0.0' in out
    assert 'service="fraud-check"' in out and 'status_code="504"' in out
    assert 'fintech_payment_settled_inr_total{corridor="upi_qr",merchant_tier="retail",service="payment-gateway"} 0.0' in out
    series = [line for line in out.splitlines() if line.startswith("fintech_http_requests_total{")]
    assert len(series) < 100, "request series must stay bounded"
