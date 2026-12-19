"""TELEMETRY_PROFILE: legacy keeps the original traps, optimized has bounded metric labels."""

from __future__ import annotations

import pytest
from prometheus_client import CollectorRegistry, generate_latest

from services.common.telemetry import build_metrics, record_high_cardinality_metric, resolve_profile

BANNED = ("user_id", "tx_id", "request_id", "instance_ip")


def _record(metrics, **overrides):
    args = dict(
        service="payment-gateway",
        endpoint="/pay",
        status_code=200,
        user_id="usr_00042",
        tx_id="tx_abc123",
        request_id="req_xyz789",
        duration_s=0.05,
        amount_inr=1250.0,
        merchant_tier="retail",
        corridor="upi_qr",
    )
    args.update(overrides)
    record_high_cardinality_metric(metrics=metrics, **args)


def _exposition(metrics_registry: CollectorRegistry) -> str:
    return generate_latest(metrics_registry).decode()


def test_resolve_profile_defaults_and_rejects_typos() -> None:
    assert resolve_profile(None) == "optimized"
    assert resolve_profile("") == "optimized"
    assert resolve_profile(" Legacy ") == "legacy"
    with pytest.raises(ValueError):
        resolve_profile("legcay")


def test_legacy_profile_keeps_the_original_high_cardinality_labels() -> None:
    registry = CollectorRegistry()
    metrics = build_metrics("legacy", registry=registry)
    _record(metrics)
    text = _exposition(registry)
    for label in BANNED:
        assert f'{label}="' in text, f"legacy must still carry {label}"
    assert 'user_id="usr_00042"' in text


def test_optimized_profile_has_no_banned_labels_and_has_bounded_dimensions() -> None:
    registry = CollectorRegistry()
    metrics = build_metrics("optimized", registry=registry)
    _record(metrics)
    text = _exposition(registry)
    for label in BANNED:
        assert f"{label}=" not in text, f"optimized must not expose {label}"
    for value in ("usr_00042", "tx_abc123", "req_xyz789"):
        assert value not in text, f"identifier {value} leaked into a metric"
    assert 'corridor="upi_qr"' in text
    assert 'merchant_tier="retail"' in text
    assert 'status_class="2xx"' in text


def test_optimized_series_count_does_not_grow_with_identifiers() -> None:
    registry = CollectorRegistry()
    metrics = build_metrics("optimized", registry=registry)
    for i in range(200):
        _record(metrics, user_id=f"usr_{i:05d}", tx_id=f"tx_{i}", request_id=f"req_{i}")
    series = [
        line
        for line in _exposition(registry).splitlines()
        if line.startswith("fintech_http_requests_total{")
    ]
    assert len(series) == 1
    assert series[0].endswith(" 200.0")


def test_status_class_and_unknown_dimensions_default_to_na() -> None:
    registry = CollectorRegistry()
    metrics = build_metrics("optimized", registry=registry)
    _record(metrics, status_code=503, corridor="na", merchant_tier="na", amount_inr=0.0)
    text = _exposition(registry)
    assert 'status_class="5xx"' in text
    assert 'corridor="na"' in text
