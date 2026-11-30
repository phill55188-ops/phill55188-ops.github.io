# Preserved legacy / refill v1.7.1 comparison

This research package executes the unchanged legacy engine and a separate implementation of the new refill mechanics. It does not place trades or read a brokerage account.

## Reproduce the six-arm study

From the repository root, with the repository requirements installed:

```bash
python macro-backtest/refill_dual/runner.py \
  --data-dir macro-backtest/refill_dual/data \
  --output macro-backtest/results-refill-dual \
  --as-of 2026-11-30T18:00:00Z
```

The existing `MACRO Defense Mix Test` workflow supports an explicit `research_mode=refill_dual` dispatch with the same `as_of`. Its default remains `legacy_defense`. The production paired capture requires all six arms, complete code/input hashes and matching detailed results. Completed generation and independent observer acceptance are separate checks.

| Arm | Role |
|---|---|
| OLD_RETAINED_FINANCIAL_INPUTS | Original program, retained reported-earnings reference |
| OLD_NEUTRAL_NONCHART | Original program, no earnings data; primary matched control |
| NEW_V171_NEUTRAL_NONCHART | New mechanics, explicit neutral non-chart assumptions |
| NEW_V171_STRICT_EVIDENCE | Missing-evidence guard diagnostic; not an investable cash strategy |
| NEW_V171_PIVOT_005 | New model, 0.5% research pivot prominence |
| NEW_V171_PIVOT_020 | New model, 2.0% research pivot prominence |

The main new arm uses 1.0% prominence. These are disclosed research parameters, not thresholds supplied by the written policy. The generic local API also supports explicitly reduced arm sets; the production workflow's independent gate requires its full six-arm contract.

## Preservation and comparison scope

The base is commit `e4c8b0efa477cadb57a1eb27aac3410e6b0d3983`.

- `backtest.py` SHA-256: `68723a2eac96928acf1f0e29d4b6efcb8f7365627b4fe8f4e21325085464cf35`.
- `performance_metrics.py` SHA-256: `a715adc460b1393206d40b4fcaa2e2cf38fa652f0ff48366354c5439826940f3`.

Both files remain byte unchanged. Their callable is executed directly. The old raw performance is retained; a named adapter binds reported annualization to the actual observed session instead of a weekend month label. The old program's 50/30/20 proxy is not an implementation of the previous human refill procedure.

The 22 targets and cash target are in `current22.json`. Both matched arms use the same price matrix, cash flows, fee and relative-drift settings. Initialization, qualification, cash priority, rounding and broker minimums differ by design. The fixed fixture yields October 31, 2024 through October 30, 2026: 24 return intervals, $500 initial capital and $200 per subsequent review, $5,300 contributed. Only complete calendar months with their actual final XNYS session are accepted. Advancing `as_of` without refreshing data can therefore fail visibly; stale data are never promoted into a month-end observation.

## Evidence boundary

The long matched study assumes intended-seat, thesis and financial eligibility, acceptable valuation, neutral valuation/revisions scores and equal risk. Those assumptions are counted and never become verified historical judgments. All study outputs retain `full_policy_historical_acceptance=false` and scenario `faithful_policy_acceptance=false`. Independent capture acceptance is `MODELED_MECHANICS` only.

Strict API records must identify the exact security; their `known_at` must precede the actual session close, including early closes. A separate chart cutoff is the prior completed session. An equity chart requires a recognized route, a dated observation and usable protected structure. Optional missing EMA data alone do not veto otherwise valid structure. A dated fund route requires a separately supported room judgment; a model-only fund route cannot become verified eligibility. SGOV uses explicit near-NAV reserve evidence in strict mode, or a clearly labeled near-NAV assumption in model mode, without inherited equity floors.

SGOV release is disabled in the six default arms. The optional interface requires explicit authorization, an existing recipient holding, all six gates and a distinct tier identifier. Each tier shares one 25% starting-reserve budget, subject to a 4% reserve floor. A sale and its affordable purchase are planned together after risk caps, target room, both fees, operating cash and lot sizing. If an exact required reserve sale cannot satisfy an indivisible lot, the pair is withheld; the engine does not round the sale up and strand unauthorized proceeds. A tier opens on its first executable eligible release.

## Outputs and tests

`comparison.json` and `summary.csv` contain the six results. Each arm retains its config and raw result, trade file, and where supported its full position/source ledger and decision/ranking snapshots. `input_manifest.json` binds the source commit and file hashes. `monthly_prices_used.csv` supplies the common observed marks.

```bash
python -m unittest discover -s macro-backtest/refill_dual/tests -v
python -m unittest discover -s macro-backtest/acceptance -p 'test_*.py' -v
python -m unittest discover -s macro-backtest -p 'test_*.py' -v
```

See `data/README.md` and `data/provenance.json` for market retrieval, history coverage and adjusted-price limitations. A locally fabricated provider receipt is suitable only for integration testing; only an actual completed workflow and independently retrieved observer artifact establish provider-backed execution acceptance.
