"""QA 3 - frame indexing: queryable by time, object, zone, text; idempotent; persistent."""
from datetime import datetime

from drone_agent import SecurityAnalystAgent
from drone_agent.simulator import build_demo_scenario


def test_all_frames_indexed(demo):
    assert demo.index.count_frames() == len(build_demo_scenario())


def test_query_by_object_truck(demo):
    rows = demo.index.detections(obj="truck")
    assert len(rows) == 5 and {r["label"] for r in rows} == {"blue ford f150"}


def test_object_aliases_and_plurals(demo):
    assert len(demo.index.detections(obj="trucks")) == len(demo.index.detections(obj="pickup")) == 5
    assert len(demo.index.detections(obj="people")) == len(demo.index.detections(obj="person"))
    assert {r["label"] for r in demo.index.detections(obj="vehicles")} >= {"blue ford f150", "red toyota camry"}


def test_query_by_absolute_time_range(demo):
    rows = demo.index.frames(datetime(2026, 12, 2, 8, 0), datetime(2026, 12, 2, 9, 0))
    assert [r["frame_id"] for r in rows] == [7, 8]


def test_time_of_day_window_wrapping_midnight(demo):
    rows = demo.index.frames(tod_from="22:00", tod_to="02:00")
    assert {r["frame_id"] for r in rows} == {1, 2, 3, 4, 5, 19, 20, 21}


def test_query_by_zone_and_activity(demo):
    assert len(demo.index.detections(zone="garage")) == 2
    assert [r["frame_id"] for r in demo.index.detections(obj="truck", activity="enter")] == [7, 11]


def test_combined_filters(demo):
    rows = demo.index.detections(obj="person", tod_from="00:00", tod_to="01:00", zone="main gate")
    assert len(rows) == 3


def test_full_text_search(demo):
    assert [r["frame_id"] for r in demo.index.search_text("crowbar")] == [20]
    assert len(demo.index.search_text("ford f150")) == 5
    assert demo.index.search_text("") == []
    assert demo.index.search_text('"; DROP TABLE frames; --') == []      # injection-safe


def test_reingest_is_idempotent(mf):
    a = SecurityAnalystAgent()
    f = mf(1, "12:00", "Blue Ford F150 spotted at garage")
    a.index.add(f, a.extractor.extract(f)); a.index.add(f, a.extractor.extract(f))
    assert a.index.count_frames() == 1 and len(a.index.detections()) == 1
    assert len(a.index.search_text("ford")) == 1


def test_persistence_roundtrip(tmp_path, mf):
    db = str(tmp_path / "x.db")
    a = SecurityAnalystAgent(db_path=db)
    a.process_frame(mf(1, "00:01", "Person loitering near main gate"))
    a.index.db.close()
    b = SecurityAnalystAgent(db_path=db)
    assert b.index.count_frames() == 1 and len(b.index.alerts()) == 1


def test_semantic_search_bridges_vocabulary(demo):
    hits = [f for f, _ in demo.semantic.search("pickup")]
    assert 7 in hits and 12 in hits
    assert demo.semantic.search("someone trying to break in with a tool")[0][0] == 20
