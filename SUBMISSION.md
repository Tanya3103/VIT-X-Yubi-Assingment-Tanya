**Submission Header:** Problem 5 – Autonomous Portfolio Management System  
**Candidate Name:** Tanya Bharti  
**Institution & Roll Identifier:** VIT Bhopal University | 23BCE11555  
**GitHub Repository Link:** https://github.com/Tanya3103/VIT-X-Yubi-Assingment-Tanya  
**Target Commit Hash:** 7685696d38fd25aad818940262e342f8500249f6  

---

### 1. Problem Definition
The challenge requires engineering an autonomous multi-agent system to manage 50 heterogeneous client accounts continuously over a simulated 2-year horizon (504 trading days; 25,200 account-days) with **zero compliance breaches or unsuitable trades**. Key difficulties include: (a) preventing look-ahead bias, (b) adapting allocations across shifting market regimes and client cashflows, and (c) guaranteeing hard Investment Policy Statement (IPS) invariants even under market drift, fees, and adversarial shocks.

### 2. Solution Approach with Usecase
From a wealth-manager perspective, each client account is onboarded with an explicit IPS (risk tier, single-asset/equity caps, cash floor, ESG/sector exclusions, volatility ceiling, and drawdown limit). Daily:
1. `MarketAgent` ingests prices up to day $t$ and classifies the market regime.
2. `AllocationAgent` detects drift, cashflows, or regime stress and proposes rebalance orders.
3. `ComplianceAgent` acts as an independent zero-trust gatekeeper, rejecting or clipping non-compliant orders.
4. `ExecutionAgent` routes sells before buys and updates cash/positions atomically.

**Key Trade-Off:** We chose a decoupled deterministic multi-agent pipeline over an end-to-end LLM or RL policy. Alpha generation (`AllocationAgent`) is completely separated from guardrail enforcement (`ComplianceAgent`), ensuring compliance is mathematically verifiable rather than probabilistic.

### 3. User Interface Design
The system provides a structured CLI summary report and exports a machine-readable `artifacts/report.json` containing per-account NAV, risk-adjusted returns, order disposition counts (proposed/approved/clipped/rejected), and compliance audit telemetry.

### 4. System Architecture & Technical Approach
- **Market Formulation:** `MarketAgent` computes an exponentially weighted covariance matrix ($\lambda=0.94$) with 15% diagonal shrinkage and classifies regimes (`BULL`, `NORMAL`, `HIGH_VOL`, `BEAR_DRAWDOWN`) using 21-day volatility and 63-day drawdown.
- **Optimization:** `AllocationAgent` solves a constrained quadratic program via SLSQP with analytical Jacobians:
  $$\min_w \tfrac{1}{2}w^T\Sigma_t w - \lambda_{\text{eff}}\mu_t^T w + \gamma\|w - w_{\text{curr}}\|_2^2$$
  subject to simplex, equity-cap, cash-floor, single-asset, and ex-ante volatility constraints, with an inverse-volatility risk-parity fallback.
- **Data Structures:** Strongly typed Pydantic v2 models (`ClientAccount`, `IPSConstraints`, `ProposedOrder`, `ComplianceDecision`) and NumPy arrays ensure strict schema validation and low-overhead computation.

### 5. Invariants, Concurrency & Edge Conditions
- **Hard Invariants:** (1) `breach_count == 0` across all 25,200 account-days; (2) atomic ledger conservation ($|\text{NAV} - (\text{Cash} + \sum q_i P_i)| < 10^{-6}$); (3) point-in-time causality ($t \le \text{current\_day}$); (4) zero shorting / negative cash.
- **Edge & Adversarial Cases Tested:** 100% equity-restricted ESG accounts, sudden 30% withdrawals, stale/NaN price ticks, Hypothesis property-based order fuzzing, and an adversarial `-15%` 3-day flash crash with `3×` volatility and correlation-to-1 shocks.

### 6. Empirical Benchmarks & Performance Metrics
**Environment:** Python 3.12 (`.venv`), pinned `numpy==1.26.4`, `scipy==1.13.1`, `pandas==2.2.2`, `pydantic==2.7.4`; 12-asset universe, 50 accounts, 504 days, seed `42`, 5 bps commission + 2–8 bps regime slippage.
- **Compliance Breaches:** `0` across 25,200 account-days (both standard and adversarial modes).
- **Orders:** `16,545` proposed (`9,942` approved, `5,679` clipped, `924` rejected).
- **Portfolio Performance:** Mean Annualized Return `6.93%` (60/40 Benchmark: `3.76%`), Mean Sharpe `0.393` (Benchmark: `0.026`), Mean Sortino `1.097`, Worst Max Drawdown `-23.20%`.
- **Latency & Throughput:** Total runtime `19.69s` (`1,279.8` account-days/sec); decision latency `p50 = 0.071 ms`, `p95 = 4.333 ms`, `p99 = 5.849 ms`.

### 7. Trade-Off Analysis & Scalability Limits
- **Trade-Off:** Operational safety buffers (`±0.5%` inside IPS caps) and a 5-day drift cooldown slightly reduce peak equity utilization in exchange for preventing passive intra-day drift breaches and cutting daily SLSQP churn by ~5×.
- **10× Scale Bottleneck (500 Accounts):** Sequential per-account SLSQP calls on rebalance days (~200s at 500 accounts). **Remediation:** Since `MarketState_t` is read-only per day, shard accounts across `ProcessPoolExecutor` workers using shared memory and batch-vectorize drift checks.

### 8. AI Assistance Audit Log (Mandatory)
- **Tools Used:** Antigravity (Gemini 4 Hydrogen) for scaffolding, optimization, and test generation.
- **Flawed Logic Caught & Fixed:** Initial implementation placed SLSQP bounds directly on hard IPS limits (`max_single_asset_weight`, `min_cash_weight`) and filtered small sells under a `0.1%` minimum notional threshold. Under daily price drift, accounts (`ACC-043`, `ACC-012`) crossed `SINGLE_ASSET_CAP` and `CASH_FLOOR_BREACH` because corrective sells were skipped as dust, and clipped targets triggered daily re-optimization (`147.8s` runtime). **Fix:** Added `0.5%` operational safety buffers inside IPS bounds, bypassed `min_notional` for passive-excess sells, added analytical SLSQP Jacobians, and introduced a 5-day drift cooldown—achieving `0` breaches and a `7.5×` speedup (`19.69s`).
