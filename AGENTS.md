# Instructions for AI coding agents working in this repo

This is a hackathon prototype (Track 2, "The Cost of Noise"). Two people, each with an AI agent, work in parallel.

1. Read `docs/published/TRACK.md` first (status, handoffs, published facts), then **only your phase file** in `phases/`. Open `phases/README.md` and `docs/contracts.md` only for the parts they are cited for. Update your own row and section in `TRACK.md` in your PR.
2. **Edit only the files your phase owns** (listed in your phase file and in the ownership map in `phases/README.md`).
   Never edit another phase's files. If you need a change there, comment on that phase's GitHub issue with the label `contract-change`.
3. Names, labels, metric names, span attributes, env vars, ports and file paths are fixed in `docs/contracts.md`. Do not invent alternatives.
   If something must be decided late, write it in `docs/published/<your-phase>.md`.
4. Work on branch `phase-<n>/<slug>`. Do not force-push. Do not commit secrets or `.env`.
5. Prototype scope: smallest thing that is demonstrably correct. Stay inside your phase's "In scope" list. Do not do its "Out of scope" list.
6. Do not alert on `fintech_active_fault_mode`. Do not re-add the labels `user_id`, `tx_id`, `request_id`, `instance_ip` to any metric.
7. Never claim a number you did not measure. Unverified items are marked `[?]` in the plans: check them before relying on them.
8. Do not delete Docker volumes or prune Docker.
