# Results (measured, same live run)

Windows: before 90s, after 90s. 'Before' for logs and spans is the gross view (what the legacy pipeline would have stored) from the same run; metric cardinality 'before' needs a legacy-stack run and is not measured here.

| Metric | Before | After | Saved |
|---|---|---|---|
| Log bytes | 512502.0 | 112182.0 | 78.1% |
| Log lines | 806.0 | 207.0 | 74.3% |
| DEBUG lines stored | 599.0 | 0 | 100.0% |
| Spans received/s vs exported/s | 5.18 | 2.75 | 46.9% |
| Head series | not measured | 7723.0 | n/a |

## Invariants (after)

- inr_exact: FAIL
- interesting_traces_100pct: PASS
- pii_zero: PASS
- audit_complete: not measured

Interesting traces kept: 24 of 24
PII matches in Loki: 0
