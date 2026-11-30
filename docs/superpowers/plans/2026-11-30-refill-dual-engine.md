# Preserved legacy and current refill engine implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox syntax for tracking.

**Goal:** Preserve and execute the existing engine, implement and execute the v1.7.1 refill mechanics on the same current 22-seat portfolio, and retain reproducible comparisons.

**Architecture:** The existing `macro-backtest/backtest.py` and performance module remain byte unchanged. An additive `refill_dual` package implements explicit policy/evidence interfaces and a matched monthly simulator. The runner executes the original code with both retained financial inputs and neutral inputs; new neutral-model and strict-evidence scenarios remain separately identified.

**Tech Stack:** Python 3.12, pandas, numpy, standard unittest, existing unitized performance module.

**Spec:** `docs/superpowers/specs/2026-11-30-refill-dual-engine.md`

## Global Constraints

- Current authority v11.48; exact 22 targets plus 1% cash; no account or trading operations.
- Preserve old core and performance source hashes; additive implementation only.
- $500 initial, $200 at each subsequent monthly review, fee 0.0005, relative drift threshold 0.10; completed months only.
- Same input monthly prices and cash-flow dates for compared scenarios; record actual market session as well as calendar label.
- Never convert unknown decisive evidence to verified PASS. Modeling assumptions are explicitly named, counted, and excluded from faithful policy acceptance.
- Neutral matched comparison supplies no earnings data to old code and fixed acceptable/neutral non-chart assumptions to new code. Retained-earnings old result remains a separate reference.
- New policy uses 45/25/20/10, positive bonuses, one-of equity routes, same qualification for first buys/refills, source-specific ranking, target-capped affordable sizing, and protected cash.
- Ordinary resistance proximity cannot independently veto, downrank, or shrink. SGOV requires explicit separate authorization and six gates.
- Reports disclose retrospective selection, modeled qualitative gates, imperfect adjusted-price convention, and no current canonical acceptance without independent workflow receipt.
- No private account holdings, balances, transactions, credentials, or source canons enter the code branch.

## Review Focus

- Same-date or future evidence/pivot confirmation must not enter an earlier signal; tests in Task 1.
- Initial purchases must not bypass hard gates or ignore fees; tests in Task 2.
- Multiple cash sources cannot double-spend cash or target room; tests in Tasks 1 and 2.
- A small target gap must not be enlarged to meet a broker minimum; tests in Task 1.
- A strict run with missing history must retain its missing-evidence status even if it returns valid cash-only arithmetic; tests in Task 2.

### Task 1: Explicit policy and chart primitives

**Files:** Create `macro-backtest/refill_dual/policy.py`, `charts.py`, `__init__.py`; tests `test_policy.py`, `test_charts.py`.

**Interfaces:** `score(v,c,g,e,cross,trend)` returns base/final; `qualify(record, chart, price, as_of, mode)` returns eligible/reasons/evidence kind; `rank_candidates(rows, source)` returns ordered rows; `buy_budget(gap, available, minimum, cap)` floors budget; `sgov_tranche(...)` enforces authorization/holding/gates/floor. `chart_snapshot(frame, signal_date, prominence)` returns dated routes/floor, bonuses, chart score, diagnostic levels and history status.

- [x] Write hand-derived tests: 50/50/100/50 gives 60 base, established+cross gives68; adverse revisions never alone veto; either valid route qualifies even with nearby resistance; UNKNOWN/future/model evidence rejected in strict mode; exact ties favor unowned only after score/value/risk; minimum and caps never enlarge gap; SGOV no-authorization/unheld/floor; confirmed pivots unavailable before right-side completion; EMA fresh cross only.
- [x] Run `python -m unittest discover -s macro-backtest/refill_dual/tests -v`; expected failing missing functions.
- [x] Implement only the specified primitives; retain explicit research prominence and chart-strength assumptions.
- [x] Run the same test command; expected all pass, then full existing suite.
- [x] Commit policy/chart implementation and evidence-backed specification.

### Task 2: Flow-accounted new simulator and reproducible runner

**Files:** Create `engine.py`, `runner.py`, `test_engine.py`; use existing performance module and unchanged old code.

**Interfaces:** `run_new(prices, daily, targets, records, mode, config)` returns primary performance, trades, source ledger, 22-seat decisions, assumption/unknown counts. `run_comparison(input_dir, output_dir, config)` writes all actual scenario/config/input/hash/result artifacts.

- [x] Write financial known-answer tests: flat prices/no fees give zero performance despite contributions; positive fees lose value exactly once; initial hard-gate fail produces no buys; zero/fractional gap stays target capped; source balances reconcile after fresh and existing fills; strict missing inputs do not buy; negative/nonfinite prices fail visibly; November excluded at intraday November30; retained source is byte unchanged after old execution.
- [x] Run tests and observe failures for absent implementation.
- [x] Implement monthly events in original order (flow, drift sells, fresh fills, existing fills, optional authorized reserve), with prior-completed-session chart signals and exact output metadata. Model cash stays fresh until spent; old code's pooled behavior remains unchanged.
- [x] Run tests; expected pass. Run all repository offline tests; inspect failures rather than hide them.
- [x] Commit simulator, runner and tests.

### Task 3: Execute both versions, review, persist and deliver

**Files:** Run artifacts under external research output, reproducible generic run configuration/README in package; final report as PDF with complete results and source/evidence links.

**Interfaces:** Actual input CSV/JSON with provenance and source hashes feed Task2 runner; no network loading inside numerical replay.

- [x] Execute preserved old with recorded original inputs, old with neutral non-chart inputs, new neutral model, new strict evidence; execute predeclared pivot prominence sensitivity 0.005/0.01/0.02 and dated Nov27 source replay where supported.
- [x] Expected: all output identities distinct; each result binds exact code/input hashes and actual execution; old source hashes unchanged; strict missing gates are explicit.
- [x] Independently recalculate contributions, fee-inclusive returns and drawdown from exported ledgers; compare old reproduction control to captured accepted RSP output exactly.
- [x] Obtain one fresh whole-branch review; fix important findings with observed RED-to-GREEN tests and full suite.
- [ ] Retain old and new code/results, visually inspect rendered final report, save governed artifacts, verify readback, and report actual runs with honest acceptance limits.

## Execution rulings

- User explicitly authorized completing both engines and automatic repairs. No intermediate plan/worktree permission is required; implementation is isolated from the authoritative branch.
- Historical human valuation/forecast/thesis decisions cannot be invented. The long comparison is an explicitly modeled mechanics experiment; a separate strict mode demonstrates the evidence boundary. This is not a full historical policy-acceptance claim.
- Dataset and portfolio weights are market research inputs, separate from live brokerage state. No brokerage connector account reads or trading actions are required.
