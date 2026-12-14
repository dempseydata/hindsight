# Requirements sheets: what, where, how

The brief for [New styling direction for the dashboard](https://github.com/dempseydata/hindsight/issues/128), written for [Requirements sheet for each dashboard view](https://github.com/dempseydata/hindsight/issues/146), 13 Dec 2026. The sheet follows Few's Dashboard Design Requirements Questionnaire (*Information Dashboard Design*, 2nd ed., ch. 3–4) and Bach et al.'s early stages (context, data and information, structure). It records what ships: the restyle's floor ([Restyle: what the new look must keep](https://github.com/dempseydata/hindsight/issues/126)) freezes content, so nothing here is a redesign.

## Context (Bach: context)

- **One user, the operator.** Desktop at 1440 × 900, both themes. Opened on demand. The server is off at rest (ADR-0001).
- **Use is look-up, not monitoring.** Each view answers one informational question: what did I do in a session, where did my tokens go and through which tooling, and how did I get here in a project. The rest of each view is summary and trend.
- **Action is the exception.** The operator acts on bottlenecks only: a tool erroring more than it used to, a large swing in tokens consumed, response times slowing or speeding up, and a backlog of sessions waiting for analysis. In a project, the trigger is a **repeated** deviation from the declared process. A one-off deviation is not an issue. A repeated pattern suggests that a different process is being followed in practice.
- **Use is light.** View use since 1 Dec: 55 requests over four days, 42 of them on 3 Dec, none after 7 Dec (`serve.log`, ticket 119's record).

## The blind rating (lesson 8)

19 one-sentence cards, rendered from the real store on 13 Dec 2026 and shuffled without view labels. The cards and their key are in `local-data/eval/requirements-146/` and are never committed. The operator answered with a framing rather than card by card: the views are informational, and only the four bottleneck signals above lead to action. Read against that framing:

- **Act as rendered: 1 card.** The analysis backlog ("5 sessions awaiting analysis").
- **Would be act with a baseline: 6 cards.** These are per-tool errors, MCP connection failures, latency and token totals. Each states a **level**, but the trigger is a **change against before**. Only the stat cards carry a prior-window comparison, and only as window totals. No consumer, server or model row compares its errors or latency with an earlier period.
- **Informational: 12 cards.** Summaries and trends, read but not acted on.

**The finding:** the deviation question was raised after the rating, so no card covers it. The exception thresholds Few asks for are almost wholly unshipped. The views show levels and sparks, and they leave the operator to spot the change. Adding a baseline comparison is a content change, so it lies beyond the restyle's floor. It is recorded here and goes to the map, not into the direction.

## What (session ledger, all projects)

| Questionnaire item | What ships |
|---|---|
| **Question** | What did I do, session by session? |
| **Action that follows** | Informational. The one action is the backlog: run an analysis when pending sessions pile up. |
| **Data items** | The ledger row (project chip, title, actions and decisions count, ADR badge, subagent count, multi-day "started · day n" tag, pending and SKIP rows). The expansion (Actions, Decisions, Setup changes). The session heatmap. Four stat cards: sessions, actions, decisions and ADRs, with % against the prior window. The "n awaiting analysis" count. Trivial and hidden exclusions. |
| **Key items** | The ledger rows. The awaiting-analysis count. |
| **Groupings** | By local day, newest first. Project chips filter. |
| **Comparisons** | Stat cards against the equal prior window. |
| **Exceptions** | Backlog: count shown, no threshold. Breakage banners (all views). |

## Where (tokens and tooling, all projects)

| Questionnaire item | What ships |
|---|---|
| **Question** | Where did my tokens go, and through which tooling? |
| **Action that follows** | A tool erroring more than before: fix or drop it. A large token swing: find the day and consumer. A latency shift: find the model or server. Everything else is informational. |
| **Data items** | The stacked per-day token chart. Eight stat cards (input, output, cache create, cache read, sessions, tool calls, errors, subagents) with % against the prior window. The consumer league (calls spark with errors below, calls, errors, session and message lenses, category chips, 5-call floor, tail). Models (messages, tokens by kind, API p50/p95). MCP servers → tools (calls, errors, p50/p95). CLI tools (calls, errors, p50/p95, projects). Session-start sunk cost. Reliability (API retries, MCP connection health). Hook activity (firings, wall p50/p95). Coverage notes. |
| **Key items** | Token totals against prior. Per-consumer calls and errors. Latency p50/p95 per model and per tool. |
| **Groupings** | By consumer category (mcp, cli, skill, shell, builtin). Server → tool. Panel order as shipped (`048`). |
| **Comparisons** | Stat cards against the prior window. Sparks show the shape over the window. **No per-row comparison with before.** |
| **Exceptions** | Error spark in `--o-problem`. Shaded pre-coverage gaps. **No threshold on an error uptick, a token swing or a latency shift.** |

## How (one project's process)

| Questionnaire item | What ships |
|---|---|
| **Question** | How did I get to where I am in this project? Where am I deviating from the declared process, by how much, and does it repeat? |
| **Action that follows** | The path is informational. A repeated deviation leads to action: adopt it into the declaration, or correct the habit. A one-off deviation needs nothing. |
| **Data items** | The status card (standing, superseded, now; stale flag; mechanical line with runs, sessions and stage tallies). Stated process (source line, each stage's events and span, markers, "nothing observed"). Phase runs, newest first (stage, span, sessions, events, audit titles, names used). Off-script (count, distinct, boundary exclusions, collapsed list). The trail tally. The invalid-declaration banner. |
| **Key items** | The current stage and its start. The status card. |
| **Groupings** | By phase run, newest first. Stages in declared order, hue by position. |
| **Comparisons** | Stage tallies against the declaration. |
| **Exceptions** | Stale narrative. Invalid declaration. **No measure of recurrence.** Off-script shows a count per name for the whole trail, and off-script runs appear among the phase runs. Neither says whether a deviation recurs across sessions or runs, or how large it is against the declared path. |

## Structure (Bach: structure)

Three pages with one shared shell. What and Where are cross-project, with project chips, a window preset and a header visual (heatmap, token chart). How is per-project, chosen by a switcher. Panel order and every visible element carry over (ticket 126).

## What the direction must allow

The direction keeps every element above and meets the density floor. It must also show how a **flagged exception** would read, using the amber/caution form rule (ADR-0029 §8). A baseline-comparison flag is likely to arrive later, and a direction with no room for one would have to be redone.
