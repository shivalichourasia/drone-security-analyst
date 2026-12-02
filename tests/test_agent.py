"""QA 4 - agent behaviour: context across frames, Q&A, summary, robustness to bad/dynamic input."""
import json

from drone_agent import SecurityAnalystAgent, Severity
from drone_agent.cli import main
from drone_agent.simulator import write_demo_json


def test_log_format_matches_expected_sample(demo):
    logs = [l for r in demo.results for l in r.log]
    assert "Blue Ford F150 spotted at garage, 12:00." in logs


def test_context_counts_visits_across_hours(demo):
    ans = demo.ask("How many times did the blue ford f150 enter today?")
    assert "2 visit(s)" in ans.text and ans.intent == "count"


def test_show_all_truck_events(demo):
    ans = demo.ask("show all truck events")
    assert ans.intent == "events" and len(ans.frame_ids) == 5


def test_time_window_question(demo):
    ans = demo.ask("What happened between 00:00 and 01:00?")
    assert ans.frame_ids == [1, 2, 3, 4]


def test_zone_question(demo):
    assert "storage shed" in demo.ask("anything at the storage shed?").text


def test_alert_question_with_time_filter(demo):
    txt = demo.ask("any alerts at night?").text
    assert "Person loitering at main gate" in txt and "Blue Ford" not in txt


def test_objects_question(demo):
    txt = demo.ask("What objects were in the video?").text
    for needle in ["Blue Ford F150", "Red Toyota Camry", "White Van", "Dog", "Person"]:
        assert needle in txt


def test_recommendations_sorted_by_severity(demo):
    txt = demo.ask("what should I do?").text
    assert txt.index("CRITICAL") < txt.index("HIGH") < txt.index("MEDIUM")


def test_one_sentence_summary(demo):
    s = demo.summary_one_line()
    assert s.count("\n") == 0 and "21 frames" in s and "intrusion" in s


def test_fallback_when_nothing_matches(demo):
    assert "couldn't find" in demo.ask("quantum chromodynamics").text.lower()


def test_empty_agent_is_safe():
    a = SecurityAnalystAgent()
    assert "not analysed" in a.ask("anything?").text
    assert "No frames" in a.summary_one_line()


def test_invalid_frames_are_skipped_not_fatal():
    a = SecurityAnalystAgent()
    good = {"frame_id": 1, "timestamp": "2026-12-02T10:00:00", "description": "Empty driveway",
            "telemetry": {"location": "driveway"}}
    bad = [{"frame_id": 2}, {"frame_id": 3, "timestamp": "nonsense", "description": "x", "telemetry": {"location": "a"}},
           {"frame_id": 4, "timestamp": "2026-12-02T10:00:00", "description": "x",
            "telemetry": {"location": "a", "battery": "full"}}, "not-a-dict"]
    out = a.ingest([good, *bad])
    assert len(out) == 1 and len(a.errors) == 4


def test_out_of_order_frames_do_not_crash(mf):
    a = SecurityAnalystAgent()
    a.ingest([mf(2, "10:05", "Red sedan parked at driveway"), mf(1, "10:00", "Red sedan enters main gate")])
    assert a.index.count_frames() == 2


def test_dynamic_emergency_sequence(mf):
    """Quiet patrol -> sudden fire: the agent must escalate on the very frame it appears."""
    a = SecurityAnalystAgent()
    for i, t in enumerate(["13:00", "13:05", "13:10"], 1):
        assert a.process_frame(mf(i, t, "Empty driveway")).alerts == []
    r = a.process_frame(mf(4, "13:15", "Flames visible near storage shed"))
    assert r.alerts[0].severity == Severity.CRITICAL


def test_llm_backend_is_used_for_open_questions(demo):
    class Fake:
        def complete(self, system, user): return "FAKE:" + user.splitlines()[0]
    demo.llm = Fake()
    assert demo.ask("is the property safe overall").text.startswith("FAKE:")


def test_cli_demo_runs(capsys):
    main(["demo"])
    out = capsys.readouterr().out
    assert "ALERT [HIGH] Person loitering at main gate, 00:01" in out and "VIDEO SUMMARY" in out


def test_cli_custom_scenario_file(tmp_path, capsys):
    p = tmp_path / "s.json"; write_demo_json(p)
    main(["--scenario", str(p), "query", "--object", "truck"])
    assert "-- 5 row(s)" in capsys.readouterr().out
