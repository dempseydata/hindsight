# ADR-0001: One ingest-only listener; everything else stays on-demand

**Date:** 2026-08-01 · **Status:** accepted, amended by ADR-0036 (plugin install, menu bar retired) and on 2026-12-28 (the views server starts at login) · **Decides:** the tension raised in `definition/command-centre-review.md`

## Context

ccwhere's ADR-0001 ruled "no daemon — on-demand foreground process," written for a product whose only source was files already on disk. Hindsight adds opt-in OTEL telemetry, which is push-based: Claude Code posts OTLP events and does not retry. With no listener running, events are lost permanently — and OTEL uniquely carries edit decisions, hook timings, api-error detail, compactions, precise MCP attribution, and productivity counters. An on-demand-only app therefore means silently gappy metrics in exactly the data OTEL exists to provide; a gappy metric presented as complete is worse than none.

## Decision

Hindsight runs **exactly one background process: an ingest-only OTLP listener** (launchd-managed) that receives `/v1/logs` + `/v1/metrics` and writes to the local SQLite store. Nothing else. It has no UI, calls no model, reads no transcripts, schedules nothing, and orchestrates nothing. The application proper — JSONL sync, model analysis passes, and the dashboard — remains on-demand foreground, per the carried posture.

Boundary test for future additions: if a proposed background capability does anything other than *receive pushed telemetry and persist it*, it belongs in the on-demand app or nowhere. The command-centre prompt's dispatcher stack (task queue, heartbeat, PID management, Telegram) is the named counter-example and is rejected.

## Consequences

- OTEL coverage is continuous from enablement; every OTEL-fed metric still states its coverage window (no pretence of history before enablement).
- The listener must be fault-tolerant per the adopted ingest constraints: per-row try/except, count drops, always return 200.
- Failure degrades gracefully: if the listener is down, JSONL-derived metrics are unaffected; OTEL-fed panels show the gap honestly.
- Supersedes ccwhere ADR-0001's strict form for this product; the *spirit* (no orchestration sprawl) is preserved by the boundary test above.

## Amendment (2026-08-17)

The Context above lists "hook timings" among what OTEL uniquely carries. That claim was falsified during definition (`definition/ingest-schema-verification.md`: hook execution timings — **falsified**; OTEL emits no hook telemetry). Hook timing data comes instead from self-instrumentation: `build/hook.py` POSTs `hindsight.hook` events to this listener — see ADR-0005. The decision itself stands unchanged; do not remove hook.py on the strength of the original sentence.

## Amendment (2026-08-24)

"Schedules nothing" constrains the *listener*: a launchd calendar job that invokes the on-demand analysis command (the nightly, ADR-0008) is a scheduled *invocation* of a foreground process, not a background process, and does not breach the boundary test.

## Amendment (2026-09-18)

"Always return 200" applies to a body the listener has accepted: once read, a batch is never refused, only counted and skipped. Issue #34 adds two guards that run *before* the body is read, and they do refuse: a `Content-Type` that is not `application/json` gets `415`, a declared `Content-Length` over `MAX_BODY` (8 MiB) gets `413`. The first closes the one vector the loopback bind does not — a web page the operator visits can issue a cross-origin simple POST to `127.0.0.1:4318`, but cannot send `application/json` without a preflight the listener never answers. The second, with the same ceiling on the chunked reader and the inflated gzip size, bounds memory. Both real senders already send the JSON type. No authentication: the trust boundary remains the machine.

## Amendment (2026-09-23)

A menu bar icon needs a process that lives as long as the login session, which the boundary test forbids Hindsight from owning. The same reasoning that admitted the nightly job admits it: the host is a third-party app the operator installs, SwiftBar, and Hindsight ships only the script it runs every 30 s, `build/menubar.py` (issue #37), reached through a two-line wrapper `install` writes into SwiftBar's plugin folder with the interpreter baked in, as the plists do. The script reads `GET /health` on the listener — the one GET it answers, added for this and touching no data — and the open `breakage` rows read-only; its menu items call `launchctl` and `analyze.py acknowledge-breakage`, the commands the operator would otherwise type. Its Start for the views server launches the same on-demand `serve.py`, detached from a terminal but with no plist and no `KeepAlive`: it lives until stopped or logout, which is a foreground process without a window, not a daemon. Nothing new runs in the background and nothing new writes.

## Amendment (2026-11-15)

The 2026-08-17 amendment is itself falsified: OTel does emit hook telemetry (`hook_execution_complete`; issue #61). The original Context sentence was right. Self-instrumentation is retired by ADR-0033, which also makes the capture hook a second short-lived writer to the store. It is spawned per event by Claude Code and is never resident, so the boundary test holds.

## Amendment (2026-11-23)

"Always return 200" covered a store failure too, and that lost data: a write that could not get the store (the nightly holding it past the 5 s busy timeout, a full disk) rolled back, and was answered `200` with one rejected record, which the OTel exporter treats as delivered. Worse, the per-row handlers caught the lock as a bad row, so the batch was half-counted and gone. A store failure is now `503` with `Retry-After: 5`: retryable to the exporter Claude Code bundles (`@opentelemetry/otlp-exporter-base` retries 429, 502, 503 and 504, and honours `Retry-After`), and safe to resend because the transaction rolled back. Per-row handlers re-raise `sqlite3.OperationalError`, so a store failure is never mistaken for a bad row. A body the listener cannot parse is still `200` with `partialSuccess`: a resend of the same bytes cannot succeed, so the original reasoning holds there.

## Amendment (2026-12-28)

The views server gets a launchd job, `com.hindsight.views` (issue #190). The boundary test above forbids it: serving a view is not receiving pushed telemetry. It is admitted as a named exception, on evidence. #124 kept the server on-demand because off is its rest state, but `serve.log` shows one process running from 15 to 28 December until a restart ended it. The operator was already running a resident server, without the autostart and with old code after each update.

- **Login only.** `RunAtLoad`, no `KeepAlive`. With no database the server exits at once, and a kept-alive job would loop on a fresh install. After a crash it stays down until the next login, or until `/hindsight:ops open`.
- **Off is still not a fault.** #124's other half stands: no health row, no probe, and a missing views job is not "not installed".
- **Updates restart it.** The health hook kickstarts it with the listener when it re-points `current`.
- **What does not change.** The server is read-only, loopback only, calls no model and schedules nothing (ADR-0008). The boundary test still governs any further background capability.
- **Cost.** A start line in the view-use record no longer means someone wanted a view. Request lines still show use.
