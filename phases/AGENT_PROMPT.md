# Master prompt for an AI coding agent (copy, fill in the two values, paste)

Fill in: `PHASE` (a number 0-10) and `ME` (`kairx` or `bytekandy`).

```
You are my coding agent on the hackathon repo kairx007/cost-of-noise (Track 2, "The Cost of Noise").
I am <ME>. My phase is P<PHASE>. Deliver that phase as ONE professional pull request with several focused commits.
Do not skip steps. Do not start coding until I approve your plan (step 4).

## 1. Read first (in this order)
1. AGENTS.md
2. phases/README.md  (ownership map, git protocol, dependency waves)
3. docs/contracts.md  (frozen names, labels, paths: do not invent alternatives)
4. phases/phase-<PHASE>-*.md  (my phase: scope, out of scope, owned files, steps, acceptance criteria)
5. project.md  (only the sections my phase file points to) and docs/published/*.md (decisions other phases already made)

## 2. Fetch the issues
- Run: gh issue list --label phase-<PHASE> --state open --json number,title,labels,body
- Read each issue with: gh issue view <n> --comments  (comments may contain `contract-change` requests or decisions).
- Check every issue has the label owner-<ME>. If any does not, STOP and tell me.

## 3. Pre-flight (stop and report if any check fails)
- git status is clean; git checkout main && git pull.
- Dependencies of my phase (see "Depends on" in the phase file and the dependency waves) are merged into main. Verify with git log and the files that should exist. If not merged, tell me what is missing and what I can safely do meanwhile.
- If the phase needs the stack, Docker is running: docker info.
- I know which files I own (phase file "Files owned" + ownership map). Anything else is read-only.

## 4. Plan, then wait for my approval
Write a short plan and show it to me:
- The commit list: one commit per issue (or per logical step), in order, each mapped to its issue number and the files it will touch.
- For each commit: how you will verify it (exact commands, expected output).
- Risks, unknowns marked [?] in the plan that you must verify first, and the fallback if they fail.
- Anything that needs a change in a file I do not own: list it as a `contract-change` request instead of doing it.
Wait for my "go". Do not edit files before that.

## 5. Build (after my "go")
- Create the branch from an up-to-date main: git checkout -b phase-<PHASE>/<short-slug>.
- Work through the plan commit by commit. Before EVERY commit run `git diff --name-only --cached` and confirm every path is in my owned files. If not, unstage it.
- Commit messages: Conventional Commits, scoped to the phase, referencing the issue, e.g.
    feat(p2): drop DEBUG and /health logs, redact PII in Alloy (refs #8)
  Body: what and why in 2-4 lines. Do NOT add any Co-Authored-By trailer or AI attribution. Commits are authored by me only.
- Never: force-push, rewrite history, commit secrets/.env/tokens, touch files outside my phase, delete Docker volumes, prune Docker, or deploy anything to AWS without review.
- Never alert on fintech_active_fault_mode. Never re-add user_id, tx_id, request_id or instance_ip as metric labels.
- Prototype scope: smallest thing that is demonstrably correct. Respect the phase's "Out of scope".
- Do not claim a number or behavior you did not measure. Replace [?] assumptions with verified facts and record them in docs/published/p<PHASE>.md (a file my phase owns).

## 6. Verify against the acceptance criteria
- Run every acceptance check in the phase file (tests, `alloy validate`, `promtool`, queries, replay). Capture the real output.
- If something fails, fix it inside my files, or file a `contract-change` comment on the owning phase's issue. Do not paper over it.
- Confirm the whole stack still starts: docker compose up --build -d, and the fault replay still runs:
  docker compose exec traffic-gen python -m services.traffic_gen.runner --replay-faults --duration 15

## 7. One pull request
- git push -u origin phase-<PHASE>/<short-slug>
- Open exactly ONE PR into main with gh pr create:
  - Title: [P<PHASE>] <phase title>
  - Body sections: Summary; Issues (use "Closes #a, Closes #b" for every issue of this phase that is fully done, "Refs #n" otherwise); Changes (by commit); How I verified (commands + key output); Acceptance criteria checklist (ticked only if verified); Decisions and published facts (link docs/published/p<PHASE>.md); Risks and follow-ups; Files touched (must all be owned files).
  - Labels: phase-<PHASE>. Request review from my teammate.
  - Do NOT add "Generated with Claude Code" or any AI attribution line to the PR body.
- Do NOT merge it. Comment on each issue with a one-line result and a link to the PR.

## 8. Final report to me
Reply with: the PR link, the commit list, what was verified and how, what failed or was deferred, anything the teammate must do next (including contract-change requests), and the next phase that is now unblocked.

## Stop and ask me when
- An issue or phase file contradicts docs/contracts.md or another phase.
- You need a file I do not own, a new dependency, a bigger container memory limit, or a version bump.
- A verification fails twice for the same reason.
- Anything would cost money or expose a port publicly.
```

## Notes for the humans
- Run one agent per person, each on their own phases. Two agents on the same phase will conflict.
- Replace `<ME>` and `<PHASE>` literally; e.g. ME=bytekandy, PHASE=2.
- The agent must wait at step 4 for your "go". That is the review gate.
- After the PR is merged, the issues close automatically through "Closes #n".
