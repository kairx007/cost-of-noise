"""Continuous fintech traffic & telemetry-noise generator."""

from __future__ import annotations

import argparse
import json
import os
import random
import time
import uuid

import httpx

GATEWAY_URL = os.getenv("PAYMENT_GATEWAY_URL", "http://payment-gateway:8011")
LEDGER_URL = os.getenv("LEDGER_SERVICE_URL", "http://ledger-service:8012")
FRAUD_URL = os.getenv("FRAUD_SERVICE_URL", "http://fraud-check:8013")

JOURNAL_PATH = os.getenv("TRAFFIC_JOURNAL", "/tmp/traffic_journal.jsonl")

CORRIDORS = ("upi_collect", "upi_qr", "imps", "card_3ds")
MERCHANT_TIERS = ("retail", "enterprise", "smb")


def seed_from_env() -> int | None:
    """TRAFFIC_SEED makes the request sequence reproducible. Empty or unset means random.

    docker-compose passes an unset variable as an empty string, so empty must mean "unset".
    """
    raw = os.getenv("TRAFFIC_SEED", "").strip()
    return int(raw) if raw else None


def write_journal(entry: dict[str, object], path: str | None = None) -> None:
    """Append one JSON line per payment so measurements can compare what was sent with what was kept.

    The journal is for evidence, never for control flow, so a write failure must not stop traffic.
    """
    try:
        with open(path or JOURNAL_PATH, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(entry, separators=(",", ":")) + "\n")
    except OSError:
        pass


def run_tick(client: httpx.Client) -> None:
    """Send one burst of /health probes and fintech payments with unique user_ids."""
    fault_mode = "unknown"
    for base in (GATEWAY_URL, LEDGER_URL, FRAUD_URL):
        try:
            resp = client.get(f"{base}/health", timeout=2.0)
            if base == GATEWAY_URL and resp.status_code == 200:
                fault_mode = resp.json().get("mode", "unknown")
        except (httpx.HTTPError, ValueError):
            pass

    user_num = random.randint(1, 5000)
    is_high_value = random.random() < 0.08
    amount = round(random.uniform(5500.0, 24000.0), 2) if is_high_value else round(random.uniform(45.0, 850.0), 2)
    payload = {
        "user_id": f"usr_{user_num:05d}",
        "amount_inr": amount,
        "corridor": random.choice(CORRIDORS),
        "merchant_tier": random.choice(MERCHANT_TIERS),
        "customer_email": f"customer.{user_num}@example.in",
        "card_last4": f"{random.randint(1000, 9999)}",
    }
    started = time.perf_counter()
    http_status: int | None = None
    tx_id = trace_id = None
    try:
        resp = client.post(f"{GATEWAY_URL}/pay", json=payload, timeout=5.0)
        http_status = resp.status_code
        tx_id = resp.headers.get("x-tx-id")
        trace_id = resp.headers.get("x-trace-id")
    except httpx.HTTPError:
        pass
    write_journal(
        {
            "ts": round(time.time(), 3),
            "tx_id": tx_id,
            "trace_id": trace_id,
            "user_id": payload["user_id"],
            "amount_inr": amount,
            "corridor": payload["corridor"],
            "merchant_tier": payload["merchant_tier"],
            "fault_mode": fault_mode,
            "http_status": http_status,
            "duration_s": round(time.perf_counter() - started, 4),
        }
    )


def trigger_fault_replay(client: httpx.Client, duration_s: int = 20) -> None:
    """Replay all Track 2 fault modes briefly so teams can test post-optimization detection."""
    for mode in ("gateway_503", "slow_settlement", "silent_mismatch", "fraud_timeout"):
        print(f"[replay] setting fault mode -> {mode} ({duration_s}s)")
        client.post(f"{GATEWAY_URL}/admin/fault", json={"mode": mode}, timeout=3.0)
        deadline = time.time() + duration_s
        while time.time() < deadline:
            run_tick(client)
            time.sleep(0.5)
    client.post(f"{GATEWAY_URL}/admin/fault", json={"mode": "normal"}, timeout=3.0)
    print("[replay] restored fault mode -> normal")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--interval", type=float, default=float(os.getenv("TRAFFIC_INTERVAL_S", "0.75")))
    parser.add_argument("--replay-faults", action="store_true", help="Cycle through all production fault scenarios")
    parser.add_argument("--duration", type=int, default=15)
    args = parser.parse_args()

    seed = seed_from_env()
    if seed is not None:
        random.seed(seed)

    print(
        f"traffic-gen starting target={GATEWAY_URL} interval={args.interval}s "
        f"run={uuid.uuid4().hex[:6]} seed={seed}"
    )
    with httpx.Client() as client:
        if args.replay_faults:
            trigger_fault_replay(client, duration_s=args.duration)
            return

        while True:
            run_tick(client)
            time.sleep(args.interval)


if __name__ == "__main__":
    main()
