#!/usr/bin/env python3
"""Generates the three round-2 layout-B sketches. Throwaway."""
import random, datetime as dt

OUT = ".impeccable/mocks/decision/"
R = random.Random(128)

HEAD = """<!DOCTYPE html>
<!-- Survey map, round 2, layout B (top bar). Light -> dark per role: ground gradient #f8f4eb..#eee6d6 -> #0e1820..#0b141b; panel #fffdf9 -> #15222c; well #f4eee2 -> #101b23; ink #1d1c1a -> #ebe6db; ink2 #57534b -> #b9b2a5; ink3 #736e65 -> #8f897e; line #e6dfd0 -> #263540; current/interaction magenta #b0136c (tint #fbe7f1) -> #e0569f (tint #3a1a2c); water #1f7fc4 / #8cc0e6 -> #5aa9e6 / #2f5d80; contour+hatch #b8743a -> #d49a62; buff #e4d5b7 -> #4a3f2c; needs-you signal lime #d4e22b (ink #3f4500) -> #c6d63a (ink #1a1d00); danger #c8232a -> #f05a5e -->
<html lang="en"><head><meta charset="utf-8"><title>hindsight · %s</title>
<link href="https://fonts.googleapis.com/css2?family=JetBrains+Mono:wght@400;500&family=Schibsted+Grotesk:wght@400;500;600&display=swap" rel="stylesheet">
<style>
:root{--ink:#1d1c1a;--ink2:#57534b;--ink3:#736e65;--line:#e6dfd0;--panel:#fffdf9;--well:#f4eee2;--mag:#b0136c;--magt:#fbe7f1;--water:#1f7fc4;--waterl:#8cc0e6;--contour:#b8743a;--buff:#e4d5b7;--sig:#d4e22b;--sigink:#3f4500;--danger:#c8232a}
*{box-sizing:border-box}html,body{width:1440px;height:900px;overflow:hidden;margin:0}
body{position:relative;background:linear-gradient(180deg,#f8f4eb 0%%,#eee6d6 100%%);color:var(--ink);font:400 13.5px/20px "Schibsted Grotesk",system-ui,sans-serif;-webkit-font-smoothing:antialiased}
::selection{background:var(--magt)}
button{font:inherit;color:inherit;background:none;border:0;padding:0;cursor:pointer}
button:focus-visible,a:focus-visible{outline:2px solid var(--mag);outline-offset:2px}
.m{font-family:"JetBrains Mono",ui-monospace,monospace;font-variant-numeric:tabular-nums}
.lab{font:500 10.5px/14px "JetBrains Mono",ui-monospace,monospace;letter-spacing:.12em;text-transform:uppercase;color:var(--ink3)}
.mu{color:var(--ink2)}.q{color:var(--ink3)}
a.l{color:var(--mag);text-decoration:underline;text-underline-offset:3px;text-decoration-thickness:1px}
.panel{position:absolute;left:12px;right:12px;background:var(--panel);border-radius:24px;box-shadow:0 1px 2px rgba(60,44,18,.06),0 12px 32px -10px rgba(60,44,18,.16)}
.well{background:var(--well);border-radius:14px;box-shadow:inset 0 1px 2px rgba(60,44,18,.08),inset 0 0 0 1px rgba(60,44,18,.03)}
.top{position:absolute;top:12px;left:12px;right:12px;height:56px;border-radius:20px;background:var(--panel);box-shadow:0 1px 2px rgba(60,44,18,.06),0 12px 32px -10px rgba(60,44,18,.16);display:flex;align-items:center;gap:20px;padding:0 12px 0 20px}
.brand{display:flex;align-items:center;gap:9px;font-weight:600;font-size:17px;letter-spacing:-.01em;margin-right:6px}
.seg{display:inline-flex;align-items:center;background:#efe8da;border-radius:999px;padding:3px;box-shadow:inset 0 1px 2px rgba(60,44,18,.09)}
.seg button{height:30px;padding:0 14px;border-radius:999px;color:var(--ink2);font-weight:500}
.seg button[aria-pressed=true],.seg button[aria-current]{background:#fff;color:var(--mag);font-weight:600;box-shadow:0 1px 1px rgba(40,30,10,.08),0 3px 8px -3px rgba(40,30,10,.22)}
.seg.sm button{height:26px;padding:0 11px;font-size:12.5px}
.grp{display:flex;align-items:center;gap:8px}
.kbd{display:inline-block;font:500 10.5px/16px "JetBrains Mono",monospace;padding:0 5px;border:1px solid var(--line);border-bottom-width:2px;border-radius:5px;background:#fff;color:var(--ink2)}
.find{display:flex;align-items:center;gap:8px;height:36px;width:236px;padding:0 8px 0 12px;border-radius:12px;background:var(--well);box-shadow:inset 0 0 0 1px var(--line);color:var(--ink3)}
.find .kbd{margin-left:auto}
h1{margin:0;font-weight:500;font-size:42px;line-height:46px;letter-spacing:-.025em}
h2{margin:0;font-weight:600;font-size:15px;line-height:20px;letter-spacing:-.005em}
.hrow{display:flex;align-items:baseline;gap:18px}
.chip{display:inline-flex;align-items:center;gap:7px;height:28px;padding:0 12px 0 10px;border-radius:999px;border:1px solid var(--line);background:var(--panel);color:var(--ink2);font-weight:500;font-size:13px}
.chip i{width:9px;height:9px;border-radius:2px;border:1.5px solid #b3ab9b}
.chip[aria-pressed=true]{border-color:var(--mag);background:var(--magt);color:#7d0c4c}
.chip[aria-pressed=true] i{background:var(--mag);border-color:var(--mag)}
.strip{display:flex;align-items:center;gap:6px}
.note{font-size:12.5px;line-height:17px;color:var(--ink2);white-space:nowrap}
.pill{display:inline-flex;align-items:center;gap:5px;height:20px;padding:0 8px;border-radius:999px;font:500 11px/20px "JetBrains Mono",monospace;white-space:nowrap;border:1px solid var(--line);color:var(--ink2);background:var(--panel)}
.sig{background:var(--sig);border-color:var(--sig);color:var(--sigink);font-weight:500}
.now{background:var(--mag);border-color:var(--mag);color:#fff}
.caut{border:1.5px dashed #6f7800}
.hatch{background-image:repeating-linear-gradient(135deg,rgba(184,116,58,.24) 0 1px,transparent 1px 6px)}
.cs{display:flex;align-items:center;gap:12px;padding:9px 10px 9px 14px;border-radius:14px;border:1.5px dashed #6f7800;background:#fbfce9}
.cs p{margin:0;flex:1;font-size:13.5px}
table{border-collapse:collapse;width:100%%;table-layout:fixed}
th{text-align:left;font-weight:500}
.n{text-align:right}
</style></head><body>
<svg width="0" height="0" style="position:absolute" aria-hidden="true"><defs><pattern id="hx" width="6" height="6" patternUnits="userSpaceOnUse" patternTransform="rotate(45)"><line x1="0" y1="0" x2="0" y2="6" stroke="#b8743a" stroke-width="1.2" stroke-opacity=".55"/></pattern></defs></svg>
"""

MARK = '<svg width="22" height="22" viewBox="0 0 22 22" aria-hidden="true"><circle cx="11" cy="11" r="9.5" fill="none" stroke="#b0136c" stroke-width="1.6"/><path d="M5 13.5c2.5-3 5-3.6 7.5-2s4 1.2 5-1" fill="none" stroke="#1f7fc4" stroke-width="1.6" stroke-linecap="round"/><path d="M6.5 8.5c2-1.6 4-1.8 6-.6" fill="none" stroke="#b8743a" stroke-width="1.6" stroke-linecap="round"/></svg>'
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


def spark(vals, w=84, h=24, color="#1f7fc4", fill="#8cc0e6"):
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
        out.append(f'<polygon points="{s[0][0]},{h} {line} {s[-1][0]},{h}" fill="{fill}" fill-opacity=".45"/><polyline points="{line}" fill="none" stroke="{color}" stroke-width="1.5" stroke-linejoin="round"/>')
    return f'<svg width="{w}" height="{h}" viewBox="0 0 {w} {h}" aria-hidden="true">{"".join(out)}</svg>'


def walk(n=28, trend=0.0, gap=None):
    v, out = 50.0, []
    for i in range(n):
        v += R.uniform(-7, 7) + trend
        out.append(v)
    out[gap if gap is not None else R.randint(6, 20)] = None
    return out


def runstrip(n=30, errs=False):
    """Tiny per-day bar strip: calls (water) with errors beneath (danger); missing days left blank."""
    bw, gapx, s = 3, 1, []
    for i in range(n):
        if i in (10, 17, 23):
            continue
        x = i * (bw + gapx)
        h = R.randint(4, 14)
        s.append(f'<rect x="{x}" y="{15 - h}" width="{bw}" height="{h}" fill="#1f7fc4"/>')
        if errs and R.random() < .35:
            eh = R.randint(2, 5)
            s.append(f'<rect x="{x}" y="18" width="{bw}" height="{eh}" fill="#c8232a"/>')
    return f'<svg width="{n * (bw + gapx)}" height="24" aria-hidden="true">{"".join(s)}</svg>'


def write(name, body):
    html = body
    with open(OUT + name, "w") as f:
        f.write(html)
    print(name, html.count("\n") + 1, "lines")


ALLP = ["atlas", "hindsight", "field-notes", "kiln", "orchard", "lantern", "quarry", "tidewater"]
NOTE1 = '28 projects have no chip (scratch dirs, probes, low volume) — their data is still counted; chips filter, never switch. · 5 hidden — workspace folder gone (ADR-0009): <a class="l" href="#">show hidden (5)</a>'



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
    # grid with grid-reference labels (survey style), weekly eastings heavier
    for v in range(0, 81, 10):
        yy = round(y(v), 1)
        s.append(f'<line x1="{L}" x2="{L + pw}" y1="{yy}" y2="{yy}" stroke="#1f7fc4" stroke-opacity="{.28 if v % 20 == 0 else .1}" stroke-width="1"/>')
        if v % 20 == 0:
            s.append(f'<text x="{L - 8}" y="{yy + 3.5}" text-anchor="end" class="ax">{v}M</text>' if v else f'<text x="{L - 8}" y="{yy + 3.5}" text-anchor="end" class="ax">0</text>')
    for i in range(31):
        xx = round(L + i * cw, 1)
        wk = (i % 7 == 3)
        s.append(f'<line x1="{xx}" x2="{xx}" y1="{T}" y2="{T + ph}" stroke="#1f7fc4" stroke-opacity="{.22 if wk else .06}"/>')
    # selection column 12-03 (idx 20)
    sx = L + 20 * cw
    s.append(f'<rect x="{sx + 1}" y="{T}" width="{cw - 2}" height="{ph}" rx="6" fill="#fbe7f1" stroke="#b0136c" stroke-width="1.2"/>')
    # pre-coverage band
    s.append(f'<rect x="{L + 1}" y="{T}" width="{cw - 2}" height="{ph}" rx="4" fill="url(#hx)" stroke="#b8743a" stroke-opacity=".45" stroke-dasharray="3 3"/>')
    tops = {}
    for i, d in enumerate(days):
        x = L + i * cw + (cw - bw) / 2
        if i == 0:
            continue
        if i in (10, 17, 23):
            s.append(f'<line x1="{x}" x2="{x + bw}" y1="{T + ph - 1.5}" y2="{T + ph - 1.5}" stroke="#57534b" stroke-width="1.5" stroke-dasharray="2 3"/>')
            continue
        cr = R.uniform(22, 48) + (14 if i >= 20 else 0)
        if i == 20: cr = 63
        cc, out, inp = R.uniform(.7, 1.8), R.uniform(.12, .3), R.uniform(.06, .16)
        base = T + ph
        for v, col in ((cr, "#1f7fc4"), (cc, "#b8743a"), (out, "#8cc0e6"), (inp, "#c9b58c")):
            hgt = max(v / ymax * ph, 1.2)
            base -= hgt
            s.append(f'<rect x="{x:.1f}" y="{base:.1f}" width="{bw}" height="{hgt:.1f}" fill="{col}"/>')
        s.append(f'<rect x="{x:.1f}" y="{base:.1f}" width="{bw}" height="{T + ph - base:.1f}" rx="2.5" fill="none"/>')
        tops[i] = base
    for i, d in enumerate(days):
        if i % 3 == 0 or i == 20 or i == 29:
            if i in (18, 21, 27, 28): continue
            cls = "ax sel" if i == 20 else "ax"
            s.append(f'<text x="{L + i * cw + cw / 2:.1f}" y="{H - 6}" text-anchor="middle" class="{cls}">{d:%m-%d}</text>')
    # now marker 12-12
    nx = L + 29 * cw + cw / 2
    s.append(f'<line x1="{nx:.1f}" x2="{nx:.1f}" y1="{T - 10}" y2="{tops[29] - 3:.1f}" stroke="#1d1c1a" stroke-width="1"/>')
    s.append(f'<rect x="{nx - 40:.1f}" y="{T - 30}" width="46" height="20" rx="10" fill="#1d1c1a"/><text x="{nx - 17:.1f}" y="{T - 16}" text-anchor="middle" class="pt" fill="#fff">now</text>')
    # flag onset 12-03: marker + callout pill
    fx = sx + cw / 2
    s.append(f'<line x1="{fx:.1f}" x2="{fx:.1f}" y1="{T - 10}" y2="{tops[20] - 4:.1f}" stroke="#3f4500" stroke-width="1.2" stroke-dasharray="2 2"/>')
    s.append(f'<rect x="{fx - 5:.1f}" y="{tops[20] - 9:.1f}" width="10" height="10" transform="rotate(45 {fx:.1f} {tops[20] - 4:.1f})" fill="#d4e22b" stroke="#3f4500" stroke-width="1.2"/>')
    s.append(f'<rect x="{fx - 196:.1f}" y="{T - 30}" width="196" height="20" rx="10" fill="#d4e22b"/><text x="{fx - 98:.1f}" y="{T - 16}" text-anchor="middle" class="pt" fill="#3f4500">12-03 · errors 2.4× prior</text>')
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
<div class="kr"><span class="lab" style="color:var(--ink)">{lab}</span><span class="m kv">{val}</span><span class="m kd" style="color:var(--ink)">{d}</span>{spark(walk(trend=1.6), color="#1d1c1a", fill="#d4e22b")}</div>
<span class="pill sig" style="margin-top:5px;height:19px;font-size:10.5px;letter-spacing:.06em">● UP 46% ON PRIOR 28 DAYS</span></div>''')
        else:
            sub = f'<div class="q" style="font-size:11.5px;line-height:12px;margin:-6px 0 4px">{x}</div>' if x else ""
            rows.append(f'<div class="kr"><span class="lab">{lab}</span><span class="m kv">{val}</span><span class="m kd">{d}</span>{spark(walk())}</div>{sub}')
    league = [("mcp", "playwright · browser_click", 412, 19, 31), ("cli", "gh", 380, 4, 44), ("skill", "mattpocock-skills:grilling", 96, 0, 12)]
    lrows = "".join(f'<tr><td><span class="pill" style="height:19px;font-size:10.5px">{c}</span> <span class="m" style="font-size:13px;margin-left:4px">{n}</span></td><td>{runstrip(errs=e > 0)}</td><td class="n m">{a}</td><td class="n m">{e}</td><td class="n m">{ss}</td></tr>' for c, n, a, e, ss in league)
    cats = "".join(f'<span class="pill">{c} <span style="color:var(--ink)">{n}</span> err</span>' for c, n in (("mcp", 25), ("cli", 46), ("skill", 2), ("shell", 63), ("builtin", 7)))
    legend = " ".join([key(sq("#c9b58c"), "input"), key(sq("#8cc0e6"), "output"), key(sq("#b8743a"), "cache create"), key(sq("#1f7fc4"), "cache read"),
                       key(sq("url(#none)", "background-image:repeating-linear-gradient(135deg,rgba(184,116,58,.6) 0 1px,transparent 1px 4px);box-shadow:inset 0 0 0 1px rgba(184,116,58,.5)"), "no capture before 2026-11-14"),
                       key('<i style="display:inline-block;width:12px;border-top:1.5px dashed #57534b"></i>', "gap"),
                       key(sq("#fbe7f1", "box-shadow:inset 0 0 0 1.2px #b0136c"), "selected")])
    body = HEAD % "where" + topbar("where") + f'''<style>
.ax{{font:400 10px "JetBrains Mono",monospace;fill:#1f6aa3;letter-spacing:.04em}}.ax.sel{{fill:#b0136c;font-weight:500}}
.pt{{font:500 11px "JetBrains Mono",monospace}}
.kr{{display:grid;grid-template-columns:1fr 62px 50px 84px;align-items:center;gap:10px;height:31px}}
.kv{{font-size:15px;font-weight:500;text-align:right}}.kd{{font-size:12px;color:var(--ink2);text-align:right}}
.lg{{display:flex;gap:14px;font-size:12px;color:var(--ink2);flex-wrap:wrap}}
td,th{{height:36px;padding:0 12px;border-top:1px solid var(--line)}}th{{height:30px;border-top:0}}
</style>
<main>
<section class="panel" style="top:80px;padding:22px 24px 20px">
{header("Where", '<label style="margin-left:auto;display:flex;align-items:center;gap:8px;font-size:13px;color:var(--ink2)"><input type="checkbox" style="accent-color:#b0136c;width:15px;height:15px;margin:0"> hide cache reads</label>')}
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
<div class="cs" style="margin-top:6px"><span class="pill sig">● needs you</span><p>Errors climb from <span class="m">12-03</span> and end the window <span class="m">46%</span> above the prior 28 days, mostly shell and cli calls.</p><a class="l" href="#" style="font-size:13px">show errors</a></div>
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
    write("r2b.html", body)


where()


# ---------------------------------------------------------------- WHAT
def heatmap():
    end = dt.date(2026, 12, 13)  # Sunday closing the last week; 12-13 is after the sync
    start = end - dt.timedelta(weeks=24) + dt.timedelta(1)
    c, g, L, T = 19, 3, 34, 18
    ramp = ["#ebe3d3", "#d3c7ae", "#a89c85", "#72695c", "#38332d"]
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
                s.append(f'<rect x="{x}" y="{y}" width="{c}" height="{c}" rx="4" fill="url(#hx)" stroke="#b8743a" stroke-opacity=".5" stroke-dasharray="2 2"/>')
                continue
            lv = R.choices(range(5), (30, 25, 20, 15, 10))[0]
            s.append(f'<rect x="{x}" y="{y}" width="{c}" height="{c}" rx="4" fill="{ramp[lv]}"/>')
    for w, m in months.items():
        s.append(f'<text x="{L + w * (c + g)}" y="10" class="ax">{m}</text>')
    fx = L + 20 * (c + g) - 4
    s.append(f'<rect x="{fx}" y="{T - 4}" width="{4 * (c + g) + 4}" height="{7 * (c + g) + 4}" rx="8" fill="none" stroke="#b0136c" stroke-width="1.5"/>')
    s.append(f'<text x="{fx + 2}" y="{T + 7 * (c + g) + 16}" class="ax sel">in window · 28d</text>')
    # now marker on 12-12 (Sat of last column) + flag callout
    nx, ny = L + 23 * (c + g), T + 5 * (c + g)
    s.append(f'<rect x="{nx - 2.5}" y="{ny - 2.5}" width="{c + 5}" height="{c + 5}" rx="6" fill="none" stroke="#1d1c1a" stroke-width="1.6"/>')
    px = nx + c + 22
    s.append(f'<path d="M{nx + c + 3} {ny + c / 2} H{px}" stroke="#3f4500" stroke-width="1.2" stroke-dasharray="2 2"/>')
    s.append(f'<rect x="{px}" y="{ny + c / 2 - 10}" width="204" height="20" rx="10" fill="#d4e22b"/><text x="{px + 102}" y="{ny + c / 2 + 4}" text-anchor="middle" class="pt" fill="#3f4500">◐ 12-12 · 5 awaiting analysis</text>')
    s.append(f'<rect x="{px}" y="{ny - 24}" width="40" height="18" rx="9" fill="#1d1c1a"/><text x="{px + 20}" y="{ny - 11}" text-anchor="middle" class="pt" fill="#fff">now</text>')
    W = px + 210
    return f'<svg width="{W}" height="{T + 7 * (c + g) + 22}" role="img" aria-label="Sessions per day, July to December">{"".join(s)}</svg>'


def what():
    def tag(t, cls=""):
        return f'<span class="pill {cls}">{t}</span>'
    pend = tag("◐ pending", "sig")
    rows = [
        ("2026-12-12", [("orchard", pend + tag("started 2026-12-11 · day 2") + tag("9 subagents"), '<span class="mu">synced, not yet analyzed — run an analysis</span>', "", "hatch")]),
        ("2026-12-11", [("orchard", pend + tag("9 subagents"), '<span class="mu">synced, not yet analyzed — run an analysis</span>', "", "hatch"),
                        ("field-notes", tag("started 2026-11-29 · day 13"), "Refactored process into discovery-evolution split with triage; created public diagram", "5 actions · 4 decisions", "")]),
        ("2026-12-10", [("hindsight", tag("ADR"), "Recorded the requirements sheets for the three dashboard views", "3 actions · 2 decisions", ""),
                        ("kiln", "", "Fixed the export button's focus ring", "1 action", ""),
                        ("atlas", tag("▢ SKIP"), '<span class="q">trivial: one-line question</span>', "", "dim")]),
    ]
    tb = []
    for day, items in rows:
        tb.append(f'<tr class="day"><td colspan="4"><span class="m">{day}</span></td></tr>')
        for p, sess, entry, cnt, cls in items:
            tb.append(f'<tr class="lrow {cls}"><td><span class="proj"><i></i>{p}</span></td><td><span style="display:inline-flex;gap:5px">{sess}</span></td><td>{entry}</td><td class="n m q" style="font-size:12px">{cnt}</td></tr>')
    lst = "".join(f'<div class="kr"><span class="lab">{l}</span><span class="m kv">{v}</span><span class="m kd">{d}</span>{spark(walk())}</div>' for l, v, d in (("actions", "227", "+5%"), ("decisions", "141", "+4%"), ("adrs", "10", "+2")))
    body = HEAD % "what" + topbar("what") + f'''<style>
.ax{{font:400 10px "JetBrains Mono",monospace;fill:#57534b;letter-spacing:.04em}}.ax.sel{{fill:#b0136c;font-weight:500}}
.pt{{font:500 11px "JetBrains Mono",monospace}}
.kr{{display:grid;grid-template-columns:1fr 62px 50px 84px;align-items:center;gap:10px;height:31px}}
.kv{{font-size:15px;font-weight:500;text-align:right}}.kd{{font-size:12px;color:var(--ink2);text-align:right}}
td,th{{padding:0 12px;height:40px;border-top:1px solid var(--line)}}th{{height:30px;border-top:0}}
tr.day td{{height:30px;background:var(--well);font-size:12px;font-weight:500;color:var(--ink);border-top:0}}
tr.day td:first-child{{border-radius:10px 0 0 10px}}tr.day td:last-child{{border-radius:0 10px 10px 0}}
tr.day+tr.lrow td{{border-top:0}}
.proj{{display:inline-flex;align-items:center;gap:7px;font-weight:500}}.proj i{{width:8px;height:8px;border-radius:2px;background:#a89c85}}
tr.dim td{{color:var(--ink3)}}tr.dim .proj{{color:var(--ink3)}}
tr.hatch td{{background-image:repeating-linear-gradient(135deg,rgba(184,116,58,.13) 0 1px,transparent 1px 7px)}}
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
<span style="margin-left:auto;display:inline-flex;align-items:center;gap:5px;font-size:12px" class="mu">less {"".join(f'<i style="width:11px;height:11px;border-radius:3px;background:{c}"></i>' for c in ("#ebe3d3", "#d3c7ae", "#a89c85", "#72695c", "#38332d"))} more
<i style="width:11px;height:11px;border-radius:3px;margin-left:12px;background-image:repeating-linear-gradient(135deg,rgba(184,116,58,.7) 0 1px,transparent 1px 4px);box-shadow:inset 0 0 0 1px rgba(184,116,58,.5)"></i> not yet synced</span></div>
<div style="margin-top:8px">{heatmap()}</div>
<div class="cs" style="margin-top:4px"><span class="pill sig">● needs you</span><p>5 sessions are synced but not yet analyzed, the newest from orchard on <span class="m">12-12</span>.</p><a class="l" href="#" style="font-size:13px">show pending</a></div>
</div>
<div class="well" style="padding:16px 22px 8px">
<div class="lab">sessions · 28d</div>
<div style="display:flex;align-items:flex-end;justify-content:space-between">
<div style="font-weight:400;font-size:92px;line-height:86px;letter-spacing:-.045em">56</div>
<div style="text-align:right;padding-bottom:6px"><div class="m" style="font-size:13px">+6% <span class="q">vs prior 28d</span></div>{spark(walk(trend=.3), w=150, h=30)}</div></div>
<div class="caut" style="display:inline-flex;margin-top:6px;border-radius:999px;padding:2px"><span class="pill sig">◐ 5 awaiting analysis</span></div>
<div style="margin-top:8px;border-top:1px solid var(--line);padding-top:2px">{lst}</div>
</div></div>
</section>
<section class="panel" style="top:603px;height:420px;padding:12px 12px 0">
<table><colgroup><col style="width:170px"><col style="width:380px"><col><col style="width:200px"></colgroup>
<thead><tr class="lab"><th>project</th><th>session</th><th>entry</th><th></th></tr></thead>
<tbody>{"".join(tb)}</tbody></table>
</section></main></body></html>
'''
    write("r2b-what.html", body)


what()


# ---------------------------------------------------------------- HOW
HUE = {"Ideate": "#6f4fa0", "Plan": "#1f7fc4", "Design": "#2f8a57", "Build": "#b8743a", "Review": "#8b7d12", "Release": "#2a9a9a", "Learn": "#9c4a3a"}


def keysq(stage, hatch=False):
    bg = "background-image:repeating-linear-gradient(135deg,rgba(184,116,58,.6) 0 1px,transparent 1px 4px);" if hatch else ""
    return f'<i class="ks" style="border-color:{HUE[stage]};{bg}"></i>'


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
        inner = '<div class="hatch" style="height:100%;border-radius:6px;box-shadow:inset 0 0 0 1px rgba(184,116,58,.35)"></div>' if k == 0 else f'<div style="height:{k / 6 * 100:.0f}%;background:#b9ad95;border-radius:6px 6px 3px 3px"></div>'
        mk = '<span class="pill now" style="height:16px;font-size:10px;padding:0 6px;margin:4px auto auto">now</span>' if n == "Design" else ""
        bars.append(f'<div class="db"><div class="dbb">{mk}{inner}</div><div class="dl">{keysq(n)}<span>{n}</span></div><div class="m dc">×{k}</div></div>')
    bars.append('<div class="db"><div class="dbb caut" style="border-radius:8px;padding:2px;justify-content:space-between"><span class="m" style="font-size:10px;line-height:14px;text-align:center;color:var(--sigink);font-weight:500;margin-top:3px">repeats</span><div style="height:48%;background:var(--sig);border-radius:6px"></div></div><div class="dl"><span style="color:var(--ink);font-weight:600">off-script</span></div><div class="m dc" style="color:var(--ink);font-weight:500">×3</div></div>')
    body = HEAD % "how" + topbar("how") + f'''<style>
.ks{{flex:none;display:inline-block;width:13px;height:13px;border-radius:3px;border:2px solid;margin-top:3px}}
.st{{display:flex;gap:12px;padding:9px 12px;border-radius:12px}}.st+.st{{margin-top:2px}}.st b{{font-weight:600}}
.st.none{{border:1.5px dashed #c9bda5}}
.col h3{{margin:0 0 8px}}.col ul{{margin:0;padding:0;list-style:none}}.col li{{padding:6px 10px;border-radius:10px;font-size:13px;line-height:18px}}.col li+li{{margin-top:4px}}
.x{{text-decoration:line-through;text-decoration-thickness:1px;color:var(--ink3)}}
.db{{display:grid;grid-template-rows:62px auto auto;gap:4px;width:74px}}.dbb{{display:flex;flex-direction:column;justify-content:flex-end;height:62px;background:rgba(255,255,255,.5);border-radius:8px}}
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
<div><h3 class="lab">now</h3><ul><li style="background:var(--magt);box-shadow:inset 0 0 0 1px #efc3d9"><span class="pill now" style="height:18px;font-size:10.5px;margin-right:4px">now</span> Design, since Dec 13: choosing the dashboard's styling direction</li></ul></div>
</div>
<div class="well" style="margin-top:12px;padding:14px 18px 14px;display:flex;gap:26px;align-items:flex-end">
<div style="flex:none"><div class="lab">runs · plan since <span class="m">2026-11-24</span></div>
<div style="display:flex;align-items:baseline;gap:10px"><span style="font-size:88px;line-height:84px;letter-spacing:-.045em">17</span><span class="mu" style="font-size:13px;line-height:18px">runs<br><span class="m">94</span> sessions</span></div></div>
<div style="flex:1;display:flex;gap:6px;justify-content:flex-end">{"".join(bars)}</div>
</div>
<div class="cs" style="margin-top:12px"><span class="pill sig">● off-script ×3 in last 5 runs — repeats</span><p>Build went back to Plan without Review in three of the last five runs.</p><a class="l" href="#" style="font-size:13px">show runs</a></div>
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
    write("r2b-how.html", body)


how()
