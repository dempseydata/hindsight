#!/usr/bin/env python3
"""Palette study over the round-2 layout-B sketches: four 60/30/10 schemes x light/dark. Throwaway.

python3 gen.py          -> writes the pages and the swatch sheet
python3 gen.py --check  -> contrast report only (exit 1 on any failure)
"""
import random, sys, datetime as dt

OUT = ".impeccable/mocks/decision/pal/"
SCRATCH = "<scratch>/pal/"
R = random.Random(128)

# Per-theme constants shared by every palette: elevation, stage hues (How marks only).
THEME = {
    "light": dict(sh1="rgba(16,22,34,.06)", sh2="rgba(16,22,34,.14)", ring="rgba(16,22,34,.05)",
                  st1="#6f4fa0", st2="#2f6fb8", st3="#2f8a57", st4="#b0703a", st5="#8b7d12", st6="#2a8f8f", st7="#9c4a3a"),
    "dark": dict(sh1="rgba(0,0,0,.35)", sh2="rgba(0,0,0,.55)", ring="rgba(255,255,255,.06)",
                 st1="#a48ad6", st2="#6aa6e6", st3="#5fbf86", st4="#d49a62", st5="#c9b74a", st6="#5cc6c6", st7="#d07c6a"),
}

# Role values. 60: bg/bg2/panel/well/line. 30: bar/seg/s1-s4. 10: accent/accent-tint. Fixed: problem/caution/hatch.
PAL = {
    "p1": ("Slate / cobalt", {
        "light": dict(bg="#f4f6f9", bg2="#e8ecf1", panel="#ffffff", well="#f3f5f8", line="#e0e5ec", ink="#131a26", ink2="#4a5566", ink3="#5c6878",
                      bar="#1d2634", **{"bar-ink": "#f1f4f8", "bar-ink2": "#a9b4c4"}, seg="#2b3546", s1="#34527d", s2="#6f8fbd", s3="#a9bedb", s4="#c6cfdb",
                      accent="#2450d4", **{"accent-tint": "#e7edfc", "on-accent": "#ffffff"}, problem="#c22b2b", caution="#94570a", **{"caution-tint": "#fdf3e1"}, hatch="#8592a6"),
        "dark": dict(bg="#0d1118", bg2="#090c11", panel="#131923", well="#0f141c", line="#252e3a", ink="#e8edf3", ink2="#aab4c2", ink3="#8d98a8",
                     bar="#253244", **{"bar-ink": "#eef2f7", "bar-ink2": "#b3bfcf"}, seg="#1a2433", s1="#6286bb", s2="#3f5b86", s3="#9fb7d8", s4="#c8d3e2",
                     accent="#5f8dff", **{"accent-tint": "#1c2a4c", "on-accent": "#07112b"}, problem="#f26d6d", caution="#efb04a", **{"caution-tint": "#2e2410"}, hatch="#6b7a8f"),
    }),
    "p5": ("Slate / cobalt, orange alert", {
        "light": dict(bg="#f4f6f9", bg2="#e8ecf1", panel="#ffffff", well="#f3f5f8", line="#e0e5ec", ink="#131a26", ink2="#4a5566", ink3="#5c6878",
                      bar="#1d2634", **{"bar-ink": "#f1f4f8", "bar-ink2": "#a9b4c4"}, seg="#2b3546", s1="#34527d", s2="#6f8fbd", s3="#a9bedb", s4="#c6cfdb",
                      accent="#2450d4", **{"accent-tint": "#e7edfc", "on-accent": "#ffffff"}, problem="#a3123f", caution="#c2410c", **{"caution-tint": "#fff1e8"}, hatch="#8592a6"),
        "dark": dict(bg="#0d1118", bg2="#090c11", panel="#131923", well="#0f141c", line="#252e3a", ink="#e8edf3", ink2="#aab4c2", ink3="#8d98a8",
                     bar="#253244", **{"bar-ink": "#eef2f7", "bar-ink2": "#b3bfcf"}, seg="#1a2433", s1="#6286bb", s2="#3f5b86", s3="#9fb7d8", s4="#c8d3e2",
                     accent="#5f8dff", **{"accent-tint": "#1c2a4c", "on-accent": "#07112b"}, problem="#f0628f", caution="#ff8a4c", **{"caution-tint": "#33190c"}, hatch="#6b7a8f"),
    }),
    "p2": ("Stone / petrol", {
        "light": dict(bg="#f7f6f2", bg2="#ecebe5", panel="#fffffc", well="#f5f4ef", line="#e4e1d9", ink="#1c1a17", ink2="#57534c", ink3="#6a655d",
                      bar="#0f4346", **{"bar-ink": "#eef6f5", "bar-ink2": "#a8cac7"}, seg="#0a3437", s1="#1d5e63", s2="#5f9693", s3="#a9c6bf", s4="#d8c49a",
                      accent="#0b9583", **{"accent-tint": "#dcf3ef", "on-accent": "#021a17"}, problem="#c0312b", caution="#91570a", **{"caution-tint": "#fbf1df"}, hatch="#9d9688"),
        "dark": dict(bg="#13120f", bg2="#0d0c0a", panel="#1b1a17", well="#161512", line="#2e2c27", ink="#ece9e3", ink2="#b5b0a6", ink3="#979287",
                     bar="#175054", **{"bar-ink": "#eaf5f4", "bar-ink2": "#a9d0cd"}, seg="#0f3d40", s1="#3f9195", s2="#2a6467", s3="#8fbcb4", s4="#cfba8e",
                     accent="#33d1bb", **{"accent-tint": "#103a35", "on-accent": "#04211e"}, problem="#f2716a", caution="#e9ae4f", **{"caution-tint": "#2e2513"}, hatch="#716b60"),
    }),
    "p3": ("Graphite / violet", {
        "light": dict(bg="#f6f6f8", bg2="#eaeaee", panel="#ffffff", well="#f4f4f7", line="#e3e3e9", ink="#18181d", ink2="#52525d", ink3="#666673",
                      bar="#251f3b", **{"bar-ink": "#f2f0fa", "bar-ink2": "#b5aed2"}, seg="#332b50", s1="#4b4470", s2="#8379b0", s3="#bab4d4", s4="#d6d4df",
                      accent="#6a3cec", **{"accent-tint": "#efeafe", "on-accent": "#ffffff"}, problem="#c32a3a", caution="#94570a", **{"caution-tint": "#fdf2de"}, hatch="#8d8b99"),
        "dark": dict(bg="#101013", bg2="#0b0b0d", panel="#18181c", well="#131316", line="#2b2b32", ink="#ececf1", ink2="#b2b2bd", ink3="#94949f",
                     bar="#30294b", **{"bar-ink": "#f0eefa", "bar-ink2": "#c0b8de"}, seg="#221d38", s1="#7f74bb", s2="#564e87", s3="#b3abd7", s4="#d4d1e1",
                     accent="#9f7dff", **{"accent-tint": "#2b2252", "on-accent": "#14093a"}, problem="#f2707c", caution="#ebb04f", **{"caution-tint": "#2e2513"}, hatch="#71717d"),
    }),
    "p4": ("Paper / navy + vermilion", {
        "light": dict(bg="#fbfaf6", bg2="#f1efe8", panel="#fffefb", well="#f7f5ef", line="#e7e3d9", ink="#161b2b", ink2="#4d5263", ink3="#62667a",
                      bar="#16254b", **{"bar-ink": "#f3f5fb", "bar-ink2": "#aeb9d6"}, seg="#0f1b3a", s1="#1f3468", s2="#5a6f9f", s3="#a5b2cf", s4="#d3cab7",
                      accent="#d0401a", **{"accent-tint": "#fde8e0", "on-accent": "#ffffff"}, problem="#a3123f", caution="#8f5600", **{"caution-tint": "#fbf0db"}, hatch="#999385"),
        "dark": dict(bg="#0f1221", bg2="#0b0d18", panel="#171b2b", well="#121625", line="#282d41", ink="#eeece6", ink2="#b8b7b1", ink3="#969aa8",
                     bar="#213569", **{"bar-ink": "#f2f4fb", "bar-ink2": "#b7c3e3"}, seg="#182853", s1="#7089cb", s2="#425b95", s3="#a9b9de", s4="#d8cfba",
                     accent="#ff6b3d", **{"accent-tint": "#3c1e16", "on-accent": "#2a0a00"}, problem="#f0628f", caution="#eab04c", **{"caution-tint": "#2d2513"}, hatch="#6f7388"),
    }),
}


# ---------------------------------------------------------------- contrast
def _lum(h):
    c = [int(h[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    c = [x / 12.92 if x <= .04045 else ((x + .055) / 1.055) ** 2.4 for x in c]
    return .2126 * c[0] + .7152 * c[1] + .0722 * c[2]


def ratio(a, b):
    la, lb = sorted((_lum(a), _lum(b)), reverse=True)
    return (la + .05) / (lb + .05)


assert round(ratio("#000000", "#ffffff"), 1) == 21.0 and round(ratio("#777777", "#ffffff"), 2) == 4.48

PAIRS = [("ink", "panel", 4.5), ("ink2", "panel", 4.5), ("ink3", "panel", 4.5), ("ink3", "well", 4.5),
         ("bar-ink", "bar", 4.5), ("bar-ink2", "bar", 4.5), ("bar-ink2", "seg", 4.5), ("accent", "panel", 3),
         ("on-accent", "accent", 4.5), ("caution", "panel", 4.5), ("caution", "caution-tint", 4.5), ("problem", "panel", 4.5)]


def check():
    fails = []
    for p, (_, th) in PAL.items():
        for t, v in th.items():
            row = []
            for a, b, need in PAIRS:
                r = ratio(v[a], v[b])
                row.append(f"{a}/{b} {r:.2f}")
                if r < need:
                    fails.append(f"{p}-{t} {a}/{b} {r:.2f} < {need}")
            print(f"{p}-{t}: " + " · ".join(row))
    print("FAILS:", fails or "none")
    return not fails


# ---------------------------------------------------------------- shell
def head(title, p, t):
    v = {**PAL[p][1][t], **THEME[t]}
    roots = ";".join(f"--{k}:{x}" for k, x in v.items())
    return f"""<!DOCTYPE html>
<!-- Palette study {p} "{PAL[p][0]}", {t} theme. 60 bg/panel/well/line · 30 bar/seg/s1-s4 · 10 accent/accent-tint · fixed problem/caution/hatch -->
<html lang="en"><head><meta charset="utf-8"><title>hindsight · {title}</title>
<link href="https://fonts.googleapis.com/css2?family=JetBrains+Mono:wght@400;500&family=Schibsted+Grotesk:wght@400;500;600&display=swap" rel="stylesheet">
<style>
:root{{{roots};color-scheme:{t}}}
*{{box-sizing:border-box}}html,body{{width:1440px;height:900px;overflow:hidden;margin:0}}
body{{position:relative;background:linear-gradient(180deg,var(--bg) 0%,var(--bg2) 100%);color:var(--ink);font:400 13.5px/20px "Schibsted Grotesk",system-ui,sans-serif;-webkit-font-smoothing:antialiased}}
::selection{{background:var(--accent-tint)}}
button{{font:inherit;color:inherit;background:none;border:0;padding:0;cursor:pointer}}
button:focus-visible,a:focus-visible{{outline:2px solid var(--accent);outline-offset:2px}}
.m{{font-family:"JetBrains Mono",ui-monospace,monospace;font-variant-numeric:tabular-nums}}
.lab{{font:500 10.5px/14px "JetBrains Mono",ui-monospace,monospace;letter-spacing:.12em;text-transform:uppercase;color:var(--ink3)}}
.mu{{color:var(--ink2)}}.q{{color:var(--ink3)}}
a.l{{color:var(--ink);text-decoration:underline;text-decoration-color:var(--accent);text-underline-offset:3px;text-decoration-thickness:1.5px}}
.panel{{position:absolute;left:12px;right:12px;background:var(--panel);border-radius:24px;box-shadow:0 0 0 1px var(--ring),0 1px 2px var(--sh1),0 12px 32px -10px var(--sh2)}}
.well{{background:var(--well);border-radius:14px;box-shadow:inset 0 1px 2px var(--sh1),inset 0 0 0 1px var(--ring)}}
.top{{position:absolute;top:12px;left:12px;right:12px;height:56px;border-radius:20px;background:var(--bar);color:var(--bar-ink);box-shadow:0 0 0 1px var(--ring),0 1px 2px var(--sh1),0 12px 32px -10px var(--sh2);display:flex;align-items:center;gap:20px;padding:0 12px 0 20px}}
.top .lab,.top .q{{color:var(--bar-ink2)}}
.brand{{display:flex;align-items:center;gap:9px;font-weight:600;font-size:17px;letter-spacing:-.01em;margin-right:6px}}
.seg{{display:inline-flex;align-items:center;background:var(--seg);border-radius:999px;padding:3px;box-shadow:inset 0 1px 2px rgba(0,0,0,.18)}}
.seg button{{height:30px;padding:0 14px;border-radius:999px;color:var(--bar-ink2);font-weight:500}}
.seg button[aria-pressed=true],.seg button[aria-current]{{background:var(--accent);color:var(--on-accent);font-weight:600;box-shadow:0 1px 1px rgba(0,0,0,.12),0 3px 8px -3px rgba(0,0,0,.35)}}
.seg.sm button{{height:26px;padding:0 11px;font-size:12.5px}}
.grp{{display:flex;align-items:center;gap:8px}}
.kbd{{display:inline-block;font:500 10.5px/16px "JetBrains Mono",monospace;padding:0 5px;border:1px solid color-mix(in oklab,var(--bar-ink) 22%,var(--bar));border-bottom-width:2px;border-radius:5px;background:var(--bar);color:var(--bar-ink2)}}
.find{{display:flex;align-items:center;gap:8px;height:36px;width:236px;padding:0 8px 0 12px;border-radius:12px;background:var(--seg);color:var(--bar-ink2)}}
.find .kbd{{margin-left:auto}}
h1{{margin:0;font-weight:500;font-size:42px;line-height:46px;letter-spacing:-.025em}}
h2{{margin:0;font-weight:600;font-size:15px;line-height:20px;letter-spacing:-.005em}}
.hrow{{display:flex;align-items:baseline;gap:18px}}
.chip{{display:inline-flex;align-items:center;gap:7px;height:28px;padding:0 12px 0 10px;border-radius:999px;border:1px solid var(--line);background:var(--panel);color:var(--ink2);font-weight:500;font-size:13px}}
.chip i{{width:9px;height:9px;border-radius:2px;border:1.5px solid var(--ink3)}}
.chip[aria-pressed=true]{{border-color:var(--accent);background:var(--accent-tint);color:var(--ink)}}
.chip[aria-pressed=true] i{{background:var(--accent);border-color:var(--accent)}}
.strip{{display:flex;align-items:center;gap:6px}}
.note{{font-size:12.5px;line-height:17px;color:var(--ink2);white-space:nowrap}}
.pill{{display:inline-flex;align-items:center;gap:5px;height:20px;padding:0 8px;border-radius:999px;font:500 11px/20px "JetBrains Mono",monospace;white-space:nowrap;border:1px solid var(--line);color:var(--ink2);background:var(--panel)}}
.flag{{background:var(--caution-tint);border:1.5px dashed var(--caution);color:var(--caution);font-weight:600}}
.now{{background:var(--accent);border-color:var(--accent);color:var(--on-accent)}}
.caut{{border:1.5px dashed var(--caution)}}
.hatch{{background-image:repeating-linear-gradient(135deg,color-mix(in srgb,var(--hatch) 40%,transparent) 0 1px,transparent 1px 6px)}}
.cs{{display:flex;align-items:center;gap:12px;padding:9px 12px 9px 14px;border-radius:14px;border:1px solid var(--line);background:var(--panel)}}
.cs p{{margin:0;flex:1;font-size:13.5px}}
table{{border-collapse:collapse;width:100%;table-layout:fixed}}
th{{text-align:left;font-weight:500}}
.n{{text-align:right}}
.gl{{stroke:var(--line);stroke-width:1}}.gl.d{{stroke-dasharray:3 4}}
</style></head><body>
<svg width="0" height="0" style="position:absolute" aria-hidden="true"><defs><pattern id="hx" width="6" height="6" patternUnits="userSpaceOnUse" patternTransform="rotate(45)"><line x1="0" y1="0" x2="0" y2="6" style="stroke:var(--hatch)" stroke-width="1.2" stroke-opacity=".6"/></pattern></defs></svg>
"""


MARK = '<svg width="22" height="22" viewBox="0 0 22 22" aria-hidden="true"><circle cx="11" cy="11" r="9.5" fill="none" style="stroke:var(--bar-ink)" stroke-width="1.6"/><path d="M5 13.5c2.5-3 5-3.6 7.5-2s4 1.2 5-1" fill="none" style="stroke:var(--accent)" stroke-width="1.6" stroke-linecap="round"/><path d="M6.5 8.5c2-1.6 4-1.8 6-.6" fill="none" style="stroke:var(--bar-ink2)" stroke-width="1.6" stroke-linecap="round"/></svg>'
SEARCH = '<svg width="15" height="15" viewBox="0 0 16 16" aria-hidden="true"><circle cx="7" cy="7" r="4.8" fill="none" stroke="currentColor" stroke-width="1.6"/><path d="M10.6 10.6 14 14" stroke="currentColor" stroke-width="1.6" stroke-linecap="round"/></svg>'


def topbar(view):
    tabs = "".join(f'<button{" aria-current=page" if v == view else ""}>{v}</button>' for v in ("what", "where", "how"))
    win = "".join(f'<button class="m" aria-pressed="{"true" if w == "28" else "false"}">{w}</button>' for w in ("7", "14", "28", "90", "all"))
    return f'''<header class="top"><div class="brand">{MARK}hindsight</div>
<nav class="seg" aria-label="views">{tabs}</nav>
<div class="grp" role="group" aria-label="window"><span class="lab">window</span><div class="seg sm">{win}</div><button class="q" style="font-size:12.5px;padding:0 6px">clear</button></div>
<div style="margin-left:auto" class="find">{SEARCH}<span>Find a project</span><span class="kbd">⌘K</span></div>
<div class="grp"><span class="lab">theme</span><div class="seg sm" role="group" aria-label="theme"><button aria-pressed="true">auto</button><button aria-pressed="false">dark</button><button aria-pressed="false">light</button></div></div></header>
'''


def header(title, extra=""):
    return f'''<div class="hrow"><h1>{title}</h1><span class="lab">synced through <span class="m" style="color:var(--ink2)">2026-12-12</span> · <span class="m" style="color:var(--ink2)">701</span> sessions</span>{extra}</div>
<div class="mu" style="margin-top:4px">token usage per session from OTel, else the transcript's — days without data render as gaps; pruned transcripts read unknown, never zero</div>'''


def chips(names, on):
    return "".join(f'<button class="chip" aria-pressed="{"true" if n in on else "false"}"><i></i>{n}</button>' for n in names)


def spark(vals, w=84, h=24, color="var(--s1)", fill="var(--s1)"):
    """Area-line spark; None in vals breaks the path (a gap, never a zero)."""
    nums = [v for v in vals if v is not None]
    lo, hi = min(nums), max(nums)
    step = w / (len(vals) - 1)
    pts = [None if v is None else (round(i * step, 1), round(h - 2 - (v - lo) / (hi - lo or 1) * (h - 5), 1)) for i, v in enumerate(vals)]
    segs, cur = [], []
    for p in pts:
        if p is None:
            if cur: segs.append(cur)
            cur = []
        else:
            cur.append(p)
    if cur: segs.append(cur)
    out = []
    for s in segs:
        line = " ".join(f"{x},{y}" for x, y in s)
        out.append(f'<polygon points="{s[0][0]},{h} {line} {s[-1][0]},{h}" style="fill:{fill}" fill-opacity=".2"/><polyline points="{line}" fill="none" style="stroke:{color}" stroke-width="1.5" stroke-linejoin="round"/>')
    return f'<svg width="{w}" height="{h}" viewBox="0 0 {w} {h}" aria-hidden="true">{"".join(out)}</svg>'


def walk(n=28, trend=0.0, gap=None):
    v, out = 50.0, []
    for i in range(n):
        v += R.uniform(-7, 7) + trend
        out.append(v)
    out[gap if gap is not None else R.randint(6, 20)] = None
    return out


def runstrip(n=30, errs=False):
    """Tiny per-day bar strip: calls (s1) with errors beneath (problem); missing days left blank."""
    bw, gapx, s = 3, 1, []
    for i in range(n):
        if i in (10, 17, 23):
            continue
        x = i * (bw + gapx)
        h = R.randint(4, 14)
        s.append(f'<rect x="{x}" y="{15 - h}" width="{bw}" height="{h}" style="fill:var(--s1)"/>')
        if errs and R.random() < .35:
            eh = R.randint(2, 5)
            s.append(f'<rect x="{x}" y="18" width="{bw}" height="{eh}" style="fill:var(--problem)"/>')
    return f'<svg width="{n * (bw + gapx)}" height="24" aria-hidden="true">{"".join(s)}</svg>'


def write(name, html):
    with open(OUT + name, "w") as f:
        f.write(html)
    print(name, html.count("\n") + 1, "lines")


ALLP = ["atlas", "hindsight", "field-notes", "kiln", "orchard", "lantern", "quarry", "tidewater"]
NOTE1 = '28 projects have no chip (scratch dirs, probes, low volume) — their data is still counted; chips filter, never switch. · 5 hidden — workspace folder gone (ADR-0009): <a class="l" href="#">show hidden (5)</a>'
SVGCSS = '''.ax{font:400 10px "JetBrains Mono",monospace;fill:var(--ink3);letter-spacing:.04em}
.pt{font:500 11px "JetBrains Mono",monospace}
.kr{display:grid;grid-template-columns:1fr 62px 50px 84px;align-items:center;gap:10px;height:31px}
.kv{font-size:15px;font-weight:500;text-align:right}.kd{font-size:12px;color:var(--ink2);text-align:right}'''


# ---------------------------------------------------------------- WHERE
def token_chart(W=916, H=330):
    L, T, B = 42, 34, 24
    pw, ph = W - L - 8, H - T - B
    days = [dt.date(2026, 11, 13) + dt.timedelta(d) for d in range(30)]
    cw = pw / 30
    bw = 18
    ymax = 80
    y = lambda v: T + ph - v / ymax * ph
    s = []
    for v in range(0, 81, 20):
        yy = round(y(v), 1)
        s.append(f'<line x1="{L}" x2="{L + pw}" y1="{yy}" y2="{yy}" class="gl{" d" if v else ""}"/>')
        s.append(f'<text x="{L - 8}" y="{yy + 3.5}" text-anchor="end" class="ax">{f"{v}M" if v else "0"}</text>')
    # selection column 12-03 (idx 20)
    sx = L + 20 * cw
    s.append(f'<rect x="{sx + 1}" y="{T}" width="{cw - 2}" height="{ph}" rx="6" style="fill:var(--accent-tint);stroke:var(--accent)" stroke-width="1.2"/>')
    # pre-coverage band
    s.append(f'<rect x="{L + 1}" y="{T}" width="{cw - 2}" height="{ph}" rx="4" fill="url(#hx)" style="stroke:var(--hatch)" stroke-opacity=".7" stroke-dasharray="3 3"/>')
    tops = {}
    for i, d in enumerate(days):
        x = L + i * cw + (cw - bw) / 2
        if i == 0:
            continue
        if i in (10, 17, 23):
            s.append(f'<line x1="{x}" x2="{x + bw}" y1="{T + ph - 1.5}" y2="{T + ph - 1.5}" style="stroke:var(--ink3)" stroke-width="1.5" stroke-dasharray="2 3"/>')
            continue
        cr = R.uniform(22, 48) + (14 if i >= 20 else 0)
        if i == 20: cr = 63
        cc, out, inp = R.uniform(.7, 1.8), R.uniform(.12, .3), R.uniform(.06, .16)
        base = T + ph
        for v, col in ((cr, "s1"), (cc, "s2"), (out, "s3"), (inp, "s4")):
            hgt = max(v / ymax * ph, 1.2)
            base -= hgt
            s.append(f'<rect x="{x:.1f}" y="{base:.1f}" width="{bw}" height="{hgt:.1f}" style="fill:var(--{col})"/>')
        tops[i] = base
    for i, d in enumerate(days):
        if i % 3 == 0 or i == 20 or i == 29:
            if i in (18, 21, 27, 28): continue
            cx = L + i * cw + cw / 2
            if i == 20:  # selected day: label carried by an accent tag
                s.append(f'<rect x="{cx - 20:.1f}" y="{H - 18}" width="40" height="16" rx="8" style="fill:var(--accent)"/><text x="{cx:.1f}" y="{H - 6}" text-anchor="middle" class="ax" style="fill:var(--on-accent);font-weight:500">{d:%m-%d}</text>')
            else:
                s.append(f'<text x="{cx:.1f}" y="{H - 6}" text-anchor="middle" class="ax">{d:%m-%d}</text>')
    # now marker 12-12
    nx = L + 29 * cw + cw / 2
    s.append(f'<line x1="{nx:.1f}" x2="{nx:.1f}" y1="{T - 10}" y2="{tops[29] - 3:.1f}" style="stroke:var(--accent)" stroke-width="1.2"/>')
    s.append(f'<rect x="{nx - 40:.1f}" y="{T - 30}" width="46" height="20" rx="10" style="fill:var(--accent)"/><text x="{nx - 17:.1f}" y="{T - 16}" text-anchor="middle" class="pt" style="fill:var(--on-accent)">now</text>')
    return f'<svg width="{W}" height="{H}" viewBox="0 0 {W} {H}" role="img" aria-label="Tokens per day, 11-13 to 12-12, stacked by input, output, cache create, cache read">{"".join(s)}</svg>'


def key(sw, label):
    return f'<span style="display:inline-flex;align-items:center;gap:6px">{sw}<span>{label}</span></span>'


def sq(fill, extra=""):
    return f'<i style="display:inline-block;width:11px;height:11px;border-radius:2px;background:{fill};{extra}"></i>'


def where():
    stats = [("input", "3.1M", "+12%", ""), ("output", "5.3M", "−4%", ""), ("cache create", "29.8M", "+8%", ""),
             ("sessions", "59", "+6%", ""), ("tool calls", "6.7k", "+9%", ""), ("errors", "143", "+46%", "flag"),
             ("subagents", "198", "+11%", "30% of tokens")]
    rows = []
    for lab, val, d, x in stats:
        if x == "flag":
            rows.append(f'''<div class="caut" style="border-radius:12px;padding:7px 10px 8px;margin:4px -11px">
<div class="kr"><span class="lab" style="color:var(--ink)">{lab}</span><span class="m kv">{val}</span><span class="m kd" style="color:var(--caution);font-weight:600">{d}</span>{spark(walk(trend=1.6), color="var(--caution)", fill="var(--caution)")}</div>
<span class="pill flag" style="margin-top:5px;height:19px;font-size:10.5px;letter-spacing:.06em">UP 46% ON PRIOR 28 DAYS</span></div>''')
        else:
            sub = f'<div class="q" style="font-size:11.5px;line-height:12px;margin:-6px 0 4px">{x}</div>' if x else ""
            rows.append(f'<div class="kr"><span class="lab">{lab}</span><span class="m kv">{val}</span><span class="m kd">{d}</span>{spark(walk())}</div>{sub}')
    league = [("mcp", "playwright · browser_click", 412, 19, 31), ("cli", "gh", 380, 4, 44), ("skill", "mattpocock-skills:grilling", 96, 0, 12)]
    lrows = "".join(f'<tr><td><span class="pill" style="height:19px;font-size:10.5px">{c}</span> <span class="m" style="font-size:13px;margin-left:4px">{n}</span></td><td>{runstrip(errs=e > 0)}</td><td class="n m">{a}</td><td class="n m">{e}</td><td class="n m">{ss}</td></tr>' for c, n, a, e, ss in league)
    cats = "".join(f'<span class="pill">{c} <span style="color:var(--ink)">{n}</span> err</span>' for c, n in (("mcp", 25), ("cli", 46), ("skill", 2), ("shell", 63), ("builtin", 7)))
    legend = " ".join([key(sq("var(--s4)"), "input"), key(sq("var(--s3)"), "output"), key(sq("var(--s2)"), "cache create"), key(sq("var(--s1)"), "cache read"),
                       key('<i class="hatch" style="display:inline-block;width:11px;height:11px;border-radius:2px;box-shadow:inset 0 0 0 1px var(--hatch)"></i>', "no capture before 2026-11-14"),
                       key('<i style="display:inline-block;width:12px;border-top:1.5px dashed var(--ink3)"></i>', "gap"),
                       key(sq("var(--accent-tint)", "box-shadow:inset 0 0 0 1.2px var(--accent)"), "selected")])
    return topbar("where") + f'''<style>
{SVGCSS}
.lg{{display:flex;gap:14px;font-size:12px;color:var(--ink2);flex-wrap:wrap}}
td,th{{height:36px;padding:0 12px;border-top:1px solid var(--line)}}th{{height:30px;border-top:0}}
</style>
<main>
<section class="panel" style="top:80px;padding:22px 24px 20px">
{header("Where", '<label style="margin-left:auto;display:flex;align-items:center;gap:8px;font-size:13px;color:var(--ink2)"><input type="checkbox" style="accent-color:var(--accent);width:15px;height:15px;margin:0"> hide cache reads</label>')}
<div style="margin-top:14px;padding-top:14px;border-top:1px solid var(--line)">
<div class="strip" role="group" aria-label="projects"><span class="lab" style="margin-right:8px">projects</span>{chips(ALLP, ("hindsight", "field-notes", "orchard"))}</div>
<div class="note" style="margin-top:9px">{NOTE1}</div>
<div class="note">tokens for <span class="m">513</span> of <span class="m">701</span> synced sessions — <span class="m">444</span> from OTel, <span class="m">69</span> from transcript usage · OTel capture from <span class="m">2026-11-14</span> · <span class="m">2538</span> of hindsight's own analysis sessions excluded</div>
</div>
<div style="display:grid;grid-template-columns:minmax(0,1fr) 400px;gap:16px;margin-top:16px;height:448px">
<div class="well" style="padding:14px 18px 14px">
<div style="display:flex;align-items:baseline;gap:12px"><h2>Tokens per day</h2><span class="q" style="font-size:12.5px">click a day to filter to it, shift-click for a range</span></div>
<div class="lg" style="margin-top:6px">{legend}</div>
{token_chart(916, 320)}
<div class="cs" style="margin-top:6px"><span class="lab">errors</span><p><span class="m">143</span> errors in the window, <span class="m">46%</span> above the prior 28 days; shell (<span class="m">63</span>) and cli (<span class="m">46</span>) account for <span class="m">109</span> of them.</p><a class="l" href="#" style="font-size:13px">show errors</a></div>
</div>
<div class="well" style="padding:18px 22px 10px">
<div class="lab">cache read · 28d</div>
<div style="display:flex;align-items:flex-end;justify-content:space-between;margin-top:2px">
<div style="font-weight:400;font-size:92px;line-height:88px;letter-spacing:-.045em">1.1<span style="color:var(--ink3)">B</span></div>
<div style="text-align:right;padding-bottom:6px"><div class="m" style="font-size:13px">+3% <span class="q">vs prior 28d</span></div>{spark(walk(trend=.4), w=150, h=34)}</div></div>
<div style="margin-top:10px;border-top:1px solid var(--line);padding-top:4px">{"".join(rows)}</div>
</div></div>
</section>
<section class="panel" style="top:768px;height:200px;padding:16px 12px 0">
<div style="display:flex;align-items:center;gap:8px;padding:0 12px 10px"><h2 style="margin-right:10px">Consumer league</h2>{cats}</div>
<table><colgroup><col style="width:38%"><col style="width:28%"><col><col><col></colgroup>
<thead><tr class="lab"><th>consumer</th><th>calls <span style="letter-spacing:.04em;text-transform:none">(30d spark, errors spark beneath)</span></th><th class="n">calls</th><th class="n">errors</th><th class="n">sessions</th></tr></thead>
<tbody>{lrows}</tbody></table>
</section></main></body></html>
'''


# ---------------------------------------------------------------- WHAT
RAMP = (8, 22, 40, 62, 85)  # % of ink mixed into the well: the neutral ink ramp


def heatmap():
    end = dt.date(2026, 12, 13)  # Sunday closing the last week; 12-13 is after the sync
    start = end - dt.timedelta(weeks=24) + dt.timedelta(1)
    c, g, L, T = 19, 3, 34, 18
    s = []
    for wd, nm in ((0, "Mon"), (2, "Wed"), (4, "Fri"), (6, "Sun")):
        s.append(f'<text x="0" y="{T + wd * (c + g) + 14}" class="ax">{nm}</text>')
    months = {}
    for w in range(24):
        for d in range(7):
            day = start + dt.timedelta(w * 7 + d)
            x, y = L + w * (c + g), T + d * (c + g)
            if day.day <= 7 and day.weekday() == 0:
                months[w] = f"{day:%b}"
            if day > dt.date(2026, 12, 12):
                s.append(f'<rect x="{x}" y="{y}" width="{c}" height="{c}" rx="4" fill="url(#hx)" style="stroke:var(--hatch)" stroke-opacity=".7" stroke-dasharray="2 2"/>')
                continue
            lv = R.choices(range(5), (30, 25, 20, 15, 10))[0]
            s.append(f'<rect x="{x}" y="{y}" width="{c}" height="{c}" rx="4" class="r{lv}"/>')
    for w, m in months.items():
        s.append(f'<text x="{L + w * (c + g)}" y="10" class="ax">{m}</text>')
    fx = L + 20 * (c + g) - 4
    s.append(f'<rect x="{fx}" y="{T - 4}" width="{4 * (c + g) + 4}" height="{7 * (c + g) + 4}" rx="8" fill="none" style="stroke:var(--accent)" stroke-width="1.5"/>')
    s.append(f'<text x="{fx + 2}" y="{T + 7 * (c + g) + 16}" class="ax" style="fill:var(--ink2);font-weight:500">in window · 28d</text>')
    nx, ny = L + 23 * (c + g), T + 5 * (c + g)
    s.append(f'<rect x="{nx - 2.5}" y="{ny - 2.5}" width="{c + 5}" height="{c + 5}" rx="6" fill="none" style="stroke:var(--accent)" stroke-width="1.6"/>')
    px = nx + c + 22
    s.append(f'<path d="M{nx + c + 3} {ny + c / 2} H{px}" style="stroke:var(--ink3)" stroke-width="1.2" stroke-dasharray="2 2"/>')
    s.append(f'<rect x="{px}" y="{ny + c / 2 - 10}" width="204" height="20" rx="10" style="fill:var(--panel);stroke:var(--line)"/><text x="{px + 102}" y="{ny + c / 2 + 4}" text-anchor="middle" class="pt" style="fill:var(--ink2)">12-12 · 5 awaiting analysis</text>')
    s.append(f'<rect x="{px}" y="{ny - 24}" width="40" height="18" rx="9" style="fill:var(--accent)"/><text x="{px + 20}" y="{ny - 11}" text-anchor="middle" class="pt" style="fill:var(--on-accent)">now</text>')
    W = px + 210
    return f'<svg width="{W}" height="{T + 7 * (c + g) + 22}" role="img" aria-label="Sessions per day, July to December">{"".join(s)}</svg>'


def what():
    def tag(t, cls=""):
        return f'<span class="pill {cls}">{t}</span>'
    pend = tag("pending", "flag")
    rows = [
        ("2026-12-12", [("orchard", pend + tag("started 2026-12-11 · day 2") + tag("9 subagents"), '<span class="mu">synced, not yet analyzed — run an analysis</span>', "", "hatch")]),
        ("2026-12-11", [("orchard", pend + tag("9 subagents"), '<span class="mu">synced, not yet analyzed — run an analysis</span>', "", "hatch"),
                        ("field-notes", tag("started 2026-11-29 · day 13"), "Refactored process into discovery-evolution split with triage; created public diagram", "5 actions · 4 decisions", "")]),
        ("2026-12-10", [("hindsight", tag("ADR"), "Recorded the requirements sheets for the three dashboard views", "3 actions · 2 decisions", ""),
                        ("kiln", "", "Fixed the export button's focus ring", "1 action", ""),
                        ("atlas", tag("SKIP"), '<span class="q">trivial: one-line question</span>', "", "dim")]),
    ]
    tb = []
    for day, items in rows:
        tb.append(f'<tr class="day"><td colspan="4"><span class="m">{day}</span></td></tr>')
        for p, sess, entry, cnt, cls in items:
            tb.append(f'<tr class="lrow {cls}"><td><span class="proj"><i></i>{p}</span></td><td><span style="display:inline-flex;gap:5px">{sess}</span></td><td>{entry}</td><td class="n m q" style="font-size:12px">{cnt}</td></tr>')
    lst = "".join(f'<div class="kr"><span class="lab">{l}</span><span class="m kv">{v}</span><span class="m kd">{d}</span>{spark(walk())}</div>' for l, v, d in (("actions", "227", "+5%"), ("decisions", "141", "+4%"), ("adrs", "10", "+2")))
    ramp_css = "".join(f".r{i}{{fill:color-mix(in oklab,var(--ink) {p}%,var(--well))}}" for i, p in enumerate(RAMP))
    sw = "".join(f'<i style="width:11px;height:11px;border-radius:3px;background:color-mix(in oklab,var(--ink) {p}%,var(--well))"></i>' for p in RAMP)
    return topbar("what") + f'''<style>
{SVGCSS}{ramp_css}
td,th{{padding:0 12px;height:40px;border-top:1px solid var(--line)}}th{{height:30px;border-top:0}}
tr.day td{{height:30px;background:var(--well);font-size:12px;font-weight:500;color:var(--ink);border-top:0}}
tr.day td:first-child{{border-radius:10px 0 0 10px}}tr.day td:last-child{{border-radius:0 10px 10px 0}}
tr.day+tr.lrow td{{border-top:0}}
.proj{{display:inline-flex;align-items:center;gap:7px;font-weight:500}}.proj i{{width:8px;height:8px;border-radius:2px;background:var(--ink3)}}
tr.dim td{{color:var(--ink3)}}tr.dim .proj{{color:var(--ink3)}}
tr.hatch td{{background-image:repeating-linear-gradient(135deg,color-mix(in srgb,var(--hatch) 22%,transparent) 0 1px,transparent 1px 7px)}}
</style>
<main>
<section class="panel" style="top:80px;padding:22px 24px 20px">
{header("What")}
<div style="margin-top:14px;padding-top:14px;border-top:1px solid var(--line)">
<div class="strip" role="group" aria-label="projects"><span class="lab" style="margin-right:8px">projects</span>{chips(ALLP, ("hindsight", "field-notes", "orchard"))}</div>
<div class="note" style="margin-top:9px">{NOTE1}</div>
</div>
<div style="display:grid;grid-template-columns:minmax(0,1fr) 400px;gap:16px;margin-top:16px">
<div class="well" style="padding:14px 18px;display:flex;flex-direction:column">
<div style="display:flex;align-items:baseline;gap:12px"><h2>Sessions per day</h2><span class="q" style="font-size:12.5px">click a day to filter to it</span>
<span style="margin-left:auto;display:inline-flex;align-items:center;gap:5px;font-size:12px" class="mu">less {sw} more
<i class="hatch" style="width:11px;height:11px;border-radius:3px;margin-left:12px;box-shadow:inset 0 0 0 1px var(--hatch)"></i> not yet synced</span></div>
<div style="margin-top:8px">{heatmap()}</div>
<div class="cs" style="margin-top:4px"><span class="lab">backlog</span><p>5 sessions are synced but not yet analyzed, the newest from orchard on <span class="m">12-12</span>.</p><a class="l" href="#" style="font-size:13px">show pending</a></div>
</div>
<div class="well" style="padding:16px 22px 8px">
<div class="lab">sessions · 28d</div>
<div style="display:flex;align-items:flex-end;justify-content:space-between">
<div style="font-weight:400;font-size:92px;line-height:86px;letter-spacing:-.045em">56</div>
<div style="text-align:right;padding-bottom:6px"><div class="m" style="font-size:13px">+6% <span class="q">vs prior 28d</span></div>{spark(walk(trend=.3), w=150, h=30)}</div></div>
<div style="margin-top:6px"><span class="pill flag">5 awaiting analysis</span></div>
<div style="margin-top:8px;border-top:1px solid var(--line);padding-top:2px">{lst}</div>
</div></div>
</section>
<section class="panel" style="top:603px;height:420px;padding:12px 12px 0">
<table><colgroup><col style="width:170px"><col style="width:380px"><col><col style="width:200px"></colgroup>
<thead><tr class="lab"><th>project</th><th>session</th><th>entry</th><th></th></tr></thead>
<tbody>{"".join(tb)}</tbody></table>
</section></main></body></html>
'''


# ---------------------------------------------------------------- HOW
HUE = {"Ideate": "st1", "Plan": "st2", "Design": "st3", "Build": "st4", "Review": "st5", "Release": "st6", "Learn": "st7"}


def keysq(stage, hatch=False):
    return f'<i class="ks{" hatch" if hatch else ""}" style="border-color:var(--{HUE[stage]})"></i>'


def how():
    stages = [("Ideate", "1 event · <span class='m'>2026-11-13</span>", "brainstorm"),
              ("Plan", "149 events · <span class='m'>2026-09-08 → 2026-11-24</span>", "wayfinder, grilling, domain-modeling, research, prototype"),
              ("Design", "5 events", "impeccable, design-taste-frontend"),
              ("Build", "148 events", "tdd, diagnosing-bugs, code-review"),
              ("Review", "71 events", "independent-review, release-gate"),
              ("Release", None, "ship, release-notes"),
              ("Learn", None, "retro")]
    srows = "".join(f'''<div class="st{' none hatch' if ev is None else ''}">{keysq(n, ev is None)}<div><div><b>{n}</b> <span class="{'q' if ev is None else 'mu'}" style="font-size:12.5px">{ev or 'nothing observed'}</span></div><div class="m q" style="font-size:11px;line-height:16px">commands: {c}</div></div></div>''' for n, ev, c in stages)
    dist = [("Ideate", 0), ("Plan", 5), ("Design", 1), ("Build", 6), ("Review", 3), ("Release", 0), ("Learn", 0)]
    bars = []
    for n, k in dist:
        inner = '<div class="hatch" style="height:100%;border-radius:6px;box-shadow:inset 0 0 0 1px color-mix(in srgb,var(--hatch) 50%,transparent)"></div>' if k == 0 else f'<div style="height:{k / 6 * 100:.0f}%;background:var(--s2);border-radius:6px 6px 3px 3px"></div>'
        mk = '<span class="pill now" style="height:16px;font-size:10px;padding:0 6px;margin:4px auto auto">now</span>' if n == "Design" else ""
        bars.append(f'<div class="db"><div class="dbb">{mk}{inner}</div><div class="dl">{keysq(n)}<span>{n}</span></div><div class="m dc">×{k}</div></div>')
    bars.append('<div class="db"><div class="dbb caut" style="border-radius:8px;padding:2px;justify-content:space-between"><span class="m" style="font-size:10px;line-height:14px;text-align:center;color:var(--caution);font-weight:600;margin-top:3px">repeats</span><div style="height:48%;background:var(--caution-tint);box-shadow:inset 0 0 0 1px var(--caution);border-radius:6px"></div></div><div class="dl"><span style="color:var(--ink);font-weight:600">off-script</span></div><div class="m dc" style="color:var(--ink);font-weight:500">×3</div></div>')
    return topbar("how") + f'''<style>
.ks{{flex:none;display:inline-block;width:13px;height:13px;border-radius:3px;border:2px solid;margin-top:3px}}
.st{{display:flex;gap:12px;padding:9px 12px;border-radius:12px}}.st+.st{{margin-top:2px}}.st b{{font-weight:600}}
.st.none{{border:1.5px dashed var(--hatch)}}
.col h3{{margin:0 0 8px}}.col ul{{margin:0;padding:0;list-style:none}}.col li{{padding:6px 10px;border-radius:10px;font-size:13px;line-height:18px}}.col li+li{{margin-top:4px}}
.x{{text-decoration:line-through;text-decoration-thickness:1px;color:var(--ink3)}}
.db{{display:grid;grid-template-rows:62px auto auto;gap:4px;width:74px}}.dbb{{display:flex;flex-direction:column;justify-content:flex-end;height:62px;background:var(--panel);border-radius:8px}}
.dl{{display:flex;align-items:center;gap:5px;font-size:11.5px;color:var(--ink2);white-space:nowrap}}.dl .ks{{width:9px;height:9px;border-width:1.5px;margin:0}}
.dc{{font-size:12px;color:var(--ink2)}}
</style>
<main>
<section class="panel" style="top:80px;padding:22px 24px 18px">
{header("How")}
<div style="margin-top:14px;padding-top:14px;border-top:1px solid var(--line);display:flex;align-items:center;gap:16px">
<div class="strip" role="radiogroup" aria-label="project"><span class="lab" style="margin-right:8px">project</span>{chips(("hindsight", "atlas", "field-notes", "kiln", "orchard", "lantern"), ("hindsight",))}</div>
<span class="note">the choice switches the view — workspace folders that declare a process</span></div>
</section>
<section class="panel" style="top:260px;right:auto;width:432px;height:628px;padding:20px 18px">
<div style="display:flex;align-items:baseline;gap:10px;padding:0 6px 10px"><h2>Stated process</h2><span class="m q" style="font-size:12px">process: house master</span></div>
{srows}
<div style="margin:14px 6px 0;padding-top:12px;border-top:1px solid var(--line)"><div class="lab" style="margin-bottom:4px">off-script</div>
<div style="font-size:13px">Build → Plan without Review, <span class="m" style="font-size:12px">2026-12-02 · 2026-12-07 · 2026-12-11</span></div></div>
</section>
<section class="panel" style="top:260px;left:456px;padding:20px 22px 20px">
<div style="display:flex;align-items:baseline;gap:12px"><h2>Status</h2><span class="m q" style="font-size:11.5px;margin-left:auto">narrative written 2026-12-12 by claude-haiku</span></div>
<div style="display:grid;grid-template-columns:1.35fr 1.1fr .75fr;gap:16px;margin-top:12px" class="col">
<div><h3 class="lab">standing <span class="m" style="letter-spacing:0">3</span></h3><ul>
<li>One ingest-only listener via plugin capture on Stop <span class="m q" style="font-size:11.5px;display:block">(ADR-0001, ADR-0033, Nov 16)</span></li>
<li>Raw records keyed by position, compacted per session <span class="m q" style="font-size:11.5px;display:block">(ADR-0031, ADR-0034, Nov 15)</span></li>
<li>UI opens to React, Tailwind and shadcn/ui <span class="m q" style="font-size:11.5px;display:block">(ADR-0044, Dec 13)</span></li></ul></div>
<div><h3 class="lab">superseded <span class="m" style="letter-spacing:0">2</span></h3><ul>
<li class="hatch" style="box-shadow:inset 0 0 0 1px var(--line)"><span class="x">Hook self-instrumentation (Aug 29)</span> → capture runs on Stop (Nov 15)</li>
<li class="hatch" style="box-shadow:inset 0 0 0 1px var(--line)"><span class="x">The so-what view (ADR-0021–0025)</span> → dropped after the dry run (ADR-0026)</li></ul></div>
<div><h3 class="lab">now</h3><ul><li style="background:var(--accent-tint);box-shadow:inset 0 0 0 1px var(--accent)"><span class="pill now" style="height:18px;font-size:10.5px;margin-right:4px">now</span> Design, since Dec 13: choosing the dashboard's styling direction</li></ul></div>
</div>
<div class="well" style="margin-top:12px;padding:14px 18px 14px;display:flex;gap:26px;align-items:flex-end">
<div style="flex:none"><div class="lab">runs · plan since <span class="m">2026-11-24</span></div>
<div style="display:flex;align-items:baseline;gap:10px"><span style="font-size:88px;line-height:84px;letter-spacing:-.045em">17</span><span class="mu" style="font-size:13px;line-height:18px">runs<br><span class="m">94</span> sessions</span></div></div>
<div style="flex:1;display:flex;gap:6px;justify-content:flex-end">{"".join(bars)}</div>
</div>
<div class="cs" style="margin-top:12px"><span class="pill flag">off-script ×3 in last 5 runs — repeats</span><p>Build went back to Plan without Review in three of the last five runs.</p><a class="l" href="#" style="font-size:13px">show runs</a></div>
</section>
<section class="panel" style="top:720px;left:456px;height:260px;padding:16px 22px">
<div class="lab" style="margin-bottom:10px">phase runs · newest first</div>
<div class="well" style="padding:12px 16px;display:flex;gap:12px">{keysq("Design")}<div style="flex:1">
<div><b style="font-weight:600">Design</b> <span class="pill now" style="height:18px;font-size:10.5px">now</span> <span class="m mu" style="font-size:12px;margin-left:4px">2026-12-13 · 2 sessions · 9 events</span></div>
<ul style="margin:6px 0 6px;padding-left:18px;font-size:13px;line-height:19px"><li>Recorded requirements sheets for the three views</li><li>Opened the UI stack to React (ADR-0044)</li></ul>
<div class="q" style="font-size:12px">used: <span class="pill" style="height:19px">mattpocock-skills:wayfinder</span> <span class="pill" style="height:19px">impeccable</span></div></div></div>
<div style="padding:12px 16px;display:flex;gap:12px">{keysq("Plan")}<div><b style="font-weight:600">Plan</b> <span class="m mu" style="font-size:12px;margin-left:4px">2026-11-24 · 5 sessions · 22 events</span></div></div>
</section></main></body></html>
'''


# ---------------------------------------------------------------- swatches
def swatches():
    groups = (("60", ("bg", "panel", "well", "line"), (24, 18, 12, 6)),
              ("30", ("bar", "seg", "s1", "s2", "s3", "s4"), (7, 4, 7, 4, 4, 4)),
              ("10", ("accent", "accent-tint"), (6, 4)))
    rows = []
    for p, (name, th) in PAL.items():
        for t, v in th.items():
            segs = []
            for g, roles, ws in groups:
                for r, w in zip(roles, ws):
                    fg = v["ink"] if ratio(v[r], v["ink"]) > ratio(v[r], v["panel"]) else v["panel"]
                    segs.append(f'<div style="flex:{w};background:{v[r]};color:{fg}"><b>{r.replace("accent-tint", "tint")}</b><span>{v[r]}</span></div>')
            stat = "".join(f'<span class="st"><i style="background:{v[r]}"></i>{r} {v[r]}</span>' for r in ("problem", "caution", "hatch"))
            rows.append(f'<div class="row"><div class="nm"><b>{p} · {name}</b><span>{t}</span><div class="sts">{stat}</div></div><div class="bar" style="outline:1px solid {v["line"]}">{"".join(segs)}</div></div>')
    html = '''<!DOCTYPE html><html><head><meta charset="utf-8"><style>
html,body{width:1440px;height:900px;margin:0;overflow:hidden}body{background:#fafafa;color:#16181d;font:13px/18px system-ui,sans-serif;padding:24px 32px;box-sizing:border-box}
h1{margin:0 0 4px;font:600 20px/26px system-ui}.sub{color:#555;margin-bottom:14px}
.row{display:grid;grid-template-columns:230px 1fr;gap:16px;align-items:center;height:94px;border-top:1px solid #e3e3e3}
.nm b{display:block}.nm span{color:#555}
.bar{display:flex;height:64px;border-radius:10px;overflow:hidden}.bar div{display:flex;flex-direction:column;justify-content:flex-end;padding:6px 3px 6px 5px;font:500 10px/13px ui-monospace,monospace;min-width:0;overflow:hidden}
.bar b{font-weight:600}.sts{display:flex;flex-direction:column;gap:1px;margin-top:4px;font:10.5px/14px ui-monospace,monospace;color:#444}.st{display:inline-flex;align-items:center;gap:5px}.st i{width:12px;height:12px;border-radius:3px}
.leg{display:flex;margin-left:246px;font:600 11px ui-monospace,monospace;color:#555;padding-bottom:4px}.leg span{border-left:2px solid #bbb;padding-left:6px}
</style></head><body><h1>Palette study: 60 / 30 / 10</h1><div class="sub">Bar widths are the role proportions: 60 neutral surfaces · 30 secondary (top bar, segment track, series s1 cache read → s4 input) · 10 accent. Fixed status roles under each name.</div>
<div class="leg"><span style="flex:60">60 · surfaces</span><span style="flex:30">30 · secondary</span><span style="flex:10">10 · accent</span></div>''' + "".join(rows) + "</body></html>"
    with open(SCRATCH + "swatches.html", "w") as f:
        f.write(html)
    print("swatches.html")


if __name__ == "__main__":
    ok = check()
    if "--check" in sys.argv:
        sys.exit(0 if ok else 1)
    import os
    os.makedirs(OUT, exist_ok=True)
    VIEWS = {"": where, "-what": what, "-how": how}
    jobs = [(p, t, "") for p in PAL for t in ("light", "dark")] + [("p1", "light", "-what"), ("p1", "dark", "-how"), ("p5", "light", "-what"), ("p5", "dark", "-what"), ("p5", "light", "-how"), ("p5", "dark", "-how")]
    for p, t, v in jobs:
        R.seed(128)  # identical data on every page
        title = v[1:] or "where"
        write(f"{p}-{t}{v}.html", head(title, p, t) + VIEWS[v]())
    swatches()
