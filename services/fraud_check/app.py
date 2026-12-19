"""Fraud scoring microservice (port 8013) with chatty debug logging."""

from __future__ import annotations

import asyncio
import os
import random
import time
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from opentelemetry import trace
from pydantic import BaseModel

from services.common.telemetry import (
    preinit_metrics,
    record_high_cardinality_metric,
    setup_telemetry,
    start_debug_heartbeat,
)

SERVICE_NAME = "fraud-check"
tracer = trace.get_tracer(SERVICE_NAME)


class FraudRequest(BaseModel):
    tx_id: str
    user_id: str
    amount_inr: float
    simulate_timeout: bool = False


@asynccontextmanager
async def lifespan(_: FastAPI):
    start_debug_heartbeat(log, SERVICE_NAME, interval_s=float(os.getenv("HEARTBEAT_INTERVAL_S", "2.0")))
    yield


app = FastAPI(title="Fintech Fraud Check Service", version="1.0.0", lifespan=lifespan)
log = setup_telemetry(app, SERVICE_NAME)
# fraud-check knows neither corridor nor merchant tier (both "na"); it can answer 200 or time out with 504.
preinit_metrics(service=SERVICE_NAME, endpoint="/fraud/score", status_codes=(200, 504))


@app.get("/health")
def health() -> dict[str, str]:
    log.debug("health_probe status=ok service=%s", SERVICE_NAME)
    return {"status": "ok", "service": SERVICE_NAME}


@app.post("/fraud/score")
async def score_transaction(req: FraudRequest) -> dict[str, object]:
    t0 = time.perf_counter()
    req_id = f"req_{uuid.uuid4().hex[:10]}"
    status_code = 200

    with tracer.start_as_current_span("fraud.evaluate") as span:
        span.set_attribute("fintech.tx_id", req.tx_id)
        span.set_attribute("fintech.amount_inr", req.amount_inr)

        log.debug(
            "fraud_feature_lookup tx_id=%s user_id=%s features=velocity_1h,device_fp,geo_ip",
            req.tx_id,
            req.user_id,
        )
        log.debug(
            "fraud_model_inference tx_id=%s model=xgb-risk-v3 latency_budget_ms=120",
            req.tx_id,
        )

        try:
            if req.simulate_timeout and random.random() < 0.7:
                await asyncio.sleep(1.5)
                status_code = 504
                log.error("fraud_model_timeout tx_id=%s user_id=%s", req.tx_id, req.user_id)
                raise HTTPException(status_code=504, detail="fraud engine timed out")

            await asyncio.sleep(random.uniform(0.015, 0.06))
            risk_score = round(random.uniform(0.02, 0.35), 3)
            span.set_attribute("fintech.risk_score", risk_score)
            log.info("fraud_scored tx_id=%s risk_score=%.3f", req.tx_id, risk_score)
            return {"tx_id": req.tx_id, "risk_score": risk_score, "decision": "ALLOW"}
        finally:
            record_high_cardinality_metric(
                service=SERVICE_NAME,
                endpoint="/fraud/score",
                status_code=status_code,
                user_id=req.user_id,
                tx_id=req.tx_id,
                request_id=req_id,
                duration_s=time.perf_counter() - t0,
            )
