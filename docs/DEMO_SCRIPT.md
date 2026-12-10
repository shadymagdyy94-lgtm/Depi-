# Demo script — DEPI final presentation (Thursday 10 Dec 2026)

Deck: "FinTech Customer 360 Lakehouse — DEPI Final Demo" (17 slides, ~9.5 min; slide 15 = the six USPs) + live demo (~6 min) + questions.
Data: **Snowflake FINTECH_DB is the project's source** (decided 2026-12-09). The first generated 100k dataset is kept in
`_archive_local_100k\` and is not used. Slide numbers are approximate (≈) because Snowflake adds a batch every hour; they already allow for a few
more batches. Say "about" when presenting them.

## Before the session (15 min earlier)
1. Docker Desktop running. Close the departments app and Power BI (DuckDB allows one writer).
2. Optional time saver: start `airflow\RUN_AIRFLOW.bat test 2026-12-10` (the day of the run) now and only show the result
   (12 tasks; the first one extracts from Snowflake, so `snowflake.env` must be in the project folder; the data's
   as-of date, 2025-12-31, comes from the extract, not from the run date).
3. Re-run `.venv\Scripts\python tests\kpi_report.py` — every KPI must show `"pass": true`.
4. Open Power BI (`powerbi\FinTech360.pbip`) and press Refresh; open the departments app (desktop icon **FinTech Customer 360**).

## Live demo (6 steps)
| # | Show | Say |
|---|------|-----|
| 1 | `landing\2025-12-31\` — 9 CSV files and `_SUCCESS` (written by the Snowflake extract) | We read a folder only after the extract proved it matches Snowflake. |
| 2 | Airflow: the 12 tasks green (or the finished run's log) | One DAG does the whole day: extract from Snowflake, wait, load, check, build, test, refresh, pause the pool. |
| 3 | `lake\_audit\bronze_load_log.csv` | Every file: rows in = rows written, a SHA-256 fingerprint, older batches superseded and kept. |
| 4 | One customer in `silver.dim_customer_history` | Each change of risk band is a new version; exactly one is current. |
| 5 | Power BI → Customer 360, then move the As-of date back | The same customer as they were on that date — this is the SCD2 history at work. |
| 6 | Departments app: log in as `collector1` (collections: Mass segment only, full names), then as `lending1` (all segments, names masked) | Same platform, different rows and masked personal data per role. |

## Numbers to remember (Snowflake, approximate — grows hourly)
- ≈ 7,550 customers · ≈ 37,750 loans · ≈ 259,000 installments · ≈ 45,300 collections · ≈ 15,100 limit events · ≈ 22,500 customer updates
- ≈ 29,100 customer versions, 0 gaps · 138 dbt steps (0 errors, 1 warning) · 111 data tests · every Bronze load reconciled
- ≈ 89 M EGP outstanding · NPL ≈ 21% · ≈ 30% of the open book overdue · default ≈ 5% · recovery ≈ 32% · arrears ≈ 26 M EGP

## Likely questions
- **Where does the data come from?** Snowflake FINTECH_DB; the team's job adds a batch every hour, the platform syncs every 5 minutes.
- **Why dbt snapshots for SCD2?** One mechanism, tested (one current row, no gaps), no hand-written MERGE.
- **What happens to bad rows?** They go to `__rejected` tables with a reason; the day is not blocked.
- **Cost on Azure?** The Dedicated SQL pool is resumed only for the run and paused after it; budget alert at $200.
- **How is access controlled?** Roles decide pages; row-level security by segment and city; personal data full / masked / hidden per role.

Team task sheets (one PDF per member): `Team Tasks\`.
