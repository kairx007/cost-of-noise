"""Shared telemetry helpers with intentional Track 2 over-instrumentation traps."""

from __future__ import annotations

import logging
import os
import socket
import threading
import time
from dataclasses import dataclass
from typing import Any

from fastapi import FastAPI, Response
from opentelemetry import trace
from opentelemetry._logs import set_logger_provider
from opentelemetry.exporter.otlp.proto.grpc._log_exporter import OTLPLogExporter
from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import OTLPSpanExporter
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
from opentelemetry.instrumentation.httpx import HTTPXClientInstrumentor
from opentelemetry.sdk._logs import LoggerProvider, LoggingHandler
from opentelemetry.sdk._logs.export import BatchLogRecordProcessor
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from prometheus_client import (
    CONTENT_TYPE_LATEST,
    REGISTRY,
    CollectorRegistry,
    Counter,
    Gauge,
    Histogram,
    generate_latest,
)

PROFILES = ("legacy", "optimized")
NA = "na"  # value for a dimension a service does not know (see docs/contracts.md section 2)
CORRIDORS = ("upi_collect", "upi_qr", "imps", "card_3ds")
MERCHANT_TIERS = ("retail", "enterprise", "smb")


def resolve_profile(raw: str | None) -> str:
    """Normalise TELEMETRY_PROFILE. Unset means 'optimized'; an unknown value fails loudly.

    Failing fast is deliberate: a typo such as 'legcay' must not silently run the wrong
    pipeline and produce a 'before' or 'after' report that measures the wrong thing.
    """
    value = (raw or "optimized").strip().lower()
    if value not in PROFILES:
        raise ValueError(f"TELEMETRY_PROFILE must be one of {PROFILES}, got {raw!r}")
    return value


PROFILE = resolve_profile(os.getenv("TELEMETRY_PROFILE"))


@dataclass(frozen=True)
class Metrics:
    """The Prometheus metric set for one profile.

    Prometheus fixes a metric's label names when it is created, so the two profiles cannot
    share definitions. Building them from one factory keeps a single source of truth and lets
    tests build both profiles side by side with separate registries.
    """

    profile: str
    requests_total: Counter
    request_duration: Histogram
    payment_volume_inr: Counter
    payment_settled_inr: Counter
    silent_mismatch_total: Counter
    active_fault_gauge: Gauge


def build_metrics(profile: str, registry: CollectorRegistry = REGISTRY) -> Metrics:
    legacy = profile == "legacy"
    # legacy: the original over-labelled series (Trap 1), kept exactly so the "before" run is honest.
    # optimized: bounded labels only (docs/contracts.md section 3).
    requests_labels = (
        ["service", "endpoint", "status_code", "user_id", "tx_id", "request_id", "instance_ip"]
        if legacy
        else ["service", "endpoint", "status_code", "status_class", "corridor", "merchant_tier"]
    )
    volume_labels = (
        ["service", "status", "merchant_tier", "user_id", "tx_id"]
        if legacy
        else ["service", "status", "corridor", "merchant_tier"]
    )
    return Metrics(
        profile=profile,
        requests_total=Counter(
            "fintech_http_requests_total",
            "Total HTTP requests across fintech services",
            requests_labels,
            registry=registry,
        ),
        request_duration=Histogram(
            "fintech_request_duration_seconds",
            "Request duration in seconds",
            ["service", "endpoint", "status"],
            buckets=(0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0),
            registry=registry,
        ),
        payment_volume_inr=Counter(
            "fintech_payment_volume_inr_total",
            "Payment volume in INR",
            volume_labels,
            registry=registry,
        ),
        payment_settled_inr=Counter(
            "fintech_payment_settled_inr_total",
            "INR actually settled by the ledger (compare with fintech_payment_volume_inr_total)",
            ["service", "corridor", "merchant_tier"],
            registry=registry,
        ),
        silent_mismatch_total=Counter(
            "fintech_silent_settlement_mismatch_total",
            "Silent HTTP 200 settlement mismatches between charged amount and ledger amount",
            ["service", "corridor"],
            registry=registry,
        ),
        active_fault_gauge=Gauge(
            "fintech_active_fault_mode",
            "Current chaos fault mode flag (1 when active)",
            ["service", "mode"],
            registry=registry,
        ),
    )


METRICS = build_metrics(PROFILE)

# Backwards-compatible names used by the service modules.
FINTECH_REQUESTS_TOTAL = METRICS.requests_total
FINTECH_PAYMENT_VOLUME_INR = METRICS.payment_volume_inr
FINTECH_PAYMENT_SETTLED_INR = METRICS.payment_settled_inr
FINTECH_REQUEST_DURATION_SECONDS = METRICS.request_duration
FINTECH_SILENT_MISMATCH_TOTAL = METRICS.silent_mismatch_total
FINTECH_ACTIVE_FAULT_GAUGE = METRICS.active_fault_gauge

_HTTPX_INSTRUMENTED = False


class _TraceJsonFilter(logging.Filter):
    """Attach trace_id and span_id to every Python log record."""

    def __init__(self, service_name: str) -> None:
        super().__init__()
        self._service_name = service_name

    def filter(self, record: logging.LogRecord) -> bool:
        span = trace.get_current_span()
        ctx = span.get_span_context() if span else None
        if ctx and ctx.is_valid:
            record.trace_id = f"{ctx.trace_id:032x}"
            record.span_id = f"{ctx.span_id:016x}"
        else:
            record.trace_id = "0" * 32
            record.span_id = "0" * 16
        record.service_name = self._service_name
        return True


def setup_telemetry(app: FastAPI, service_name: str) -> logging.Logger:
    """Configure OTel tracing, OTLP logs, and Prometheus /metrics for a service."""
    global _HTTPX_INSTRUMENTED

    endpoint = os.getenv("OTEL_EXPORTER_OTLP_ENDPOINT", "http://alloy:4317")
    resource = Resource.create({"service.name": service_name, "deployment.environment": "fintech-prod"})

    tracer_provider = TracerProvider(resource=resource)
    if os.getenv("DISABLE_OTLP_EXPORT", "false").lower() != "true":
        tracer_provider.add_span_processor(
            BatchSpanProcessor(OTLPSpanExporter(endpoint=endpoint, insecure=True))
        )
    trace.set_tracer_provider(tracer_provider)

    logger_provider = LoggerProvider(resource=resource)
    if os.getenv("DISABLE_OTLP_EXPORT", "false").lower() != "true":
        logger_provider.add_log_record_processor(
            BatchLogRecordProcessor(OTLPLogExporter(endpoint=endpoint, insecure=True))
        )
    set_logger_provider(logger_provider)

    logger = logging.getLogger(service_name)
    logger.setLevel(logging.DEBUG)
    logger.handlers.clear()

    stream_handler = logging.StreamHandler()
    stream_handler.setLevel(logging.DEBUG)
    stream_handler.setFormatter(
        logging.Formatter(
            "%(asctime)s %(levelname)s service=%(service_name)s "
            "trace_id=%(trace_id)s span_id=%(span_id)s %(message)s"
        )
    )
    stream_handler.addFilter(_TraceJsonFilter(service_name))
    logger.addHandler(stream_handler)

    otel_handler = LoggingHandler(level=logging.DEBUG, logger_provider=logger_provider)
    otel_handler.addFilter(_TraceJsonFilter(service_name))
    logger.addHandler(otel_handler)
    logger.propagate = False

    if PROFILE == "optimized":
        # Probes and Prometheus scrapes are not business traffic: no server span for them, and no
        # internal ASGI 'http send' / 'http receive' child spans (3 spans per request otherwise).
        FastAPIInstrumentor.instrument_app(
            app, excluded_urls="/health,/metrics", exclude_spans=["send", "receive"]
        )
    else:
        FastAPIInstrumentor.instrument_app(app)
    if not _HTTPX_INSTRUMENTED:
        HTTPXClientInstrumentor().instrument()
        _HTTPX_INSTRUMENTED = True

    @app.get("/metrics")
    def metrics() -> Response:
        return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)

    return logger


def start_debug_heartbeat(logger: logging.Logger, service_name: str, interval_s: float = 2.0) -> None:
    """Trap 2: Emit noisy repetitive DEBUG heartbeats that inflate log ingestion volume."""
    if os.getenv("DISABLE_HEARTBEAT", "false").lower() == "true":
        return

    host_ip = socket.gethostbyname(socket.gethostname())

    def _loop() -> None:
        tick = 0
        while True:
            tick += 1
            logger.debug(
                "heartbeat_ok service=%s pod_ip=%s tick=%d pool_idle=12 pool_busy=1 "
                "gc_gen0=14 verbose_payload=routine_keepalive_check_passed",
                service_name,
                host_ip,
                tick,
            )
            time.sleep(interval_s)

    thread = threading.Thread(target=_loop, daemon=True, name=f"{service_name}-heartbeat")
    thread.start()


def status_class(status_code: int) -> str:
    """HTTP status class label value: 2xx, 4xx, 5xx (contracts section 2)."""
    return f"{status_code // 100}xx"


def bounded(value: str, allowed: tuple[str, ...]) -> str:
    """Map a free-form request value onto a closed set, so a label can never be unbounded.

    corridor and merchant_tier arrive in the request body. Used raw as labels, a client sending a
    new value per request would recreate the cardinality explosion through the "bounded" labels.
    Anything outside the contract's value set becomes ``na``.
    """
    return value if value in allowed else NA


def _dims(corridor: str, merchant_tier: str, m: Metrics) -> tuple[str, str]:
    """legacy keeps the raw values (original behaviour); optimized bounds them."""
    if m.profile == "legacy":
        return corridor, merchant_tier
    return bounded(corridor, CORRIDORS), bounded(merchant_tier, MERCHANT_TIERS)


def record_settlement(
    *,
    service: str,
    corridor: str,
    merchant_tier: str,
    settled_inr: float,
    metrics: Metrics | None = None,
) -> None:
    """Count INR the ledger actually settled. Call only for a successful payment.

    With fintech_payment_volume_inr_total{status="ok"} this gives a settled/charged ratio that
    detects a silent HTTP 200 mismatch even if the dedicated mismatch counter is wrong or missing.
    """
    m = metrics or METRICS
    corridor, merchant_tier = _dims(corridor, merchant_tier, m)
    m.payment_settled_inr.labels(service=service, corridor=corridor, merchant_tier=merchant_tier).inc(
        settled_inr
    )


def record_silent_mismatch(*, service: str, corridor: str, metrics: Metrics | None = None) -> None:
    m = metrics or METRICS
    corridor, _ = _dims(corridor, NA, m)
    m.silent_mismatch_total.labels(service=service, corridor=corridor).inc()


def preinit_metrics(
    *,
    service: str,
    endpoint: str,
    status_codes: tuple[int, ...],
    corridors: tuple[str, ...] = (NA,),
    merchant_tiers: tuple[str, ...] = (NA,),
    mismatch: bool = False,
    business: bool = False,
    metrics: Metrics | None = None,
) -> None:
    """Create known series at 0 so Prometheus sees the first real increment.

    A counter child that first appears with value 1 has no earlier sample, so rate()/increase()
    over a window cannot see the 0 -> 1 step and the first event is invisible to alerts. Creating
    the series at 0 at startup closes that gap. Only done for ``optimized``: the legacy label set
    is unbounded and cannot be enumerated, and "lazy series" is one of the original traps that the
    "before" run is meant to show.
    """
    m = metrics or METRICS
    if m.profile == "legacy":
        return
    for code in status_codes:
        for corridor in corridors:
            for tier in merchant_tiers:
                m.requests_total.labels(
                    service=service,
                    endpoint=endpoint,
                    status_code=str(code),
                    status_class=status_class(code),
                    corridor=corridor,
                    merchant_tier=tier,
                )
    if business:
        for corridor in corridors:
            for tier in merchant_tiers:
                m.payment_volume_inr.labels(service=service, status="ok", corridor=corridor, merchant_tier=tier)
                m.payment_settled_inr.labels(service=service, corridor=corridor, merchant_tier=tier)
    if mismatch:
        for corridor in corridors:
            m.silent_mismatch_total.labels(service=service, corridor=corridor)


def status_bucket(status_code: int) -> str:
    """Coarse outcome used by the duration histogram and the INR volume counter."""
    return "error" if status_code >= 500 else ("client_err" if status_code >= 400 else "ok")


def record_high_cardinality_metric(
    *,
    service: str,
    endpoint: str,
    status_code: int,
    user_id: str,
    tx_id: str,
    request_id: str,
    duration_s: float,
    amount_inr: float = 0.0,
    merchant_tier: str = NA,
    corridor: str = NA,
    metrics: Metrics | None = None,
) -> None:
    """Record RED and INR metrics for one request.

    The name is historical (the starter kit's trap). Under the ``legacy`` profile it still records
    the unbounded user_id / tx_id / request_id / instance_ip labels. Under ``optimized`` those
    arguments are accepted but never become labels: identifiers belong in logs and traces
    (where they are searchable per request), not in metric labels (where each value is a series).
    """
    m = metrics or METRICS
    bucket = status_bucket(status_code)
    corridor, merchant_tier = _dims(corridor, merchant_tier, m)

    if m.profile == "legacy":
        m.requests_total.labels(
            service=service,
            endpoint=endpoint,
            status_code=str(status_code),
            user_id=user_id,
            tx_id=tx_id,
            request_id=request_id,
            instance_ip=socket.gethostname(),
        ).inc()
    else:
        m.requests_total.labels(
            service=service,
            endpoint=endpoint,
            status_code=str(status_code),
            status_class=status_class(status_code),
            corridor=corridor,
            merchant_tier=merchant_tier,
        ).inc()

    m.request_duration.labels(service=service, endpoint=endpoint, status=bucket).observe(duration_s)

    if amount_inr > 0:
        if m.profile == "legacy":
            m.payment_volume_inr.labels(
                service=service,
                status=bucket,
                merchant_tier=merchant_tier,
                user_id=user_id,
                tx_id=tx_id,
            ).inc(amount_inr)
        else:
            m.payment_volume_inr.labels(
                service=service,
                status=bucket,
                corridor=corridor,
                merchant_tier=merchant_tier,
            ).inc(amount_inr)


def emit_noisy_request_logs(
    logger: logging.Logger,
    *,
    tx_id: str,
    user_id: str,
    customer_email: str,
    card_last4: str,
    payload: dict[str, Any],
) -> None:
    """Trap 2: Log verbose debug traces and sensitive fields unnecessarily on healthy paths."""
    logger.debug(
        "request_headers_parsed tx_id=%s user_id=%s email=%s card_last4=%s step=validate_schema",
        tx_id,
        user_id,
        customer_email,
        card_last4,
    )
    logger.debug(
        "payload_serialization_complete tx_id=%s raw_keys=%s status=continue",
        tx_id,
        sorted(payload.keys()),
    )
