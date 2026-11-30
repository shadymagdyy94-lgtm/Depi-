"""
Refresh the Power BI dataset (Import mode) after Gold passed its tests — the DAG's refresh_powerbi task.

Settings (Airflow connection / env, never in code):
  PBI_TENANT_ID, PBI_CLIENT_ID, PBI_CLIENT_SECRET   service principal allowed in the Power BI workspace
  PBI_GROUP_ID, PBI_DATASET_ID                      workspace and dataset
Until Power BI is set up (phase 9) the task logs "not configured" and exits 0, so it never blocks the daily DAG
(verifier 2026-11-29: a missing script failed day 1 and, with depends_on_past, stalled every later day).
With settings it starts the refresh, polls it, and exits 1 if Power BI reports a failure.
"""
import json
import os
import sys
import time
import urllib.parse
import urllib.request

KEYS = ("PBI_TENANT_ID", "PBI_CLIENT_ID", "PBI_CLIENT_SECRET", "PBI_GROUP_ID", "PBI_DATASET_ID")


def _call(url, token=None, data=None, method="GET"):
    headers = {"Content-Type": "application/json"} if token else {"Content-Type": "application/x-www-form-urlencoded"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    with urllib.request.urlopen(req, timeout=60) as r:
        body = r.read()
        return json.loads(body) if body else {}


def main() -> int:
    if not all(os.getenv(k) for k in KEYS):
        print("Power BI refresh not configured (phase 9) - skipped")
        return 0
    e = os.environ
    tok = _call(f"https://login.microsoftonline.com/{e['PBI_TENANT_ID']}/oauth2/v2.0/token",
                data=urllib.parse.urlencode({"grant_type": "client_credentials", "client_id": e["PBI_CLIENT_ID"],
                                             "client_secret": e["PBI_CLIENT_SECRET"],
                                             "scope": "https://analysis.windows.net/powerbi/api/.default"}).encode(),
                method="POST")["access_token"]
    base = f"https://api.powerbi.com/v1.0/myorg/groups/{e['PBI_GROUP_ID']}/datasets/{e['PBI_DATASET_ID']}/refreshes"
    _call(base, tok, data=json.dumps({"notifyOption": "NoNotification"}).encode(), method="POST")
    for _ in range(60):                                  # up to ~30 min
        time.sleep(30)
        last = _call(base + "?$top=1", tok)["value"][0]
        if last["status"] == "Completed":
            print("Power BI refresh completed")
            return 0
        if last["status"] == "Failed":
            print("Power BI refresh FAILED:", last.get("serviceExceptionJson"))
            return 1
    print("Power BI refresh still running after 30 min")
    return 1


if __name__ == "__main__":
    sys.exit(main())
