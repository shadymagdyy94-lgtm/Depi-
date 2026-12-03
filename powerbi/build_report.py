"""
Phase 9 — writes the report of powerbi/FinTech360.pbip in the PBIR format (one JSON file per page / visual, validated
against Microsoft's published schemas by tests/test_powerbi.py). The four dashboards of architecture doc §14:

  1 Executive Summary   2 Customer 360   3 Collections Analytics   4 Risk Analytics

  .venv\\Scripts\\python powerbi\\build_report.py        (after build_model.py; then open powerbi\\FinTech360.pbip)

Every visual uses the model's measures / columns by name (tests check each one exists). Generated: the folder is
rebuilt from scratch; edit this file, not the JSON.
"""
import json
import re
import shutil
import sys
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_model as bm  # noqa: E402

RPT = bm.RPT
SCHEMA = "https://developer.microsoft.com/json-schemas/fabric/item/report/definition"
S_REPORT, S_PAGE, S_PAGES = f"{SCHEMA}/report/3.3.0/schema.json", f"{SCHEMA}/page/2.1.0/schema.json", f"{SCHEMA}/pagesMetadata/1.1.0/schema.json"
S_VERSION, S_VISUAL = f"{SCHEMA}/versionMetadata/1.0.0/schema.json", f"{SCHEMA}/visualContainer/2.13.0/schema.json"
S_PBIR = "https://developer.microsoft.com/json-schemas/fabric/item/report/definitionProperties/2.0.0/schema.json"
W, H = 1280, 720
MEASURE_TABLE = {m: t for t, ms in bm.MEASURES.items() for m, _, _ in ms}


def vid(*parts):
    return uuid.uuid5(bm.NS, "/".join(("report",) + parts)).hex[:20]


def lit(v):
    return {"expr": {"Literal": {"Value": v}}}


def field(ref):
    """'Total Customers' (a measure) or 'Customer.segment' (a column) -> (query expression, queryRef, display name)."""
    if ref in MEASURE_TABLE:
        t = MEASURE_TABLE[ref]
        return {"Measure": {"Expression": {"SourceRef": {"Entity": t}}, "Property": ref}}, f"{t}.{ref}", ref
    t, c = ref.split(".", 1)
    return {"Column": {"Expression": {"SourceRef": {"Entity": t}}, "Property": c}}, f"{t}.{c}", c


def visual(page, i, vtype, x, y, w, h, title, roles, sort=None, slicer_mode="Dropdown"):
    query = {}
    for role, refs in roles.items():
        proj = []
        for r in refs:
            expr, qref, name = field(r)
            proj.append({"field": expr, "queryRef": qref, "nativeQueryRef": name})
        query[role] = {"projections": proj}
    # a card already prints the measure name under the value: its title would repeat it
    title_props = {"show": lit("false")} if vtype == "card" else {
        "show": lit("true"), "text": lit("'" + title.replace("'", "''") + "'"), "fontSize": lit("12D"), "bold": lit("true")}
    v = {"visualType": vtype, "query": {"queryState": query}, "drillFilterOtherVisuals": True,
         "visualContainerObjects": {"title": [{"properties": title_props}]}}
    if vtype == "slicer":   # 52 px high: a drop-down (a list of 100,000 customers would show nothing) or a date range
        # the container title names the field: the slicer's own header would push the drop-down box out of 66 px
        v["objects"] = {"data": [{"properties": {"mode": lit(f"'{slicer_mode}'")}}],
                        "header": [{"properties": {"show": lit("false")}}]}
    if sort:
        expr, _, _ = field(sort[0])
        v["query"]["sortDefinition"] = {"sort": [{"field": expr, "direction": sort[1]}], "isDefaultSort": False}
    return {"$schema": S_VISUAL, "name": vid(page, str(i)), "position": {"x": x, "y": y, "z": i * 1000, "width": w, "height": h, "tabOrder": i * 1000},
            "visual": v}


def cards(page, measures, y=70, h=110):
    n, gap = len(measures), 12
    w = (W - 40 - gap * (n - 1)) / n
    return [visual(page, i, "card", 20 + i * (w + gap), y, w, h, m, {"Values": [m]}) for i, m in enumerate(measures)]


TALL = 1000   # pages with a third row (doc §14 point-in-time, DPD analysis, score distribution, risk band trend)

PAGES = [
    ("Executive Summary", H, lambda p: [
        visual(p, 90, "slicer", 20, 0, 300, 66, "Segment", {"Values": ["Segment.segment"]}),
        *cards(p, ["Total Customers", "Total Portfolio", "Total Overdue", "Recovery Rate", "Default Rate", "NPL Ratio"]),
        visual(p, 10, "clusteredColumnChart", 20, 195, 610, 250, "Portfolio by segment", {"Category": ["Segment.segment"], "Y": ["Total Portfolio"]}),
        visual(p, 11, "donutChart", 650, 195, 610, 250, "Customers by risk band", {"Category": ["Customer.current_risk_band"], "Y": ["Total Customers"]}),
        visual(p, 12, "lineChart", 20, 460, 610, 245, "Disbursed amount by cohort year", {"Category": ["Date.year"], "Y": ["Disbursed Amount"]}),
        visual(p, 13, "clusteredBarChart", 650, 460, 610, 245, "Overdue % by segment", {"Category": ["Segment.segment"], "Y": ["Overdue %"]}),
    ]),
    ("Customer 360", TALL, lambda p: [
        visual(p, 90, "slicer", 20, 0, 300, 66, "Customer (pick one; 'n/a' = not a customer yet on that date)",
               {"Values": ["Customer.customer_id"]}),
        visual(p, 91, "slicer", 340, 0, 500, 66, "As of date (point in time: the end of the range)",
               {"Values": ["As Of Date.as_of_date"]}, slicer_mode="Between"),
        *cards(p, ["Risk Band (as of)", "Credit Score (as of)", "Segment (as of)", "Credit Limit (as of)", "Total Portfolio",
                   "Total Overdue"]),
        visual(p, 10, "tableEx", 20, 195, 610, 250, "Risk history (SCD2 versions)",
               {"Values": ["Customer History.valid_from", "Customer History.valid_to", "Customer History.risk_band",
                           "Customer History.credit_score", "Customer History.segment"]}, sort=("Customer History.valid_from", "Descending")),
        visual(p, 11, "tableEx", 650, 195, 610, 250, "Limit history",
               {"Values": ["Limit History.valid_from", "Limit History.limit_type", "Limit History.credit_limit_egp",
                           "Limit History.change_reason"]}, sort=("Limit History.valid_from", "Descending")),
        visual(p, 12, "tableEx", 20, 460, 610, 245, "Loans",
               {"Values": ["Loans.loan_id", "Loans.product_type", "Loans.loan_amount_egp", "Loans.outstanding_balance",
                           "Loans.dpd", "Loans.loan_status"]}),
        visual(p, 13, "tableEx", 650, 460, 610, 245, "Installments",
               {"Values": ["Installments.loan_id", "Installments.installment_no", "Installments.due_date",
                           "Installments.amount_due", "Installments.amount_paid", "Installments.status"]},
               sort=("Installments.due_date", "Descending")),
        visual(p, 14, "lineChart", 20, 720, 610, 260, "Credit score over time (SCD2 versions)",
               {"Category": ["Customer History.valid_from"], "Y": ["Credit Score (version)"]}),
        visual(p, 15, "lineChart", 650, 720, 610, 260, "Credit limit over time by type",
               {"Category": ["Limit History.valid_from"], "Y": ["Credit Limit (version)"], "Series": ["Limit History.limit_type"]}),
    ]),
    ("Collections Analytics", TALL, lambda p: [
        visual(p, 90, "slicer", 20, 0, 300, 66, "Segment", {"Values": ["Segment.segment"]}),
        *cards(p, ["Collections Due", "Recovered", "Recovery Rate", "Collection Actions", "Arrears", "Arrears 90+ %"]),
        visual(p, 10, "clusteredColumnChart", 20, 195, 610, 250, "Recovery rate by DPD bucket",
               {"Category": ["Collections.bucket"], "Y": ["Recovery Rate"]}, sort=("Collections.bucket", "Ascending")),
        visual(p, 11, "clusteredColumnChart", 650, 195, 610, 250, "Collections due by DPD bucket",
               {"Category": ["Collections.bucket"], "Y": ["Collections Due"]}, sort=("Collections.bucket", "Ascending")),
        visual(p, 12, "lineChart", 20, 460, 610, 245, "Recovered by week", {"Category": ["Collections.week_start"], "Y": ["Recovered"]}),
        visual(p, 13, "lineChart", 650, 460, 610, 245, "Portfolio arrears at month end (open book)",
               {"Category": ["Portfolio Snapshot.snapshot_date"], "Y": ["Arrears", "Arrears 90+"]}),
        visual(p, 14, "clusteredColumnChart", 20, 720, 610, 260, "Arrears today by DPD bucket",
               {"Category": ["Portfolio Snapshot.bucket"], "Y": ["Arrears"]}, sort=("Portfolio Snapshot.bucket", "Ascending")),
        visual(p, 15, "clusteredBarChart", 650, 720, 610, 260, "Arrears today by product",
               {"Category": ["Portfolio Snapshot.product_type"], "Y": ["Arrears"]}, sort=("Arrears", "Descending")),
    ]),
    ("Risk Analytics", TALL, lambda p: [
        visual(p, 90, "slicer", 20, 0, 300, 66, "Segment", {"Values": ["Segment.segment"]}),
        *cards(p, ["Migrations", "Migrations Worsened", "Migrations Improved", "Customers with Default", "Avg Credit Score"]),
        visual(p, 10, "clusteredBarChart", 20, 195, 610, 250, "Risk migration by transition",
               {"Category": ["Risk Migration.transition"], "Y": ["Migrations"]}, sort=("Migrations", "Descending")),
        visual(p, 11, "lineChart", 650, 195, 610, 250, "Worsened vs improved by year",
               {"Category": ["Date.year"], "Y": ["Migrations Worsened", "Migrations Improved"]}),
        visual(p, 12, "clusteredColumnChart", 20, 460, 610, 245, "Default rate by product",
               {"Category": ["Loan Performance.product_type"], "Y": ["Default Rate"]}, sort=("Default Rate", "Descending")),
        visual(p, 13, "clusteredColumnChart", 650, 460, 610, 245, "Default rate and NPL ratio by segment",
               {"Category": ["Segment.segment"], "Y": ["Default Rate", "NPL Ratio"]}),
        visual(p, 14, "clusteredColumnChart", 20, 720, 610, 260, "Credit score distribution (today)",
               {"Category": ["Customer.score_band"], "Y": ["Total Customers"]}, sort=("Customer.score_band", "Ascending")),
        visual(p, 15, "lineChart", 650, 720, 610, 260, "Customers by risk band at month end",
               {"Category": ["Risk Band Trend.snapshot_date"], "Y": ["Band Customers"], "Series": ["Risk Band Trend.risk_band"]}),
    ]),
]

def write(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")


def build():
    for old in (RPT / "definition", RPT / "report.json"):
        if old.is_dir():
            shutil.rmtree(old)
        elif old.exists():
            old.unlink()
    d = RPT / "definition"
    write(RPT / "definition.pbir", {"$schema": S_PBIR, "version": "4.0",
                                    "datasetReference": {"byPath": {"path": f"../{bm.NAME}.SemanticModel"}}})
    write(d / "version.json", {"$schema": S_VERSION, "version": "2.0.0"})
    write(d / "report.json", {"$schema": S_REPORT, "themeCollection": {}, "settings": {"useStylableVisualContainerHeader": True}})
    names, n_vis = [], 0
    for title, height, make in PAGES:
        name = vid("page", title)
        names.append(name)
        write(d / "pages" / name / "page.json", {"$schema": S_PAGE, "name": name, "displayName": title,
                                                 "displayOption": "FitToPage" if height == H else "FitToWidth",
                                                 "height": height, "width": W})
        for v in make(title):
            write(d / "pages" / name / "visuals" / v["name"] / "visual.json", v)
            n_vis += 1
    write(d / "pages" / "pages.json", {"$schema": S_PAGES, "pageOrder": names, "activePageName": names[0]})
    print(f"report: {len(PAGES)} pages, {n_vis} visuals -> {RPT}")


def used_fields():
    """Every measure / column reference of the report (for the tests)."""
    out = []
    for title, _, make in PAGES:
        for v in make(title):
            for role in v["visual"]["query"]["queryState"].values():
                out += [p["queryRef"] for p in role["projections"]]
    return out


if __name__ == "__main__":
    build()
