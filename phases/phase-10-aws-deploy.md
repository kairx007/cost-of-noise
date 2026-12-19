# Phase 10: AWS deployment (single-node prototype)

**Owner:** A (kairx) | **Priority:** should | **Time box:** 75 min | **Depends on:** P0 for the stack; a working optimized stack (I1) for the smoke test. The infrastructure files can be written in parallel from the start. | **Unblocks:** a shareable demo URL, a backup for the live demo

## Goal
Run the exact same Docker Compose stack on one AWS EC2 instance, so judges (and the team) can open the dashboards from anywhere and we have a backup if the laptop fails.
It is a **prototype deployment**, not production: one node, one region, easy to create and easy to destroy.

## Design decisions (do not expand scope)
- **One EC2 instance running `docker compose`.** No ECS/EKS, no managed Grafana/Prometheus: the point is that the *Alloy pipeline* is what is being judged, and it must be the same code as the laptop.
- **Region:** `ap-south-1` (Mumbai) by default, a parameter. **Instance:** `t3a.large` (2 vCPU, 8 GB) is enough for the optimized stack (container limits sum to about 2.3 GB). Use `t3a.xlarge` (16 GB) if you also want to run the `legacy` profile or the recorder. Check current pricing before relying on a cost figure. `[?]`
- **Infrastructure as code:** one CloudFormation template (`deploy/aws/cloudformation.yaml`), because it needs no extra tooling and tears down with a single command. (CDK is acceptable if the team prefers, but keep it to one stack.)
- **Access:** shell via **SSM Session Manager** (no SSH port, no key pair). Only HTTPS to the public internet.
- **Exposure:** public: Caddy on 443 serving **Grafana** and the **KuberPay UI**. Private (loopback or Docker network only): Prometheus, Loki, Tempo, Alloy UI/OTLP, the three services' ports, `/admin/fault`, `/metrics`. Judges inject faults over an SSM port-forward to `:8011`, or from the laptop, not over the public internet.
- **Secrets:** no secrets in git. The Grafana admin password and the service-account token are generated on the instance (or read from SSM Parameter Store) and written to an untracked `.env`. **`admin/admin` must not be used on a public URL.**
- **Cost guard:** an auto-stop timer (`AutoStopHours` parameter, default 8) so a forgotten instance does not run for days, and a one-command teardown.

## In scope
1. `deploy/aws/cloudformation.yaml`: parameters (`InstanceType`, `AutoStopHours`, `AllowedHttpsCidr`, `RepoUrl`, `RepoRef`, optional `DomainName`), a security group with **only** 443 (and 80 for the certificate challenge if a domain is used) from `AllowedHttpsCidr`, an IAM role with `AmazonSSMManagedInstanceCore` only, a gp3 root volume (30-40 GB), the instance with Ubuntu 24.04 (resolved via the public SSM parameter, not a hard-coded AMI), instance-initiated-shutdown behavior `stop`, and outputs (instance id, public DNS/IP, the SSM connect command, the Grafana URL).
2. `deploy/aws/userdata.sh`: install Docker and the compose plugin, clone the repo at `RepoRef`, generate secrets into `.env`, `docker compose -f docker-compose.yml -f docker-compose.aws.yml up --build -d`, then schedule the auto-stop (`shutdown -h +N`). Builds happen **on the instance** (no arm64/amd64 mismatch from Mac-built images).
3. `docker-compose.aws.yml` (override file; the base `docker-compose.yml` stays untouched): binds every published port to `127.0.0.1`, adds a **Caddy** service (HTTPS, reverse proxy `/` to the frontend and `/grafana` or a subdomain to Grafana), sets Grafana `GF_SERVER_ROOT_URL`, disables anonymous access, and reads the admin password from `.env`.
4. `deploy/aws/deploy.sh` and `deploy/aws/teardown.sh`: thin wrappers around `aws cloudformation deploy` and `delete-stack` (with a confirmation prompt on teardown), plus `deploy/aws/smoke_test.sh`.
5. `deploy/aws/README.md`: prerequisites (AWS account, CLI configured, region), deploy steps, the SSM port-forward commands for Grafana/gateway, how to run `make after` and the replay on the instance, how to stop and destroy, estimated cost per hour with a "verify current pricing" note, and a security checklist.
6. `deploy/aws/smoke_test.sh` checks: UI returns 200 over HTTPS; Grafana login works with the generated password; Prometheus has samples (via SSM or on-box `curl`); Loki and Tempo have data; **`/admin/fault` and `:9090`/`:3100`/`:3200`/`:12345` are not reachable from the internet** (negative test).

## Out of scope
- Kubernetes, ECS/Fargate, Amazon Managed Grafana/Prometheus, CloudWatch ingestion, load balancers, multi-AZ, autoscaling, backups, a CI/CD pipeline.
- Moving or changing `docker-compose.yml`, any `telemetry/**` file, or the application code. If the stack needs a change to run on AWS, add it to `docker-compose.aws.yml` only or file a `contract-change`.
- Persisting data across `destroy` (the prototype is disposable; `reports/*.json` in git is the durable record).
- A custom domain and TLS certificate beyond what Caddy does automatically (optional if a domain is available; otherwise use the instance's public DNS name with Caddy's internal CA or HTTP behind the allow-list, and say so in the README).
- Running the AWS deployment as the **primary** demo. The laptop is primary; AWS is a backup and a shareable link.

## Files owned
`deploy/aws/**`, `docker-compose.aws.yml`, `docs/published/p10.md`.

## Steps
1. Branch `phase-10/aws-deploy`. Confirm you have an AWS account, the CLI configured (`aws sts get-caller-identity`), and the target region. **Do not run `deploy.sh` until the template has been reviewed by the other person**: creating the stack costs money and opens HTTPS to `AllowedHttpsCidr`.
2. Write and lint the template (`aws cloudformation validate-template`, `cfn-lint` if available).
3. Write `userdata.sh` and test it on a throwaway instance or in a local Ubuntu VM first.
4. Write `docker-compose.aws.yml`; verify locally with `docker compose -f docker-compose.yml -f docker-compose.aws.yml config --quiet`.
5. Deploy with a **restrictive** `AllowedHttpsCidr` (your own IP, then widen deliberately). Run the smoke test. Run `make after` and one replay on the instance.
6. Record the public URL, the measured boot-to-ready time and the hourly cost in `docs/published/p10.md`. Tear down when not demoing.

## Acceptance criteria
- `deploy.sh` brings up a working stack in under about 15 minutes; `teardown.sh` removes everything it created.
- From the internet only HTTPS is reachable; the smoke test's negative checks pass (no `/admin`, no `/metrics`, no database ports).
- Grafana on AWS shows the same dashboards and alerts as the laptop, with data after a replay.
- No credentials, tokens or account ids are committed; `.env` is untracked.
- The instance stops itself after `AutoStopHours`.

## Risks and fallbacks
- Corporate/venue network blocks outbound pulls on the instance: pre-pull and note it, or use a larger instance with a local build cache.
- Out of memory with the legacy profile: use `t3a.xlarge`, or only run `optimized` on AWS (the before numbers come from the laptop run, committed in `reports/`).
- Certificate issuance fails without a domain: serve over the instance DNS name with Caddy's internal certificate and tell judges to accept it, or restrict by CIDR over plain HTTPS using a self-signed certificate.
- Account quotas or permissions block creation: fall back to a laptop-only demo; this phase is not required by the brief.
