# Stage 1 screener data report (Nifty 50 + Nifty 50 index)

Read `PROJECT_CONTEXT.md` first. This report is data inspection only: no prices were filled, deleted or adjusted.

## Official constituent source

- URL: https://nsearchives.nseindia.com/content/indices/ind_nifty50list.csv
- Mirror checked (identical bytes): https://www.niftyindices.com/IndexConstituent/ind_nifty50list.csv
- Retrieved: 2026-12-24T12:16:56Z (2026-12-24)
- Snapshot: `backend/config/nifty50_constituents_2026-12-24.csv`
- SHA-256: `f5ba4027d935ae72879d5c24bbebf0e8439ec8ed504ffdf4175fde69206244b3`
- Rows: 50 unique NSE symbols; mapping: <NSE Symbol>.NS; index mapped to ^NSEI
- Date range: `2021-12-01` to `2026-11-30` inclusive (yfinance exclusive end `2026-12-01`).
- Ticker resolution probe (all 50 mapped stocks + `^NSEI` over the full range): **51/51 resolved, 0 unresolved**. Short history (`JIOFIN.NS`) is flagged below.
- Current official constituents were applied to the full historical window; newer constituents therefore have short histories.

## Protection, backup and idempotency

- Pre-schema-change `pg_dump` backup (out of git, `data/` ignored): `data/backups/stocks_pre_stage1_20261224T121839Z.dump` (966,234 bytes, custom format).
- Original 10 stocks were never re-fetched or updated (`protected_tickers`; also guarded by `skip_existing`).
- Original-10 `daily_prices` row count: **12,350 before, 12,350 after**.
- Original-10 `adj_close` checksum (`ticker|date|adj_close`, SHA-256): `3d74e504308398f9edfac07f83330cf74290ff58a39731b78f0f025bb9743ce7` before and after (unchanged).
- Original 21 cached CSVs in `data/`: all 21 SHA-256 hashes unchanged; 41 new CSVs added.
- Stage 1 ingest run 1: 41 succeeded (40 new stocks + `^NSEI`), 10 skipped as protected, 0 failed; 62,557 total rows / 62,557 distinct `(symbol_id, date)`.
- Stage 1 ingest run 2 (rerun): 0 fetched, 10 skipped protected, 41 skipped existing; 62,557 rows / 62,557 distinct unchanged.
- `symbols.instrument_type`: `stock` for all 50 stocks (including the original 10), `index` for `^NSEI`. `/symbols` exposes it, the dashboard excludes indices from the dropdown, and `/forecast/%5ENSEI` returns HTTP 400.

## Common calendar and per-symbol coverage

Common calendar = union of dates present across the 51 stored symbols in the range: **1235 dates** (2021-12-01 to 2026-11-30). Missing dates are counted only from each symbol's own first date, per your instruction.

| Symbol | Type | First date | Last date | Rows | Missing from first date | >15% 1-day adj_close moves |
|---|---|---|---|---:|---:|---:|
| ADANIENT.NS | stock | 2021-12-01 | 2026-11-30 | 1235 | 0 | 9 |
| ADANIPORTS.NS | stock | 2021-12-01 | 2026-11-30 | 1235 | 0 | 4 |
| APOLLOHOSP.NS | stock | 2021-12-01 | 2026-11-30 | 1235 | 0 | 0 |
| ASIANPAINT.NS | stock | 2021-12-01 | 2026-11-30 | 1235 | 0 | 0 |
| AXISBANK.NS | stock | 2021-12-01 | 2026-11-30 | 1235 | 0 | 0 |
| BAJAJ-AUTO.NS | stock | 2021-12-01 | 2026-11-30 | 1235 | 0 | 0 |
| BAJAJFINSV.NS | stock | 2021-12-01 | 2026-11-30 | 1235 | 0 | 0 |
| BAJFINANCE.NS | stock | 2021-12-01 | 2026-11-30 | 1235 | 0 | 0 |
| BEL.NS | stock | 2021-12-01 | 2026-11-30 | 1235 | 0 | 1 |
| BHARTIARTL.NS | stock | 2021-12-01 | 2026-11-30 | 1235 | 0 | 0 |
| BSE.NS | stock | 2021-12-01 | 2026-11-30 | 1235 | 0 | 5 |
| CIPLA.NS | stock | 2021-12-01 | 2026-11-30 | 1235 | 0 | 0 |
| COALINDIA.NS | stock | 2021-12-01 | 2026-11-30 | 1235 | 0 | 0 |
| DRREDDY.NS | stock | 2021-12-01 | 2026-11-30 | 1235 | 0 | 0 |
| EICHERMOT.NS | stock | 2021-12-01 | 2026-11-30 | 1235 | 0 | 0 |
| ETERNAL.NS | stock | 2021-12-01 | 2026-11-30 | 1235 | 0 | 2 |
| GRASIM.NS | stock | 2021-12-01 | 2026-11-30 | 1235 | 0 | 0 |
| HCLTECH.NS | stock | 2021-12-01 | 2026-11-30 | 1235 | 0 | 0 |
| HDFCBANK.NS | stock | 2021-12-01 | 2026-11-30 | 1235 | 0 | 0 |
| HDFCLIFE.NS | stock | 2021-12-01 | 2026-11-30 | 1235 | 0 | 0 |
| HINDALCO.NS | stock | 2021-12-01 | 2026-11-30 | 1235 | 0 | 0 |
| HINDUNILVR.NS | stock | 2021-12-01 | 2026-11-30 | 1235 | 0 | 0 |
| ICICIBANK.NS | stock | 2021-12-01 | 2026-11-30 | 1235 | 0 | 0 |
| INDIGO.NS | stock | 2021-12-01 | 2026-11-30 | 1235 | 0 | 0 |
| INFY.NS | stock | 2021-12-01 | 2026-11-30 | 1235 | 0 | 0 |
| ITC.NS | stock | 2021-12-01 | 2026-11-30 | 1235 | 0 | 0 |
| JIOFIN.NS | stock | 2023-08-21 | 2026-11-30 | 808 | 0 | 0 |
| JSWSTEEL.NS | stock | 2021-12-01 | 2026-11-30 | 1235 | 0 | 0 |
| KOTAKBANK.NS | stock | 2021-12-01 | 2026-11-30 | 1235 | 0 | 0 |
| LT.NS | stock | 2021-12-01 | 2026-11-30 | 1235 | 0 | 0 |
| M&M.NS | stock | 2021-12-01 | 2026-11-30 | 1235 | 0 | 0 |
| MARUTI.NS | stock | 2021-12-01 | 2026-11-30 | 1235 | 0 | 0 |
| MAXHEALTH.NS | stock | 2021-12-01 | 2026-11-30 | 1235 | 0 | 0 |
| NESTLEIND.NS | stock | 2021-12-01 | 2026-11-30 | 1235 | 0 | 0 |
| NTPC.NS | stock | 2021-12-01 | 2026-11-30 | 1235 | 0 | 1 |
| ONGC.NS | stock | 2021-12-01 | 2026-11-30 | 1235 | 0 | 1 |
| POWERGRID.NS | stock | 2021-12-01 | 2026-11-30 | 1235 | 0 | 0 |
| RELIANCE.NS | stock | 2021-12-01 | 2026-11-30 | 1235 | 0 | 0 |
| SBILIFE.NS | stock | 2021-12-01 | 2026-11-30 | 1235 | 0 | 0 |
| SBIN.NS | stock | 2021-12-01 | 2026-11-30 | 1235 | 0 | 0 |
| SHRIRAMFIN.NS | stock | 2021-12-01 | 2026-11-30 | 1235 | 0 | 0 |
| SUNPHARMA.NS | stock | 2021-12-01 | 2026-11-30 | 1235 | 0 | 0 |
| TATACONSUM.NS | stock | 2021-12-01 | 2026-11-30 | 1235 | 0 | 0 |
| TATASTEEL.NS | stock | 2021-12-01 | 2026-11-30 | 1235 | 0 | 0 |
| TCS.NS | stock | 2021-12-01 | 2026-11-30 | 1235 | 0 | 0 |
| TECHM.NS | stock | 2021-12-01 | 2026-11-30 | 1235 | 0 | 0 |
| TITAN.NS | stock | 2021-12-01 | 2026-11-30 | 1235 | 0 | 0 |
| TMPV.NS | stock | 2021-12-01 | 2026-11-30 | 1235 | 0 | 1 |
| TRENT.NS | stock | 2021-12-01 | 2026-11-30 | 1235 | 0 | 2 |
| ULTRACEMCO.NS | stock | 2021-12-01 | 2026-11-30 | 1235 | 0 | 0 |
| ^NSEI | index | 2021-12-01 | 2026-11-30 | 1234 | 1 | 0 |

### Missing dates

- All 50 stocks: 0 missing dates from their first date against the 1,235-date common calendar.
- `^NSEI` (index): **1 missing date — `2026-01-15`** (1,234 rows vs 1,235 calendar dates). All 50 stocks have data on that date. Flag for review; no fill applied.

### One-day `adj_close` moves over 15%

| Symbol | Date | 1-day adj_close move | adj_close | close |
|---|---|---:|---:|---:|
| ADANIENT.NS | 2023-01-27 | -18.52% | 2756.43 | 2761.45 |
| ADANIENT.NS | 2023-02-01 | -28.20% | 2131.47 | 2135.35 |
| ADANIENT.NS | 2023-02-02 | -26.70% | 1562.41 | 1565.25 |
| ADANIENT.NS | 2023-02-08 | +20.04% | 2160.32 | 2164.25 |
| ADANIENT.NS | 2023-03-03 | +16.94% | 1876.09 | 1879.50 |
| ADANIENT.NS | 2023-05-22 | +18.92% | 2321.88 | 2326.10 |
| ADANIENT.NS | 2023-12-05 | +16.91% | 2955.41 | 2959.35 |
| ADANIENT.NS | 2024-06-04 | -19.31% | 2937.33 | 2941.25 |
| ADANIENT.NS | 2024-11-21 | -22.61% | 2181.59 | 2183.65 |
| ADANIPORTS.NS | 2023-01-27 | -16.29% | 585.11 | 596.95 |
| ADANIPORTS.NS | 2023-02-01 | -19.18% | 485.33 | 495.15 |
| ADANIPORTS.NS | 2023-12-05 | +15.30% | 999.67 | 1013.10 |
| ADANIPORTS.NS | 2024-06-04 | -21.15% | 1232.40 | 1248.95 |
| BEL.NS | 2024-06-04 | -19.80% | 251.46 | 255.55 |
| BSE.NS | 2022-03-10 | +18.60% | 277.25 | 291.05 |
| BSE.NS | 2023-11-13 | +15.47% | 765.29 | 773.97 |
| BSE.NS | 2024-09-16 | +18.23% | 1137.34 | 1143.93 |
| BSE.NS | 2024-09-18 | +16.87% | 1291.23 | 1298.72 |
| BSE.NS | 2025-03-28 | +16.98% | 1816.07 | 1826.60 |
| ETERNAL.NS | 2022-01-24 | -19.62% | 91.35 | 91.35 |
| ETERNAL.NS | 2022-08-02 | +19.98% | 55.55 | 55.55 |
| NTPC.NS | 2024-06-04 | -15.45% | 309.45 | 331.25 |
| ONGC.NS | 2024-06-04 | -16.83% | 204.75 | 236.30 |
| TMPV.NS | 2025-10-14 | -40.15% | 392.20 | 395.45 |
| TRENT.NS | 2024-02-07 | +18.86% | 3598.45 | 3607.50 |
| TRENT.NS | 2026-01-01 | -33.05% | 2860.71 | 2864.93 |

## Flags for manual review

### Short histories

- **`JIOFIN.NS` (Jio Financial Services)**: first date `2023-08-21`, 808 rows, 0 missing dates from first date. Confirmed NSE demerger of financial services undertaking from Reliance Industries (record date `20-Jul-2023`; allotment `11-Aug-2023`), listing on `21-Aug-2023`:
  - [Reliance record-date intimation, 08-Jul-2023](https://nsearchives.nseindia.in/corporate/RELIANCE_08072023143329_updateandintimationofrecorddate_signed.pdf)
  - [JFSL share allotment intimation, 11-Aug-2023](https://nsearchives.nseindia.in/corporate/RELIANCE_11082023235314_JFSL.pdf)
- All other 49 stocks and `^NSEI` start on `2021-12-01` with 1,235 rows (index 1,234).

### Confirmed demergers (NSE corporate actions / announcements)

Small demergers can be missed by a 15% move rule (for example ITC's ~4.5% adjusted move and HUL's ~5.0% adjusted move on their ex-dates, with visible `adj_close` vs `close` offsets). Confirmed from NSE corporate actions and announcements:

| Symbol | NSE ex-date | Corporate action | NSE confirmation link |
|---|---|---|---|
| `RELIANCE.NS` | 2023-07-20 | Demerger (Jio Financial Services; `JIOFIN.NS` listed 2023-08-21) | [NSE intimation](https://nsearchives.nseindia.in/corporate/RELIANCE_08072023143329_updateandintimationofrecorddate_signed.pdf) · [NSE allotment](https://nsearchives.nseindia.in/corporate/RELIANCE_11082023235314_JFSL.pdf) |
| `ITC.NS` | 2025-01-06 | Demerger of Hotels Business into ITC Hotels Limited | [NSE record-date intimation](https://nsearchives.nseindia.in/corporate/ITC_18122024125536_SE_Recorddate_.pdf) |
| `TMPV.NS` | 2025-10-14 | Composite scheme / demerger of Commercial Vehicles business; 1-day adj_close move -40.15% | [NSE record date](https://nsearchives.nseindia.in/corporate/TATAMOTORSSJS_01102025114858_NSEBSERECORDDATE.pdf) · [NSE transfer letter](https://nsearchives.nseindia.in/corporate/TATAMOTORSSJS_03102025195707_LetterNSEBSEtransferofcvbusiness.pdf) · [NSE listing](https://nsearchives.nseindia.in/corporate/TATAMOTORSSJS_10112025220440_NSEBSELISTING.pdf) |
| `HINDUNILVR.NS` | 2025-12-05 | Demerger of Ice Cream Business | [NSE record date](https://nsearchives.nseindia.in/corporate/HINDUNILVR_18112025175401_SEIntimationRecordDate18112025signed.pdf) · [NSE NCLT sanction](https://nsearchives.nseindia.in/corporate/HINDUNILVR_30102025210005_SEIntimationFinalOrdersigned.pdf) |

Other confirmed NSE corporate actions in the window (bonuses, face-value splits, and schemes) are recorded in the NSE corporate actions API; yfinance `adj_close` reflects them, so they are not data errors. No duplicate rows were introduced and no data was altered.

### Ticker changes / naming mismatches for review

| Current official NSE symbol / Yahoo ticker | Prior name or entity | Evidence |
|---|---|---|
| `ETERNAL` / `ETERNAL.NS` | Zomato Limited (renamed Eternal Limited, 2025) | [NSE name-change intimation, 06-Feb-2025](https://nsearchives.nseindia.in/corporate/ZOMATO_06022025170452_Zomatonamechangesigned.pdf) |
| `SHRIRAMFIN` / `SHRIRAMFIN.NS` | Shriram Transport Finance Company Limited (renamed/amalgamated 2022; 5:1 split 10-Jan-2025) | [NSE name-change intimation, 30-Nov-2022](https://nsearchives.nseindia.in/corporate/SRTRANSFIN_30112022210524_NSEBSEREG30Changeofname.pdf) · [NSE split record date](https://nsearchives.nseindia.in/corporate/Mathew_23122024105132_Intimation_of_Record_Date.pdf) |
| `TMPV` / `TMPV.NS` | Tata Motors Limited (post-demerger renamed Tata Motors Passenger Vehicles) | [NSE name-change intimation, 30-Oct-2025](https://nsearchives.nseindia.in/corporate/TATAMOTORSSJS_30102025175401_NSEBSENAMECHANGE.pdf) |
| `JIOFIN` / `JIOFIN.NS` | New listing from Reliance demerger (2023-08-21) | [Reliance record-date intimation](https://nsearchives.nseindia.in/corporate/RELIANCE_08072023143329_updateandintimationofrecorddate_signed.pdf) |
- The 2026-12-24 official Nifty 50 constituent file has no unresolved Yahoo tickers; Yahoo's own historical company/symbol names for these tickers were not separately audited.

### Unexplained large move / calendar gap

- **`TRENT.NS` `-33.05%` on `2026-01-01`**: largest single-day move not matching an NSE-listed corporate action on that date (NSE shows bonus 1:2 ex-date `04-Jun-2026`). Flag for manual verification; no fill or deletion applied.
- **`^NSEI` missing `2026-01-15`**: index-only gap against the 1,235-date stock calendar; flag for manual verification.
