#!/usr/bin/env python3
"""Generator for the r2a Survey-map dual-rail sketches (throwaway)."""
import random, datetime as dt, os
OUT = ".impeccable/mocks/decision/"
R = random.Random(128)

INK, MUT, FAINT = "#1c1b1a", "#5d5a55", "#8a857c"
MAG, WAT, LWAT, CON, BUFF, LIME, RED = "#b0136c", "#1f7fc4", "#8cc0e6", "#b8743a", "#e3d3b3", "#d6f04c", "#c8232a"
STAGE = ["#7a4fa0", "#1f7fc4", "#2e8a5f", "#b8743a", "#8a7a1e", "#3a8a9a", "#a0463a"]

HEAD = """<!DOCTYPE html>
<!-- Survey map r2 · Layout A (dual rail) · light → dark counterparts:
 ground #f7f3ea→#ede6d7 → #0d161c→#111d25 · panel #fffdf8 → #16232c · well #f4eee2 → #1d2c36 · ink rail #1b2227 → #0a1014
 ink #1c1b1a → #ece6da · muted #5d5a55 → #a9a294 · rule #e4dccb → #2a3a45 · magenta (current/interaction) #b0136c → #e0569f
 water #1f7fc4 → #5aa9e6 · light water #8cc0e6 → #2d5f86 · contour #b8743a → #d49a62 · buff #e3d3b3 → #4a3f2c
 signal lime (needs you only) #d6f04c → #c4e23a (ink text on it both themes) · error red #c8232a → #f05a5e · hatch contour on ground → contour on well -->
<html lang="en"><head><meta charset="utf-8"><title>hindsight · %(view)s</title>
<link href="https://fonts.googleapis.com/css2?family=JetBrains+Mono:wght@400;500&family=Schibsted+Grotesk:wght@400;500;600&display=swap" rel="stylesheet">
<style>
*{box-sizing:border-box}html,body{width:1440px;height:900px;overflow:hidden;margin:0}
body{background:linear-gradient(180deg,#f7f3ea 0%%,#ede6d7 100%%);color:#1c1b1a;font:13.5px/20px "Schibsted Grotesk",system-ui,sans-serif;-webkit-font-smoothing:antialiased}
::selection{background:#f3c6de}
.m{font-family:"JetBrains Mono",ui-monospace,monospace;font-variant-numeric:tabular-nums}
.lb{font:500 10.5px/14px "JetBrains Mono",ui-monospace,monospace;letter-spacing:.12em;text-transform:uppercase;color:#5d5a55}
.mu{color:#5d5a55}.sm{font-size:12px;line-height:17px}
.shell{position:absolute;inset:12px;display:flex;gap:12px}
.rail{width:64px;flex:none;background:linear-gradient(180deg,#232b31,#1b2227);border-radius:22px;display:flex;flex-direction:column;align-items:center;padding:14px 0 10px;gap:6px;box-shadow:0 1px 2px rgba(20,24,28,.25),0 12px 28px -10px rgba(20,24,28,.45)}
.ri{width:44px;height:44px;border-radius:14px;display:grid;place-items:center;color:#aab3b9}
.ri[aria-current]{background:#b0136c;color:#fff;box-shadow:0 1px 1px rgba(0,0,0,.3),0 6px 14px -6px rgba(176,19,108,.7)}
.ri svg{width:20px;height:20px}
.rail .sep{width:28px;height:1px;background:#3a454d;margin:6px 0}
.theme{margin-top:auto;display:flex;flex-direction:column;align-items:center;gap:6px}
.theme .t{font:500 9px/12px "JetBrains Mono",monospace;letter-spacing:.14em;color:#8e989f}
.vseg{background:#11171b;border-radius:14px;padding:3px;display:flex;flex-direction:column;gap:2px}
.vseg span{width:44px;height:24px;border-radius:11px;display:grid;place-items:center;font:500 10px/1 "JetBrains Mono",monospace;color:#aab3b9}
.vseg span[aria-pressed=true]{background:#fffdf8;color:#1c1b1a;box-shadow:0 1px 2px rgba(0,0,0,.4)}
.panel{background:#fffdf8;border-radius:24px;box-shadow:0 1px 2px rgba(70,50,20,.06),0 10px 30px -12px rgba(70,50,20,.18)}
.well{background:#f4eee2;border-radius:14px;box-shadow:inset 0 1px 2px rgba(70,50,20,.07)}
.nav{width:240px;flex:none;padding:18px 16px 16px;display:flex;flex-direction:column}
.brand{display:flex;align-items:center;gap:9px;font:600 19px/1 "Schibsted Grotesk";letter-spacing:-.02em;padding:2px 6px 16px}
.k{display:inline-block;font:500 10px/16px "JetBrains Mono",monospace;padding:0 5px;border-radius:5px;background:#fffdf8;color:#5d5a55;box-shadow:0 0 0 1px #ddd3c0,0 1px 0 1px #e9e1d0}
.search{height:36px;border-radius:12px;display:flex;align-items:center;gap:8px;padding:0 8px 0 11px;color:#5d5a55;font-size:13px}
.search .k{margin-left:auto}
.sec{margin:18px 6px 6px;display:flex;justify-content:space-between;align-items:baseline}
.ni{text-decoration:none;height:34px;border-radius:11px;display:flex;align-items:center;gap:10px;padding:0 10px;color:#3d3a36}
.ni svg{width:16px;height:16px;color:#8a857c}
.ni .c{margin-left:auto;font:400 11.5px "JetBrains Mono",monospace;color:#5d5a55}
.ni[aria-current]{background:#f4eee2;color:#1c1b1a;font-weight:600;box-shadow:inset 0 0 0 1px #e8dfcd}
.ni[aria-current] svg{color:#b0136c}
.pr{height:28px;display:flex;align-items:center;gap:10px;padding:0 10px;font-size:13px;color:#3d3a36}
.cb{width:15px;height:15px;border-radius:5px;box-shadow:inset 0 0 0 1.5px #b3aa98;display:grid;place-items:center;flex:none}
.cb[aria-checked=true]{background:#b0136c;box-shadow:none}
.rd{width:15px;height:15px;border-radius:50%%;box-shadow:inset 0 0 0 1.5px #b3aa98;flex:none}
.rd[aria-checked=true]{box-shadow:inset 0 0 0 4.5px #b0136c}
.note{font-size:11.5px;line-height:16px;color:#5d5a55;padding:8px 10px 0}
a.l{color:#b0136c;text-decoration:underline;text-underline-offset:3px;text-decoration-thickness:1px}
.seg{display:flex;background:#ece5d6;border-radius:12px;padding:3px;gap:2px;box-shadow:inset 0 1px 2px rgba(70,50,20,.08)}
.seg span{flex:1;height:26px;border-radius:9px;display:grid;place-items:center;font:500 12px/1 "JetBrains Mono",monospace;color:#5d5a55}
.seg span[aria-pressed=true]{background:#fffdf8;color:#1c1b1a;box-shadow:0 1px 2px rgba(70,50,20,.18),0 2px 6px -2px rgba(70,50,20,.15)}
.main{flex:1;display:flex;flex-direction:column;gap:12px;min-width:0}
.hd{padding:10px 8px 0 10px;display:flex;justify-content:space-between;align-items:flex-end}
h1{margin:0;font:500 42px/46px "Schibsted Grotesk";letter-spacing:-.035em}
h2{margin:0;font:600 15px/20px "Schibsted Grotesk";letter-spacing:-.01em}
.meta{font:500 10.5px/14px "JetBrains Mono",monospace;letter-spacing:.12em;color:#5d5a55;margin-left:16px}
.disp{font:400 104px/0.9 "Schibsted Grotesk";letter-spacing:-.03em}
.pill{display:inline-flex;align-items:center;gap:5px;height:22px;padding:0 9px;border-radius:11px;font:500 11px/1 "JetBrains Mono",monospace;white-space:nowrap}
.sig{background:#d6f04c;color:#1c1b1a;box-shadow:0 0 0 1px #b9d22e,0 2px 6px -2px rgba(120,140,0,.5)}
.ok{background:#eef3e6;color:#2f5a2a}.neu{background:#f0ebe0;color:#3d3a36;box-shadow:inset 0 0 0 1px #e2d9c6}
.up{color:#2f6a3a}.dn{color:#8a3a1e}
.ins{display:flex;align-items:center;gap:12px;height:40px;border-radius:12px;padding:0 8px 0 10px;background:#f8fbe6;box-shadow:inset 0 0 0 1px #dbe9a1}
.ins b{font-weight:600}
.dash{border:1.5px dashed #9bb51f}
table{border-collapse:collapse;width:100%%;table-layout:fixed}
th{text-align:left;font-weight:500;padding:0 14px;height:34px}
td{padding:0 14px;height:42px;border-top:1px solid #ece4d4;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.n{text-align:right}
.tag{display:inline-block;font:500 11.5px/20px "JetBrains Mono",monospace;padding:0 7px;border-radius:7px;background:#f4eee2;box-shadow:inset 0 0 0 1px #e4dccb}
.hatch{background:repeating-linear-gradient(135deg,#f4eee2 0 3px,#e6d6bb 3px 4.5px)}
</style></head><body>
<svg width="0" height="0" style="position:absolute" aria-hidden="true"><defs>
<pattern id="h" width="5" height="5" patternUnits="userSpaceOnUse" patternTransform="rotate(45)"><rect width="5" height="5" fill="#f4eee2"/><line x1="0" y1="0" x2="0" y2="5" stroke="#c99a6c" stroke-width="1.4"/></pattern>
<pattern id="hl" width="4" height="4" patternUnits="userSpaceOnUse" patternTransform="rotate(45)"><line x1="0" y1="0" x2="0" y2="4" stroke="#b8743a" stroke-opacity=".55" stroke-width="1.2"/></pattern>
<linearGradient id="ag" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#1f7fc4" stop-opacity=".28"/><stop offset="1" stop-color="#1f7fc4" stop-opacity="0"/></linearGradient>
</defs></svg>
"""

ICON = {
 "what": '<svg viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round"><path d="M4 5h12M4 10h12M4 15h7"/></svg>',
 "where": '<svg viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="1.6"><circle cx="10" cy="10" r="2"/><path d="M10 3.5c3.6 0 6.5 2.9 6.5 6.5s-2.9 6.5-6.5 6.5S3.5 13.6 3.5 10" stroke-linecap="round"/><path d="M10 6.5a3.5 3.5 0 1 1-3.5 3.5" stroke-linecap="round"/></svg>',
 "how": '<svg viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round"><circle cx="4.5" cy="15" r="1.8"/><circle cx="15.5" cy="5" r="1.8"/><path d="M6 13.6 9 10.5h2l3-3.6"/></svg>',
}
LOGO = '<svg width="26" height="26" viewBox="0 0 26 26" aria-hidden="true"><rect width="26" height="26" rx="8" fill="%s"/><path d="M5 17c3-1 4-6 8-6s5 4 8 3M5 21c4-1 5-4 8-4s5 2 8 2M8 9c2-2 6-3 10 0" fill="none" stroke="#1b2227" stroke-width="1.6" stroke-linecap="round"/></svg>'
CHECK = '<svg width="9" height="9" viewBox="0 0 10 10"><path d="M2 5.2 4.2 7.3 8 2.8" fill="none" stroke="#fff" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/></svg>'
NAVCOUNT = {"what": "56", "where": "1.1B", "how": "17 runs"}

def shell_open(view):
    rail = ['<nav class="rail" aria-label="views">', '<div style="margin-bottom:8px">' + LOGO % '#fffdf8' + '</div>']
    for v in ("what", "where", "how"):
        cur = ' aria-current="page"' if v == view else ""
        rail.append(f'<a class="ri" href="#" aria-label="{v}"{cur}>{ICON[v]}</a>')
    rail.append('<div class="theme" role="group" aria-label="theme"><span class="t">THEME</span><div class="vseg"><span aria-pressed="true">auto</span><span aria-pressed="false">dark</span><span aria-pressed="false">light</span></div></div></nav>')
    nav = ['<aside class="panel nav">', '<div class="brand">hindsight</div>',
           '<div class="search well"><svg width="15" height="15" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.6"><circle cx="7" cy="7" r="4.5"/><path d="m10.5 10.5 3 3" stroke-linecap="round"/></svg>Find a project<span class="k">⌘K</span></div>',
           '<div class="sec"><span class="lb">Views</span></div>']
    for v in ("what", "where", "how"):
        cur = ' aria-current="page"' if v == view else ""
        nav.append(f'<a class="ni" href="#"{cur}>{ICON[v]}{v}<span class="c">{NAVCOUNT[v]}</span></a>')
    if view == "how":
        projs = [("hindsight", 1), ("atlas", 0), ("field-notes", 0), ("kiln", 0), ("orchard", 0), ("lantern", 0)]
        nav.append('<div class="sec"><span class="lb">Project</span><span class="m sm mu">switch</span></div><div role="radiogroup" aria-label="project">')
        for p, on in projs:
            nav.append(f'<div class="pr" role="radio" aria-checked="{"true" if on else "false"}"><span class="rd" aria-checked="{"true" if on else "false"}"></span>{p}</div>')
        nav.append('</div><div class="note">the choice switches the view — workspace folders that declare a process</div>')
    else:
        projs = [("atlas", 0), ("hindsight", 1), ("field-notes", 1), ("kiln", 0), ("orchard", 1), ("lantern", 0), ("quarry", 0), ("tidewater", 0)]
        nav.append('<div class="sec"><span class="lb">Projects</span><span class="m sm mu">3 of 8</span></div><div role="group" aria-label="project filters">')
        for p, on in projs:
            nav.append(f'<div class="pr" role="checkbox" aria-checked="{"true" if on else "false"}"><span class="cb" aria-checked="{"true" if on else "false"}">{CHECK if on else ""}</span>{p}</div>')
        nav.append('</div><div class="note">28 projects have no chip (scratch dirs, probes, low volume) — their data is still counted; chips filter, never switch. · 5 hidden — workspace folder gone (ADR-0009): <a class="l" href="#">show hidden (5)</a></div>')
    nav.append('<div style="margin-top:auto"><div class="sec" style="margin-top:0"><span class="lb">Window</span><span class="sm mu" style="display:flex;gap:6px;align-items:center"><a class="l" href="#">clear</a><span class="k">Esc</span></span></div>'
               '<div class="seg" role="group" aria-label="window"><span aria-pressed="false">7</span><span aria-pressed="false">14</span><span aria-pressed="true">28</span><span aria-pressed="false">90</span><span aria-pressed="false">all</span></div></div></aside>')
    return "\n".join(rail + nav)

def header(title, extra_right="", second=""):
    return (f'<header class="hd"><div><div style="display:flex;align-items:baseline"><h1>{title}</h1>'
            f'<span class="meta">SYNCED THROUGH 2026-12-12 · 701 SESSIONS</span></div>'
            f'<div class="sm mu" style="margin-top:6px">token usage per session from OTel, else the transcript\'s — days without data render as gaps; pruned transcripts read unknown, never zero</div>'
            f'{second}</div>{extra_right}</header>')

def spark(vals, w, h, color=WAT, area=True, sw=1.5):
    """Trend spark: None breaks the path (a gap, never a drop to zero)."""
    lo, hi = min(v for v in vals if v is not None), max(v for v in vals if v is not None)
    n = len(vals); out = []
    seg = []
    def flush():
        if len(seg) > 1:
            d = "M" + " L".join(f"{x:.1f},{y:.1f}" for x, y in seg)
            if area:
                out.append(f'<path d="{d} L{seg[-1][0]:.1f},{h} L{seg[0][0]:.1f},{h}Z" fill="url(#ag)"/>')
            out.append(f'<path d="{d}" fill="none" stroke="{color}" stroke-width="{sw}" stroke-linejoin="round" stroke-linecap="round"/>')
    for i, v in enumerate(vals):
        if v is None:
            flush(); seg = []; continue
        seg.append((i * (w - 2) / (n - 1) + 1, h - 2 - (v - lo) / (hi - lo or 1) * (h - 5)))
    flush()
    last = seg[-1] if seg else None
    if last: out.append(f'<circle cx="{last[0]:.1f}" cy="{last[1]:.1f}" r="2.2" fill="{color}"/>')
    return f'<svg width="{w}" height="{h}" viewBox="0 0 {w} {h}" aria-hidden="true">{"".join(out)}</svg>'

def series(trend=0.0, n=30, gap=None):
    v, out = 50.0, []
    for i in range(n):
        v += R.uniform(-9, 9) + trend
        v = max(10, min(95, v)); out.append(v)
    g = gap if gap is not None else R.randint(6, 22)
    out[g] = None
    return out

def write(name, view, body):
    html = HEAD % {"view": view} + '<div class="shell">\n' + shell_open(view) + '\n<main class="main">\n' + body + '\n</main></div></body></html>\n'
    open(os.path.join(OUT, name), "w").write(html)
    print(name, html.count("\n") + 1, "lines")

DAYS = [dt.date(2026, 11, 13) + dt.timedelta(d) for d in range(30)]
def ds(d): return d.strftime("%m-%d")

# ---------------- WHERE ----------------
def where():
    W, H = 676, 322
    L, T, B, Rr = 38, 44, 24, 6
    pw, ph = W - L - Rr, H - T - B
    n = len(DAYS); step = pw / n; bw = 13
    ymax = 80.0
    y = lambda v: T + ph - v / ymax * ph
    s = [f'<svg width="{W}" height="{H}" viewBox="0 0 {W} {H}" role="img" aria-label="Stacked tokens per day, 2026-11-13 to 2026-12-12">']
    for i in range(n + 1):
        x = L + i * step
        s.append(f'<line x1="{x:.1f}" y1="{T}" x2="{x:.1f}" y2="{T+ph}" stroke="#1f7fc4" stroke-opacity="{.22 if i % 5 == 0 else .07}"/>')
    for v in range(0, 81, 10):
        s.append(f'<line x1="{L}" y1="{y(v):.1f}" x2="{L+pw}" y2="{y(v):.1f}" stroke="#1f7fc4" stroke-opacity="{.22 if v % 20 == 0 else .07}"/>')
        if v % 20 == 0 and v:
            s.append(f'<text x="{L-6}" y="{y(v)+3.5:.1f}" text-anchor="end" class="m" font-size="10" fill="#5d5a55">{v}M</text>')
    s.append(f'<text x="{L-6}" y="{y(0)+3.5:.1f}" text-anchor="end" class="m" font-size="10" fill="#5d5a55">0</text>')
    gaps = {"11-23", "11-30", "12-06"}
    sel = "12-03"
    tops = {}
    for i, d in enumerate(DAYS):
        k = ds(d); x0 = L + i * step; bx = x0 + (step - bw) / 2
        if i == 0:
            s.append(f'<rect x="{x0:.1f}" y="{T}" width="{step:.1f}" height="{ph}" fill="url(#h)"/>')
            s.append(f'<text transform="translate({x0+step/2+3.5:.1f},{T+ph-8}) rotate(-90)" class="m" font-size="9.5" fill="#6b4a2a" letter-spacing=".04em">no capture before 2026-11-14</text>')
            continue
        if k == sel:
            s.append(f'<rect x="{x0+1:.1f}" y="{T-2}" width="{step-2:.1f}" height="{ph+2}" rx="5" fill="#b0136c" fill-opacity=".09" stroke="#b0136c" stroke-opacity=".55"/>')
        if k in gaps:
            s.append(f'<line x1="{bx:.1f}" y1="{T+ph-1.5}" x2="{bx+bw:.1f}" y2="{T+ph-1.5}" stroke="#8a857c" stroke-width="1.5" stroke-dasharray="2 2"/>')
            continue
        cr = R.uniform(24, 58) + (14 if k in ("12-03", "12-08", "12-09") else 0)
        cc, out, inp = cr * R.uniform(.025, .04), R.uniform(.15, .3), R.uniform(.08, .16)
        yy = T + ph
        for v, c in ((cr, WAT), (cc, CON), (out, LWAT), (inp, BUFF)):
            hh = max(v / ymax * ph, 1.2 if c in (LWAT, BUFF) else 0)
            yy -= hh
            s.append(f'<rect x="{bx:.1f}" y="{yy:.1f}" width="{bw}" height="{hh:.1f}" fill="{c}"/>')
        s.append(f'<rect x="{bx:.1f}" y="{yy:.1f}" width="{bw}" height="2" rx="1" fill="{c}"/>')
        tops[k] = (bx + bw / 2, yy)
    for i, d in enumerate(DAYS):
        if i % 3 == 0 or ds(d) == sel:
            if ds(d) in ("12-04",): continue
            col = MAG if ds(d) == sel else "#5d5a55"
            wt = ' font-weight="500"' if ds(d) == sel else ""
            s.append(f'<text x="{L+i*step+step/2:.1f}" y="{H-7}" text-anchor="middle" class="m" font-size="10" fill="{col}"{wt}>{ds(d)}</text>')
    # onset callout
    cx, cy = tops[sel]
    s.append(f'<line x1="{cx:.1f}" y1="{cy-4:.1f}" x2="{cx:.1f}" y2="{T-12}" stroke="#1c1b1a" stroke-width="1"/><circle cx="{cx:.1f}" cy="{cy-4:.1f}" r="3.2" fill="#d6f04c" stroke="#1c1b1a"/>')
    s.append(f'<g transform="translate({cx-89:.1f},{T-36})"><rect width="178" height="24" rx="12" fill="#d6f04c" stroke="#b9d22e"/><text x="89" y="16" text-anchor="middle" class="m" font-size="11" font-weight="500" fill="#1c1b1a">12-03 · errors 2.4× prior</text></g>')
    # now marker
    nx, ny = tops["12-12"]
    s.append(f'<line x1="{nx:.1f}" y1="{ny-4:.1f}" x2="{nx:.1f}" y2="{T-12}" stroke="#1c1b1a" stroke-dasharray="2 2"/>')
    s.append(f'<g transform="translate({nx-40:.1f},{T-34})"><rect width="46" height="20" rx="10" fill="#1c1b1a"/><text x="23" y="14" text-anchor="middle" class="m" font-size="10.5" fill="#fffdf8">now</text></g>')
    s.append('</svg>')
    chart = "".join(s)

    def key(sw, label):
        return f'<span style="display:inline-flex;align-items:center;gap:6px">{sw}<span>{label}</span></span>'
    sq = lambda fill, extra="": f'<svg width="12" height="12" aria-hidden="true"><rect x=".5" y=".5" width="11" height="11" rx="3" fill="{fill}" stroke="#1c1b1a" stroke-opacity=".25"{extra}/></svg>'
    legend = ('<div class="sm mu" style="display:flex;gap:16px;align-items:center;margin:12px 0 4px">'
              + key(sq(WAT), "cache read") + key(sq(CON), "cache create") + key(sq(LWAT), "output") + key(sq(BUFF), "input")
              + key(sq("url(#h)"), "no capture") + key('<svg width="14" height="12" aria-hidden="true"><line x1="0" y1="10" x2="14" y2="10" stroke="#8a857c" stroke-width="1.5" stroke-dasharray="2 2"/></svg>', "no data — gap")
              + key(sq(MAG, ' fill-opacity=".12" style="stroke:#b0136c;stroke-opacity:.6"'), "selected day") + '</div>')
    toggle = ('<label class="sm" style="display:flex;align-items:center;gap:8px;color:#3d3a36"><span style="width:30px;height:18px;border-radius:9px;background:#ddd3c0;position:relative;box-shadow:inset 0 1px 2px rgba(70,50,20,.15)">'
              '<span style="position:absolute;left:2px;top:2px;width:14px;height:14px;border-radius:50%;background:#fffdf8;box-shadow:0 1px 2px rgba(0,0,0,.25)"></span></span>hide cache reads</label>')
    left = (f'<div style="flex:1;min-width:0"><div style="display:flex;justify-content:space-between;align-items:center"><div style="display:flex;align-items:baseline;gap:12px"><h2>Tokens per day</h2>'
            f'<span class="sm mu">click a day to filter to it, shift-click for a range</span></div>{toggle}</div>{legend}{chart}'
            '<div class="ins" style="margin-top:10px"><span><b>Errors are up 46% on the prior 28 days</b>, climbing from 12-03 — shell (63) and cli (46) carry most.</span><a class="l sm" href="#" style="margin-left:auto">show</a></div></div>')

    stats = [("INPUT", "3.1M", "+12%", 1), ("OUTPUT", "5.3M", "−4%", 0), ("CACHE CREATE", "29.8M", "+8%", 1),
             ("SESSIONS", "59", "+6%", 1), ("TOOL CALLS", "6.7k", "+9%", 1), ("ERRORS", "143", "+46%", 2), ("SUBAGENTS", "198", "+11%", 1)]
    rows = []
    for lab, val, dl, kind in stats:
        sp = spark(series(2.2 if kind == 2 else R.uniform(-.5, 1)), 72, 24, RED if kind == 2 else WAT, area=True, sw=1.4)
        cls = "dn" if dl.startswith("−") else "up"
        sub = '<div class="sm mu" style="font-size:11px;line-height:14px;margin-top:-1px">30% of tokens</div>' if lab == "SUBAGENTS" else ""
        line = (f'<div style="display:grid;grid-template-columns:104px 1fr 72px 40px;align-items:center;gap:8px;min-height:32px">'
                f'<div><span class="lb" style="font-size:10px">{lab}</span>{sub}</div><span class="m" style="font-size:15px;font-weight:500">{val}</span>{sp}<span class="m sm n {cls}">{dl}</span></div>')
        if kind == 2:
            line = (f'<div class="dash" style="border-radius:12px;margin:3px -9px;padding:2px 8px 7px;background:#fbfde9">{line}'
                    '<span class="pill sig">● UP 46% ON PRIOR 28 DAYS</span></div>')
        else:
            line = f'<div style="border-top:1px solid #e6dccb">{line}</div>' if rows and "dash" not in rows[-1] else line
        rows.append(line)
    right = (f'<div class="well" style="width:336px;flex:none;padding:16px 18px 10px">'
             '<div style="display:flex;justify-content:space-between"><span class="lb">Cache read · 28d</span></div>'
             '<div class="disp" style="margin:10px 0 8px">1.1B</div>'
             f'<div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:10px"><span class="m sm up">+3% <span class="mu">vs prior 28d</span></span>{spark(series(.4), 130, 28)}</div>'
             + "".join(rows) + '</div>')
    second = ('<div class="sm mu" style="margin-top:2px">tokens for <span class="m">513</span> of <span class="m">701</span> synced sessions — <span class="m">444</span> from OTel, <span class="m">69</span> from transcript usage · OTel capture from <span class="m">2026-11-14</span> · <span class="m">2538</span> of hindsight\'s own analysis sessions excluded</div>')
    body = [header("Where", "", second),
            f'<section class="panel" style="padding:18px 18px 18px 22px;display:flex;gap:20px">{left}{right}</section>']

    def runstrip(seed_calls, errs):
        o = ['<svg width="150" height="30" viewBox="0 0 150 30" aria-hidden="true">']
        for i in range(30):
            x = i * 5
            if i in (10, 17, 23):
                o.append(f'<rect x="{x}" y="19" width="3.4" height="1.5" fill="#8a857c" opacity=".6"/>'); continue
            h = R.uniform(4, 17) * seed_calls
            o.append(f'<rect x="{x}" y="{20-h:.1f}" width="3.4" height="{h:.1f}" rx=".8" fill="{WAT}"/>')
            if R.random() < errs:
                e = R.uniform(2, 8)
                o.append(f'<rect x="{x}" y="22" width="3.4" height="{e:.1f}" rx=".8" fill="{RED}"/>')
        return "".join(o) + '</svg>'
    lrows = [("mcp", "playwright · browser_click", 1.0, .45, "412", "19", "31"),
             ("cli", "gh", .95, .15, "380", "4", "44"),
             ("skill", "mattpocock-skills:grilling", .5, 0, "96", "0", "12")]
    trs = "".join(f'<tr><td><span class="tag" style="font-size:10.5px;margin-right:9px">{c}</span><span class="m" style="font-size:13px">{nm}</span></td>'
                  f'<td>{runstrip(a, b)}</td><td class="n m">{ca}</td><td class="n m">{er}</td><td class="n m">{se}</td></tr>'
                  for c, nm, a, b, ca, er, se in lrows)
    cats = "".join(f'<span class="pill neu" style="font-size:11.5px">{c}<span class="mu"> · {e} err</span></span>' for c, e in
                   (("mcp", 25), ("cli", 46), ("skill", 2), ("shell", 63), ("builtin", 7)))
    body.append('<section class="panel" style="padding:16px 18px 14px 22px;flex:1;min-height:0">'
                f'<div style="display:flex;align-items:center;gap:14px;margin-bottom:12px"><h2>Consumer league</h2><div style="display:flex;gap:6px">{cats}</div></div>'
                '<div class="well" style="padding:0 4px 4px"><table><colgroup><col style="width:31%"><col style="width:33%"><col><col><col></colgroup>'
                '<thead><tr><th class="lb">Consumer</th><th class="lb">Calls <span style="letter-spacing:.04em;text-transform:none">(30d spark, errors spark beneath)</span></th><th class="lb n">Calls</th><th class="lb n">Errors</th><th class="lb n">Sessions</th></tr></thead>'
                f'<tbody style="background:#fffdf8">{trs}</tbody></table></div></section>')
    write("r2a.html", "where", "\n".join(body))



# ---------------- WHAT ----------------
def what():
    start = dt.date(2026, 6, 28)
    pitch, cs, L, T = 21, 17, 30, 62
    ramp = ["#ece4d3", "#d8cbb0", "#b9a988", "#8a7a5e", "#4a4236"]
    s = [f'<svg width="{L+24*pitch+64}" height="{T+7*pitch+4}" role="img" aria-label="Sessions per day, 2026-06-28 to 2026-12-12">']
    s.append(f'<rect x="{L+20*pitch-4}" y="{T-4}" width="{4*pitch+4}" height="{7*pitch+6}" rx="8" fill="#b0136c" fill-opacity=".08" stroke="#b0136c" stroke-opacity=".5"/>')
    for i, lab in ((1, "Mon"), (3, "Wed"), (5, "Fri")):
        s.append(f'<text x="0" y="{T+i*pitch+12.5}" class="m" font-size="10" fill="#5d5a55">{lab}</text>')
    lastm = None
    for w in range(24):
        for d in range(7):
            day = start + dt.timedelta(w * 7 + d)
            if d == 0 and day.day <= 7:
                lastm = day.month
                s.append(f'<text x="{L+w*pitch}" y="{T-14}" class="m" font-size="10" fill="#5d5a55">{day.strftime("%b")}</text>')
            v = R.choices(range(5), weights=[3, 4, 3, 2, 1])[0]
            x, y = L + w * pitch, T + d * pitch
            if day in (dt.date(2026, 12, 11), dt.date(2026, 12, 12)):
                s.append(f'<rect x="{x}" y="{y}" width="{cs}" height="{cs}" rx="4" fill="{ramp[3]}"/><rect x="{x}" y="{y}" width="{cs}" height="{cs}" rx="4" fill="url(#hl)" stroke="#1c1b1a" stroke-dasharray="2.5 2"/>')
                s[-1] = s[-1].replace('fill="url(#hl)"', 'fill="url(#h)" fill-opacity=".55"')
            else:
                s.append(f'<rect x="{x}" y="{y}" width="{cs}" height="{cs}" rx="4" fill="{ramp[v]}"/>')
    cx = L + 23 * pitch + cs / 2
    s.append(f'<line x1="{L+24*pitch-2}" y1="{T+6*pitch+cs/2}" x2="{L+24*pitch+10}" y2="{T+6*pitch+cs/2}" stroke="#1c1b1a" stroke-dasharray="2 2"/>'
             f'<g transform="translate({L+24*pitch+10},{T+6*pitch-1})"><rect width="44" height="20" rx="10" fill="#1c1b1a"/><text x="22" y="14" text-anchor="middle" class="m" font-size="10.5" fill="#fffdf8">now</text></g>')
    gx = L + 23 * pitch - 2
    s.append(f'<path d="M{gx},{T-36} V{T+5*pitch+cs/2} H{cx}" fill="none" stroke="#1c1b1a"/><circle cx="{cx}" cy="{T+5*pitch+cs/2}" r="3" fill="#d6f04c" stroke="#1c1b1a"/>')
    s.append(f'<g transform="translate({gx-200},{T-60})"><rect width="210" height="24" rx="12" fill="#d6f04c" stroke="#b9d22e"/><text x="105" y="16" text-anchor="middle" class="m" font-size="11" font-weight="500" fill="#1c1b1a">12-11 · 5 awaiting analysis</text></g>')
    s.append('</svg>')
    sq = lambda f: f'<span style="width:12px;height:12px;border-radius:3px;background:{f};display:inline-block"></span>'
    key = ('<div class="sm mu" style="display:flex;gap:18px;align-items:center;margin:10px 0 0 30px"><span style="display:inline-flex;gap:3px;align-items:center">less ' + "".join(sq(c) for c in ramp) + ' more</span>'
           '<span style="display:inline-flex;gap:6px;align-items:center"><span style="width:12px;height:12px;border-radius:3px;background:rgba(176,19,108,.1);box-shadow:inset 0 0 0 1px rgba(176,19,108,.5)"></span>in window (28d)</span>'
           '<span style="display:inline-flex;gap:6px;align-items:center"><span class="hatch" style="width:12px;height:12px;border-radius:3px;outline:1px dashed #1c1b1a;outline-offset:-1px"></span>synced, not yet analyzed</span></div>')
    left = ('<div style="flex:1;min-width:0"><div style="display:flex;align-items:baseline;gap:12px;margin-bottom:6px"><h2>Sessions per day</h2><span class="sm mu">click a day to filter to it</span></div>'
            + "".join(s) + key +
            '<div class="ins" style="margin-top:14px"><span><b>5 sessions synced, not yet analyzed</b> — the newest two are orchard\'s (12-11, 12-12).</span><a class="l sm" href="#" style="margin-left:auto">show</a></div></div>')
    rows = []
    for lab, val, dl in (("ACTIONS", "227", "+5%"), ("DECISIONS", "141", "+4%"), ("ADRS", "10", "+2")):
        rows.append(f'<div style="display:grid;grid-template-columns:96px 1fr 110px 44px;align-items:center;gap:8px;height:44px;border-top:1px solid #e6dccb">'
                    f'<span class="lb" style="font-size:10px">{lab}</span><span class="m" style="font-size:17px;font-weight:500">{val}</span>{spark(series(R.uniform(0, 1)), 110, 26)}<span class="m sm n up">{dl}</span></div>')
    right = ('<div class="well" style="width:372px;flex:none;padding:16px 18px 8px">'
             '<span class="lb">Sessions · 28d</span>'
             '<div style="display:flex;align-items:flex-end;justify-content:space-between;margin:10px 0 12px"><div class="disp">56</div>'
             f'<div style="text-align:right"><div style="margin-bottom:6px">{spark(series(.8), 150, 40)}</div><span class="m sm up">+6% <span class="mu">vs prior 28d</span></span></div></div>'
             '<div class="dash" style="border-radius:12px;padding:7px 10px;background:#fbfde9;display:flex;align-items:center;gap:10px;margin-bottom:10px"><span class="pill sig">◐ 5 awaiting analysis</span><span class="sm" style="color:#3d4a12">synced, waiting on a run</span></div>'
             + "".join(rows) + '</div>')
    body = [header("What"), f'<section class="panel" style="padding:18px 18px 18px 22px;display:flex;gap:24px">{left}{right}</section>']
    pend = '<span class="pill sig" style="height:20px;font-size:10.5px">◐ pending</span>'
    b = lambda t: f'<span class="pill neu" style="height:20px;font-size:10.5px">{t}</span>'
    day = lambda d: f'<tr><td colspan="4" style="height:30px;background:#f4eee2;border-top:0"><span class="m" style="font-size:12px;font-weight:500">{d}</span></td></tr>'
    def row(p, badges, entry, right="", dim=False):
        st = ' style="opacity:.62"' if dim else ""
        ent = f'<span{" style=\"text-decoration:line-through;text-decoration-thickness:1px\"" if dim else ""}>{entry}</span>'
        rt = f'<span class="m sm mu">{right}</span>'
        return f'<tr{st}><td><span class="tag">{p}</span></td><td><span style="display:inline-flex;gap:6px">{badges}</span></td><td style="white-space:normal;line-height:18px;padding-top:9px;padding-bottom:9px">{ent}</td><td class="n">{rt}</td></tr>'
    skip = '<span class="pill hatch" style="height:20px;font-size:10.5px;color:#3d3a36;box-shadow:inset 0 0 0 1px #d3c4a6">▢ SKIP</span>'
    trs = (day("2026-12-12") + row("orchard", pend + b("started 2026-12-11 · day 2") + b("9 subagents"), "synced, not yet analyzed — run an analysis")
           + day("2026-12-11") + row("orchard", pend + b("9 subagents"), "synced, not yet analyzed — run an analysis")
           + row("field-notes", b("started 2026-11-29 · day 13"), "Refactored process into discovery-evolution split with triage; created public diagram", "5 actions · 4 decisions")
           + day("2026-12-10") + row("hindsight", b("ADR"), "Recorded the requirements sheets for the three dashboard views", "3 actions · 2 decisions")
           + row("kiln", "", "Fixed the export button's focus ring", "1 action") + row("atlas", skip, "trivial: one-line question", dim=True))
    body.append('<section class="panel" style="padding:12px 14px 14px;flex:1;min-height:0;overflow:hidden">'
                '<div class="well" style="padding:0 4px 4px;overflow:hidden"><table><colgroup><col style="width:136px"><col style="width:394px"><col><col style="width:192px"></colgroup>'
                '<thead><tr><th class="lb">Project</th><th class="lb">Session</th><th class="lb">Entry</th><th></th></tr></thead>'
                f'<tbody style="background:#fffdf8">{trs}</tbody></table></div></section>')
    write("r2a-what.html", "what", "\n".join(body))



# ---------------- HOW ----------------
def how():
    stages = [("Ideate", "1 event · 2026-11-13", "brainstorm"), ("Plan", "149 events · 2026-09-08 → 2026-11-24", "wayfinder, grilling, domain-modeling, research, prototype"),
              ("Design", "5 events", "impeccable, design-taste-frontend"), ("Build", "148 events", "tdd, diagnosing-bugs, code-review"),
              ("Review", "71 events", "independent-review, release-gate"), ("Release", None, "ship, release-notes"), ("Learn", None, "retro")]
    route = []
    for i, (nm, ev, cmd) in enumerate(stages):
        hue = STAGE[i]; last = i == len(stages) - 1
        nxt_dash = i >= 4
        line = '' if last else f'<span style="position:absolute;left:7px;top:22px;bottom:-6px;border-left:2px {"dashed" if nxt_dash else "solid"} {"#c9bda6" if nxt_dash else "#d9cfbd"}"></span>'
        if ev:
            node = f'<span style="position:absolute;left:0;top:4px;width:16px;height:16px;border-radius:50%;background:#fffdf8;box-shadow:inset 0 0 0 4px {hue}"></span>'
            meta = f'<span class="m sm mu" style="font-size:10.5px;white-space:nowrap">{ev}</span>'
            name = f'<b style="font-weight:600">{nm}</b>'
        else:
            node = f'<span class="hatch" style="position:absolute;left:0;top:4px;width:16px;height:16px;border-radius:50%;outline:1.5px dashed {hue};outline-offset:-1.5px"></span>'
            meta = '<span class="pill hatch" style="height:18px;font-size:10px;color:#3d3a36;box-shadow:inset 0 0 0 1px #d3c4a6">○ nothing observed</span>'
            name = f'<b style="font-weight:600;color:#5d5a55">{nm}</b>'
        route.append(f'<div style="position:relative;padding:0 0 0 28px;padding-bottom:{0 if last else 14}px">{line}{node}'
                     f'<div style="display:flex;align-items:center;gap:8px">{name}{meta}</div>'
                     f'<div class="m mu" style="font-size:11px;line-height:16px;margin-top:3px">commands: {cmd}</div></div>')
    leftcol = ('<div style="width:352px;flex:none;display:flex;flex-direction:column;gap:12px">'
               '<section class="panel" style="padding:18px 18px 14px 20px"><div style="display:flex;justify-content:space-between;align-items:baseline;margin-bottom:16px"><span class="lb" style="color:#1c1b1a">Stated process</span><span class="m sm mu">process: house master</span></div>'
               + "".join(route) + '</section>'
               '<section class="panel" style="padding:16px 18px 16px 20px"><span class="lb" style="color:#1c1b1a">Off-script</span>'
               '<div style="margin:10px 0 8px;display:flex;align-items:center;gap:8px"><span style="width:10px;height:10px;border-radius:50%;box-shadow:inset 0 0 0 3px #b8743a"></span>Build → Plan <span class="mu">without Review</span></div>'
               '<div style="display:flex;gap:6px">' + "".join(f'<span class="pill neu">{d}</span>' for d in ("2026-12-02", "2026-12-07", "2026-12-11")) + '</div></section></div>')
    stamp = lambda w: f'<span class="m" style="display:inline-block;font-size:9.5px;font-weight:500;letter-spacing:.14em;border:1.5px solid #3d3a36;border-radius:4px;padding:0 5px;line-height:15px;color:#3d3a36;transform:rotate(-2deg);background:#fffdf8">{w}</span>'
    li = lambda t: f'<li style="margin:0 0 10px">{t}</li>'
    standing = ''.join(li(t) for t in ("One ingest-only listener via plugin capture on Stop <span class=\"m mu sm\">(ADR-0001, ADR-0033, Nov 16)</span>",
                                        "Raw records keyed by position, compacted per session <span class=\"m mu sm\">(ADR-0031, ADR-0034, Nov 15)</span>",
                                        "UI opens to React, Tailwind and shadcn/ui <span class=\"m mu sm\">(ADR-0044, Dec 13)</span>"))
    x = lambda t: f'<s style="text-decoration-thickness:1.5px;color:#6d6a64">{t}</s>'
    sup = (f'<div style="margin-bottom:12px">{stamp("SUPERSEDED")}<div style="margin-top:5px">{x("Hook self-instrumentation (Aug 29)")} → capture runs on Stop <span class="m mu sm">(Nov 15)</span></div></div>'
           f'<div>{stamp("DROPPED")}<div style="margin-top:5px">{x("The so-what view (ADR-0021–0025)")} → dropped after the dry run <span class="m mu sm">(ADR-0026)</span></div></div>')
    col = lambda lab, inner, extra="", fl=1: f'<div style="flex:{fl};min-width:0;padding:14px 16px;border-radius:14px;{extra}"><div class="lb" style="margin-bottom:10px">{lab}</div>{inner}</div>'
    cols = ('<div style="display:flex;gap:10px;font-size:13px;line-height:18px">'
            + col("○ Standing", f'<ul style="margin:0;padding-left:16px">{standing}</ul>', "background:#f4eee2;box-shadow:inset 0 1px 2px rgba(70,50,20,.07)", 1.3)
            + col("▢ Superseded", sup, "background:repeating-linear-gradient(135deg,#f6f1e7 0 5px,#efe5d2 5px 6.5px);box-shadow:inset 0 0 0 1px #e6dac3")
            + col("● Now", '<span class="pill" style="background:#b0136c;color:#fff;margin-bottom:8px">● now</span><div style="font-size:15px;line-height:21px;font-weight:500">Design, since Dec 13: choosing the dashboard\'s styling direction</div>', "background:#fff;box-shadow:inset 0 0 0 1.5px #b0136c", .8)
            + '</div>')
    counts = [("Ideate", 0), ("Plan", 5), ("Design", 1), ("Build", 6), ("Review", 3), ("Release", 0), ("Learn", 0)]
    bars = []
    for i, (nm, c) in enumerate(counts):
        h = c / 6 * 44
        bar = (f'<span style="display:block;height:{h:.0f}px;border-radius:4px 4px 2px 2px;background:#3d3a36"></span>' if c else
               '<span class="hatch" style="display:block;height:6px;border-radius:2px"></span>')
        bars.append(f'<div style="width:46px;flex:none"><div style="height:46px;display:flex;flex-direction:column;justify-content:flex-end">{bar}</div>'
                    f'<div style="height:3px;background:{STAGE[i]};border-radius:2px;margin:5px 0 5px"></div><div class="m" style="font-size:10.5px;line-height:15px">{nm}<br><span class="mu">×{c}</span></div></div>')
    bars.append('<div style="width:70px;flex:none;white-space:nowrap"><div style="height:46px;display:flex;flex-direction:column;justify-content:flex-end"><span class="dash" style="display:block;height:22px;border-radius:4px 4px 2px 2px;background:#d6f04c"></span></div>'
                '<div style="height:3px;margin:5px 0 5px"></div><div class="m" style="font-size:11px;line-height:15px;font-weight:500">off-script<br>×3</div></div>')
    footer = ('<div style="display:flex;gap:26px;align-items:flex-end;margin-top:16px;padding:16px 4px 0 6px;border-top:1px solid #ece4d4">'
              '<div style="flex:none;width:232px"><div class="disp" style="font-size:96px">17</div><div class="m sm" style="margin-top:8px">runs · <span class="mu">Plan since 2026-11-24</span><br><span class="mu">· 94 sessions</span></div></div>'
              '<div style="flex:1;min-width:0"><div style="display:flex;justify-content:flex-end;margin-bottom:8px"><span class="pill sig">● off-script ×3 in last 5 runs — repeats</span></div>'
              '<div style="display:flex;gap:4px;align-items:flex-end;justify-content:flex-end">' + "".join(bars) + '</div></div></div>'
              '<div class="m mu" style="font-size:11px;margin:10px 0 0 6px">narrative written 2026-12-12 by claude-haiku</div>')
    status = (f'<section class="panel" style="padding:18px 20px 14px">'
              f'<div style="display:flex;align-items:baseline;gap:12px;margin-bottom:12px"><h2>Status</h2></div>{cols}{footer}</section>')
    run = lambda hue, nm, now, meta, bullets, used: (
        f'<div class="well" style="padding:14px 18px;margin-bottom:10px"><div style="display:flex;align-items:center;gap:10px">'
        f'<span style="width:12px;height:12px;border-radius:50%;box-shadow:inset 0 0 0 3.5px {hue}"></span><b style="font-weight:600;font-size:15px">{nm}</b>{now}<span class="m sm mu">{meta}</span></div>'
        f'<ul style="margin:8px 0 0;padding-left:40px;line-height:21px">{"".join(f"<li>{b}</li>" for b in bullets)}</ul>{used}</div>')
    runs = (run(STAGE[2], "Design", '<span class="pill" style="background:#b0136c;color:#fff;height:20px">● now</span>', "2026-12-13 · 2 sessions · 9 events",
                ["Recorded requirements sheets for the three views", "Opened the UI stack to React (ADR-0044)"],
                '<div style="margin:8px 0 0 22px;display:flex;gap:6px;align-items:center"><span class="lb" style="letter-spacing:.08em">used</span><span class="tag">mattpocock-skills:wayfinder</span><span class="tag">impeccable</span></div>')
            + run(STAGE[1], "Plan", "", "2026-11-24 · 5 sessions · 22 events",
                  ["Settled the view-use record and its glossary entry", "Split the dashboard into what · where · how"], ""))
    phase = f'<section class="panel" style="padding:18px 20px;flex:1;min-height:0;overflow:hidden"><div class="lb" style="color:#1c1b1a;margin-bottom:12px">Phase runs · newest first</div>{runs}</section>'
    body = [header("How"), f'<div style="display:flex;gap:12px;flex:1;min-height:0">{leftcol}<div style="flex:1;min-width:0;display:flex;flex-direction:column;gap:12px">{status}{phase}</div></div>']
    write("r2a-how.html", "how", "\n".join(body))

where(); what(); how()
