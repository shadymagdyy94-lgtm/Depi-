"""Look & feel: palette, plotly template, RTL / fonts, KPI cards and infographic tiles (HTML)."""
from html import escape

import plotly.graph_objects as go
import plotly.io as pio
import streamlit as st

NAVY, BLUE, TEAL, AMBER, GREEN, RED, PURPLE, PINK, SKY = ("#0D1B2A", "#1565C0", "#0EA5A4", "#F59E0B", "#10B981",
                                                         "#EF4444", "#8B5CF6", "#EC4899", "#38BDF8")
COLORWAY = [BLUE, TEAL, AMBER, PURPLE, GREEN, PINK, SKY, RED, "#64748B"]
BAND_COLORS = {"LOW": GREEN, "MEDIUM": AMBER, "HIGH": RED}
BUCKET_COLORS = {"Current": GREEN, "1-30": "#A3E635", "31-60": AMBER, "61-90": "#F97316", "91-180": RED, "180+": "#7F1D1D"}
GRADIENTS = {"blue": ("#1565C0", "#42A5F5"), "teal": ("#0F766E", "#2DD4BF"), "amber": ("#B45309", "#FBBF24"),
             "purple": ("#6D28D9", "#A78BFA"), "green": ("#047857", "#34D399"), "red": ("#B91C1C", "#F87171"),
             "navy": ("#0D1B2A", "#334155"), "pink": ("#BE185D", "#F472B6")}

pio.templates["fintech"] = go.layout.Template(layout=dict(
    colorway=COLORWAY, font=dict(family="Cairo, Segoe UI, Tahoma, sans-serif", size=13, color="#1E293B"),
    title=dict(font=dict(size=16, color=NAVY)), paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
    xaxis=dict(gridcolor="#E2E8F0", zeroline=False), yaxis=dict(gridcolor="#E2E8F0", zeroline=False),
    hoverlabel=dict(font=dict(family="Cairo, Segoe UI, Tahoma, sans-serif")), legend=dict(orientation="h", y=-0.18)))
pio.templates.default = "plotly_white+fintech"


def inject_css(rtl: bool):
    direction = "rtl" if rtl else "ltr"
    align = "right" if rtl else "left"
    st.markdown(f"""
<style>
@import url('https://fonts.googleapis.com/css2?family=Cairo:wght@400;600;700;800&display=swap');
html, body, [class*="css"], .stMarkdown, .stText, button, input, label {{ font-family: 'Cairo', 'Segoe UI', Tahoma, sans-serif !important; }}
section.main .block-container, [data-testid="stSidebar"] > div, [data-testid="stMainBlockContainer"] {{ direction: {direction}; text-align: {align}; }}
.js-plotly-plot, .stDataFrame, [data-testid="stDataFrame"] {{ direction: ltr; }}
h1 {{ background: linear-gradient(90deg, {NAVY}, {BLUE}); -webkit-background-clip: text; -webkit-text-fill-color: transparent; font-weight: 800 !important; }}
.kpi-card {{ border-radius: 16px; padding: 16px 18px; color: #fff; box-shadow: 0 8px 22px rgba(13,27,42,.18); min-height: 112px;
            position: relative; overflow: hidden; margin-bottom: 12px; }}
.kpi-card .ico {{ position: absolute; {'left' if rtl else 'right'}: 14px; top: 10px; font-size: 34px; opacity: .35; }}
.kpi-card .lbl {{ font-size: 13px; opacity: .92; font-weight: 600; }}
.kpi-card .val {{ font-size: 28px; font-weight: 800; line-height: 1.25; margin-top: 4px; }}
.kpi-card .sub {{ font-size: 12px; opacity: .9; }}
.info-tile {{ background: #fff; border-radius: 16px; padding: 14px 16px; border: 1px solid #E2E8F0; box-shadow: 0 4px 14px rgba(0,0,0,.06);
             display: flex; gap: 14px; align-items: center; margin-bottom: 12px; }}
.info-tile .big {{ font-size: 30px; font-weight: 800; }}
.info-tile .pict {{ font-size: 20px; letter-spacing: 2px; }}
.info-tile .txt {{ font-size: 13px; color: #475569; }}
.badge {{ display: inline-block; padding: 2px 12px; border-radius: 999px; color: #fff; font-weight: 700; font-size: 12px; margin: 2px; }}
.profile {{ display: flex; gap: 16px; align-items: center; background: linear-gradient(120deg, #EFF6FF, #F5F3FF);
           border-radius: 18px; padding: 16px; margin: 8px 0 16px; }}
.avatar {{ width: 64px; height: 64px; border-radius: 50%; background: linear-gradient(135deg, {BLUE}, {PURPLE}); color: #fff;
          display: flex; align-items: center; justify-content: center; font-size: 28px; font-weight: 800; }}
</style>""", unsafe_allow_html=True)


def kpi_cards(items, per_row=4):
    """items: (label, value, icon, gradient key, optional sub text)."""
    for i in range(0, len(items), per_row):
        cols = st.columns(per_row)
        for c, it in zip(cols, items[i:i + per_row]):
            label, value, icon, g = it[:4]
            sub = it[4] if len(it) > 4 and it[4] else ""
            a, b = GRADIENTS[g]
            c.markdown(f'<div class="kpi-card" style="background:linear-gradient(135deg,{a},{b})"><div class="ico">{icon}</div>'
                       f'<div class="lbl">{escape(label)}</div><div class="val">{escape(str(value))}</div>'
                       f'<div class="sub">{escape(sub)}</div></div>', unsafe_allow_html=True)


def info_tiles(items):
    """Infographic tiles: (big number, pictogram, sentence, colour)."""
    cols = st.columns(len(items))
    for c, (big, pict, text, color) in zip(cols, items):
        c.markdown(f'<div class="info-tile"><div><div class="big" style="color:{color}">{escape(big)}</div>'
                   f'<div class="pict">{pict}</div></div><div class="txt">{escape(text)}</div></div>', unsafe_allow_html=True)


def pictogram(share: float, full="🟥", empty="⬜", n=10) -> str:
    k = max(0, min(n, round(share * n)))
    return full * k + empty * (n - k)


def gauge(value: float, title: str, maximum: float, steps, suffix="%", fmt=".1f"):
    fig = go.Figure(go.Indicator(
        mode="gauge+number", value=value, number=dict(suffix=suffix, valueformat=fmt, font=dict(size=34)),
        title=dict(text=title, font=dict(size=15)),
        gauge=dict(axis=dict(range=[0, maximum]), bar=dict(color=NAVY, thickness=0.28),
                   steps=[dict(range=r, color=c) for r, c in steps], borderwidth=0)))
    fig.update_layout(height=230, margin=dict(l=20, r=20, t=50, b=10))
    return fig


def badge(text: str, color: str) -> str:
    return f'<span class="badge" style="background:{color}">{escape(str(text))}</span>'
