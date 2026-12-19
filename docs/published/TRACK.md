# TRACK: live status of every phase (agents read THIS first, not the whole repo)

Rule: each phase PR updates ONLY its own section below (keeps merges conflict-free). Keep it short. Facts only, measured not assumed.
Status values: `todo` | `in-progress` | `PR open` | `merged`.

## Repo map (stable)
- Frozen names/labels/paths: `docs/contracts.md` (read only the sections your phase file cites)
- Phase scope/owned files/steps/acceptance: `phases/phase-<n>-*.md`
- Ownership + dependency waves: `phases/README.md` (only if unsure who owns a file)
- Rationale: `project.md` (only sections your phase file points to)
- Branch: `phase-<n>/<slug>`. Owners: A=kairx (P0,1,3,4,6,8,10), B=bytekandy (P2,5,7,9)

## Status board
| Phase | Owner | Status | PR | Issues |
|---|---|---|---|---|
| P0 | A | in-progress | - | - |
| P1 | A | todo | - | - |
| P2 | B | todo | - | - |
| P3 | A | todo | - | - |
| P4 | A | todo | - | - |
| P5 | B | todo | - | - |
| P6 | A | todo | - | - |
| P7 | B | todo | - | - |
| P8 | A | todo | - | - |
| P9 | B | todo | - | - |
| P10 | A | todo | - | - |

Gates: I1 (after P1,P2,P3 merged; 8 checks in project.md s9) = not run. I2 (final replay x2 -> reports/RESULTS.md) = not run.

## Per-phase handoff (owner fills their section when the PR is opened)
Template:
```
### P<n>: <title>  [status]
- Delivered: <files actually created>
- Verified: <command -> real result>
- Published facts: <names, ports, versions, measured numbers; or link docs/published/p<n>.md>
- Deviations / [?] resolved: <what changed vs plan>
- Next phase must know: <1-3 lines>
- contract-change requests open: <issue links or none>
```

### P0: Scaffold, compose wiring, contracts  [in-progress]
- Delivered: legacy Alloy snapshot, Makefile, dashboard provider, testdata datasource, layout, phase plans, AGENTS.md, frozen contracts (see git log)
- Next phase must know: contracts are frozen once P0 merges.

(P1..P10 sections are added by their owners.)
