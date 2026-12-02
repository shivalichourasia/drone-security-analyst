"""QA 5 - scalability: ingest a big stream, queries must stay fast."""
import time

from drone_agent import SecurityAnalystAgent
from drone_agent.simulator import build_stress_scenario


def test_20k_frames_ingest_and_query():
    frames = build_stress_scenario(20_000)
    a = SecurityAnalystAgent()
    t0 = time.perf_counter(); a.ingest(frames); ingest_s = time.perf_counter() - t0
    assert a.index.count_frames() == 20_000
    t0 = time.perf_counter()
    for _ in range(50):
        a.index.detections(obj="truck", tod_from="08:00", tod_to="09:00")
        a.index.search_text("loitering")
    per_query_ms = (time.perf_counter() - t0) / 100 * 1000
    print(f"\nSCALE: ingest {ingest_s:.2f}s ({20000/ingest_s:.0f} frames/s), avg query {per_query_ms:.2f} ms")
    assert ingest_s < 60 and per_query_ms < 100
