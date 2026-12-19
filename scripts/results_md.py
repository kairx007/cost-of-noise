#!/usr/bin/env python3
"""Generate reports/RESULTS.md from reports/before.json and reports/after.json (null = not measured)."""
import json, os
R = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "reports")
b, a = (json.load(open(os.path.join(R, f + ".json"))) for f in ("before", "after"))
def row(name, bv, av, unit=""):
    if bv in (None, 0) or av is None: pct = "n/a"
    else: pct = "%.1f%%" % (100 * (1 - av / bv))
    f = lambda x: "not measured" if x is None else ("%s%s" % (x, unit))
    return "| %s | %s | %s | %s |" % (name, f(bv), f(av), pct)
L = ["# Results (measured, same live run)", "",
     "Windows: before %ss, after %ss. 'Before' for logs and spans is the gross view (what the legacy pipeline would have stored) from the same run; metric cardinality 'before' needs a legacy-stack run and is not measured here." % (b["window_seconds"], a["window_seconds"]), "",
     "| Metric | Before | After | Saved |", "|---|---|---|---|",
     row("Log bytes", b["logs"]["bytes"], a["logs"]["bytes"]), row("Log lines", b["logs"]["lines"], a["logs"]["lines"]),
     row("DEBUG lines stored", b["logs"]["debug_lines"], a["logs"]["debug_lines"]),
     row("Spans received/s vs exported/s", b["traces"]["spans_received_per_s"], a["traces"]["spans_exported_per_s"]),
     row("Head series", b["metrics"]["head_series"], a["metrics"]["head_series"]), "",
     "## Invariants (after)", ""]
for k, v in a["invariants"].items(): L.append("- %s: %s" % (k, "PASS" if v else ("FAIL" if v is False else "not measured")))
L += ["", "Interesting traces kept: %s of %s" % (a["traces"]["interesting_kept"], a["traces"]["interesting_total"]), "PII matches in Loki: %s" % a["logs"]["pii_matches"]]
open(os.path.join(R, "RESULTS.md"), "w").write("\n".join(L) + "\n"); print("\n".join(L))
