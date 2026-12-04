# Autonomous Portfolio Management System (Yubi Challenge — Problem 5)

A deterministic, multi-agent wealth management system that continuously manages **50 distinct client accounts** over a **simulated 2-year horizon (504 trading days / 25,200 account-days)** with **zero compliance breaches**.

## Architecture Flow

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
┌───────────────┐   Approved/Clipped Fills            ┌──────────────────┐
│ExecutionAgent │ ◀────────────────────────────────── │ ComplianceAgent  │
│(Atomic Ledger)│                                     │ (Hard Gatekeeper)│
└───────┬───────┘                                     └──────────────────┘
        │
        ▼
 DailySnapshot + EOD Audit (0 Breaches) ──▶ artifacts/report.json
```

## Repository Structure

```text
├── README.md                  # Architecture & one-command execution
├── SUBMISSION.md              # Technical write-up (<= 800 words)
├── PRD.md                     # Product Requirements Document
├── TRD.md                     # Technical Requirements Document
├── IMPLEMENTATION_PLAN.md     # 7-phase build plan
├── Dockerfile                 # Reproducible Python 3.11 container
├── Makefile                   # One-command run, test, and docker targets
├── pyproject.toml             # Pinned project config & pytest settings
├── requirements.txt           # Exact pinned dependency versions
├── src/
│   ├── main.py                # CLI entrypoint
│   ├── core/                  # Enums, Pydantic models, domain exceptions
│   ├── agents/                # Market, Allocation, Compliance, Execution, Orchestrator
│   ├── simulation/            # 12-asset universe, regime market gen, 50-client gen, runner
│   └── metrics/               # Sharpe/Sortino/Drawdown & latency telemetry
└── tests/                     # Unit, compliance, invariant, edge-case, adversarial, perf
```

## One-Command Execution

### Using Docker (Recommended for Reproducibility)
```bash
docker build -t yubi-portfolio-agent . && docker run --rm yubi-portfolio-agent
```

### Using Make / Python
```bash
# Run 50-account, 2-year simulation end-to-end
make run

# Run adversarial stress mode (-15% flash crash + 3x vol spike)
make benchmark

# Run full automated test & invariant suite
make test
```

### Direct Python CLI
```bash
python -m src.main --accounts 50 --days 504 --seed 42
```
