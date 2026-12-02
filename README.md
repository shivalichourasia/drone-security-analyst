# Drone Security Analyst Agent

A prototype agent for a **docked drone that patrols a fixed property daily**. It ingests telemetry + video-frame
descriptions, logs objects/events with context, raises real-time security alerts, **indexes every frame** so it can be
queried by time / object / zone / free text, and answers follow-up questions and summarises the day.

## Demo video
https://drive.google.com/file/d/1wBO9oyD0YmCjjBSJ5DCSCZe2Ktkw1oe0/view?usp=sharing

```
Logs     : Blue Ford F150 spotted at garage, 12:00.
Alert    : [HIGH] Person loitering at main gate, 00:01
Query    : "show all truck events"  ->  5 events (frames 7, 8, 9, 11, 12)
Summary  : On 2026-12-02 the drone analysed 21 frames: 10 person sightings and 4 distinct vehicle(s); 10 alerts raised (2 critical, 4 high); most serious: Person climbing north fence, 23:25 - possible intrusion.
```

![architecture](docs/architecture.png)

## Quick start (Python 3.10+, no third-party runtime dependencies)

```bash
cd drone-security-analyst
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt                          # only pytest (+ optional matplotlib/reportlab)

python -m drone_agent demo                               # full walkthrough on the built-in simulated day
python -m drone_agent ask "show all truck events"
python -m drone_agent ask "How many times did the blue ford f150 enter today?"
python -m drone_agent query --object person --between 22:00-02:00
python -m drone_agent report                             # summary + alerts + tracked objects
python -m drone_agent chat                               # interactive follow-up Q&A
python -m pytest -v                                      # 56 tests (~12 s, offline)
```
Options: `--scenario my.json` (your own frames), `--db drone.db` (persist the index), `--llm` (use Claude for open-ended
questions; needs `pip install anthropic` + `ANTHROPIC_API_KEY`). Frame format: see `data/demo_day.json`.

## What each part does

| Module | Responsibility |
|---|---|
| `models.py`, `config.py` | Frame/Telemetry/Detection/Alert types with validation; site policy (night hours, known vehicles, zones, thresholds) |
| `extractor.py` | **Perception**: frame description -> structured detections (kind, colour, make, model, activity, zone, carried items). Handles counts ("two people"), negation ("no person visible"), zone aliases |
| `context.py` | **Cross-frame memory**: per-object daily tracks, an inside/outside *visit state machine* (so "entered twice today" is right even with parking in between), dwell episodes |
| `alerts.py` | **Rule engine**: 8 detection rules + 3 telemetry rules, severity levels, 10-min cooldown, a recommended action per alert |
| `index.py` | **Frame-by-frame index** in SQLite: `frames`, `detections`, `alerts` tables, FTS5 full-text, B-tree indexes on time / time-of-day / label / zone; idempotent upserts |
| `semantic.py` | Dependency-free semantic search (synonym-expanded TF-IDF cosine) - finds "break in with a tool" -> crowbar frame |
| `agent.py` | Orchestrates the pipeline; intent-routed Q&A (events, counts, alerts, objects, recommendations, summary), optional LLM fallback |
| `simulator.py` | The demo day (21 frames) and a 20k-frame stress generator |
| `scripts/caption_video.py` | *Optional* real VLM (BLIP) captioning of an actual video into the same JSON format |

## Design decisions (short version - full reasoning in the report)
1. **Text-described frames** as the perception contract: the brief allows simulated descriptions, and it makes the
   whole system deterministic and testable. The `Extractor` interface is the seam where a real VLM plugs in.
2. **Rules + memory, not a prompt-only LLM**: alerts must be fast, auditable and reproducible. The LLM is optional,
   used only for open-ended questions, answering strictly from retrieved frames.
3. **SQLite + FTS5**: zero-ops, ACID, and enough to demonstrate frame indexing; the schema ports directly to Postgres/pgvector.
4. **No LangChain**: the control flow is a fixed pipeline plus a small intent router; a framework would add weight without adding capability here.
5. **Dedup + severity + recommendations**: alert fatigue is the real failure mode of security systems.

## AI tools used
Claude (Anthropic) generated the first version of the modules, tests, diagrams and docs; I reviewed, ran and adapted them.
See `docs/AI_USAGE.md` and the report for specifics, including bugs found while testing (e.g. exits being miscounted as new visits).

## Testing
`docs/TESTING.md` lists every scenario. Highlights: midnight vs noon alerting, malformed input, out-of-order frames, a
quiet-patrol-then-fire emergency sequence, and a 20,000-frame scalability test (~1.8k frames/s ingest, ~2.6 ms query).

## Limitations / next steps
Real VLM evaluation on labelled footage; embedding-based retrieval (sentence-transformers + FAISS/pgvector) instead of TF-IDF;
object re-identification across cameras/days; video clip storage + thumbnails per frame; streaming ingestion; push notifications; web dashboard.

## Repo layout
```
drone_agent/   core package          tests/    56 pytest tests
data/          demo_day.json         docs/     spec, architecture, testing, demo script, diagrams
scripts/       diagrams, report, VLM captioning, GitHub publishing
```
