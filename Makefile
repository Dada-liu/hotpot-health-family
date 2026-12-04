.PHONY: help venv env dev test lint typecheck fmt migrate revision db-up db-down up down logs eval-fast eval eval-compare seed-dict seed-demo backup clean perf perf-real

PY := $(CURDIR)/.venv/bin/python
PIP := $(CURDIR)/.venv/bin/pip
PYTHON ?= $(shell command -v python3.12 2>/dev/null || command -v python3)
BACKEND := backend
COMPOSE := docker compose

help:
	@echo "make venv        创建虚拟环境并安装依赖"
	@echo "make db-up       仅启动 PostgreSQL（127.0.0.1:55432）"
	@echo "make migrate     执行 Alembic 迁移"
	@echo "make dev         启动 API（:8000，热重载）"
	@echo "make worker      启动任务 worker（异步解析 / 提醒巡检）"
	@echo "make rerank      启动重排服务（:8082，M3，权重只在本进程加载）"
	@echo "make test        运行全部测试（无数据库时集成测试自动跳过）"
	@echo "make lint/typecheck/fmt"
	@echo "make up/down     起停全栈（api + web + db）"
	@echo "make eval-fast   50 条评测的快速子集（M1 起可用）"
	@echo "make perf        首字/P95 延迟门禁（假模型，量流水线开销）"
	@echo "make perf-real   同上的真模型版本，只作参考"
	@echo "make seed-dict   补齐内置指标词典（幂等，不覆盖已有项）"
	@echo "make seed-demo   给当前家庭补齐五口之家的 demo 成员"

venv:
	$(PYTHON) -m venv .venv
	$(PIP) install -U pip
	$(PIP) install -e "$(BACKEND)[dev]"

env:
	@test -f .env || (cp .env.example .env && echo "已生成 .env，请修改 FHK_SECRET_KEY")
	@test -f .env && echo ".env 就绪"

dev: env
	cd $(BACKEND) && $(PY) -m uvicorn app.main:app --reload --port 8000

worker: env
	cd $(BACKEND) && $(PY) -m app.jobs.worker

rerank:
	cd models/rerank && $(PY) -m uvicorn server:app --host 127.0.0.1 --port 8082

test:
	cd $(BACKEND) && $(PY) -m pytest

lint:
	$(PY) -m ruff check $(BACKEND)

fmt:
	$(PY) -m ruff check --fix $(BACKEND)
	$(PY) -m ruff format $(BACKEND)

typecheck:
	cd $(BACKEND) && $(PY) -m mypy app

migrate: env
	cd $(BACKEND) && $(PY) -m alembic upgrade head

revision: env
	@read -p "迁移说明: " msg; cd $(BACKEND) && $(PY) -m alembic revision -m "$$msg"

db-up:
	$(COMPOSE) up -d db
	@echo "等待数据库就绪..."
	@until $(COMPOSE) exec -T db pg_isready -U fhk -d fhk >/dev/null 2>&1; do sleep 1; done
	@echo "PostgreSQL 就绪：127.0.0.1:55432"

db-down:
	$(COMPOSE) stop db

up: env
	$(COMPOSE) up -d --build
	@echo "web: http://127.0.0.1:5173  api docs: http://127.0.0.1:8000/api/docs"

down:
	$(COMPOSE) down

logs:
	$(COMPOSE) logs -f --tail=100

eval-fast:
	cd $(BACKEND) && $(PY) -m pytest -q tests/integration/test_eval_m1.py

eval:
	cd $(BACKEND) && $(PY) -m eval.runner --gate

BASE ?= eval/baseline/m6.json

eval-compare:
	cd $(BACKEND) && $(PY) -m eval.runner --compare $(BASE)

RUNS ?= 20

perf:
	cd $(BACKEND) && $(PY) -m eval.latency --gate --runs $(RUNS)

perf-real:
	cd $(BACKEND) && $(PY) -m eval.latency --real --runs $(RUNS)

seed-dict: env
	cd $(BACKEND) && $(PY) -c "from app.core.db import get_session_factory; from app.ingest.seed import seed_analytes; s = get_session_factory()(); print('analytes added:', seed_analytes(s)); s.close()"

seed-demo:
	$(PY) scripts/seed_demo.py

backup:
	./scripts/backup.sh

clean:
	rm -rf .venv frontend/node_modules frontend/dist .pytest_cache $(BACKEND)/.pytest_cache $(BACKEND)/.mypy_cache $(BACKEND)/.ruff_cache
