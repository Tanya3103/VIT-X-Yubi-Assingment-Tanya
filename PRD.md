# Product Requirements Document (PRD)
## Problem 5: Autonomous Portfolio Management System

**Event:** Yubi Engineering Campus Challenge  
**Problem Statement:** 5. Autonomous Portfolio Management System  
**Document Version:** 1.0  
**Date:** December 4, 2026  

---

## 1. Executive Summary & Vision

The **Autonomous Portfolio Management System** is a multi-agent wealth management platform designed to execute continuous, personalized asset management across **50 distinct client accounts** over a **simulated two-year horizon (~504 trading days)** with **zero compliance breaches** and **zero unsuitable trades**.

Rather than relying on static rules or hardcoded lookup tables, the system combines quantitative portfolio optimization with an autonomous multi-agent architecture where specialized agents collaborate—and check one another—under strict, mathematically verifiable system invariants.

---

## 2. Goals & Success Criteria

### Primary Objectives
1. **Zero Compliance Breaches (Hard Invariant):** 0 suitability, concentration, restricted-asset, cash-floor, or leverage violations across all `50 × 504 = 25,200` account-days, including under adversarial market shocks.
2. **Dynamic Personalization:** Manage 50 heterogeneous client accounts with distinct Investment Policy Statements (IPS), risk tolerances, liquidity needs, tax/jurisdiction constraints, and ESG/sector exclusions.
3. **Quantitative Performance:** Deliver strong risk-adjusted returns (Sharpe ratio, Sortino ratio, controlled max drawdown, low unnecessary turnover) relative to passive/naive benchmarks.
4. **Reproducibility & Speed:** Build and execute end-to-end via a single command (`make run` or `docker run`) in **under 3 minutes** (target: < 30 seconds for full 2-year simulation) with pinned dependencies.
5. **Empirical Verification:** Provide an automated test suite proving invariants, edge-case resilience, and out-of-sample generalization.

### Evaluation Alignment
| Pillar | Weight | How This System Addresses It |
| :--- | :---: | :--- |
| **Correctness & System Invariants** | 35% | Deterministic pre-trade/post-trade Compliance Agent + atomic ledger + invariant test suite |
| **Software Engineering Rigor** | 25% | Modular `src/` architecture, strict typing, pinned `Dockerfile`/`pyproject.toml`, clean `tests/` |
| **Performance & Quantitative Depth** | 20% | Regime-aware quantitative allocation, vectorized/fast simulation, latency & risk-adjusted metrics |
| **Technical Defense & Mastery** | 20% | Clear trade-off analysis, 10× scalability path, transparent AI audit log in `SUBMISSION.md` |

---

## 3. Target Users & Personas

1. **Wealth Management Client (50 Simulated Accounts):** Represented by a structured IPS profile (Conservative, Moderate, Balanced, Growth, Aggressive; varying AUM from ₹10L / $100K to ₹50Cr / $50M, liquidity schedules, and exclusion lists).
2. **Compliance & Risk Officer:** Requires an immutable, auditable trail of every proposed trade, approved trade, and rejected trade (with exact rule citation), guaranteeing zero breaches.
3. **Platform Evaluator / Core Engineering Reviewer:** Runs the system via a single command, inspects `SUBMISSION.md`, reviews invariants in `tests/`, and stress-tests the system on unseen/adversarial market data.

---

## 4. System Architecture & Multi-Agent Design

The system uses a **decoupled, pipeline-oriented multi-agent architecture** with strict separation between *alpha/allocation generation* and *compliance enforcement*:

### 4.1 Agent Roster & Responsibilities
1. **Market Intelligence & Regime Agent (`MarketAgent`)**
   - Ingests daily market prices, yields, macro indicators, and rolling return/covariance estimates.
   - Classifies current market regime (e.g., *Normal/Bull*, *High-Volatility*, *Drawdown/Bear*, *Rate-Shock*) using rolling volatility, drawdown, and correlation spikes.
   - Outputs structured `MarketState` snapshots without looking ahead (strict point-in-time causality).

2. **Client & IPS Profiler (`ClientProfileManager`)**
   - Maintains the 50 distinct client accounts, their IPS constraints, cashflows (scheduled deposits/withdrawals), and current holdings.
   - Computes dynamic drift from target risk/allocation bands.

3. **Portfolio Allocation Agent (`AllocationAgent`)**
   - Proposes target portfolio weights and rebalance orders per account based on `MarketState` and the client's IPS.
   - Uses quantitative optimization (e.g., regularized Mean-Variance / CVaR-aware / Risk-Parity optimization with transaction-cost penalty) rather than hardcoded weights.
   - Adapts risk exposure dynamically to market regime (e.g., de-risking during volatility spikes).

4. **Compliance & Suitability Guardrail Agent (`ComplianceAgent`) — *Hard Gatekeeper***
   - Operates independently from `AllocationAgent` as a deterministic, zero-trust validator.
   - Evaluates every proposed order **pre-trade** and **post-trade** against:
     - **Suitability:** Asset risk tier vs. client risk tolerance; portfolio volatility/beta ceiling.
     - **Concentration Limits:** Max single-asset weight, max sector/asset-class weight.
     - **Exclusions:** ESG, restricted tickers, jurisdiction/tax rules.
     - **Liquidity & Cash Floor:** Minimum cash reserve requirement; no negative cash / unauthorized margin.
     - **Turnover & Drawdown Controls:** Daily/monthly turnover caps and drawdown de-risking triggers.
   - Rejects or safely clips non-compliant orders and logs a structured `ComplianceDecision` with exact violation codes.

5. **Execution & Ledger Agent (`ExecutionAgent`)**
   - Simulates realistic order execution with transaction costs, slippage, and bid-ask spreads.
   - Updates account positions and cash atomically (`cash + sum(qty * price) == NAV`), preventing double-allocation or floating-point drift.
   - Emits an immutable audit log of all fills and daily account states.

6. **Orchestrator / Supervisor (`PortfolioOrchestrator`)**
   - Coordinates the daily/rebalance cycle across all 50 accounts over the 504-day horizon.
   - Tracks per-agent latency, throughput, and system health metrics.

---

## 5. Functional Requirements

### FR-1: Market & Simulation Engine
- **Horizon:** Continuous simulation over **2 years (504 trading days)** with daily resolution.
- **Asset Universe:** Multi-asset universe spanning Equities (Large/Mid/Small Cap, Sectoral/Tech, International), Fixed Income (Sovereign Bonds, Investment-Grade Corporate, High-Yield, Short-Term T-Bills), Commodities/Gold, and Cash.
- **Dynamic Data Generation & Out-of-Sample Support:**
  - Must support both synthetic regime-switching market generators (with configurable seeds) and external/out-of-sample CSV/JSON market feeds.
  - Must handle corporate actions/cashflows (dividends/coupons), missing/stale prices, and extreme tail events (e.g., -15% flash crash, 3× volatility spike, correlation breakdown).

### FR-2: 50 Distinct Client Accounts
- Programmatically or configurably instantiate 50 unique accounts covering:
  - **5 Risk Profiles:** Conservative, Moderately Conservative, Balanced, Growth, Aggressive.
  - **Heterogeneous Constraints:** Varying AUM, minimum cash buffers (e.g., 2%–15%), single-issuer caps (e.g., 5%–20%), restricted asset lists (e.g., no fossil fuels, no crypto/high-yield), scheduled cash inflows/outflows (withdrawals), and max drawdown tolerances.

### FR-3: Continuous Rebalancing & Event Handling
- Support threshold-based + periodic + regime-triggered rebalancing.
- Handle mid-horizon client events (e.g., sudden large withdrawal requiring liquidity-aware liquidation without breaching cash floor or concentration limits).

### FR-4: Reporting, Telemetry & Observability
- Generate end-of-simulation summary report:
  - Per-account and aggregate metrics: Total Return, Annualized Return, Volatility, Sharpe Ratio, Sortino Ratio, Max Drawdown, Turnover, Transaction Costs.
  - Compliance metrics: Total proposed trades, approved trades, rejected/clipped trades, **Total Breaches (must equal 0)**.
  - Systems metrics: Total runtime, throughput (account-days/sec), p50/p95/p99 decision latency.
- Export structured artifacts (JSON/Markdown summary) for inspection.

---

## 6. Non-Functional Requirements & System Invariants

### Non-Negotiable Invariants
1. **Zero Compliance Breaches:** `breach_count == 0` across every account on every trading day.
2. **Conservation of Value / Atomic Ledger:** No phantom cash, no negative share quantities (long-only unless explicitly permitted), no double-allocation of cash across concurrent orders.
3. **Point-in-Time Causality:** Agents may only access market data `t <= current_day` (zero look-ahead bias).
4. **No Hardcoded Solutions:** Allocation and compliance decisions must generalize to unseen asset universes, modified IPS constraints, and out-of-sample market paths.
5. **Determinism:** Given a fixed random seed and input config, simulation outputs and audit logs are 100% reproducible.

### Performance & Packaging Requirements
- **One-Command Execution:** Single command in `README.md` (`make run` or `docker run`) completes build + full 50-account, 2-year simulation + summary output in `< 3 minutes`.
- **Dependency Pinning:** Exact pinned versions in `pyproject.toml` / `requirements.lock` and `Dockerfile`.
- **Code Quality:** Modular, typed Python (`src/`), clean separation of concerns, docstrings, and zero dead code.

---

## 7. Required Repository Structure

```text
yubi-challenge-/
├── README.md          # Architecture overview, setup, and one-command execution
├── SUBMISSION.md      # Technical write-up (<= 800 words, 8 required sections)
├── PRD.md             # Product Requirements Document (this file)
├── Dockerfile         # Reproducible container definition
├── Makefile           # Convenience targets (run, test, benchmark, docker-run)
├── pyproject.toml     # Pinned dependencies & project metadata
├── src/               # Modular, enterprise-grade codebase
│   ├── agents/        # Market, Allocation, Compliance, Execution, Orchestrator
│   ├── core/          # Domain models (Account, IPS, Order, Portfolio, MarketState)
│   ├── simulation/    # Market generator, shock injector, 2-year runner
│   └── metrics/       # Performance, risk, and latency telemetry
└── tests/             # Automated unit, edge-case, adversarial, and invariant tests
```

---

## 8. Testing & Verification Plan

| Test Category | Scope & Purpose |
| :--- | :--- |
| **Unit Tests** | IPS constraint validation, order sizing, fee/slippage math, ledger accounting, regime detector. |
| **Invariant Tests** | Property-based / full-horizon checks asserting `0` compliance breaches, `cash >= cash_floor`, `sum(weights) == 1.0`, and `NAV == cash + holdings_value` at every step. |
| **Edge-Case Tests** | Zero/tiny AUM, 100% restricted equity universe, sudden 30% client withdrawal, zero-liquidity/stale price tick, NaN/corrupt market input handling. |
| **Adversarial & Stress Tests** | Out-of-sample market regimes (2008-style crash, stagflation, flash crash + correlation-to-1 shock) verifying the Compliance Agent blocks unsafe allocations and Execution Agent maintains ledger integrity. |
| **Performance Benchmark** | Measure end-to-end runtime for 50 accounts × 504 days and profile bottlenecks for 10× scale (500 accounts). |

---

## 9. Deliverables & Timeline Checklist

- [ ] `src/` implementation of all agents, simulation engine, and telemetry
- [ ] `tests/` automated suite (unit, edge-case, adversarial, invariant verification)
- [ ] `Dockerfile` & pinned `pyproject.toml` / lockfile + `Makefile`
- [ ] `README.md` with one-command execution routine verified end-to-end
- [ ] `SUBMISSION.md` strictly ≤ 800 words following all 8 mandated sections (including AI Assistance Audit Log)
- [ ] Final Git commit SHA frozen prior to **Sunday, 5:00 PM IST**
