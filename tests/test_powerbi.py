"""
Phase 9 — the Power BI semantic model (powerbi/FinTech360.SemanticModel) against its data (powerbi/data/*.parquet):

1. every column in the TMDL exists in the table's Parquet file with the same type
2. every relationship: the one side is unique, the many side has no orphans (else Power BI shows a blank row)
3. the measures, computed the same way in DuckDB on the exported files, equal Gold (the numbers in the doc)
4. RLS: every customer belongs to exactly one role's segment, and every role names an existing segment

  .venv\\Scripts\\python -m pytest tests\\test_powerbi.py -q        (after powerbi/export_gold.py + build_model.py)
"""
import json
import re
import sys
from pathlib import Path

import duckdb
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "powerbi"))
import build_model as bm  # noqa: E402

DEF = bm.SM / "definition"
pytestmark = pytest.mark.skipif(not (bm.DATA / "Customer.parquet").exists() or not DEF.exists(),
                                reason="run powerbi/export_gold.py and powerbi/build_model.py first")


@pytest.fixture(scope="module")
def con():
    c = duckdb.connect()
    for t in bm.TABLES:
        c.execute(f'create view "{t}" as select * from read_parquet(\'{(bm.DATA / f"{t}.parquet").as_posix()}\')')
    yield c
    c.close()


def tmdl_columns(table):
    text = (DEF / "tables" / f"{table}.tmdl").read_text(encoding="utf-8")
    return dict(re.findall(r"^\tcolumn '?([^'\n]+?)'?\n\t\tdataType: (\w+)", text, flags=re.M))


@pytest.mark.parametrize("table", bm.TABLES)
def test_tmdl_columns_match_parquet(table):
    parquet = {c: bm.data_type(t) for c, t in bm.columns(table)}
    assert tmdl_columns(table) == parquet


@pytest.mark.parametrize("rel", bm.RELATIONSHIPS, ids=lambda r: f"{r[0]}.{r[1]}->{r[2]}")
def test_relationship_keys(con, rel):
    ft, fc, tt, tc = rel
    assert con.execute(f'select count(*) - count(distinct "{tc}") from "{tt}"').fetchone()[0] == 0, "one side not unique"
    assert con.execute(f'select count(*) from "{tt}" where "{tc}" is null').fetchone()[0] == 0
    orphans = con.execute(f'select count(*) from "{ft}" f left join "{tt}" t on f."{fc}" = t."{tc}" '
                          f'where t."{tc}" is null').fetchone()[0]
    assert orphans == 0


def test_relationships_in_tmdl_match_the_list():
    text = (DEF / "relationships.tmdl").read_text(encoding="utf-8")
    assert text.count("relationship ") == len(bm.RELATIONSHIPS)
    for ft, fc, tt, tc in bm.RELATIONSHIPS:
        assert f"fromColumn: {bm.q(ft)}.{bm.q(fc)}\n\ttoColumn: {bm.q(tt)}.{bm.q(tc)}" in text


def test_measures_equal_gold(con):
    wh = duckdb.connect(str(ROOT / "warehouse" / "fintech.duckdb"), read_only=True)
    gold = {
        "customers": wh.execute("select count(*) from gold.mart_customer360").fetchone()[0],
        "portfolio": wh.execute("select sum(total_exposure) from gold.mart_customer360").fetchone()[0],
        "npl": wh.execute("select sum(npl_balance) / sum(open_balance) from gold.mart_loan_performance").fetchone()[0],
        "recovery": wh.execute("select sum(recovered_amount) / sum(amount_due) from gold.mart_collections").fetchone()[0],
        "default": wh.execute("select 1.0 * sum(is_default) / count(*) from silver.fct_loans").fetchone()[0],
        "migrations": wh.execute("select count(*) from gold.mart_risk_migration").fetchone()[0],
        "arrears_last": wh.execute("select sum(arrears_amount) from gold.mart_portfolio_snapshot where snapshot_date = "
                                   "(select max(snapshot_date) from gold.mart_portfolio_snapshot)").fetchone()[0],
        # risk band trend on its last date = today's customers
        "band_last": wh.execute("select count(*) from gold.mart_customer360").fetchone()[0],
    }
    wh.close()
    pbi = {
        "customers": con.execute('select count(*) from "Customer"').fetchone()[0],
        "portfolio": con.execute('select sum(total_exposure) from "Customer"').fetchone()[0],
        "npl": con.execute('select sum(npl_balance) / sum(open_balance) from "Loan Performance"').fetchone()[0],
        "recovery": con.execute('select sum(recovered_amount) / sum(amount_due) from "Collections"').fetchone()[0],
        "default": con.execute('select 1.0 * sum(defaulted_loans) / sum(loans_disbursed) from "Loan Performance"').fetchone()[0],
        "migrations": con.execute('select count(*) from "Risk Migration"').fetchone()[0],
        # the Arrears measure takes the last snapshot date, never the sum of month ends
        "arrears_last": con.execute('select sum(arrears_amount) from "Portfolio Snapshot" where snapshot_date = '
                                    '(select max(snapshot_date) from "Portfolio Snapshot")').fetchone()[0],
        "band_last": con.execute('select sum(customers) from "Risk Band Trend" where snapshot_date = '
                                 '(select max(snapshot_date) from "Risk Band Trend")').fetchone()[0],
    }
    for k in gold:
        assert float(pbi[k]) == pytest.approx(float(gold[k]), rel=1e-9), k
    worse, better = (con.execute(f"select count(*) from \"Risk Migration\" where direction = '{d}'").fetchone()[0]
                     for d in ("Worsened", "Improved"))
    assert worse + better == pbi["migrations"]


def test_measure_references_exist():
    # every Table[column] in a measure is a real column, every [Measure] a real measure (no engine offline: catch typos)
    cols = {(t, c) for t in bm.TABLES for c, _ in bm.columns(t)}
    names = {m for ms in bm.MEASURES.values() for m, _, _ in ms}
    for ms in bm.MEASURES.values():
        for name, dax, _ in ms:
            for t, c in re.findall(r"'?([A-Z][\w ]*?)'?\[(\w+)\]", dax):
                assert (t, c) in cols, f"{name}: {t}[{c}]"
            for m in re.findall(r"(?<![\w'\]])\[([^\]]+)\]", dax):
                assert m in names, f"{name}: [{m}]"


def test_rls_roles_cover_every_segment(con):
    segments = {r[0] for r in con.execute('select segment from "Segment"').fetchall()}
    assert set(bm.SEGMENTS) == segments
    per_role = sum(con.execute('select count(*) from "Customer" where segment = ?', [s]).fetchone()[0] for s in bm.SEGMENTS)
    assert per_role == con.execute('select count(*) from "Customer"').fetchone()[0]
    for s in bm.SEGMENTS:
        text = (DEF / "roles" / f"Segment {s}.tmdl").read_text(encoding="utf-8")
        assert f'tablePermission Segment = Segment[segment] = "{s}"' in text


@pytest.mark.skipif(__import__("shutil").which("dotnet") is None, reason=".NET SDK not installed")
def test_tmdl_parses_with_microsoft_tom():
    import subprocess
    r = subprocess.run(["dotnet", "run", "--project", str(ROOT / "powerbi" / "tools" / "tmdl_check"), "--", str(DEF)],
                       capture_output=True, text=True, timeout=600)
    assert r.returncode == 0 and r.stdout.startswith("OK"), r.stdout[-2000:] + r.stderr[-2000:]
    assert f"tables={len(bm.TABLES)} rels={len(bm.RELATIONSHIPS)} roles={len(bm.SEGMENTS)}" in r.stdout
    assert "Date key full_date isKey=True" in r.stdout


def _registry():
    from referencing import Registry, Resource
    resources = []
    for f in (ROOT / "powerbi" / "schemas").rglob("*.json"):
        s = json.loads(f.read_text(encoding="utf-8"))
        if "$id" in s:
            resources.append((s["$id"], Resource.from_contents(s)))
        # the embedded schemas have no $id: register them under their published URL
        url = "https://developer.microsoft.com/json-schemas/fabric/item/" + f.relative_to(ROOT / "powerbi" / "schemas").as_posix()
        resources.append((url, Resource.from_contents(s, default_specification=__import__("referencing").jsonschema.DRAFT7)))
    return Registry().with_resources(resources)


REPORT_FILES = sorted((bm.RPT / "definition").rglob("*.json")) + [bm.RPT / "definition.pbir"]


@pytest.mark.parametrize("path", REPORT_FILES, ids=lambda p: p.relative_to(bm.RPT).as_posix())
def test_report_file_matches_microsoft_schema(path):
    from jsonschema import Draft7Validator
    doc = json.loads(path.read_text(encoding="utf-8"))
    reg = _registry()
    try:
        schema = reg.contents(doc["$schema"])
    except Exception:
        # Power BI Desktop auto-saves the PBIP on open and moves files to its newer, unpublished schema versions
        pytest.fail(f"{doc['$schema']} is not a generated version: the file was saved by Power BI Desktop. "
                    "The generator is the source: run powerbi\\BUILD_POWERBI.bat (or build_model.py + build_report.py)")
    errors = sorted(Draft7Validator(schema, registry=reg).iter_errors(doc), key=lambda e: list(e.path))
    assert not errors, "; ".join(f"{list(e.path)}: {e.message[:200]}" for e in errors[:5])


def test_report_pages_and_fields():
    import build_report as br
    pages = json.loads((bm.RPT / "definition" / "pages" / "pages.json").read_text(encoding="utf-8"))
    titles = [json.loads((bm.RPT / "definition" / "pages" / n / "page.json").read_text(encoding="utf-8"))["displayName"]
              for n in pages["pageOrder"]]
    assert titles == ["Executive Summary", "Customer 360", "Collections Analytics", "Risk Analytics"]   # doc §14
    cols = {f"{t}.{c}" for t in bm.TABLES for c, _ in bm.columns(t)}
    measures = {f"{t}.{m}" for t, ms in bm.MEASURES.items() for m, _, _ in ms}
    for ref in br.used_fields():
        assert ref in cols | measures, ref
    for v in (bm.RPT / "definition").rglob("visual.json"):
        pos = json.loads(v.read_text(encoding="utf-8"))["position"]
        page = json.loads((v.parents[2] / "page.json").read_text(encoding="utf-8"))
        assert pos["x"] >= 0 and pos["y"] >= 0 and pos["x"] + pos["width"] <= page["width"], v
        assert pos["y"] + pos["height"] <= page["height"], v


def test_no_pii_columns_exported():
    for t in bm.TABLES:
        for c, _ in bm.columns(t):
            assert not any(k in c for k in ("phone", "email", "national_id", "birth")), f"{t}.{c}"
