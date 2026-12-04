# Technical Requirements Document (TRD)
## Problem 5: Autonomous Portfolio Management System

**Event:** Yubi Engineering Campus Challenge  
**Reference:** [PRD.md](file:///D:/TanyaProject/PRD.md)  
**Document Version:** 1.0  
**Date:** December 4, 2026  

---

## 1. Tech Stack & Dependency Pinning

To guarantee deterministic builds, fast numerical optimization, and container reproducibility (< 3 min build + run), the system will be built in **Python 3.11** with strictly pinned dependencies:

| Component | Technology / Library | Purpose |
| :--- | :--- | :--- |
| **Runtime** | Python `3.11-slim` (Docker) | Reproducible, lightweight execution environment |
| **Numerical & Optimization** | `numpy==1.26.4`, `scipy==1.13.1`, `pandas==2.2.2` | Vectorized market math, EWMA/Ledoit-Wolf covariance, SLSQP convex optimization |
| **Data Validation & Schemas** | `pydantic==2.7.4` | Strict runtime type enforcement, IPS & order schema validation |
| **Testing & Invariants** | `pytest==8.2.2`, `hypothesis==6.103.1` | Unit, edge-case, adversarial, and property-based invariant verification |
| **Packaging & Build** | `pyproject.toml` + `requirements.txt` (pinned) + `Dockerfile` + `Makefile` | Single-command build and execution (`make run` / `docker run`) |

> **No external LLM API calls in the hot simulation loop:** All agent reasoning, regime detection, optimization, and compliance verification run locally and deterministically in-process so that evaluation works offline in a sandboxed container with zero API latency or non-determinism.

---

## 2. Repository & Module Architecture

```text
yubi-challenge-/
├── README.md                  # Architecture diagram, setup, one-command execution
├── SUBMISSION.md              # Technical report (<= 800 words, 8 required sections)
├── PRD.md                     # Product Requirements Document
├── TRD.md                     # Technical Requirements Document (this file)
├── Dockerfile                 # Multi-stage or slim Python 3.11 container
├── Makefile                   # Targets: run, test, benchmark, docker-build, docker-run
├── pyproject.toml             # Pinned project metadata & pytest config
├── requirements.txt           # Exact pinned versions (pip install --no-cache-dir)
├── src/
│   ├── __init__.py
│   ├── main.py                # CLI entrypoint: runs 50-account 2-year simulation & outputs report
│   ├── core/
│   │   ├── __init__.py
│   │   ├── enums.py           # RiskProfile, AssetClass, MarketRegime, OrderSide, ViolationCode
│   │   ├── models.py          # Pydantic models: Asset, IPS, Account, Order, Fill, AuditRecord
│   │   └── exceptions.py      # Custom domain exceptions (ComplianceBreachError, LedgerInvariantError)
│   ├── agents/
│   │   ├── __init__.py
│   │   ├── market_agent.py    # Point-in-time MarketState, EWMA covariance, regime classifier
│   │   ├── allocation_agent.py# Constrained SLSQP optimizer + regime-adaptive risk scaling
│   │   ├── compliance_agent.py# Deterministic pre-trade & post-trade guardrail enforcer
│   │   ├── execution_agent.py # Slippage/fee model + atomic cash/position ledger
│   │   └── orchestrator.py    # Coordinates daily multi-agent loop across 50 accounts
│   ├── simulation/
│   │   ├── __init__.py
│   │   ├── universe.py        # Multi-asset universe definition (Equities, Bonds, Gold, Cash)
│   │   ├── market_gen.py      # Regime-switching correlated fat-tailed generator + shock injector
│   │   ├── client_gen.py      # Generates 50 heterogeneous client accounts & IPS profiles
│   │   └── runner.py          # End-to-end 504-day simulation runner + artifact exporter
│   └── metrics/
│       ├── __init__.py
│       ├── performance.py     # Sharpe, Sortino, Max Drawdown, Calmar, Turnover, Benchmark alpha
│       └── telemetry.py       # p50/p95/p99 agent latency, throughput (account-days/sec)
└── tests/
    ├── test_unit_models.py    # Schema validation, IPS bounds, fee/slippage math
    ├── test_compliance.py     # Every ViolationCode & clipping/rejection path
    ├── test_invariants.py     # 50-account 504-day zero-breach & ledger conservation proofs
    ├── test_edge_cases.py     # 100% restricted universe, 30% sudden withdrawal, stale/NaN prices
    ├── test_adversarial.py    # Flash crash (-15%), 3x vol spike, correlation-to-1 stress tests
    └── test_performance.py    # Runtime & latency SLA assertions
```

---

## 3. Core Data Models (`src/core/models.py`)

### 3.1 Asset & Market State
- **`Asset`**: `ticker: str`, `name: str`, `asset_class: AssetClass` (`EQUITY`, `SOVEREIGN_BOND`, `CORP_BOND`, `HIGH_YIELD`, `COMMODITY`, `CASH`), `sector: str`, `risk_tier: int` (`1` = lowest risk to `5` = highest), `esg_restricted_flag: bool`, `annual_yield: float`.
- **`MarketState` (Point-in-Time `t`)**:
  - `day: int` (`0..503`)
  - `prices: dict[str, float]` (strictly `<= t`)
  - `expected_returns: dict[str, float]` (annualized EWMA/shrinkage estimate)
  - `cov_matrix: np.ndarray` (`N × N` positive-semi-definite covariance matrix with shrinkage)
  - `regime: MarketRegime` (`BULL`, `NORMAL`, `HIGH_VOL`, `BEAR_DRAWDOWN`)
  - `market_vol: float`, `market_drawdown: float`

### 3.2 Client Account & IPS (`IPSConstraints`)
Each of the 50 accounts has a unique `account_id` (`ACC-001` .. `ACC-050`), `risk_profile: RiskProfile`, `initial_aum: float`, and `ips: IPSConstraints`:
- `max_risk_tier: int` (e.g., Conservative = `2`, Moderate = `3`, Balanced = `4`, Growth/Aggressive = `5`)
- `max_single_asset_weight: float` (e.g., `0.10` to `0.25`)
- `max_equity_weight: float` (e.g., Conservative = `0.25`, Aggressive = `0.90`)
- `min_cash_weight: float` (e.g., `0.02` to `0.15`)
- `max_portfolio_vol: float` (annualized volatility ceiling, e.g., `0.06` to `0.22`)
- `max_drawdown_limit: float` (triggers automatic de-risking when breached)
- `max_daily_turnover: float` (e.g., `0.15` to `0.35`, relaxed during emergency de-risking or withdrawal)
- `excluded_tickers: set[str]` & `excluded_sectors: set[str]` & `require_esg: bool`
- `rebalance_threshold: float` (drift trigger, e.g., `0.03`–`0.05`)

### 3.3 Orders, Compliance Decisions & Ledger
- **`ProposedOrder`**: `account_id`, `ticker`, `side: OrderSide` (`BUY` | `SELL`), `quantity: float`, `target_weight: float`, `estimated_price: float`.
- **`ComplianceDecision`**: `order: ProposedOrder`, `status: Literal["APPROVED", "CLIPPED", "REJECTED"]`, `approved_quantity: float`, `violations: list[ViolationCode]`, `reason: str`.
- **`Fill`**: `account_id`, `ticker`, `side`, `quantity`, `exec_price`, `commission`, `slippage_cost`, `net_cash_delta`.

---

## 4. Algorithmic & Agent Specifications

### 4.1 `MarketAgent` (Point-in-Time Intelligence)
- **Causality:** Only accesses `price_history[:t+1]`.
- **Covariance Estimation:** Exponentially Weighted Moving Average (EWMA, $\lambda = 0.94$) shrunk toward a diagonal variance matrix ($\alpha = 0.15$ Ledoit-Wolf style shrinkage) to ensure positive-definiteness even in short windows.
- **Regime Classification:**
  - Compute 21-day annualized market volatility $\sigma_{21}$ and 63-day rolling peak-to-trough drawdown $DD_{63}$.
  - `BEAR_DRAWDOWN` if $DD_{63} \le -0.10$; `HIGH_VOL` if $\sigma_{21} \ge 0.25$; `BULL` if 21-day return $> 0.02$ and $\sigma_{21} < 0.15$; else `NORMAL`.

### 4.2 `AllocationAgent` (Quantitative Optimizer)
- **Trigger:** Runs for account $a$ on day $t$ if:
  1. Day $t == 0$ (initial deployment), OR
  2. Max weight drift $\max_i |w_i^{\text{curr}} - w_i^{\text{target}}| \ge \text{rebalance\_threshold}$, OR
  3. A scheduled cashflow (deposit/withdrawal) occurred, OR
  4. Market regime shifted to `HIGH_VOL` / `BEAR_DRAWDOWN`, OR
  5. Account drawdown approaches `max_drawdown_limit` (triggers de-risking).
- **Optimization Formulation (SLSQP):**
  $$\min_{w \in \mathbb{R}^N} \quad \frac{1}{2} w^T \Sigma_t w - \lambda_{\text{eff}} \mu_t^T w + \gamma \sum_{i=1}^{N} (w_i - w_i^{\text{curr}})^2$$
  Subject to:
  - $\sum_i w_i = 1$
  - $w_{\text{cash}} \ge \text{min\_cash\_weight}$
  - $0 \le w_i \le \text{max\_single\_asset\_weight}$ (and $w_i = 0$ for excluded/unsuitable assets)
  - $\sum_{i \in \text{Equity}} w_i \le \text{max\_equity\_weight}$
  - $\sqrt{w^T \Sigma_t w} \le \text{max\_portfolio\_vol}$
- **Regime Adaptation:** $\lambda_{\text{eff}}$ is scaled down by `0.5` in `HIGH_VOL` and `0.25` in `BEAR_DRAWDOWN`, shifting weight smoothly toward sovereign bonds, gold, and cash.
- **Deterministic Fallback:** If SLSQP fails to converge, fall back to inverse-volatility risk-parity over eligible assets, scaled to satisfy equity, single-asset, and cash-floor bounds.

### 4.3 `ComplianceAgent` (Zero-Breach Hard Gatekeeper)
Every batch of `ProposedOrder`s for an account passes through a **two-stage deterministic check**:
1. **Order-Level Pre-Trade Validation:**
   - Reject `BUY` if asset is in `excluded_tickers`, `excluded_sectors`, violates `require_esg`, or `asset.risk_tier > ips.max_risk_tier`.
   - Reject `SELL` if `quantity > current_holding` (no shorting).
   - Clip `BUY` quantity if post-trade single-asset weight $> \text{max\_single\_asset\_weight}$ or post-trade equity weight $> \text{max\_equity\_weight}$.
2. **Portfolio-Level Post-Trade Simulation & Cash/Turnover Guard:**
   - Process `SELL` orders before `BUY` orders in cash projection.
   - Compute projected `cash_after` including estimated fees/slippage; if `cash_after < ips.min_cash_weight * projected_nav`, proportionally clip `BUY` orders so `cash_after >= ips.min_cash_weight * projected_nav` (exact reserve preservation).
   - Enforce `daily_turnover <= ips.max_daily_turnover` (unless executing mandatory de-risking or funding a client withdrawal).
   - Verify projected ex-ante volatility $\le \text{ips.max\_portfolio\_vol}$.
   - **Hard Post-Trade Assertion:** Any residual violation raises `ComplianceBreachError` in test/strict mode (proving 0 breaches in simulation).

### 4.4 `ExecutionAgent` (Atomic Ledger)
- **Transaction Cost Model:** `commission = max(1.0, notional * 0.0005)` (5 bps) + `slippage = notional * slippage_bps` (regime-dependent: 2 bps in `NORMAL`/`BULL`, 8 bps in `HIGH_VOL`/`BEAR_DRAWDOWN`).
- **Execution Order:** Execute all approved `SELL` orders first, credit net cash, then execute approved `BUY` orders, debiting total cost.
- **Atomic Ledger Invariant:** After every day $t$ and every cashflow event:
  $$\left| \text{NAV}_{a,t} - \left( \text{Cash}_{a,t} + \sum_i \text{Qty}_{a,i,t} \cdot P_{i,t} \right) \right| < 10^{-6}$$
  and $\text{Cash}_{a,t} \ge 0$, $\text{Qty}_{a,i,t} \ge 0$.

---

## 5. Simulation & Stress Scenarios (`src/simulation/`)

- **Asset Universe (12 Liquid Instruments):**
  - Equities (6): `US_LARGE`, `US_TECH`, `INTL_DEV`, `EM_EQUITY`, `ENERGY_TRAD` (ESG-flagged), `CLEAN_ENERGY`
  - Fixed Income (4): `SOV_BOND_10Y`, `IG_CORP_BOND`, `HY_CORP_BOND`, `TBILL_3M`
  - Alternatives (1): `GOLD_ETF`
  - Cash (1): `CASH_USD` (risk tier 1, zero vol, 4% annual yield)
- **50 Heterogeneous Client Accounts:** Generated deterministically from a seed across all 5 `RiskProfile`s, AUMs from `$100,000` to `$25,000,000`, varying ESG flags, sector exclusions, and scheduled quarterly/random cashflows.
- **2-Year (504-Day) Market Path:**
  - Multi-regime Markov-switching correlated returns + dividends/coupons.
  - Supports **Adversarial Mode** (injecting a `-15%` 3-day flash crash, `3x` volatility spike, and correlation-to-1 stress).

---

## 6. Performance, Concurrency & Scalability

- **Current Scale (50 accounts × 504 days = 25,200 account-days):**
  - Target total runtime: **< 15 seconds** (well under the 3-minute mandate).
  - Rebalance optimization only runs on triggered accounts (drift/regime/cashflow), keeping p95 per-account decision latency `< 5 ms`.
- **10× Scalability Path (500+ accounts):**
  - Each account's `AllocationAgent` + `ComplianceAgent` step is embarrassingly parallel per day $t$ given immutable `MarketState_t`.
  - Documented remediation in `SUBMISSION.md`: shard accounts across `ProcessPoolExecutor` workers or Ray actors, share `MarketState_t` via read-only shared memory, and batch-vectorize covariance/drift checks.

---

## 7. Verification & Acceptance Criteria

1. **`make run` / `docker run`** executes end-to-end in `< 3 minutes`, prints a structured performance & compliance summary, and exits `0` with `Total Compliance Breaches: 0`.
2. **`pytest -v`** passes 100% of tests across:
   - `test_unit_models.py`
   - `test_compliance.py`
   - `test_invariants.py` (verifies `breach_count == 0`, ledger conservation, cash floor, concentration, and suitability across all 25,200 account-days)
   - `test_edge_cases.py`
   - `test_adversarial.py`
   - `test_performance.py`
3. **`SUBMISSION.md`** strictly `<= 800` words covering all 8 required sections.
