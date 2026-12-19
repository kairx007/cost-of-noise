#!/usr/bin/env python3
"""Incident recorder controller (standard library only, runs on the HOST: it needs the docker CLI).

POST /webhook   Grafana webhook. firing for a watched alert -> start recorder; resolved -> stop.
POST /start     manual start (demo / curl).     POST /stop   manual stop.
GET  /status    state as JSON.                  GET  /metrics   incident_recorder_active 0|1.

Safety: TTL (default 600 s), cooldown after a stop (default 30 s), one active incident at a time.
Docker is driven through the host CLI; in Kubernetes this would be a Job. Demo only.
"""
import json, os, subprocess, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STATE = os.path.join(ROOT, "recorder", "state", "incident.json")
TTL = int(os.environ.get("RECORDER_TTL", "600"))
COOLDOWN = int(os.environ.get("RECORDER_COOLDOWN", "30"))
PORT = int(os.environ.get("RECORDER_PORT", "8099"))
WATCH = set(filter(None, os.environ.get("RECORDER_ALERTS",
    "slo_availability_fast_burn,latency_p95_degradation,silent_settlement_mismatch_counter,"
    "silent_settlement_mismatch_ratio,fraud_check_degradation").split(",")))
COMPOSE = ["docker", "compose", "-p", os.environ.get("COMPOSE_PROJECT_NAME", "cost-of-noise"),
           "-f", os.path.join(ROOT, "docker-compose.recorder.yml"), "--profile", "recorder"]
lock = threading.Lock()
st = {"active": False, "service": None, "started_at": None, "ttl": TTL, "alert": None, "stopped_at": 0}

def write():
    os.makedirs(os.path.dirname(STATE), exist_ok=True)
    json.dump({k: st[k] for k in ("active", "service", "started_at", "ttl", "alert")}, open(STATE, "w"))

def start(alert, service):
    with lock:
        if st["active"] or time.time() - st["stopped_at"] < COOLDOWN:
            return False
        r = subprocess.run(COMPOSE + ["up", "-d"], capture_output=True, text=True)
        if r.returncode:
            print("start failed:", r.stderr[-300:], flush=True); return False
        st.update(active=True, service=service, alert=alert, started_at=int(time.time()), ttl=TTL); write()
        print("recorder STARTED for", alert, flush=True); return True

def stop(why):
    with lock:
        if not st["active"]:
            return False
        subprocess.run(COMPOSE + ["down"], capture_output=True, text=True)
        st.update(active=False, stopped_at=time.time()); write()
        print("recorder STOPPED:", why, flush=True); return True

def ttl_loop():
    while True:
        time.sleep(5)
        if st["active"] and time.time() - st["started_at"] > st["ttl"]:
            stop("ttl")

class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def send(self, code, body, ctype="application/json"):
        b = body if isinstance(body, bytes) else body.encode()
        self.send_response(code); self.send_header("content-type", ctype)
        self.send_header("content-length", str(len(b))); self.end_headers(); self.wfile.write(b)
    def do_GET(self):
        if self.path == "/metrics":
            return self.send(200, "incident_recorder_active %d\n" % int(st["active"]), "text/plain")
        self.send(200, json.dumps({k: st[k] for k in ("active", "service", "alert", "started_at", "ttl")}))
    def do_POST(self):
        n = int(self.headers.get("content-length") or 0); raw = self.rfile.read(n) if n else b"{}"
        if self.path == "/start":
            return self.send(200, json.dumps({"started": start("manual", "payment-gateway")}))
        if self.path == "/stop":
            return self.send(200, json.dumps({"stopped": stop("manual")}))
        if self.path != "/webhook":
            return self.send(404, "{}")
        try: body = json.loads(raw)
        except ValueError: return self.send(400, "{}")
        for a in body.get("alerts", []):
            name = a.get("labels", {}).get("alertname", "")
            uid = a.get("labels", {}).get("__alert_rule_uid__", "")
            watched = uid in WATCH or name in WATCH
            if a.get("status") == "firing" and watched:
                start(uid or name, a.get("labels", {}).get("service", "payment-gateway"))
            elif a.get("status") == "resolved" and watched and st["alert"] in (uid, name):
                stop("resolved")
        self.send(200, "{}")

if __name__ == "__main__":
    write(); threading.Thread(target=ttl_loop, daemon=True).start()
    print("controller on :%d ttl=%ds watching %s" % (PORT, TTL, sorted(WATCH)), flush=True)
    ThreadingHTTPServer(("0.0.0.0", PORT), H).serve_forever()
