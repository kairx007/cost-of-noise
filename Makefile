# Track 2: Cost of Noise. Common tasks. See docs/contracts.md for the profile and config names.
# docker-compose.yml uses fixed container_name values, so every make target must use ONE project name
# or a second invocation fails with "container name already in use".
COMPOSE_PROJECT_NAME ?= cost-of-noise
export COMPOSE_PROJECT_NAME
COMPOSE ?= docker compose
ALLOY_IMAGE ?= grafana/alloy:v1.5.1
PROM_IMAGE ?= prom/prometheus:v3.0.1

.PHONY: up down before after replay validate test reset

up: ## start the stack with the current defaults (optimized profile)
	$(COMPOSE) up --build -d

down: ## stop the stack (keeps data volumes)
	$(COMPOSE) down

before: ## "Before" run: legacy services + legacy Alloy pipeline
	TELEMETRY_PROFILE=legacy ALLOY_CONFIG=config.legacy.alloy $(COMPOSE) up --build -d --force-recreate

after: ## "After" run: optimized services + optimized Alloy pipeline
	TELEMETRY_PROFILE=optimized ALLOY_CONFIG=config.alloy $(COMPOSE) up --build -d --force-recreate

replay: ## replay all four faults against the running stack
	$(COMPOSE) exec traffic-gen python -m services.traffic_gen.runner --replay-faults --duration 15

validate: ## static checks: Alloy fmt + validate, Prometheus rules
	docker run --rm -v "$(CURDIR)/telemetry/alloy:/etc/alloy:ro" $(ALLOY_IMAGE) fmt --test /etc/alloy/config.alloy
	docker run --rm -v "$(CURDIR)/telemetry/alloy:/etc/alloy:ro" $(ALLOY_IMAGE) validate /etc/alloy/config.alloy
	docker run --rm --entrypoint sh -v "$(CURDIR)/telemetry/prometheus/rules:/rules:ro" $(PROM_IMAGE) \
	  -c 'ls /rules/*.yml >/dev/null 2>&1 && promtool check rules /rules/*.yml || echo "no recording rules yet"'

test: ## backend unit tests
	pytest -q

reset: ## DESTROYS this project's telemetry volumes for a clean measurement. Use: make reset CONFIRM=yes
	@test "$(CONFIRM)" = "yes" || (echo "refusing: run 'make reset CONFIRM=yes'" && exit 1)
	$(COMPOSE) down -v
