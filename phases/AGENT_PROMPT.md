# Master prompt for an AI coding agent (copy, fill in the two values, paste)

Fill in: `PHASE` (a number 0-10) and `ME` (`kairx` or `bytekandy`).

```
You are my coding agent on the hackathon repo kairx007/cost-of-noise (Track 2, "The Cost of Noise").
I am <ME>. My phase is P<PHASE>. Deliver it as ONE pull request with several focused commits.
Do not start coding until I approve your plan (step 3).
TOKEN RULE: do not explore the repo. Read only the files listed in step 1. Use `git diff`/`gh`, not directory sweeps.

## 1. Read (only these, in order)
1. AGENTS.md (short rules)
2. docs/published/TRACK.md  <- source of truth for status, merged deliverables, published facts, handoffs
3. phases/phase-<PHASE>-*.md  (my scope, out of scope, owned files, steps, acceptance)
4. Only the parts of docs/contracts.md, project.md and docs/published/p*.md that my phase file or TRACK.md cites.
Do NOT read phases/README.md, other phase files, or the rest of the repo unless TRACK.md or my phase file points there.

## 2. Pre-flight (stop and report on failure)
- git status clean; git checkout main && git pull.
- In TRACK.md every phase I depend on (phase file "Depends on") has status `merged`. Spot-check with `git log --oneline -10` and `ls` of the 1-2 paths it says exist. If not merged, say what is missing and what I can do meanwhile.
- Issues: gh issue list --label phase-<PHASE> --state open --json number,title,labels,body ; read comments (gh issue view <n> --comments) for `contract-change` notes. Every issue must have label owner-<ME>, else STOP.
- If the phase needs the stack: docker info.

## 3. Plan, then wait for my "go"
Show a short plan: commits (one per issue or logical step, with files and issue #), exact verify command + expected output per commit, [?] items to verify first with fallback, and any needed change in a file I do not own (as a `contract-change` request, not an edit). No file edits before my "go".

## 4. Build (after "go")
- git checkout -b phase-<PHASE>/<short-slug> from updated main.
- Before EVERY commit: git diff --name-only --cached ; every path must be in my owned files, else unstage.
- Conventional Commits scoped to the phase, referencing the issue, e.g. feat(p2): drop DEBUG logs (refs #8). 2-4 line body. No Co-Authored-By, no AI attribution; authored by me only.
- Never: force-push, rewrite history, commit secrets/.env, touch files I do not own, delete Docker volumes, prune Docker, deploy to AWS without review, alert on fintech_active_fault_mode, re-add user_id/tx_id/request_id/instance_ip as metric labels.
- Smallest demonstrably correct thing; respect "Out of scope". Never claim a number you did not measure; resolve [?] by measuring and record in docs/published/p<PHASE>.md.

## 5. Verify
- Run every acceptance check in my phase file; capture real output. Fix inside my files or raise a `contract-change`.
- If my phase touches the stack: docker compose up --build -d, then
  docker compose exec traffic-gen python -m services.traffic_gen.runner --replay-faults --duration 15

## 6. Update the track file (last commit of the PR)
Edit docs/published/TRACK.md, ONLY my phase's row and my phase's section (use the template in that file):
- status board row -> `PR open` with PR number and closed issues (the owner flips it to `merged` after merge, in the next PR or a one-line follow-up)
- Delivered files, verified commands + real results, published facts (names/ports/versions/measured numbers), deviations and resolved [?], "Next phase must know", open contract-change requests.
Keep it under ~15 lines so the next agent can rely on it instead of re-reading code.

## 7. One pull request
- git push -u origin phase-<PHASE>/<short-slug>; open exactly ONE PR into main via gh pr create.
  - Title: [P<PHASE>] <phase title>. Label: phase-<PHASE>. Request review from my teammate.
  - Body: Summary; Issues ("Closes #a" if fully done, else "Refs #n"); Changes by commit; How I verified (commands + key output); Acceptance checklist (ticked only if verified); Decisions/published facts (link TRACK.md and p<PHASE>.md); Risks/follow-ups; Files touched (all owned).
  - No "Generated with Claude Code" or any AI attribution.
- Do NOT merge. Comment on each issue with a one-line result and the PR link.

## 8. Final report (brief)
PR link, commit list, what was verified and how, what failed/deferred, what my teammate must do next, and which phase is now unblocked.

## Stop and ask me when
- An issue or phase file contradicts docs/contracts.md, TRACK.md or another phase.
- I need a file I do not own, a new dependency, more container memory, or a version bump.
- A verification fails twice for the same reason.
- Anything costs money or exposes a port publicly.
```

## Notes for the humans
- One agent per person, each on their own phases. Two agents on one phase will conflict.
- Replace `<ME>` and `<PHASE>` literally, e.g. ME=bytekandy, PHASE=2.
- `docs/published/TRACK.md` is the only shared status file. Each PR edits only its own row and section, so merges stay clean. After a PR merges, set its row to `merged`.
- The agent waits for your "go" at step 3 (review gate).
