"""Tiny SVG helpers for the architecture document diagrams (same palette as the document CSS)."""
from html import escape

NAVY, BLUE, SKY, AMBER, GREEN, RED, PURPLE = "#0D1B2A", "#1565C0", "#42A5F5", "#F59E0B", "#10B981", "#EF4444", "#8B5CF6"
BRONZE, SILVER, GOLD, GRAY, TEXT, MID = "#CD7F32", "#6B7280", "#D97706", "#E2E8F0", "#1E293B", "#475569"
FONT = "Segoe UI, system-ui, sans-serif"


class Svg:
    def __init__(self, w, h):
        self.w, self.h, self.parts, self.colors = w, h, [], set()

    def add(self, s):
        self.parts.append(s)
        return self

    def rect(self, x, y, w, h, fill="#fff", stroke=GRAY, rx=10, dash=False, sw=1.5, opacity=1):
        d = ' stroke-dasharray="6 4"' if dash else ""
        return self.add(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{rx}" fill="{fill}" stroke="{stroke}" '
                        f'stroke-width="{sw}" fill-opacity="{opacity}"{d}/>')

    def text(self, x, y, s, size=12, color=TEXT, weight=400, anchor="middle", italic=False):
        st = ' font-style="italic"' if italic else ""
        return self.add(f'<text x="{x}" y="{y}" font-size="{size}" fill="{color}" font-weight="{weight}" '
                        f'text-anchor="{anchor}" font-family="{FONT}"{st}>{escape(s)}</text>')

    def box(self, x, y, w, h, title, lines=(), tag=None, fill="#fff", stroke=BLUE, head=None, size=12, dash=False):
        """Card: optional coloured header band with the title, then centred lines."""
        self.rect(x, y, w, h, fill=fill, stroke=stroke, dash=dash, sw=2)
        cy = y + 18
        if head:
            self.add(f'<path d="M{x} {y + 10} a10 10 0 0 1 10 -10 h{w - 20} a10 10 0 0 1 10 10 v18 h-{w} z" fill="{head}"/>')
            self.text(x + w / 2, y + 19, title, size=size + 1, color="#fff", weight=700)
            cy = y + 44
        else:
            if tag:
                self.text(x + w / 2, cy, tag, size=size - 2, color=MID, italic=True)
                cy += 16
            self.text(x + w / 2, cy, title, size=size + 1, color=NAVY, weight=700)
            cy += 18
        if head and tag:
            self.text(x + w / 2, cy - 6, tag, size=size - 2, color=MID, italic=True)
            cy += 12
        for ln in lines:
            self.text(x + w / 2, cy, ln, size=size - 1, color=MID)
            cy += 15
        return self

    def arrow(self, x1, y1, x2, y2, label=None, color=MID, dash=False, lx=None, ly=None, size=10, both=False):
        d = ' stroke-dasharray="6 4"' if dash else ""
        self.colors.add(color)
        m = f"url(#a{color[1:]})"
        start = f' marker-start="{m}"' if both else ""
        self.add(f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="{color}" stroke-width="1.8"{d} '
                 f'marker-end="{m}"{start}/>')
        if label:
            mx = lx if lx is not None else (x1 + x2) / 2
            my = ly if ly is not None else (y1 + y2) / 2 - 6
            self.add(f'<rect x="{mx - len(label) * 3.1 - 4}" y="{my - 11}" width="{len(label) * 6.2 + 8}" height="15" '
                     f'rx="4" fill="#fff" fill-opacity="0.9"/>')
            self.text(mx, my, label, size=size, color=color, italic=True)
        return self

    def path(self, d, color=MID, dash=False, label=None, lx=0, ly=0):
        da = ' stroke-dasharray="6 4"' if dash else ""
        self.colors.add(color)
        self.add(f'<path d="{d}" fill="none" stroke="{color}" stroke-width="1.8"{da} marker-end="url(#a{color[1:]})"/>')
        if label:
            self.add(f'<rect x="{lx - len(label) * 3.1 - 4}" y="{ly - 11}" width="{len(label) * 6.2 + 8}" height="15" '
                     f'rx="4" fill="#fff" fill-opacity="0.9"/>')
            self.text(lx, ly, label, size=10, color=color, italic=True)
        return self

    def render(self, max_w=None):
        mw = max_w or self.w
        defs = "<defs>" + "".join(
            f'<marker id="a{c[1:]}" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" '
            f'orient="auto-start-reverse"><path d="M0 0 L10 5 L0 10 z" fill="{c}"/></marker>' for c in sorted(self.colors)) + "</defs>"
        return (f'<svg viewBox="0 0 {self.w} {self.h}" xmlns="http://www.w3.org/2000/svg" width="100%" '
                f'style="max-width:{mw}px;display:block;margin:0 auto;">{defs}' + "".join(self.parts) + "</svg>")
