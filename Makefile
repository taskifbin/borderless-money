# xPay — one-command verification targets
# Judges: `make smoke` runs the whole gate on a fresh venv in <60s.

PY      := python3
VENV    := backend/.venv
VPY     := $(VENV)/bin/python

.PHONY: help setup smoke test test-financial test-roi eval-sanctions eval-rag scenarios ablation train-gnn run-backend run-frontend docker-build docker-up ci-local

help:
	@echo "make setup          - create venv + install lite requirements (fastapi layer)"
	@echo "make smoke          - fresh-venv import + end-to-end pipeline gate (Step 0)"
	@echo "make test           - stdlib unit tests (core + financial + ROI)"
	@echo "make test-financial - money/eligibility/quote-lifecycle edge cases"
	@echo "make test-roi       - ROI model hand-computed checks"
	@echo "make eval-sanctions - sanctions matcher benchmark: precision/recall/FPR/FNR (Step 1)"
	@echo "make eval-rag       - regulatory retrieval hit@k benchmark (Step 3)"
	@echo "make scenarios      - end-to-end scenarios A-H -> docs/evaluation_report.json"
	@echo "make ablation       - risk-model ablation: rule vs logistic vs boosted vs GCN (Step 2)"
	@echo "make train-gnn      - retrain the GNN checkpoint (writes ml/model.pt + eval.json)"
	@echo "make run-backend    - uvicorn on :8000"
	@echo "make run-frontend   - next dev on :3000"
	@echo "make docker-build   - build the full-system image (Step 6)"
	@echo "make docker-up      - docker compose up (backend + frontend)"
	@echo "make ci-local       - everything CI runs: smoke + test + evals + scenarios"

setup:
	$(PY) -m venv $(VENV)
	$(VENV)/bin/pip install --quiet -r backend/requirements-lite.txt

$(VENV)/.lite-installed:
	$(VENV)/bin/pip install --quiet -r backend/requirements-lite.txt && touch $@

smoke: $(VENV)/.lite-installed
	$(VPY) backend/tests/test_smoke.py

test:
	$(PY) backend/tests/test_core.py
	$(PY) backend/tests/test_financial.py
	$(PY) backend/tests/test_roi.py

test-financial:
	$(PY) backend/tests/test_financial.py

test-roi:
	$(PY) backend/tests/test_roi.py

eval-sanctions:
	$(PY) backend/evals/eval_sanctions.py

eval-rag:
	$(PY) backend/evals/eval_rag.py

scenarios: $(VENV)/.lite-installed
	$(VPY) backend/evals/eval_scenarios.py

ablation: $(VENV)/.lite-installed
	$(VPY) backend/ml/ablation.py

train-gnn: $(VENV)/.full-installed
	$(VPY) backend/ml/train_gnn.py

$(VENV)/.full-installed:
	$(VENV)/bin/pip install --quiet -r backend/requirements-full.txt && touch $@

run-backend:
	cd backend && .venv/bin/uvicorn app.main:app --port 8000

run-frontend:
	cd frontend && npm run dev

docker-build:
	docker build -t xpay-backend -f backend/Dockerfile backend

docker-up:
	docker compose up --build

ci-local: smoke test eval-sanctions eval-rag scenarios
	@echo "CI-equivalent local run: ALL GREEN"

up:
	docker compose up -d --build

seed:
	docker compose exec backend python scripts/seed_db.py

tunnel:
	./scripts/tunnel.sh
