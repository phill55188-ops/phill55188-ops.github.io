# Public market inputs for the paired engine research run

This directory contains public-market observations and data provenance. Strategy configuration is maintained separately.

## Files and coverage

| File | Contents |
|---|---|
| `daily.csv.gz` | 27,665 daily OHLCV records for 24 symbols: the 22 research securities plus SPY and QQQ. |
| `earnings.csv` | The 76 captured reported-EPS/surprise rows, four rows for each of 19 equities, copied unchanged. |
| `provenance.json` | Provider conventions, retrieval and capture dates, exact coverage, validation details and SHA-256 checksums. |

The daily CSV schema is `ticker,date,open,high,low,close,volume`. The earnings schema is `ticker,date,epsEstimate,epsActual,surprisePercent`. No field is renamed or rescaled during packaging.

The daily observations end **November 27, 2026**, the last completed session included in this retrieval. Most symbols have 1,200 bars from February 16, 2022; GEV begins March 27, 2024. NBIS includes older discontinuous legacy records, so the continuous common period is **October 21, 2024 through November 27, 2026: 528 sessions per symbol**. Do not fill across NBIS's suspended-history gaps. Its 63rd uninterrupted observation is January 22, 2025. Exact per-symbol dates and counts are in `provenance.json`.

Two invalid OHLC rows were excluded upstream from the validated source CSV: FN April 18, 2022 and PLTR June 5, 2023. Both are outside the common period. Packaging preserves the validated CSV bytes exactly and adds lossless gzip compression with an empty filename and zero timestamp for deterministic output.

## Price convention

These are **Webull provider-adjusted daily prices**, retrieved November 30, 2026 at 18:01 UTC. They are not an independently authenticated exact total-return/reinvestment series and are not the original old engine's frozen provider vintage. Webull documents daily and longer bars as forward-adjusted and minute bars as unadjusted. Dates identify trading sessions rather than precise close timestamps.

Two native-data checks demonstrate cash-distribution effects already present in the daily adjustment: TPYP's September 23 raw minute close 41.57 less its next distribution 0.3425 equals daily adjusted close 41.2275; SGOV's October 30 raw close 100.73 less the November 2 distribution 0.328581 equals adjusted daily close 100.401419. **Do not add those distributions again to the adjusted-price path.** Preserve a clearly named adjusted-price return convention; the endpoint does not document every total-return reinvestment detail.

November 2026 was incomplete at retrieval. A full calendar-month series must stop at October 2026 (last trading observation October 30), unless a run is explicitly designated as a partial-month window ending November 27.

Provider documentation:

- https://developer.webull.com/apis/docs/reference/broker-market-data-api/query-batch-bars-using-post/
- https://developer.webull.com/apis/docs/market-data-api/faq/
- TPYP distribution cross-check: https://tortoisecapital.com/etf/tortoise-north-american-pipeline-etf/

## Earnings date semantics

The earnings CSV retains Yahoo Finance/yfinance historical earnings inputs captured **October 25, 2026 at 12:23:10.974194 UTC**. Its fiscal/provider index dates span **September 30, 2025 through September 30, 2026**. Those dates are **not publication timestamps**. The file supplies no authenticated historical forward-consensus vintage or point-in-time valuation/gate ledger. Do not treat a fiscal-period date as the date its reported earnings became known. `surprisePercent` values and all numeric text remain exactly as captured; no unit conversion is performed here.

The CSV was recovered with static inert pickle-opcode interpretation. The source pickle was not executed and is not included in this bundle. The public repository-relative source location, source hash and code commit are retained in provenance.

## Reading and checking

Pandas can load the files directly with `read_csv("daily.csv.gz")` and `read_csv("earnings.csv")`. To verify the daily source bytes, decompress with Python's `gzip.decompress` and compare SHA-256 with `files["daily.csv.gz"]["sha256_decompressed"]` in provenance. The gzip archive and earnings CSV have separate hashes. This bundle includes market data only; it contains no positions, cash balances, trades, account identifiers, private document IDs, private reports or dated strategy-gate ledger.
