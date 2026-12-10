# Silent screen demo of the departments app, with on-screen captions. Output: ui/video/*.webm
import re, time
from playwright.sync_api import sync_playwright

creds = {}
for line in open(r"E:\DEPI FineTech Project\dashboard\config\initial_credentials.txt", encoding="utf-8"):
    m = re.match(r"\s*(\w+)\s*[:=,\s]\s*(\S+)", line)
    if m: creds[m.group(1)] = m.group(2)

W, H = 1600, 900
CAP_JS = """(t) => { let d = document.getElementById('demo-cap');
  if (!d) { d = document.createElement('div'); d.id = 'demo-cap';
    d.style.cssText = 'position:fixed;left:50%;bottom:28px;transform:translateX(-50%);z-index:999999;background:rgba(15,42,68,.93);color:#fff;font:600 22px Segoe UI,Arial;padding:12px 26px;border-radius:12px;box-shadow:0 6px 24px rgba(0,0,0,.3);max-width:1300px;text-align:center;border-left:6px solid #F2A93B';
    document.body.appendChild(d); }
  d.textContent = t; }"""

TITLE = """<html><body style="margin:0;background:#0F2A44;color:#fff;font-family:Segoe UI;display:flex;flex-direction:column;justify-content:center;padding:0 140px;height:100vh;box-sizing:border-box">
<div style="color:#9FB6CC;letter-spacing:4px;font-size:20px">DEPI · DATA ENGINEERING · GROUP A</div>
<div style="font-size:64px;font-weight:700;margin:14px 0">FinTech Customer 360 Lakehouse</div>
<div style="color:#F2A93B;font-size:30px">Video demonstration · the departments app on live Snowflake data</div>
<div style="color:#C9D8E6;font-size:22px;margin-top:40px;line-height:1.6">Snowflake → Bronze → Silver (SCD Type 2) → Gold → Power BI + departments app<br>
Roles, row-level security and name masking · Arabic and English</div></body></html>"""
END = TITLE.replace("Video demonstration · the departments app on live Snowflake data", "Thank you").replace(
    "Snowflake → Bronze → Silver (SCD Type 2) → Gold → Power BI + departments app<br>\nRoles, row-level security and name masking · Arabic and English",
    "Source code and documentation: github.com/shadymagdyy94-lgtm/Depi-")


def cap(pg, t, wait):
    pg.evaluate(CAP_JS, t); time.sleep(wait)


def scroll(pg, px, steps=6, pause=0.6):
    for _ in range(steps):
        pg.mouse.wheel(0, px / steps); time.sleep(pause)


def nav(pg, name):
    pg.locator("[data-testid='stSidebarNav'] a, [data-testid='stSidebarNavLink']").filter(has_text=name).first.click()
    time.sleep(6)


def login(pg, user, english=True):
    pg.goto("http://127.0.0.1:8501", wait_until="networkidle"); time.sleep(3)
    if english:
        pg.get_by_text("English", exact=True).click(); time.sleep(3)
    pg.get_by_label(re.compile("Username|اسم المستخدم")).fill(user)
    pg.get_by_label(re.compile("Password|كلمة السر")).fill(creds[user])
    pg.get_by_role("button", name=re.compile("Sign in|تسجيل الدخول")).click(); time.sleep(7)


def logout(pg):
    pg.get_by_role("button", name=re.compile("Sign out|تسجيل الخروج")).click(); time.sleep(4)


with sync_playwright() as p:
    b = p.chromium.launch(channel="msedge")
    ctx = b.new_context(viewport={"width": W, "height": H}, record_video_dir="ui/video", record_video_size={"width": W, "height": H})
    pg = ctx.new_page()
    pg.set_content(TITLE); time.sleep(5)

    login(pg, "ceo")
    cap(pg, "Signed in as the Executive role: all segments, names masked, read only", 4)
    cap(pg, "Executive overview: portfolio KPIs and gauges for NPL, recovery and default rate", 4)
    scroll(pg, 900); cap(pg, "Trends from the Gold layer, refreshed within 5 minutes of a new Snowflake batch", 4)
    nav(pg, "Lending / Credit"); cap(pg, "Lending: loans by product and status, default-rate heatmap by product and vintage", 5)
    scroll(pg, 700); time.sleep(2)
    nav(pg, "Collections"); cap(pg, "Collections: recovery rate by DPD bucket and by collection action", 6)
    nav(pg, "Risk"); cap(pg, "Risk: credit-score distribution and default rate by current risk band", 6)
    nav(pg, "Customer 360")
    inp = pg.get_by_label("Customer ID"); inp.fill("CUST0002841"); inp.press("Enter"); time.sleep(6)
    cap(pg, "Customer 360: one customer with exposure, overdue amount, loans and limits (name masked for this role)", 5)
    try:
        pg.get_by_role("tab", name=re.compile("Risk history")).click(); time.sleep(3)
    except Exception as e: print("tab", e)
    scroll(pg, 500, 5); cap(pg, "SCD2 history: each change of risk band is a new version; exactly one version is current", 6)
    nav(pg, "Lending portfolio report"); cap(pg, "Lending portfolio report on the team's Snowflake Gold: NPL, PAR30, collection efficiency", 6)
    scroll(pg, 600); time.sleep(2)
    logout(pg)

    login(pg, "collector1")
    cap(pg, "Now as a Collections agent: only the Mass segment (row-level security), so the numbers are smaller", 6)
    nav(pg, "Customer 360")
    inp = pg.get_by_label("Customer ID"); inp.fill("CUST0002841"); inp.press("Enter"); time.sleep(6)
    cap(pg, "The collections agent sees this Mass customer's full name, because the role needs it to call them", 6)
    logout(pg)

    login(pg, "lending1")
    cap(pg, "As a Lending officer: all segments, names masked, only the lending pages", 5)
    nav(pg, "Customer 360")
    inp = pg.get_by_label("Customer ID"); inp.fill("CUST0002841"); inp.press("Enter"); time.sleep(6)
    cap(pg, "Same customer, but the name is masked for this role", 5)
    pg.get_by_text("العربية", exact=True).click(); time.sleep(5)
    try:
        inp = pg.get_by_label("كود العميل"); inp.fill("CUST0002841"); inp.press("Enter"); time.sleep(6)
    except Exception as e: print("ar", e)
    cap(pg, "The whole app also works in Arabic, right to left", 6)
    logout(pg)

    pg.set_content(END); time.sleep(4)
    ctx.close(); b.close()
print("done")
