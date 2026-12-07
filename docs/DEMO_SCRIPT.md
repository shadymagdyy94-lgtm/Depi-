# Demo script — DEPI final presentation (Thursday 10 Dec 2026)

Deck: "FinTech Customer 360 Lakehouse — DEPI Final Demo" (16 slides, ~9 min) + live demo (~6 min) + questions.

## Before the session (15 min earlier)
1. Docker Desktop running. Close the departments app and Power BI (DuckDB allows one writer).
2. Optional time saver: start `airflow\RUN_AIRFLOW.bat test 2026-11-22` now (about 8 min end to end) and only show the result.
3. Re-run `.venv\Scripts\python tests\kpi_report.py` — every KPI must show `"pass": true`.
4. Open Power BI (`powerbi\FinTech360.pbip`) and press Refresh; open the departments app (desktop icon **FinTech Customer 360**).

## Live demo (6 steps)
| # | Show | Say |
|---|------|-----|
| 1 | `landing\2026-11-22\` — 9 CSV files and `_SUCCESS` | The source tells us it finished; we never read a half-copied folder. |
| 2 | Airflow: the 11 tasks green (or the finished run's log) | One DAG does the whole day: wait, load, check, build, test, refresh, pause the pool. |
| 3 | `lake\_audit\bronze_load_log.csv` | Every file: rows in = rows written, plus a SHA-256 fingerprint. |
| 4 | One customer in `silver.dim_customer_history` | Each change of risk band is a new version; exactly one is current. |
| 5 | Power BI → Customer 360, then move the As-of date back | The same customer as they were on that date — this is the SCD2 history at work. |
| 6 | Departments app: log in as collections, then as retail | Same platform, different rows and masked personal data per role. |

## Numbers to remember
- 100,000 customers · 122,620 loans · 2.24 M installments · 5.8 M rows per extract
- 1,897,121 customer versions, 0 gaps · 138/138 dbt steps · 111 data tests · 247 Python tests
- 21.14 bn EGP outstanding · NPL 1.51% · default 6.07% · recovery 11.17% · arrears 246.4 M EGP

## Likely questions
- **Why dbt snapshots for SCD2?** One mechanism, tested (one current row, no gaps), no hand-written MERGE.
- **What happens to bad rows?** They go to `__rejected` tables with a reason; the day is not blocked.
- **Cost on Azure?** The Dedicated SQL pool is resumed only for the run and paused after it; budget alert at $200.
- **How is access controlled?** Roles decide pages; row-level security by segment and city; personal data full / masked / hidden per role.
