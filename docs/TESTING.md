# Testing documentation

Run: `python -m pytest -v` (56 tests, ~12 s, fully offline).

| File | Layer | What it proves |
|------|-------|----------------|
| `tests/test_extractor.py` (11) | Perception | Truck logged correctly (colour/make/model/type/zone); hyphenated models; activities; counts ("two people"); `;`-separated multi-object frames; **negation** ("no person visible" -> nothing); zone fallback to telemetry; zone aliases; attributes & hazards; a colour word alone is not a vehicle |
| `tests/test_alerts.py` (16) | Rules | **Alert at midnight** (`Person loitering at main gate, 00:01`, HIGH) vs. same frame at noon (no alert); daytime dwell logic; night-window boundaries (21:59/22:00, 05:59/06:00); cooldown; known vs unknown vehicle; climbing = CRITICAL any time; weapon vs tool severity; hazard; restricted zone day vs night; repeat-visitor only on the 2nd entry and resets next day; battery / altitude / geofence; every alert has a recommendation; config is honoured |
| `tests/test_index.py` (11) | Indexing | All frames indexed; query by object (+plural/alias), absolute time range, time-of-day window **wrapping midnight**, zone, activity, combined filters; FTS search; SQL-injection-safe search; idempotent re-ingest; persistence round-trip; semantic search bridges vocabulary ("pickup" -> F150) |
| `tests/test_agent.py` (17) | Agent / dynamic input | Log format matches the brief; cross-frame visit counting; Q&A intents; one-sentence summary; graceful fallback; empty agent; **invalid/malformed frames skipped, not fatal**; out-of-order frames; **emergency sequence** (quiet patrol then sudden fire escalates on that very frame); LLM backend hook; CLI end to end |
| `tests/test_scalability.py` (1) | Scale | 20,000 frames: ingest ~11 s (~1.8k frames/s), average query 2.6 ms |

## Dynamic-input / emergency scenarios
`test_dynamic_emergency_sequence` (quiet -> fire), `test_invalid_frames_are_skipped_not_fatal` (garbage input),
`test_out_of_order_frames_do_not_crash`, and the built-in demo day (loitering -> climbing -> crowbar -> shed -> smoke).

## Known gaps (honest)
* The extractor is rule-based, so wording it has never seen can be missed. Real captioner output must be evaluated
  on labelled footage (precision/recall per alert type) - not done here.
* No concurrency/streaming test; ingestion is single-threaded.
