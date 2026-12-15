"""The bundle's development side and its committed build (ticket #168;
ADR-0044 §3–5, §10–11; ADR-0047 §2, §4; scenarios S16, S17).

`literals(text)` is the S16 scanner: every colour, spacing or radius value
written into component source, which belongs in design/tokens.css instead.
"""
import json
import re
import unittest

import serve

UI = serve.REPO / "ui"
APP = serve.REPO / "cli" / "app"
# MIT, ISC, BSD-2/3 and Apache-2.0 (ADR-0044 §11); OFL only for the two
# faces ADR-0046 §6 bundles by name
ALLOWED = {"MIT", "ISC", "BSD-2-Clause", "BSD-3-Clause", "Apache-2.0"}
FACES = {"@fontsource-variable/schibsted-grotesk", "@fontsource-variable/jetbrains-mono"}

_COMMENT = re.compile(r"/\*.*?\*/|(?<![:\w])//[^\n]*", re.S)
_LITERAL = re.compile(
    r"#[0-9a-fA-F]{3,8}\b"                                         # hex colour
    r"|\b(?:rgba?|hsla?|oklch|oklab|lab|lch|hwb|color-mix)\("      # colour function
    r"|\b\d*\.?\d+(?:px|rem|em|vh|vw|pt)\b"                         # length
    r"|-\[(?!var\(--[\w-]+\)\])[^\]\s]*\](?!:)"                     # arbitrary value (not a variant, not a var)
    r"|(?<![\w-])\[(?:--)?[a-z][\w-]*:(?!var\(--[\w-]+\)\])[^\]\s]+\](?!:)"  # arbitrary property
    # shortcut: common named colours only, not all 148 CSS names; extend if one slips through
    # a CSS declaration or a JSX attribute (fill="red", fill={"red"}), any case
    r"|(?i:color|background|fill|stroke|border|outline)[\w-]*[\"']?\s*[:=]\s*\{?[\"']?"
    r"(?i:white|black|red|green|blue|yellow|orange|purple|pink|gr[ae]y|silver|maroon|navy|teal"
    r"|olive|lime|aqua|fuchsia|cyan|magenta|brown|gold|indigo|violet)\b"  # named colour
    r"|style=\{\{[^}]*?(?i:[\w]*(?:padding|margin|gap|inset|top|right|bottom|left|width|height|radius)\w*)"
    r"\s*:\s*-?\d*\.?\d+\s*[,}]")                                       # numeric React style value


def literals(text):
    """Every hard-coded colour, spacing or radius value in source `text`."""
    return [m.group(0) for m in _LITERAL.finditer(_COMMENT.sub("", text))]


def licence_allowed(name, lic):
    """An allowlisted licence, or an AND of them only; OFL for the faces alone."""
    if name in FACES and lic == "OFL-1.1":
        return True
    return all(part in ALLOWED for part in lic.strip("()").split(" AND "))


def _sources():
    return [p for p in (UI / "src").rglob("*") if p.suffix in (".ts", ".tsx", ".css")]


class SourceScanTest(unittest.TestCase):
    def test_component_source_holds_no_literal(self):
        found = {str(p.relative_to(UI)): literals(p.read_text()) for p in _sources()}
        self.assertTrue(found)
        self.assertEqual({k: v for k, v in found.items() if v}, {})

    def test_components_take_cn_through_the_lib_seam(self):
        direct = [str(p.relative_to(UI)) for p in _sources()
                  if p != UI / "src" / "lib" / "utils.ts" and re.search(r"""from ["']cn["']""", p.read_text())]
        self.assertEqual(direct, [])

    def test_the_scanner_finds_each_kind_of_literal(self):
        for src in ('className="bg-[#2450d4]"', "color: #fff;", 'style={{color: "rgb(1, 2, 3)"}}',
                    "fill: oklch(0.5 0.1 200);", "rounded-[min(var(--radius-md),10px)]",
                    "text-[0.8rem]", "padding: 12px;", "w-[50%]", "gap-[3]",
                    "color: white;", 'style={{color: "black"}}', "style={{padding: 4}}",
                    'style={{color: "x", marginTop: 0.5}}', "[color:red]", "hover:[scale:1.02]",
                    # owed from #168: capitalised names and JSX attributes, which charts invite
                    "color: Red;", 'fill="red"', "stroke='Navy'", 'fill={"white"}', 'stopColor="Black"'):
            with self.subTest(src=src):
                self.assertTrue(literals(src))

    def test_the_scanner_passes_tokens_variants_and_comments(self):
        for src in ("bg-panel text-ink2 rounded-lg p-4", "w-[var(--sidebar)]",
                    "has-data-[icon=inline-end]:pr-2 [&_svg:not([class*='size-'])]:size-4",
                    "// the shell lands in #169", "/* see #173 */", 'href="https://x.test/a"',
                    "radius-sm: calc(var(--radius) * 0.6);", "style={{opacity: 0.5}}",
                    "background: transparent;", "[key: string]: T", "[--gap:var(--space-2)]",
                    'fill="url(#hatch)"', 'fill={v == null ? "url(#hatch)" : undefined}', 'className="fill-s1/25"'):
            with self.subTest(src=src):
                self.assertEqual(literals(src), [])


class PinsTest(unittest.TestCase):
    def test_every_dependency_is_pinned_exact_and_locked(self):
        pkg = json.loads((UI / "package.json").read_text())
        deps = {**pkg.get("dependencies", {}), **pkg.get("devDependencies", {})}
        self.assertTrue(deps)
        self.assertEqual({n: v for n, v in deps.items() if not re.fullmatch(r"\d+\.\d+\.\d+", v)}, {})
        self.assertIn("save-exact=true", (UI / ".npmrc").read_text())
        lock = json.loads((UI / "package-lock.json").read_text())
        for field in ("dependencies", "devDependencies"):
            with self.subTest(field=field):
                self.assertEqual(lock["packages"][""][field], pkg[field])


class BundleTest(unittest.TestCase):
    """The committed build in cli/app/ (ADR-0047 §2)."""

    def test_index_loads_its_assets_from_the_app_path(self):
        html = (APP / "index.html").read_text()
        refs = re.findall(r'(?:src|href)="(/app/[^"]+)"', html)
        self.assertTrue(refs)
        for ref in refs:
            self.assertTrue((APP / ref.removeprefix("/app/")).is_file(), ref)

    def test_the_bundle_compiles_in_no_token_value(self):
        # values arrive at render time from the live tokens.css (ADR-0047 §4)
        tokens = serve.TOKENS_CSS.read_text()
        roles = set(re.findall(r"--(?!o-)[\w-]+:\s*(#[0-9a-fA-F]{6});", tokens))
        built = "".join(p.read_text().lower() for p in APP.rglob("*.css"))
        self.assertEqual(sorted(v for v in roles if v.lower() in built), [])

    def test_the_licence_file_lists_only_allowed_licences(self):
        text = (APP / "THIRD-PARTY-LICENSES.md").read_text()
        entries = re.findall(r"^## (\S+) - \S+ \(([^)]+)\)$", text, re.M)
        self.assertTrue(entries)
        self.assertEqual([(n, lic) for n, lic in entries if not licence_allowed(n, lic)], [])

    def test_a_conjunctive_licence_passes_only_when_every_part_does(self):
        self.assertTrue(licence_allowed("victory-vendor", "MIT AND ISC AND BSD-3-Clause"))
        self.assertTrue(licence_allowed("x", "(MIT AND Apache-2.0)"))
        for lic in ("MIT AND GPL-3.0", "MIT OR GPL-3.0", "MIT AND OFL-1.1", "GPL-3.0", "MIT AND", "MIT and ISC"):
            with self.subTest(lic=lic):
                self.assertFalse(licence_allowed("x", lic))

    def test_the_licence_file_carries_every_package_that_ships(self):
        # build.license covers JS imports only; CSS @imports ship code too
        text = (APP / "THIRD-PARTY-LICENSES.md").read_text()
        # a list, not a dict: one package can ship at two versions (immer does)
        pairs = re.findall(r"^## (\S+) - \S+ \([^)]+\)\n\n(.+)", text, re.M)
        entries = dict(pairs)
        css = re.findall(r'^@import "((?:@[^/"]+/)?[^/".][^/"]*)', (UI / "src" / "index.css").read_text(), re.M)
        shipped = {"tailwindcss", "tw-animate-css", *css, *entries}
        self.assertEqual(sorted(shipped - entries.keys()), [])
        self.assertEqual(len(re.findall(r"^## ", text, re.M)), len(pairs), "an entry without its text")

    def test_the_faces_ship_with_their_ofl(self):
        for face in FACES:
            with self.subTest(face=face):
                name = face.split("/")[1]
                self.assertTrue(list(APP.rglob(f"{name}-*.woff2")), face)
                text = (APP / "THIRD-PARTY-LICENSES.md").read_text()
                self.assertRegex(text, rf"## {re.escape(face)} - [\d.]+ \(OFL-1\.1\)\n(?:.*\n)*?.*SIL OPEN FONT LICENSE")


if __name__ == "__main__":
    unittest.main()
