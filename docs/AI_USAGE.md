# How AI tools were used

| Stage | Tool | What it did | What I did / changed |
|---|---|---|---|
| Learning frame indexing | Claude | Explained SQLite FTS5, B-tree indexes, time-of-day windows that wrap midnight, TF-IDF vs embeddings | I compared FTS5, structured filters and the TF-IDF fallback, then tested midnight windows and semantic queries against the demo data |
| Architecture | Claude | Proposed the pipeline (ingest -> extract -> context -> alerts -> index -> agent) and the alert-flow diagram | I kept the fixed pipeline and separated concerns into modules so rules, memory and retrieval could be tested independently; I rejected LangChain as unnecessary for this control flow |
| Code generation | Claude | Generated the modules, CLI and simulator | I reviewed the generated code, ran end-to-end demos, and corrected behavior exposed by tests and real output |
| Test generation | Claude | Generated 56 tests incl. edge cases (negation, midnight window, malformed input) | I ran the suite, investigated failures, and confirmed that the existing tests cover malformed input, edge-hour boundaries, visit tracking and retrieval |
| Debugging | Claude | Surfaced a real bug in the demo run: an *exit* was counted as a new visit ("entered 2 times" at 09:40). Fixed by replacing a time-gap rule with an inside/outside state machine. Also fixed zone selection (earliest mention wins) and aliases (pickup -> truck) | I traced the visit state transitions, validated exit versus second-entry behavior, and checked zone/alias extraction with the demo and test suite |
| Docs / report | Claude | Drafted README, spec, report | I rewrote and reviewed claims against actual code and test output, and filled in the learning and personal-contribution sections |

Prompts I used: exact prompt history is not stored in the workspace, so record the actual 3-5 prompts used during development before submission.
