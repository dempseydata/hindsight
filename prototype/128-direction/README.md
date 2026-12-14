# Prototype: styling direction for the dashboard (ticket 128)

These are throwaway first-viewport sketches at 1440 × 900, built over synthetic data. They are the primary source for [New styling direction for the dashboard](https://github.com/dempseydata/hindsight/issues/128). This branch is never merged; the decision lives on the ticket.

- `brief.md`: the content brief every sketch follows (elements, order, synthetic data, the density floor, the honesty rules).
- `round1/`: the Impeccable direction roll, three directions × three views. `assigned*` is the Survey map (the roll's direction), `model-pick*` is Markets pages, and `canon*` is the category standard. The **category standard won**. `payload.json` holds the decision-page payload, including the challengers' verdicts.
- `brief-r2.md` and `round2/`: the Survey map redrawn at product-grade richness in two layouts: A, a dual rail (`r2a*`), and B, a top bar (`r2b*`). **The top bar won.** The operator later said they had meant the standard look in round 1, so round 3 carries B's shell and richness over in neutral materials.
- `round3/`: the palette study (60/30/10) on layout B, light and dark. p1 is Slate / cobalt, p2 Stone / petrol, p3 Graphite / violet and p4 Paper / navy + vermilion. p5 is p1 with orange alerts and crimson problems. **p5 won.** Every colour is a role variable on `:root`, and `python3 gen_palettes.py --check` prints the contrast table.

Each generator wrote the HTML beside it. Paths in the scripts are placeholders (`<scratch>`, `<impeccable-skill>`), so set them before re-running. None of the values came from the commercial kit the operator showed as the richness reference (ticket 131, decision 4).
