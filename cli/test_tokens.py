"""The new token roles as a contract check (ticket #168; ADR-0046 §4–5, §9g,
Contrast; ADR-0047 §4; scenarios S14, S15).

`contract_failures(css)` reads design/tokens.css text and returns every
breach, each naming the theme block and the pair or token, so a broken
edit says what broke. The old --o-* names retired with the last old view
(#173); `OldNamesTest` keeps them out of the contract and the bundle.
"""
import re
import unittest

import serve

# selector → theme: the four blocks ADR-0017 keeps (dark default, light media, the two pins)
BLOCKS = {
    ":root {": "dark",
    ':root:not([data-theme="dark"]) {': "light",
    ':root[data-theme="light"] {': "light",
    ':root[data-theme="dark"] {': "dark",
}
STAGES = ["stage-1", "stage-2", "stage-3", "stage-4", "stage-5",
          "stage-review", "stage-release", "stage-off"]
# ADR-0046's Contrast table, row for row: (foreground, surface, need)
PAIRS = [
    ("ink", "panel", 4.5), ("ink2", "panel", 4.5), ("ink3", "panel", 4.5),
    ("ink3", "well", 4.5), ("bar-ink", "bar", 4.5), ("bar-ink2", "bar", 4.5),
    ("bar-ink2", "seg", 4.5), ("accent", "panel", 3), ("on-accent", "accent", 4.5),
    ("caution", "panel", 4.5), ("caution", "caution-tint", 4.5),
    ("problem", "panel", 4.5), ("problem", "problem-tint", 4.5),
    ("accent", "accent-tint", 4.5), ("ink2", "well", 4.5),
] + [(s, "panel", 3) for s in STAGES]   # stage hues are marks: the non-text 3:1
# roles no pair covers, each still required in every block (§9g): the shadow colour
ROLES = ["shadow"]
# ADR-0046 §9g, verbatim, as the header must carry it
HEADER_RULES = [
    "every colour renders through a token",
    "status text uses its role weight, and badge text uses its pair",
    "problem never pairs with a good-news green",
    "accent never carries body text or a large surface",
    "chart data ink uses the series tokens only",
    "stage hues carry identity only, as marks",
]


def _blocks(css):
    css = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
    out = {}
    for sel in BLOCKS:
        start = css.index(sel) + len(sel)
        body = css[start:css.index("}", start)]
        out[sel] = dict(re.findall(r"(--(?!o-)[\w-]+):\s*([^;]+);", body))
    return out


def _luminance(v):
    c = [int(v[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    r, g, b = (x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4 for x in c)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contract_failures(css):
    """Every breach of the new-role contract in `css`, as readable lines."""
    fails = []
    header = " ".join(re.sub(r"\n\s*\*(?!/)", " ", css[:css.index("*/")]).split())
    fails += [f"header: missing floor rule '{r}'" for r in HEADER_RULES if r not in header]
    for sel, tokens in _blocks(css).items():
        where = f"{BLOCKS[sel]} ({sel.rstrip(' {')})"
        names = {n for p in PAIRS for n in p[:2]} | set(ROLES)
        for name in sorted(names - {k[2:] for k in tokens}):
            fails.append(f"{where}: --{name} missing")
        for fg, bg, need in PAIRS:
            a, b = tokens.get(f"--{fg}"), tokens.get(f"--{bg}")
            if a is None or b is None:
                continue
            bad = [f"--{n}: {v}" for n, v in ((fg, a), (bg, b))
                   if not re.fullmatch(r"#[0-9a-fA-F]{6}", v)]
            if bad:
                fails += [f"{where}: {x} is not #rrggbb" for x in bad]
                continue
            hi, lo = sorted((_luminance(a), _luminance(b)), reverse=True)
            ratio = (hi + 0.05) / (lo + 0.05)
            if ratio < need:
                fails.append(f"{where}: {fg} / {bg} {ratio:.2f} < {need}")
    return fails


class TokenContractTest(unittest.TestCase):
    def setUp(self):
        self.css = serve.TOKENS_CSS.read_text()

    def test_the_contract_passes(self):
        self.assertEqual(contract_failures(self.css), [])

    def test_a_broken_pair_fails_naming_pair_and_theme(self):
        # S15: light ink3 lightened below 4.5:1 on panel, in a scratch copy
        broken = self.css.replace("--ink3: #5c6878;", "--ink3: #9aa3b0;")
        fails = contract_failures(broken)
        self.assertTrue(fails)
        self.assertTrue(all(f.startswith("light (") and "ink3 / " in f for f in fails), fails)

    def test_a_missing_stage_or_problem_tint_fails(self):
        for name in ("stage-release", "problem-tint"):
            with self.subTest(name=name):
                broken = re.sub(rf"--{name}:[^;]+;", "", self.css)
                self.assertIn(f"dark (:root): --{name} missing", contract_failures(broken))

    def test_a_missing_shadow_fails_in_every_block(self):
        # Tailwind's shadow-md/lg/xl draw in this role, not its default black
        fails = contract_failures(re.sub(r"--shadow:[^;]+;", "", self.css))
        self.assertEqual(sorted(f for f in fails if "--shadow" in f),
                         sorted(f"{t} ({s.rstrip(' {')}): --shadow missing" for s, t in BLOCKS.items()))

    def test_a_colour_it_cannot_read_fails(self):
        broken = self.css.replace("--panel: #ffffff;", "--panel: white;")
        self.assertIn("light (:root:not([data-theme=\"dark\"])): --panel: white is not #rrggbb",
                      contract_failures(broken))

    def test_each_themes_blocks_agree(self):
        # ADR-0017: the light set twice, identical; the dark pin restates every
        # token light sets, at :root's values (moved from the --o-* check, #173)
        root, media, light, dark = _blocks(self.css).values()
        self.assertEqual(media, light)
        self.assertEqual(set(dark), set(light))
        self.assertEqual(dark, {k: root[k] for k in dark})

    def test_a_missing_header_rule_fails(self):
        broken = self.css.replace("chart data ink uses the series tokens only", "", 1)
        self.assertEqual(contract_failures(broken),
                         ["header: missing floor rule 'chart data ink uses the series tokens only'"])


class OldNamesTest(unittest.TestCase):
    """#173: no V3 · Indigo --o-* name survives, in the contract or in any
    file of the committed bundle the server serves."""

    def test_no_old_name_in_the_contract_or_the_bundle(self):
        files = [serve.TOKENS_CSS] + [f for f in serve.APP.rglob("*") if f.is_file()]
        hits = [f.relative_to(serve.REPO).as_posix() for f in files
                if "--o-" in f.read_text(errors="ignore")]
        self.assertEqual(hits, [])


if __name__ == "__main__":
    unittest.main()
