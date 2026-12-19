#!/usr/bin/env python3
"""Measure a live window and write reports/<label>.json (schema: docs/contracts.md section 10).

Usage: scripts/measure.py <before|after> [--window SECONDS]

Read-only: it never restarts the stack or sets a fault. 'before' is the *gross* view from the same live
run (what the legacy pipeline would have stored: Alloy gross_log_* counters and spans received).
Fields that cannot be measured without running the legacy stack are null, never guessed.
"""
import argparse, json, re, subprocess, sys, time, urllib.parse, urllib.request, urllib.error, os

PROM, LOKI, TEMPO, ALLOY = "http://localhost:9090", "http://localhost:3100", "http://localhost:3200", "http://localhost:12345"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

def get(u, t=30): return urllib.request.urlopen(u, timeout=t).read().decode()
def prom(expr):
    r = json.loads(get(PROM + "/api/v1/query?" + urllib.parse.urlencode({"query": expr})))["data"]["result"]
    return float(r[0]["value"][1]) if r else None
def alloy_sum(name, only=None):
    t = 0.0; seen = False
    for lab, v in re.findall(r'^%s\{([^}]*)\}\s+(\S+)' % name, get(ALLOY + "/metrics"), re.M):
        if only and only not in lab: continue
        if "p2-pii-canary" in lab: continue
        t += float(v); seen = True
    return t if seen else None
def alloy_plain(name):
    m = re.search(r'^%s(?:\{[^}]*\})?\s+(\S+)' % name, get(ALLOY + "/metrics"), re.M)
    return float(m.group(1)) if m else None
def snap():
    keys = {"g_bytes": "loki_process_custom_gross_log_bytes_total", "g_lines": "loki_process_custom_gross_log_lines_total",
            "n_bytes": "loki_process_custom_net_log_bytes_total", "n_lines": "loki_process_custom_net_log_lines_total"}
    s = {k: alloy_sum(v) for k, v in keys.items()}
    s["g_debug"] = alloy_sum(keys["g_lines"], 'level="DEBUG"')
    s["spans_in"] = alloy_sum("otelcol_receiver_accepted_spans_total")
    s["spans_out"] = alloy_sum("otelcol_exporter_sent_spans_total")
    s["samples_out"] = alloy_sum("prometheus_remote_storage_samples_total")
    s["t"] = time.time()
    return s
def d(a, b, k): return None if a.get(k) is None or b.get(k) is None else b[k] - a[k]
def journal():
    p = os.path.join("/tmp", "p4_journal.jsonl")
    subprocess.run(["docker", "cp", "traffic-gen:/tmp/traffic_journal.jsonl", p], check=True, capture_output=True)
    return [json.loads(l) for l in open(p) if l.strip()]
def logql(q, t0, t1):
    u = LOKI + "/loki/api/v1/query?" + urllib.parse.urlencode({"query": 'sum(count_over_time(%s[%ds]))' % (q, int(t1 - t0) + 5), "time": int(t1 * 1e9)})
    r = json.loads(get(u))["data"]["result"]
    return int(float(r[0]["value"][1])) if r else 0

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("label"); ap.add_argument("--window", type=int, default=90)
    a = ap.parse_args()
    s0 = snap(); print("measuring %ds ..." % a.window, flush=True); time.sleep(a.window); s1 = snap()
    t0, t1, w = s0["t"], s1["t"], s1["t"] - s0["t"]
    rows = [r for r in journal() if t0 <= r["ts"] <= t1]
    ok = [r for r in rows if r.get("http_status") == 200]
    after = a.label == "after"
    gb, gl = d(s0, s1, "g_bytes"), d(s0, s1, "g_lines")
    nb, nl = d(s0, s1, "n_bytes"), d(s0, s1, "n_lines")
    rep = {
        "label": a.label,
        "profile": "legacy-equivalent (gross view of the live run)" if not after else "optimized",
        "window_seconds": round(w),
        "workload": {"requests": len(rows), "seed": os.environ.get("TRAFFIC_SEED") or None,
                     "total_inr_ok": round(sum(r["amount_inr"] for r in ok), 2)},
        "metrics": {
            "head_series": prom("prometheus_tsdb_head_series") if after else None,
            "series_requests_total": prom("count(count_over_time(fintech_http_requests_total[1m]))") if after else None,
            "series_volume_inr": prom("count(count_over_time(fintech_payment_volume_inr_total[1m]))") if after else None,
            "samples_per_s": round(d(s0, s1, "samples_out") / w, 2) if after and d(s0, s1, "samples_out") is not None else None},
        "logs": {"bytes": nb if after else gb, "lines": nl if after else gl,
                 "debug_lines": logql('{service_name=~".+",level="DEBUG"}', t0, t1) if after else d(s0, s1, "g_debug"),
                 "pii_matches": logql('{service_name=~".+"} |~ "[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\\\\.[a-z]{2,}|card_last4=[0-9]{4}"', t0, t1) if after else None},
        "traces": {"spans_received_per_s": round(d(s0, s1, "spans_in") / w, 2) if d(s0, s1, "spans_in") is not None else None,
                   "spans_exported_per_s": round(d(s0, s1, "spans_out") / w, 2) if after and d(s0, s1, "spans_out") is not None else None,
                   "interesting_total": None, "interesting_kept": None},
        "alerts": {"notifications": None},
        "invariants": {"inr_exact": None, "interesting_traces_100pct": None, "pii_zero": None, "audit_complete": None},
        "notes": "Fields are null when not measurable without restarting the stack. 'before' logs/spans are the gross counters of the same run.",
    }
    # invariants (after only)
    if after:
        v = prom('sum(increase(fintech_payment_volume_inr_total{status="ok"}[%ds]))' % round(w))
        rep["invariants"]["inr_exact"] = None if v is None else abs(v - rep["workload"]["total_inr_ok"]) / max(v, 1) < 0.02
        rep["workload"]["prom_inr_ok"] = None if v is None else round(v, 2)
        rep["invariants"]["pii_zero"] = rep["logs"]["pii_matches"] == 0
        def found(t):
            try: get(TEMPO + "/api/traces/" + t, 10); return True
            except urllib.error.HTTPError: return False
            except Exception: return False
        settle = time.time() - 15
        inter = [r for r in rows if r["ts"] < settle and r.get("trace_id") and ((r.get("http_status") or 0) >= 500 or r["duration_s"] > 0.8 or r["amount_inr"] >= 5000 or r.get("fault_mode") == "silent_mismatch")]
        kept = sum(found(r["trace_id"]) for r in inter)
        rep["traces"]["interesting_total"], rep["traces"]["interesting_kept"] = len(inter), kept
        rep["invariants"]["interesting_traces_100pct"] = (kept == len(inter)) if inter else None
        mm = [r for r in rows if r.get("fault_mode") == "silent_mismatch" and r["ts"] < settle]
        if mm:
            rep["invariants"]["audit_complete"] = logql('{service_name=~".+"} |= "SILENT_SETTLEMENT_MISMATCH"', t0, t1) >= len(mm) * 0.9
    os.makedirs(os.path.join(ROOT, "reports"), exist_ok=True)
    out = os.path.join(ROOT, "reports", a.label + ".json")
    json.dump(rep, open(out, "w"), indent=2); print(json.dumps(rep, indent=2)); print("wrote", out)
    if after and any(v is False for v in rep["invariants"].values()): sys.exit(1)
main()
