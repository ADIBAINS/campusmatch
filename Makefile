.PHONY: setup up down migrate seed test test-fixture test-e2e eval eval-live sync replay reparse demo benchmark explain fetch-model fetch-cross-encoder embed fixture-close

UV ?= uv
RUN = PYTHONPATH=backend:. $(UV) run --frozen
CLI = $(RUN) python -m campusmatch.cli
COMPOSE ?= docker compose
NPM_FLAGS ?=
EVAL_ARGS ?=
REASON ?=
REPARSE_ARGS ?= --dry-run
PROVIDER ?= greenhouse
CI_EVAL_BASE_REF ?= 733058a894b2658513db0de67889476de2745e60
CI_EVAL_BASELINE ?= .state/ci-main/offline.json
CI_NDCG_MARGIN ?= 0.02
TEST_DATABASE_URL ?= postgresql+psycopg://campusmatch:campusmatch@127.0.0.1:5432/campusmatch

setup:
	@test -f .env || { install -m 600 .env.example .env; if [ "$(PORTABLE)" = 1 ]; then sed -i 's|^DATABASE_URL=.*|DATABASE_URL=sqlite:///.state/fixture.db|' .env; fi; }
	$(UV) sync --frozen --inexact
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

.PHONY: lint eval-baseline eval-ci gate-p5 gate-p6 pilot-report coverage
lint:
	$(UV) run --frozen ruff check --select E9,F63,F7,F82 backend evals
	@for script in scripts/*.sh; do bash -n "$$script" || exit; done

eval-baseline:
	bash scripts/eval-baseline.sh "$(CI_EVAL_BASE_REF)" "$(dir $(CI_EVAL_BASELINE))"

eval-ci:
	$(MAKE) eval EVAL_ARGS='--ranker keyword --ranker vector --ranker hybrid --output .state/ci-eval'
	$(RUN) python -m evals.ci_gate "$(CI_EVAL_BASELINE)" .state/ci-eval/offline.json --margin "$(CI_NDCG_MARGIN)"

gate-p5:
	bash scripts/gate-p5.sh

gate-p6:
	bash scripts/gate-p6.sh

pilot-report:
	$(RUN) python -m evals.pilot $(if $(PILOT_OBSERVATIONS),--observations "$(PILOT_OBSERVATIONS)")

coverage:
	$(RUN) python -m evals.coverage $(COVERAGE_ARGS)

sync:
	@test -n "$(BOARD)" || { echo "Set BOARD to an allowlisted board token."; exit 2; }
	$(CLI) sync "$(BOARD)" --provider "$(PROVIDER)" --output ".state/live-source-$(BOARD).json"

replay:
	@test -n "$(JOB)" -a -n "$(REASON)" || { echo "Provide JOB and REASON."; exit 2; }
	$(CLI) replay "$(JOB)" --reason "$(REASON)"

reparse:
	$(CLI) reparse $(REPARSE_ARGS)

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

.PHONY: gate-p1 gate-p2 gate-p3 gate-p4 corpus models eval-label digest build-static verify-links verification-sample verification-report
gate-p1:
	bash scripts/gate-p1.sh

gate-p2:
	bash scripts/gate-p2.sh

gate-p3:
	bash scripts/gate-p3.sh

gate-p4:
	bash scripts/gate-p4.sh

verify-links:
	$(CLI) verify-links $(LINK_ARGS)

verification-sample:
	$(RUN) python -m evals.verification --export "$(or $(VERIFICATION_SAMPLE),.state/p4-review/verification-calibration.csv)" $(VERIFICATION_ARGS)

verification-report:
	$(RUN) python -m evals.verification $(VERIFICATION_ARGS)

digest:
	$(CLI) digest

build-static:
	CAMPUSMATCH_STATIC_EXPORT=1 NEXT_TELEMETRY_DISABLED=1 npm --prefix web run build

corpus:
	$(CLI) corpus $(CORPUS_ARGS)

models: fetch-model

eval-label:
	$(RUN) python -m evals.run offline --p2 --corpus live --encoder local --output .state/p2-review $(EVAL_ARGS)

.PHONY: bot-sim bot-poll bot-webhook gate-telegram
bot-sim:
	@TELEGRAM_MODE=fake UV_OFFLINE=1 $(RUN) python -m campusmatch.channels.cli simulate

bot-poll:
	@TELEGRAM_MODE=polling $(RUN) python -m campusmatch.channels.cli poll

bot-webhook: export TELEGRAM_WEBHOOK_URL = $(URL)
bot-webhook:
	@TELEGRAM_MODE=webhook $(RUN) python -m campusmatch.channels.cli webhook

gate-telegram:
	bash scripts/gate-telegram.sh
