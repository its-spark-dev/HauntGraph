---
inclusion: always
---

# Clock-Domain Rule (Correction #1)

Time appears in three distinct domains. **Never compare across domains in verdict logic.**

## The three time fields on every time-bearing record

- **`capture_ts`** — LOGICAL time the underlying fact/event occurred or was captured at source.
  This is the time used for Observation_Window evaluation (R6 criterion 18: window timing uses
  `capture_ts`, not ingestion time).
- **`ingestion_seq`** (monotonic) + **`ingestion_ts`** (logical) — the LOGICAL ingestion marker
  assigned by the Evidence_Store at write, via a per-store monotonic counter and the Virtual_Clock.
- **`audit_ts`** — DISPLAY-ONLY wall-clock. **Never consulted in any verdict/visibility comparison.**

## Hard rules

1. **`audit_ts` is never read by the engine.** No satisfaction, visibility, admissibility, or
   conflict comparison may read `audit_ts`. (`test_engine_never_compares_clock_domains`.)
2. **As-of admissibility uses the logical marker only.** `admissible(o, cond, now, seq_cutoff)`
   requires: `capture_ts <= now` (logical), `ingestion_seq <= seq_cutoff`, matching
   `condition_id`, `status == active`, `timestamp_trusted`.
3. **Clock-independence.** As-of filtering must yield identical results under the real-time and
   accelerated-laboratory clocks. If swapping the clock backing changes a verdict, the engine is
   reading wall-clock time somewhere — fix it.
4. **Virtual_Clock is the only time source for windows** (R3-17). It has three backings: a
   test/demo advancing clock, a real-time (wall-clock) backing, and an accelerated-laboratory
   backing that advances *logical* time rather than sleeping. The accelerated backing is what lets
   a live hosted run reach a terminal verdict within ~3s wall-clock.

## Historical as-of correctness

A re-evaluation performed as-of an EARLIER `(evaluation_time, seq_cutoff)` must still reflect
exactly what was admissible then. Later superseding evidence never rewrites an earlier historical
as-of result (`test_superseded_preserves_historical_asof`).
