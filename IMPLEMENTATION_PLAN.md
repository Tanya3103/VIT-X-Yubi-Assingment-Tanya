# Implementation Plan
## Problem 5: Autonomous Portfolio Management System

**References:** [PRD.md](file:///D:/TanyaProject/PRD.md) | [TRD.md](file:///D:/TanyaProject/TRD.md)  
**Date:** December 4, 2026  

---

## Phase 1: Project Scaffolding & Pinned Environment
**Goal:** Establish the exact repository structure, pinned dependencies, and containerization baseline.

- **Tasks:**
  1. Create `pyproject.toml` and `requirements.txt` with exact pinned versions (`numpy==1.26.4`, `scipy==1.13.1`, `pandas==2.2.2`, `pydantic==2.7.4`, `pytest==8.2.2`, `hypothesis==6.103.1`).
  2. Create `Dockerfile` (`python:3.11-slim`) and `Makefile` (`run`, `test`, `benchmark`, `docker-build`, `docker-run`).
  3. Initialize `src/` package structure (`core/`, `agents/`, `simulation/`, `metrics/`) and `tests/` directory.
- **Verification:**
  - `python --version` and `pip install -r requirements.txt` succeed cleanly (or Docker build succeeds).

---

## Phase 2: Core Domain Models & Exceptions (`src/core/`)
**Goal:** Define strict, validated data contracts shared across all agents.

- **Tasks:**
  1. `src/core/enums.py`: `RiskProfile`, `AssetClass`, `MarketRegime`, `OrderSide`, `DecisionStatus`, `ViolationCode`.
  2. `src/core/exceptions.py`: `ComplianceBreachError`, `LedgerInvariantError`, `InvalidMarketDataError`.
  3. `src/core/models.py`: Pydantic v2 models for `Asset`, `MarketState`, `IPSConstraints`, `CashFlowEvent`, `ClientAccount`, `ProposedOrder`, `ComplianceDecision`, `Fill`, `DailySnapshot`, and `SimulationReport`.
- **Verification:**
  - `tests/test_unit_models.py` passes schema validation, boundary checks, and invalid-input rejection tests.

---

## Phase 3: Simulation Universe, Market Generator & Client Generator (`src/simulation/`)
**Goal:** Build realistic, dynamic, out-of-sample-capable market and client data generators with zero hardcoded lookup tables.

- **Tasks:**
  1. `src/simulation/universe.py`: 12-asset multi-class universe (Equities, Sovereign/IG/HY Bonds, T-Bills, Gold, Cash) with risk tiers, sectors, ESG flags, and yields.
  2. `src/simulation/market_gen.py`: Seeded Markov regime-switching correlated return generator (`BULL`, `NORMAL`, `HIGH_VOL`, `BEAR_DRAWDOWN`) with dividends/coupons and an adversarial shock injector (flash crash, 3× vol spike, correlation-to-1). Also support loading external CSV/JSON price feeds for out-of-sample testing.
  3. `src/simulation/client_gen.py`: Deterministic generator for 50 heterogeneous client accounts across all 5 risk profiles, varied AUMs, ESG/sector exclusions, concentration/turnover limits, and scheduled cashflows.
- **Verification:**
  - Unit tests confirming 50 distinct accounts, positive prices, valid correlation matrices, and deterministic reproducibility under fixed seeds.

---

## Phase 4: Multi-Agent System (`src/agents/`)
**Goal:** Implement the decoupled multi-agent pipeline with strict separation between alpha generation and compliance enforcement.

- **Tasks:**
  1. `src/agents/market_agent.py`: Point-in-time `MarketState` builder using EWMA + shrinkage covariance ($\alpha = 0.15$) and rolling volatility/drawdown regime classification (strictly `t <= current_day`).
  2. `src/agents/allocation_agent.py`: Triggered rebalance detector + SLSQP constrained convex optimizer (risk-return + turnover penalty, regime-scaled $\lambda$, drawdown de-risking) with deterministic inverse-volatility risk-parity fallback.
  3. `src/agents/compliance_agent.py`: Two-stage deterministic guardrail validator (`ComplianceAgent`) enforcing:
     - Excluded tickers/sectors & ESG rules
     - Asset risk-tier suitability
     - Single-asset & equity concentration caps
     - Minimum cash reserve floor (`cash_after >= min_cash_weight * NAV`)
     - No shorting / no negative cash
     - Daily turnover cap & ex-ante portfolio volatility ceiling
     - Automatic safe clipping/rejection + post-trade assertion.
  4. `src/agents/execution_agent.py`: Sell-before-buy execution with regime-dependent slippage + commissions and atomic ledger conservation checks.
  5. `src/agents/orchestrator.py`: Daily 50-account coordinator collecting decisions, fills, audit trails, and per-agent latency telemetry.
- **Verification:**
  - `tests/test_compliance.py` passes every `ViolationCode` rejection/clipping scenario.

---

## Phase 5: Metrics, Telemetry & End-to-End Runner (`src/metrics/`, `src/simulation/runner.py`, `src/main.py`)
**Goal:** Wire the full 50-account, 504-day simulation with quantitative performance analytics and structured reporting.

- **Tasks:**
  1. `src/metrics/performance.py`: Annualized return, volatility, Sharpe, Sortino, Max Drawdown, Calmar, turnover, and equal-weight/60-40 benchmark comparison.
  2. `src/metrics/telemetry.py`: Track total runtime, throughput (account-days/sec), and p50/p95/p99 latency per agent.
  3. `src/simulation/runner.py` & `src/main.py`: CLI entrypoint supporting `--accounts 50 --days 504 --seed 42 [--adversarial]` and exporting a structured JSON/Markdown report (`artifacts/report.json`).
- **Verification:**
  - `python -m src.main` completes 50 accounts × 504 days in `< 15s` with `Total Compliance Breaches: 0`.

---

## Phase 6: Comprehensive Test & Invariant Suite (`tests/`)
**Goal:** Prove correctness, invariants, edge-case resilience, adversarial generalization, and performance SLAs.

- **Tasks:**
  1. `tests/test_invariants.py`: Full 50-account × 504-day invariant suite + `hypothesis` property-based tests asserting `breach_count == 0`, `NAV == cash + holdings_value`, `cash >= cash_floor`, `qty >= 0`, and point-in-time causality.
  2. `tests/test_edge_cases.py`: 100% equity-restricted account, sudden 30% withdrawal, tiny AUM, stale/NaN price tick recovery.
  3. `tests/test_adversarial.py`: Out-of-sample `-15%` flash crash, `3x` vol spike, correlation-to-1 shock—asserting 0 breaches and controlled drawdown.
  4. `tests/test_performance.py`: Assert full 50×504 simulation completes well under the 3-minute limit (target `< 30s` in CI/container).
- **Verification:**
  - `pytest -v` passes 100% of tests with zero skipped or relaxed assertions.

---

## Phase 7: Documentation, Docker Verification & Submission Freeze
**Goal:** Finalize challenge-compliant documentation, verify one-command execution, and prepare for Git freeze.

- **Tasks:**
  1. Write `README.md` with architecture diagram, setup, and one-command execution (`make run` and `docker run`).
  2. Write `SUBMISSION.md` strictly **≤ 800 words** following all 8 required sections (including real empirical benchmarks from Phase 5/6 and the mandatory **AI Assistance Audit Log**).
  3. Run end-to-end verification: `make test` and `make run` (and `docker build` + `docker run` if Docker is available).
  4. Verify word count of `SUBMISSION.md`, clean up any temporary files, and confirm exact commit readiness prior to **Sunday, 5:00 PM IST**.
