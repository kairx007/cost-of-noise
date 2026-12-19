"""Source-side cleanup: probe spans, slow-settlement WARN, correlation headers, seeded journal."""

from __future__ import annotations

import json
import logging
import os
import subprocess
import sys

from services.traffic_gen import runner

PAY = {"user_id": "usr_00001", "amount_inr": 700.0, "corridor": "imps", "merchant_tier": "smb"}


def test_tx_and_trace_ids_are_returned_on_success_and_on_error(gateway) -> None:
    ok = gateway.post("/pay", json=PAY)
    assert ok.status_code == 200
    assert ok.headers["x-tx-id"] == ok.json()["tx_id"]
    assert len(ok.headers["x-trace-id"]) == 32

    gateway.post("/admin/fault", json={"mode": "gateway_503"})
    failures = [r for r in (gateway.post("/pay", json=PAY) for _ in range(30)) if r.status_code == 503]
    assert failures, "gateway_503 should reject some payments"
    for r in failures:
        assert r.headers["x-tx-id"].startswith("tx_")  # error bodies have no tx_id; the header is the link
        assert len(r.headers["x-trace-id"]) == 32


def test_slow_settlement_logs_a_warning(gateway) -> None:
    records: list[logging.LogRecord] = []

    class _Capture(logging.Handler):
        def emit(self, record: logging.LogRecord) -> None:
            records.append(record)

    logger = logging.getLogger("payment-gateway")  # propagate=False, so attach directly
    handler = _Capture(level=logging.WARNING)
    logger.addHandler(handler)
    try:
        gateway.post("/admin/fault", json={"mode": "slow_settlement"})
        assert gateway.post("/pay", json=PAY).status_code == 200
    finally:
        logger.removeHandler(handler)
    slow = [r for r in records if "settlement_slow" in r.getMessage()]
    assert slow and slow[0].levelno == logging.WARNING
    assert "delay_s=" in slow[0].getMessage() and "tx_id=tx_" in slow[0].getMessage()


def test_payment_span_carries_merchant_tier(gateway) -> None:
    from opentelemetry import trace
    from opentelemetry.sdk.trace.export import SimpleSpanProcessor
    from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

    exporter = InMemorySpanExporter()
    trace.get_tracer_provider().add_span_processor(SimpleSpanProcessor(exporter))
    assert gateway.post("/pay", json=PAY).status_code == 200
    spans = [s for s in exporter.get_finished_spans() if s.name == "payment.authorize"]
    assert spans and spans[0].attributes["fintech.merchant_tier"] == "smb"
    assert spans[0].attributes["fintech.corridor"] == "imps"


_SPAN_SCRIPT = """
import json
from fastapi.testclient import TestClient
from opentelemetry import trace
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from services.payment_gateway.app import app
exporter = InMemorySpanExporter()
trace.get_tracer_provider().add_span_processor(SimpleSpanProcessor(exporter))
client = TestClient(app)
client.get("/health")
client.get("/metrics")
print(json.dumps(sorted({s.name for s in exporter.get_finished_spans()})))
"""


def _span_names(profile: str) -> list[str]:
    env = {**os.environ, "TELEMETRY_PROFILE": profile, "DISABLE_OTLP_EXPORT": "true", "DISABLE_HEARTBEAT": "true"}
    out = subprocess.run([sys.executable, "-c", _SPAN_SCRIPT], env=env, capture_output=True, text=True, check=True)
    return json.loads(out.stdout.strip().splitlines()[-1])


def test_optimized_emits_no_spans_for_probes_and_scrapes_but_legacy_does() -> None:
    assert _span_names("optimized") == []
    legacy = _span_names("legacy")
    assert any(name.startswith("GET /health") for name in legacy)
    assert any(name.startswith("GET /metrics") for name in legacy)


class _Resp:
    def __init__(self, status_code=200, headers=None, body=None) -> None:
        self.status_code, self.headers, self._body = status_code, headers or {}, body or {}

    def json(self):
        return self._body


class _FakeClient:
    def __init__(self, mode: str = "normal") -> None:
        self.mode, self.payloads = mode, []

    def get(self, url, timeout=None):
        return _Resp(200, body={"status": "ok", "mode": self.mode})

    def post(self, url, json=None, timeout=None):
        self.payloads.append(json)
        n = len(self.payloads)
        return _Resp(503, {"x-tx-id": f"tx_{n}", "x-trace-id": f"{n:032x}"})


def _payloads(seed: int, ticks: int = 8) -> list[dict]:
    import random

    random.seed(seed)
    client = _FakeClient()
    for _ in range(ticks):
        runner.run_tick(client)
    return client.payloads


def test_same_seed_gives_same_traffic_and_a_different_seed_does_not(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(runner, "JOURNAL_PATH", str(tmp_path / "j.jsonl"))
    assert _payloads(7) == _payloads(7)
    assert _payloads(7) != _payloads(8)


def test_empty_seed_means_unset(monkeypatch) -> None:
    monkeypatch.setenv("TRAFFIC_SEED", "")
    assert runner.seed_from_env() is None
    monkeypatch.setenv("TRAFFIC_SEED", " 42 ")
    assert runner.seed_from_env() == 42


def test_journal_has_one_line_per_payment_with_ids_status_and_fault_mode(tmp_path, monkeypatch) -> None:
    journal = tmp_path / "j.jsonl"
    monkeypatch.setattr(runner, "JOURNAL_PATH", str(journal))
    client = _FakeClient(mode="silent_mismatch")
    for _ in range(3):
        runner.run_tick(client)
    lines = [json.loads(line) for line in journal.read_text().splitlines()]
    assert len(lines) == 3
    first = lines[0]
    assert first["tx_id"] == "tx_1" and len(first["trace_id"]) == 32
    assert first["fault_mode"] == "silent_mismatch" and first["http_status"] == 503
    for key in ("ts", "user_id", "amount_inr", "corridor", "merchant_tier", "duration_s"):
        assert key in first


def test_journal_write_failure_does_not_stop_traffic(monkeypatch) -> None:
    monkeypatch.setattr(runner, "JOURNAL_PATH", "/nonexistent-dir/j.jsonl")
    runner.run_tick(_FakeClient())  # must not raise
