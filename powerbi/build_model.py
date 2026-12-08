"""
Phase 9 — writes the Power BI project (PBIP) of the FinTech Customer 360 semantic model (architecture doc §13 / §14):

  powerbi/FinTech360.pbip                      open this in Power BI Desktop
  powerbi/FinTech360.SemanticModel/            the model as TMDL text: tables, relationships, measures, RLS roles
  powerbi/FinTech360.Report/                   the report: written by build_report.py

  .venv\\Scripts\\python powerbi\\export_gold.py       data -> powerbi/data/*.parquet
  .venv\\Scripts\\python powerbi\\build_model.py       this script (columns are read from those Parquet files)

Import mode: every table reads its Parquet file through the DataFolder parameter (this PC's powerbi/data folder; change
it in Desktop: Transform data > Edit parameters). Star schema, single-direction one-to-many relationships:
  Segment -> Customer, Loan Performance, Collections, Portfolio Snapshot, Risk Migration   (RLS: one role per segment)
  Customer -> Customer History, Limit History, Loans, Installments
  Date -> Loans (disbursement), Installments (due), Loan Performance (cohort), Collections (week), Portfolio Snapshot,
          Risk Migration
Installments relate to Customer, not to Loans: Date -> Loans -> Installments plus Date -> Installments would be two
filter paths (ambiguous). GUIDs are uuid5 of the object name, so a rebuild changes only what really changed.
"""
import json
import shutil
import uuid
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parents[1]
PBI = ROOT / "powerbi"
DATA = PBI / "data"
NAME = "FinTech360"
SM = PBI / f"{NAME}.SemanticModel"
RPT = PBI / f"{NAME}.Report"
NS = uuid.UUID("6f1c3a52-9d1e-4b7a-8a3e-2f0c5d9b7e11")

TABLES = ["Date", "Segment", "Customer", "Customer History", "Limit History", "Loans", "Installments",
          "Loan Performance", "Collections", "Portfolio Snapshot", "Risk Band Trend", "Risk Migration", "As Of Date"]
SEGMENTS = ["Mass", "Affluent", "Premium", "SME Owner", "Student"]   # Student: in the Snowflake source (2026-12-08)

# (from table, from column, to table, to column) — "to" is the one side
RELATIONSHIPS = [
    ("Customer", "segment", "Segment", "segment"),
    ("Loan Performance", "segment", "Segment", "segment"),
    ("Collections", "segment", "Segment", "segment"),
    ("Risk Migration", "segment", "Segment", "segment"),
    ("Portfolio Snapshot", "segment", "Segment", "segment"),
    ("Risk Band Trend", "segment", "Segment", "segment"),
    ("Customer History", "customer_id", "Customer", "customer_id"),
    ("Limit History", "customer_id", "Customer", "customer_id"),
    ("Loans", "customer_id", "Customer", "customer_id"),
    ("Installments", "customer_id", "Customer", "customer_id"),
    ("Loans", "disbursement_date_sk", "Date", "date_sk"),
    ("Installments", "due_date_sk", "Date", "date_sk"),
    ("Loan Performance", "cohort_month_sk", "Date", "date_sk"),
    ("Collections", "week_start_sk", "Date", "date_sk"),
    ("Risk Migration", "migration_date_sk", "Date", "date_sk"),
    ("Portfolio Snapshot", "snapshot_date_sk", "Date", "date_sk"),
    ("Risk Band Trend", "snapshot_date_sk", "Date", "date_sk"),
]   # As Of Date has no relationship on purpose: it only feeds the point-in-time measures

PCT, MONEY, COUNT = "0.00%", "#,0", "#,0"
PIT = ("IF ( HASONEVALUE ( Customer[customer_id] ), VAR d = [As Of] RETURN COALESCE ( CALCULATE ( MAX ( '{table}'[{col}] ), "
       "'{table}'[valid_from] <= d, '{table}'[valid_to] > d ), \"n/a\" ), \"–\" )")
# table -> [(measure, DAX, format)] — architecture doc §13 definitions; Gold reconciles the same numbers
MEASURES = {
    "Customer": [
        ("Total Customers", "COUNTROWS ( Customer )", COUNT),
        ("Total Portfolio", "SUM ( Customer[total_exposure] )", MONEY),
        ("Total Overdue", "SUM ( Customer[total_overdue_amount] )", MONEY),
        ("Overdue %", "DIVIDE ( [Total Overdue], [Total Portfolio] )", PCT),
        ("Total Credit Limit", "SUM ( Customer[current_credit_limit] )", MONEY),
        ("Avg Utilization %", "DIVIDE ( AVERAGE ( Customer[limit_utilization_pct] ), 100 )", "0.0%"),
        ("Customers with Default", "CALCULATE ( COUNTROWS ( Customer ), Customer[has_defaulted_loan] = 1 )", COUNT),
        ("Avg Credit Score", "AVERAGE ( Customer[current_credit_score] )", "0"),
    ],
    "Loan Performance": [
        ("Loans Disbursed", "SUM ( 'Loan Performance'[loans_disbursed] )", COUNT),
        ("Disbursed Amount", "SUM ( 'Loan Performance'[disbursed_amount] )", MONEY),
        ("Default Rate", "DIVIDE ( SUM ( 'Loan Performance'[defaulted_loans] ), SUM ( 'Loan Performance'[loans_disbursed] ) )", PCT),
        ("NPL Ratio", "DIVIDE ( SUM ( 'Loan Performance'[npl_balance] ), SUM ( 'Loan Performance'[open_balance] ) )", PCT),
        ("On-time Rate", "DIVIDE ( SUM ( 'Loan Performance'[installments_on_time] ), SUM ( 'Loan Performance'[installments_due] ) )", PCT),
    ],
    "Collections": [
        ("Collections Due", "SUM ( Collections[amount_due] )", MONEY),
        ("Recovered", "SUM ( Collections[recovered_amount] )", MONEY),
        ("Recovery Rate", "DIVIDE ( [Recovered], [Collections Due] )", PCT),
        ("Collection Actions", "SUM ( Collections[actions_count] )", COUNT),
    ],
    "Risk Migration": [
        ("Migrations", "COUNTROWS ( 'Risk Migration' )", COUNT),
        ("Migrations Worsened", "CALCULATE ( [Migrations], 'Risk Migration'[direction] = \"Worsened\" )", COUNT),
        ("Migrations Improved", "CALCULATE ( [Migrations], 'Risk Migration'[direction] = \"Improved\" )", COUNT),
        ("Net Migration", "[Migrations Improved] - [Migrations Worsened]", COUNT),
    ],
    # arrears are a balance: over a period take the last snapshot date in it, never the sum of month ends
    "Portfolio Snapshot": [
        ("Arrears", "VAR d = CALCULATE ( MAX ( 'Portfolio Snapshot'[snapshot_date] ) ) RETURN "
                    "CALCULATE ( SUM ( 'Portfolio Snapshot'[arrears_amount] ), 'Portfolio Snapshot'[snapshot_date] = d )", MONEY),
        ("Arrears 90+", "CALCULATE ( [Arrears], 'Portfolio Snapshot'[bucket_order] >= 4 )", MONEY),
        ("Arrears 90+ %", "DIVIDE ( [Arrears 90+], [Arrears] )", PCT),
    ],
    "Risk Band Trend": [
        ("Band Customers", "VAR d = CALCULATE ( MAX ( 'Risk Band Trend'[snapshot_date] ) ) RETURN "
                           "CALCULATE ( SUM ( 'Risk Band Trend'[customers] ), 'Risk Band Trend'[snapshot_date] = d )", COUNT),
    ],
    # Customer 360 point in time (doc §14): the SCD2 version valid on the date chosen in the As Of slicer
    "As Of Date": [
        ("As Of", "MAX ( 'As Of Date'[as_of_date] )", "yyyy-mm-dd"),
        ("Risk Band (as of)", PIT.format(col="risk_band", table="Customer History"), None),
        ("Segment (as of)", PIT.format(col="segment", table="Customer History"), None),
        ("Credit Score (as of)", "IF ( HASONEVALUE ( Customer[customer_id] ), VAR d = [As Of] RETURN CALCULATE ( "
                                 "MAX ( 'Customer History'[credit_score] ), 'Customer History'[valid_from] <= d, "
                                 "'Customer History'[valid_to] > d ) )", "0"),
        ("Credit Limit (as of)", "VAR d = [As Of] RETURN CALCULATE ( SUM ( 'Limit History'[credit_limit_egp] ), "
                                 "'Limit History'[valid_from] <= d, 'Limit History'[valid_to] > d )", MONEY),
    ],
    # one customer's history lines on the Customer 360 page (a version's value on its valid_from date)
    "Customer History": [("Credit Score (version)", "MAX ( 'Customer History'[credit_score] )", "0")],
    "Limit History": [("Credit Limit (version)", "MAX ( 'Limit History'[credit_limit_egp] )", MONEY)],
    "Installments": [
        ("Installments Overdue Amount",
         "SUMX ( FILTER ( Installments, Installments[status] IN { \"Overdue\", \"Partially Paid\" } ), "
         "Installments[amount_due] - Installments[amount_paid] )", MONEY),
    ],
}

SORT_BY = {("Date", "month_name"): "month", ("Date", "day_name"): "day_of_week", ("Collections", "bucket"): "bucket_order",
           ("Portfolio Snapshot", "bucket"): "bucket_order"}
DUCK_TO_TMDL = {"VARCHAR": "string", "BIGINT": "int64", "INTEGER": "int64", "DATE": "dateTime", "TIMESTAMP": "dateTime",
                "DOUBLE": "double", "BOOLEAN": "boolean"}


def guid(*parts):
    return str(uuid.uuid5(NS, "/".join(parts)))


def q(name):
    """TMDL / DAX object name: quoted when it is not a plain identifier."""
    return name if name.replace("_", "").isalnum() and not name[0].isdigit() else "'" + name.replace("'", "''") + "'"


def columns(table):
    con = duckdb.connect()
    rows = con.execute(f"describe select * from read_parquet('{(DATA / f'{table}.parquet').as_posix()}')").fetchall()
    con.close()
    return [(r[0], r[1]) for r in rows]


def data_type(duck):
    return "decimal" if duck.startswith("DECIMAL") else DUCK_TO_TMDL[duck]


def column_tmdl(table, col, duck):
    dt = data_type(duck)
    lines = [f"\tcolumn {q(col)}", f"\t\tdataType: {dt}"]
    if dt == "dateTime":
        lines.append("\t\tformatString: yyyy-mm-dd")
    elif dt == "decimal":
        lines.append("\t\tformatString: #,0.00")
    elif dt == "int64":
        lines.append("\t\tformatString: 0")
    if table == "Date" and col == "full_date":
        lines.append("\t\tisKey")
    if col.endswith("_sk"):
        lines.append("\t\tisHidden")
    lines.append(f"\t\tlineageTag: {guid(table, col)}")
    # amounts and counts sum by default; keys, codes, dates, averages, rates and scores never sum
    additive = (dt == "decimal" or col.endswith(("_count", "_loans", "_disbursed")) or col.startswith("installments_")
                or col == "open_loans")
    no_sum = col.startswith("avg_") or any(k in col for k in ("_pct", "rate", "score", "dpd", "tenor"))
    lines.append(f"\t\tsummarizeBy: {'sum' if additive and not no_sum else 'none'}")
    lines.append(f"\t\tsourceColumn: {col}")
    if (table, col) in SORT_BY:
        lines.append(f"\t\tsortByColumn: {SORT_BY[(table, col)]}")
    lines += ["", "\t\tannotation SummarizationSetBy = Automatic", ""]
    return lines


def table_tmdl(table):
    out = [f"table {q(table)}", f"\tlineageTag: {guid(table)}"]
    if table == "Date":
        out.append("\tdataCategory: Time")
    out.append("")
    for name, dax, fmt in MEASURES.get(table, []):
        out += [f"\tmeasure {q(name)} = {dax}"] + ([f"\t\tformatString: {fmt}"] if fmt else []) + [
            f"\t\tlineageTag: {guid(table, 'measure', name)}", ""]
    for col, duck in columns(table):
        out += column_tmdl(table, col, duck)
    out += [f"\tpartition {q(table)} = m", "\t\tmode: import", "\t\tsource =",
            "\t\t\t\tlet",
            f'\t\t\t\t    Source = Parquet.Document(File.Contents(DataFolder & "\\{table}.parquet"))',
            "\t\t\t\tin",
            "\t\t\t\t    Source", "",
            "\tannotation PBI_ResultType = Table", ""]
    return "\n".join(out)


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")


def build():
    missing = [t for t in TABLES if not (DATA / f"{t}.parquet").exists()]
    if missing:
        raise SystemExit(f"run powerbi/export_gold.py first (missing: {missing})")
    if (SM / "definition").exists():
        shutil.rmtree(SM / "definition")        # generated: rebuilt from scratch so a removed table / role disappears
    d = SM / "definition"
    write(SM / "definition.pbism", json.dumps({"version": "4.0", "settings": {}}, indent=2) + "\n")
    write(d / "database.tmdl", "database\n\tcompatibilityLevel: 1600\n\n")
    model = ["model Model", "\tculture: en-US", "\tdefaultPowerBIDataSourceVersion: powerBI_V3",
             "\tsourceQueryCulture: en-US", "\tdataAccessOptions", "\t\tlegacyRedirects", "\t\treturnErrorValuesAsNull", "",
             "annotation __PBI_TimeIntelligenceEnabled = 0", "",
             f"annotation PBI_QueryOrder = {json.dumps(['DataFolder'] + TABLES)}", ""]
    model += [f"ref table {q(t)}" for t in TABLES] + [""]
    model += [f"ref role {q('Segment ' + s)}" for s in SEGMENTS] + [""]
    write(d / "model.tmdl", "\n".join(model))
    folder = str(DATA).replace('"', '""')
    write(d / "expressions.tmdl",
          f'expression DataFolder = "{folder}" meta [IsParameterQuery=true, Type="Text", IsParameterQueryRequired=true]\n'
          f"\tlineageTag: {guid('expression', 'DataFolder')}\n\n\tannotation PBI_ResultType = Text\n\n")
    for t in TABLES:
        write(d / "tables" / f"{t}.tmdl", table_tmdl(t))
    rel = []
    for ft, fc, tt, tc in RELATIONSHIPS:
        rel += [f"relationship {guid('rel', ft, fc, tt, tc)}", f"\tfromColumn: {q(ft)}.{q(fc)}", f"\ttoColumn: {q(tt)}.{q(tc)}", ""]
    write(d / "relationships.tmdl", "\n".join(rel))
    for s in SEGMENTS:
        role = "Segment " + s
        write(d / "roles" / f"{role}.tmdl", "\n".join([
            f"role {q(role)}", "\tmodelPermission: read", "",
            f'\ttablePermission Segment = Segment[segment] = "{s}"', ""]))

    write(PBI / f"{NAME}.pbip", json.dumps({
        "version": "1.0", "artifacts": [{"report": {"path": f"{NAME}.Report"}}], "settings": {"enableAutoRecovery": True}},
        indent=2) + "\n")
    n_cols = sum(len(columns(t)) for t in TABLES)
    n_meas = sum(len(v) for v in MEASURES.values())
    print(f"{NAME}.pbip: {len(TABLES)} tables, {n_cols} columns, {n_meas} measures, {len(RELATIONSHIPS)} relationships, "
          f"{len(SEGMENTS)} RLS roles -> {PBI}")


if __name__ == "__main__":
    build()
