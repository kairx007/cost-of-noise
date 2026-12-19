#!/usr/bin/env python3
"""Inject each fault, poll Grafana's rules API, print: fault, alerts that fired, seconds to fire.
Usage: scripts/replay_rehearsal.sh [faults...]   Env: HOLD (seconds each fault is held, default 60), SETTLE (default 90)
Always restores mode to normal. Needs the stack up (make after). Grafana admin:admin."""
import base64, json, os, sys, time, urllib.request
HOLD=int(os.environ.get("HOLD","60")); SETTLE=int(os.environ.get("SETTLE","90"))
AUTH="Basic "+base64.b64encode(b"admin:admin").decode()
def firing():
    r=urllib.request.Request("http://localhost:3000/api/prometheus/grafana/api/v1/rules",headers={"Authorization":AUTH})
    d=json.load(urllib.request.urlopen(r,timeout=10))["data"]["groups"]
    return {x["name"] for g in d for x in g["rules"] if x["state"] in ("firing","alerting")}
def fault(m):
    urllib.request.urlopen(urllib.request.Request("http://localhost:8011/admin/fault",data=json.dumps({"mode":m}).encode(),headers={"content-type":"application/json"}),timeout=10)
faults=sys.argv[1:] or ["gateway_503","slow_settlement","silent_mismatch","fraud_timeout"]
rows=[]
try:
    for m in faults:
        fault("normal"); t=time.time()
        while firing() and time.time()-t<SETTLE: time.sleep(5)
        base=firing(); t0=time.time(); fault(m); seen={}
        while time.time()-t0<HOLD:
            for n in firing()-base: seen.setdefault(n,round(time.time()-t0))
            time.sleep(2)
        rows.append((m,seen,sorted(base)))
finally:
    fault("normal")
print("%-16s %s"%("fault","alert: seconds to fire"))
for m,seen,base in rows:
    print("%-16s %s%s"%(m,", ".join("%s: %ss"%(n,s) for n,s in sorted(seen.items(),key=lambda x:x[1])) or "NOTHING FIRED", "   (already firing before: %s)"%base if base else ""))
