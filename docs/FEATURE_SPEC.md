# Feature Spec - Drone Security Analyst Agent

## Value to property owners
A docked drone already *sees* the property every day, but nobody watches hours of footage. The agent turns
that stream into **(1) immediate alerts** for things that need action ("Person loitering at main gate, 00:01"),
**(2) a searchable memory** of everything that happened ("show all truck events", "how many times did the
blue F150 enter today?"), and **(3) a plain-language daily summary** - so owners get automated 24/7
monitoring, faster response, and evidence they can look up later instead of scrubbing video.

## Users
Property owner / facility manager (reads alerts + summary), on-site guard (acts on alerts), later: monitoring-centre operator.

## Key requirements
| # | Requirement | Acceptance criteria |
|---|-------------|---------------------|
| R1 | **Real-time alerting** from rules over detections + drone telemetry | Alert is produced on the same frame it becomes true; night loitering = HIGH; fire/climbing = CRITICAL; duplicates suppressed for 10 min; every alert carries a recommended action |
| R2 | **Object/event logging with context** across frames | Each frame yields structured log lines (`Blue Ford F150 spotted at garage, 12:00.`); the agent remembers identities across the day (visit count per vehicle) |
| R3 | **Frame-by-frame index** queryable by time, object, zone, free text | "show all truck events", "what happened 00:00-01:00", "anything at the storage shed" answered from the index in milliseconds |
| R4 (bonus) | **Summarisation + follow-up Q&A** | One-sentence summary of the day; answers "what objects were in the video?", "what should I do?" |

## Out of scope for the prototype
Real video decoding at scale, multi-drone fleets, face/plate recognition (privacy), push-notification delivery, UI.

## Success metrics (for a real deployment)
Alert precision (false alarms/day), time-to-alert, query latency, % of incidents later found via search.
