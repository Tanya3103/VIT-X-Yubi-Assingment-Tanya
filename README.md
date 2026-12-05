# Autonomous Portfolio Management System (Yubi Challenge — Problem 5)

- **Candidate:** Tanya Bharti (`VIT Bhopal University | 23BCE11555`)
- **Problem Statement:** Problem 5 – Autonomous Portfolio Management System
- **Technical Write-Up:** See [`SUBMISSION.md`](./SUBMISSION.md)

A deterministic, multi-agent wealth management system that executes continuous asset management across **50 distinct client accounts** over a **simulated 2-year horizon (504 trading days / 25,200 account-days)** with **zero compliance breaches or unsuitable trades**.

---

## Architectural Execution Flow

```text
Price History (t <= day)
        │
        ▼
┌───────────────┐   MarketState (EWMA Cov + Regime)   ┌──────────────────┐
│  MarketAgent  │ ──────────────────────────────────▶ │ AllocationAgent  │
└───────────────┘                                     │ (SLSQP + Buffer) │
                                                      └────────┬─────────┘
                                                               │ ProposedOrders
                                                               ▼
┌───────────────┐   Approved / Clipped Fills          ┌──────────────────┐
│ExecutionAgent │ ◀────────────────────────────────── │ ComplianceAgent  │
│(Atomic Ledger)│                                     │ (Hard Gatekeeper)│
└───────┬───────┘                                     └──────────────────┘
        │
        ▼
 DailySnapshot + EOD Audit (0 Breaches) ──▶ artifacts/report.json
```

### Multi-Agent Responsibilities
| Component | Module | Responsibility |
| :--- | :--- | :--- |
| `MarketAgent` | `src/agents/market_agent.py` | Point-in-time market ingestion ($t \le \text{day}$), EWMA covariance ($\lambda=0.94$) with 15% diagonal shrinkage, and regime classification (`BULL`, `NORMAL`, `HIGH_VOL`, `BEAR_DRAWDOWN`). |
| `AllocationAgent` | `src/agents/allocation_agent.py` | Constrained SLSQP mean-variance optimization with analytical Jacobians, operational safety buffers, and inverse-volatility risk-parity fallback. |
| `ComplianceAgent` | `src/agents/compliance_agent.py` | Independent zero-trust gatekeeper enforcing ESG/sector exclusions, risk-tier suitability, single-asset/equity caps, cash floors, volatility ceilings, and drawdown limits. |
| `ExecutionAgent` | `src/agents/execution_agent.py` | Routes sells before buys with 5 bps commission + 2–8 bps regime slippage and updates positions/cash atomically. |
| `PortfolioOrchestrator` | `src/agents/orchestrator.py` | Runs the daily cycle across all 50 accounts, handles scheduled deposits/withdrawals, and records decision latency and EOD audit snapshots. |

---

## Repository Structure

```text
├── README.md                  # Architecture, execution flow, and run commands
├── SUBMISSION.md              # Technical write-up (<= 800 words)
├── PRD.md                     # Product Requirements Document
├── TRD.md                     # Technical Requirements Document
├── IMPLEMENTATION_PLAN.md     # Phased implementation plan
├── Dockerfile                 # Pinned Python 3.11 reproducible container
├── Makefile                   # One-command install, run, benchmark, test, docker targets
├── pyproject.toml             # Pinned project metadata & pytest configuration
├── requirements.txt           # Exact pinned dependency versions
├── src/
│   ├── main.py                # CLI entrypoint
│   ├── core/                  # Enums, Pydantic v2 models, domain exceptions
│   ├── agents/                # Market, Allocation, Compliance, Execution, Orchestrator
│   ├── simulation/            # 12-asset universe, market/client generators, runner
│   └── metrics/               # Sharpe/Sortino/Drawdown & latency telemetry
└── tests/                     # Unit, compliance, edge-case, invariant, adversarial, perf
```

---

## One-Command Execution

### 1. Using Docker (Recommended for Reproducibility)
```bash
docker build -t yubi-portfolio-agent . && docker run --rm yubi-portfolio-agent
```

### 2. Using Make
```bash
# Install pinned dependencies
make install

# Run full 50-account, 504-day simulation end-to-end (< 30s)
make run

# Run adversarial stress mode (-15% flash crash + 3x volatility spike)
make benchmark

# Run full automated test & invariant verification suite
make test
```

### 3. Direct Python CLI
```bash
python -m src.main --accounts 50 --days 504 --seed 42
```

Supported CLI flags (`src/main.py`):
- `--accounts` (default: `50`): Number of distinct client accounts
- `--days` (default: `504`): Simulation horizon in trading days
- `--seed` (default: `42`): Deterministic random seed
- `--adversarial`: Enable adversarial flash-crash and volatility-spike mode
- `--market-csv`: Optional path to an out-of-sample market price CSV feed
- `--output-dir` (default: `artifacts`): Output directory for `report.json`

---

## Automated Verification & Test Suite

Run all tests with:
```bash
python -m pytest -v
```

| Test Module | Coverage |
| :--- | :--- |
| `tests/test_unit_models.py` | IPS validation, NAV/weight accounting, deterministic heterogeneous client generation |
| `tests/test_compliance.py` | ESG/exclusion rejections, suitability checks, single-asset clipping, cash-floor preservation |
| `tests/test_edge_cases.py` | 100% equity-restricted ESG accounts, sudden 30% cash withdrawals, stale/NaN price ticks |
| `tests/test_invariants.py` | Full 50-account × 504-day zero-breach invariant + Hypothesis property-based order fuzzing |
| `tests/test_adversarial.py` | 50-account survival with 0 breaches under `-15%` flash crash & `3x` volatility spike |
| `tests/test_performance.py` | End-to-end 2-year runtime (`< 30s`) and `p95` decision latency (`< 25 ms`) SLA |

---

## Output & Benchmark Summary

Running `src.main` prints a summary table and exports `artifacts/report.json` with per-account NAV, risk-adjusted returns, order disposition counts, and telemetry:
- **Compliance Breaches:** `0` across `25,200` account-days (standard and adversarial modes)
- **Orders (seed 42):** `16,545` proposed (`9,942` approved, `5,679` clipped, `924` rejected)
- **Portfolio Performance:** Mean Annualized Return `6.93%` (60/40 Benchmark: `3.76%`), Mean Sharpe `0.393` (Benchmark: `0.026`), Mean Sortino `1.097`, Worst Max Drawdown `-23.20%`
