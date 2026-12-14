import { appendFileSync, readFileSync, readdirSync } from "node:fs";
import { fileURLToPath } from "node:url";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";
import { defineConfig } from "vite";

// Pins re-checked at build time (ADR-0044 §4): every dependency an exact version.
const pkg = JSON.parse(readFileSync(new URL("package.json", import.meta.url), "utf8"));
const loose = Object.entries({ ...pkg.dependencies, ...pkg.devDependencies })
  .filter(([, v]) => !/^\d+\.\d+\.\d+$/.test(v as string));
if (loose.length) throw new Error(`unpinned dependencies: ${loose.map(([n, v]) => `${n}@${v}`).join(", ")}`);

// build.license covers JS imports only: append the packages whose code ships
// through the CSS @imports (tailwind preflight, tw-animate-css, shadcn's variants)
const cssLicences = {
  name: "css-licences",
  apply: "build" as const,
  closeBundle() {
    const css = readFileSync(new URL("src/index.css", import.meta.url), "utf8");
    const names = [...css.matchAll(/^@import "((?:@[^/"]+\/)?[^/".][^/"]*)/gm)].map((m) => m[1]).sort();
    const entries = names.map((name) => {
      const dir = new URL(`node_modules/${name}/`, import.meta.url);
      const meta = JSON.parse(readFileSync(new URL("package.json", dir), "utf8"));
      const file = readdirSync(dir).find((f) => /^licen[cs]e/i.test(f));
      if (!file) throw new Error(`no licence file in ${name}`);
      return `## ${name} - ${meta.version} (${meta.license})\n\n${readFileSync(new URL(file, dir), "utf8").trim()}\n`;
    });
    appendFileSync(new URL("../cli/app/THIRD-PARTY-LICENSES.md", import.meta.url), `\n${entries.join("\n")}`);
  },
};

export default defineConfig({
  base: "/app/", // the asset path, for good (ADR-0047 §3)
  plugins: [react(), tailwindcss(), cssLicences],
  resolve: { alias: { "@": fileURLToPath(new URL("src", import.meta.url)) } },
  build: {
    outDir: "../cli/app",
    emptyOutDir: true,
    license: { fileName: "THIRD-PARTY-LICENSES.md" },
  },
});
