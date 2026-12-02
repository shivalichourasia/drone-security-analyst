# Demo video scripts (record with a voice-over - the brief says videos without one are not evaluated)

Tips: terminal font >= 16 pt, `clear` between segments, speak slowly, 3-6 min per video. Replace [brackets] with your own words.

## Video 1 - Processing, logs, alerts (≈4 min)
1. *(show README + docs/architecture.png)* "I built a Drone Security Analyst Agent. Frames arrive as text descriptions plus telemetry; [say in your own words the 5 pipeline stages]."
2. `python -m drone_agent demo | head -80` - pause on frame 1: "At 00:01 the description says a person is loitering at the main gate. Because it's night, the rule engine raises a HIGH alert. Notice frames 2 and 3 don't re-alert - cooldown de-duplication."
3. Scroll to 11:58: "The F150 entered this morning and left at 09:40. Now it enters again, so the context memory raises an INFO: second visit today. That memory across frames is what 'agent' means here."
4. Scroll to the 23:xx block: climbing = CRITICAL, crowbar = HIGH, smoke = CRITICAL, with recommendations.

## Video 2 - Indexing & follow-up questions (≈3 min)
1. `python -m drone_agent query --object truck` - "frame-by-frame index in SQLite; B-tree indexes on time, object, zone."
2. `python -m drone_agent query --between 22:00-02:00`
3. `python -m drone_agent ask "someone trying to break in with a tool"` - "semantic search: no keyword overlap with 'break in', but concept expansion finds the crowbar frame."
4. `python -m drone_agent chat` - ask: *What objects were in the video? / How many times did the blue ford f150 enter today? / What should I do?*
5. `python -m drone_agent report` - the one-sentence summary (bonus).

## Video 3 - QA, scalability, AI tooling (≈3 min)
1. `python -m pytest -v` - walk the 5 test files. 2. `python -m pytest -s tests/test_scalability.py` - "20k frames, 2-3 ms per query."
3. Show how Claude helped: [show a screenshot of your prompts; mention what you changed yourself].
4. [Optional] run `scripts/caption_video.py` on a real clip if you got it working.
