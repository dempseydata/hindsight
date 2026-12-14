"""PROTOTYPE (#155), throwaway — never merged. Renders live off-script repeat
rows (#148) as sentences over every project with a valid declaration, for a
blind "would I act on this?" rating. Real data: print only, never commit output.

  python3 prototype_155_repeats.py calibrate     knob sensitivity, no sentences
  python3 prototype_155_repeats.py rows [K] [L]  shuffled sentences, K sessions, live in last L
"""
import random
import sqlite3
import sys
from urllib.parse import quote

from analyze import DEFAULT_DB, DEFAULT_PROJECTS_DIR
from how import how_data, is_boundary


def repeats(d, k, live_n):
    trail = d["trail"]
    order = list(dict.fromkeys(e["session_id"] for e in trail))  # trail sessions, first-event order
    pos = {s: i for i, s in enumerate(order)}
    recent = set(order[-live_n:])
    seen = {}
    for e in trail:
        if e["stage"] is None and not is_boundary(e):
            seen.setdefault((e["kind"], e["name"]), set()).add(e["session_id"])
    out = []
    for (kind, name), sids in seen.items():
        if len(sids) < k:
            continue
        first = min(pos[s] for s in sids)
        out.append({"project": d["project"], "kind": kind, "name": name, "n": len(sids),
                    "m": len(order) - first, "live": bool(sids & recent),
                    "first": d["sessions"].get(order[first], {}).get("date")})
    return out, len(order), (d["sessions"].get(order[-1], {}).get("date") if order else None)


def projects(conn):
    for p in sorted(DEFAULT_PROJECTS_DIR.iterdir()):
        if p.is_dir() and not p.name.startswith("."):
            d = how_data(conn, p.name)
            if d["declaration"]["state"] == "valid" and d["trail"]:
                yield d


def main(argv):
    conn = sqlite3.connect(f"file:{quote(str(DEFAULT_DB))}?mode=ro", uri=True, timeout=30)
    data = list(projects(conn))
    if argv[:1] == ["calibrate"]:
        for d in data:
            _, total, last = repeats(d, 1, 10)
            print(f"{d['project']}: {total} trail sessions, last {last}, "
                  f"{len(d['off_script'])} off-script items")
        print("\nrows (live rows) by min sessions K x live window L")
        for k in (2, 3, 4, 5):
            cells = []
            for l in (5, 10, 20):
                rows = [r for d in data for r in repeats(d, k, l)[0]]
                cells.append(f"L={l}: {len(rows)} ({sum(r['live'] for r in rows)})")
            print(f"K={k}  " + "   ".join(cells))
        return
    k = int(argv[1]) if len(argv) > 1 else 3
    l = int(argv[2]) if len(argv) > 2 else 10
    rows = [r for d in data for r in repeats(d, k, l)[0] if r["live"]]
    random.shuffle(rows)
    for i, r in enumerate(rows, 1):
        verb = {"write": "written", "skill": "invoked", "command": "run"}[r["kind"]]
        print(f"{i:2}. [{r['project']}] {r['name']} {verb} off-script in {r['n']} of {r['m']} "
              f"sessions since first seen ({r['first']}); live")


if __name__ == "__main__":
    main(sys.argv[1:])
