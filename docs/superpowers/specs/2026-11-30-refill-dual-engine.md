# Versioned refill mechanics research specification

The existing backtest engine remains unchanged. Add an evidence-aware research implementation of supplied Refill Authority v1.7.1 mechanics. This source tree contains only generic code, the pre-existing public model targets, and market-research data. It contains no live account state or private research reports.

## Exact mechanics

- Fresh score: 0.45 valuation + 0.25 chart + 0.20 target-gap percentage + 0.10 revisions; each subscore is on 0-100. Add a fresh bullish 9/21 cross (+3) and at most one established (+5) or early (+2) trend bonus. No independent cutoff.
- Qualification precedes ranking. Intended seat, intact thesis, financial capacity, dated acceptable valuation and any one valid ordinary-equity route are required: defended base, intact uptrend or held daily recovery.
- Nearby resistance, a short-term midpoint, an additional retest or a missing optional EMA signal cannot independently veto or shrink an otherwise valid equity investment. Failed daily structure does not defeat another valid route.
- First buys and refills use the same qualification and full affordable target gap, subject to specific caps, execution minimums and existing constraints.
- Keep fresh cash, existing cash and separately authorized reserve proceeds distinct. Protect the aggregate 1% operating cash reserve once. Existing cash and reserve rank revisions, valuation and degree of underweight; fresh cash uses the weighted score.
- Exact ties in priority, valuation and risk can favor an unowned equity; remaining dollar gap and ticker break residual ties.
- Strategic reserve normal target is 8%, single-name protected floor 4%, and maximum qualifying tier is the lesser of 25% of then-current reserve, target gap and floor-preserving headroom. Require an existing holding, explicit authority, dislocation, seat quality, thesis integrity, underweight, valuation/earnings and stabilization evidence. No automatic reserve deployment.
- Use strictly confirmed two-left/two-right pivots. EMA uses completed daily closes with 63-close warmup; absent EMA evidence gives no optional bonus and cannot independently veto known structure.

## Explicit research conventions

The written policy does not provide formulas for historical valuation ceilings, business capacity, thesis integrity, qualitative risk, meaningful-swing prominence, every chart-strength band, cash aging or broker precision. These must not be invented as historical facts.

The paired long-history diagnostic freezes neutral non-chart assumptions: acceptable valuation at all prices, flat/mixed revisions, all current seats qualified, and equal risk. The old matched arm supplies no reported earnings, which invokes its original neutral defaults. A separate reference preserves its retained financial inputs. A strict arm withholds unsupported decisions and is an evidence-boundary diagnostic, not an investable strategy.

The chart model uses 1% pivot prominence, with predeclared 0.5% and 2% sensitivity. Base chart score is conservatively50 for any qualifying route; externally dated judgments may use75/100. Fund entries retain a separately declared room-to-support proxy; the Treasury reserve receives an explicit stable-near-NAV model assumption. These numerical conventions are not claimed as canonical thresholds.

Retain fresh funds until spent. Review monthly at the original calendar-end labels, use prior-completed-session chart evidence, and model adjusted-close executions. Default initial capital500, subsequent monthly contributions200, fee0.0005, relative drift0.10. Exclude the incomplete current Eastern calendar month. All funding, fee and source identities must reconcile.

## Evidence and acceptance

Each decision identifies known_at, evidence_kind, gates, valuation ceiling or explicit model flag, scores, risk tier and chart observations. Missing decisive evidence is UNKNOWN, never verified PASS. Model assumptions cannot satisfy strict mode. Date-bound judgments may provide applies_on/valid_until. Never treat fiscal quarter dates as verified publication timestamps or observations retrieved later as contemporaneously known.

Output primary performance uses unitized_fee_inclusive_twr_v1, with code/input identities, completed-month dates, trade records, source ledger and decision coverage. Workflow acceptance can verify computation and retained identities; it cannot convert assumed historical judgments into verified full-policy history. All long-run outputs must retain faithful_policy_acceptance:false and the modeled study label.

Preserve the old source and outputs. The older human v1.6 procedure is distinct from the legacy50/30/20 engine; do not present their identities interchangeably. Current stock-selection and target weights are retrospective and require the selection/survivorship label.
