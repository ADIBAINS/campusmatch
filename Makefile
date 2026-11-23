.PHONY: setup up down migrate seed test test-fixture test-e2e eval eval-live sync replay demo benchmark explain fetch-model fetch-cross-encoder embed fixture-close

UV ?= uv
RUN = PYTHONPATH=backend:. $(UV) run --frozen
CLI = $(RUN) python -m campusmatch.cli
COMPOSE ?= docker compose
NPM_FLAGS ?=
EVAL_ARGS ?=
REASON ?=
TEST_DATABASE_URL ?= postgresql+psycopg://campusmatch:campusmatch@127.0.0.1:5432/campusmatch

setup:
	@test -f .env || { install -m 600 .env.example .env; if [ "$(PORTABLE)" = 1 ]; then sed -i 's|^DATABASE_URL=.*|DATABASE_URL=sqlite:///.state/fixture.db|' .env; fi; }
	$(UV) sync --frozen
	npm --prefix web ci $(NPM_FLAGS)

up:
ifeq ($(PORTABLE),1)
	./scripts/portable-up.sh
else
	$(COMPOSE) up -d --build
endif

down:
	$(COMPOSE) down

migrate:
	$(CLI) migrate

seed:
	$(CLI) seed

test:
	TEST_DATABASE_URL="$(TEST_DATABASE_URL)" $(RUN) pytest $(PYTEST_ARGS)
	npm --prefix web run check

test-fixture:
	TEST_DATABASE_URL= $(RUN) pytest $(PYTEST_ARGS)
	npm --prefix web run check

test-e2e:
	npm --prefix web run test:e2e

eval:
	$(RUN) python -m evals.run offline $(EVAL_ARGS)

eval-live:
	$(RUN) python -m evals.run live $(EVAL_ARGS)

sync:
	@test -n "$(BOARD)" || { echo "Set BOARD to a token in GREENHOUSE_BOARDS."; exit 2; }
	$(CLI) sync "$(BOARD)" --output ".state/live-source-$(BOARD).json"

replay:
	@test -n "$(JOB)" -a -n "$(REASON)" || { echo "Provide JOB and REASON."; exit 2; }
	$(CLI) replay "$(JOB)" --reason "$(REASON)"

demo:
	$(RUN) python -m evals.run demo $(EVAL_ARGS)

benchmark:
	$(RUN) python -m evals.benchmark $(BENCHMARK_ARGS)

explain:
	$(CLI) explain --output "$(or $(OUTPUT),.state/query-plan.md)"

fetch-model:
	$(UV) pip install -r backend/requirements-models.txt
	$(CLI) fetch-model

fetch-cross-encoder:
	$(UV) pip install -r backend/requirements-models.txt
	$(CLI) fetch-cross-encoder

embed:
	$(CLI) embed

fixture-close:
	$(CLI) close-fixture-e

.PHONY: gate-p1
gate-p1:
	bash scripts/fresh-postgres.sh bash scripts/gate-p1.sh

.PHONY: corpus models eval-label gate-p2
corpus:
	$(RUN) python -m campusmatch.ingest.corpus

models: fetch-model

eval-label:
	$(MAKE) eval EVAL_ARGS='--gold --ranker keyword --ranker vector --ranker hybrid --output .state/p2-label $(EVAL_ARGS)'
ifdef ANNOTATE
	$(RUN) python -m evals.annotate .state/p2-label/review/review-relevance.csv "$(ANNOTATE)"
endif

gate-p2:
	$(MAKE) test
	$(MAKE) eval EVAL_ARGS='--output .state/p2-regression'
	$(MAKE) eval-label

.PHONY: digest gate-p3
digest:
	$(CLI) digest

gate-p3:
	$(MAKE) test
	$(MAKE) eval EVAL_ARGS='--output .state/p3-agent'
	$(RUN) python scripts/fixture_browser.py
	@echo "PENDING: live-provider smoke requires credentials and authorization for paid calls."

.PHONY: gate-p4
gate-p4:
	$(MAKE) test
	$(RUN) python -m evals.calibration $(CALIBRATION_ARGS)
	$(MAKE) corpus

.PHONY: gate-p5 ci-eval
ci-eval:
	bash scripts/ci-eval.sh

gate-p5:
	$(MAKE) test
	$(MAKE) ci-eval
	TEST_DATABASE_URL="$(TEST_DATABASE_URL)" $(RUN) pytest backend/tests/test_m5.py backend/tests/test_m4.py -q
	OPENBLAS_NUM_THREADS=1 $(MAKE) benchmark BENCHMARK_ARGS='--engine pgvector --sizes 1000 --queries 3 --output .state/p5-smoke'

.PHONY: gate-p6 pilot
gate-p6:
	bash scripts/fresh-postgres.sh bash scripts/gate-p6.sh

PILOT_CSV ?= docs/pilot-observations.csv
pilot:
	$(RUN) python -m evals.pilot "$(PILOT_CSV)"
