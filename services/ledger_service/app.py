"""Ledger microservice (port 8012) storing double-entry settlement records."""

from __future__ import annotations

import os
import time
import uuid
from collections import deque
from contextlib import asynccontextmanager

from fastapi import FastAPI
from opentelemetry import trace
from pydantic import BaseModel

from services.common.telemetry import (
    CORRIDORS,
    preinit_metrics,
    record_high_cardinality_metric,
    setup_telemetry,
    start_debug_heartbeat,
)

SERVICE_NAME = "ledger-service"
tracer = trace.get_tracer(SERVICE_NAME)
recent_entries: deque[dict[str, object]] = deque(maxlen=500)


class LedgerRecord(BaseModel):
    tx_id: str
    user_id: str
    charged_inr: float
    settled_inr: float
    corridor: str = "upi_collect"


@asynccontextmanager
async def lifespan(_: FastAPI):
    start_debug_heartbeat(log, SERVICE_NAME, interval_s=float(os.getenv("HEARTBEAT_INTERVAL_S", "2.0")))
    yield


app = FastAPI(title="Fintech Ledger Service", version="1.0.0", lifespan=lifespan)
log = setup_telemetry(app, SERVICE_NAME)
preinit_metrics(service=SERVICE_NAME, endpoint="/ledger/record", status_codes=(200,), corridors=CORRIDORS)


@app.get("/health")
def health() -> dict[str, object]:
    log.debug("health_probe status=ok entries=%d service=%s", len(recent_entries), SERVICE_NAME)
    return {"status": "ok", "service": SERVICE_NAME, "entries": len(recent_entries)}


@app.post("/ledger/record")
def record_entry(entry: LedgerRecord) -> dict[str, object]:
    t0 = time.perf_counter()
    req_id = f"req_{uuid.uuid4().hex[:10]}"
    mismatch = abs(entry.charged_inr - entry.settled_inr) > 0.01

    with tracer.start_as_current_span("ledger.commit") as span:
        span.set_attribute("fintech.tx_id", entry.tx_id)
        span.set_attribute("fintech.ledger_mismatch", mismatch)
        span.set_attribute("fintech.corridor", entry.corridor)

        log.debug(
            "ledger_precheck tx_id=%s user_id=%s double_entry=pending",
            entry.tx_id,
            entry.user_id,
        )
        recent_entries.append(
            {
                "tx_id": entry.tx_id,
                "charged_inr": entry.charged_inr,
                "settled_inr": entry.settled_inr,
                "mismatch": mismatch,
            }
        )
        if mismatch:
            log.warning(
                "ledger_amount_divergence tx_id=%s charged_inr=%.2f settled_inr=%.2f",
                entry.tx_id,
                entry.charged_inr,
                entry.settled_inr,
            )
        else:
            log.info("ledger_committed tx_id=%s settled_inr=%.2f", entry.tx_id, entry.settled_inr)

    record_high_cardinality_metric(
        service=SERVICE_NAME,
        endpoint="/ledger/record",
        status_code=200,
        user_id=entry.user_id,
        tx_id=entry.tx_id,
        request_id=req_id,
        duration_s=time.perf_counter() - t0,
        corridor=entry.corridor,
    )
    return {"recorded": True, "tx_id": entry.tx_id, "mismatch": mismatch}
