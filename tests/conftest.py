import sys
from datetime import datetime
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from drone_agent import Frame, SecurityAnalystAgent, Telemetry  # noqa: E402
from drone_agent.simulator import build_demo_scenario  # noqa: E402


def make_frame(fid, hhmm, desc, loc="main gate", day="2026-12-02", **tel):
    return Frame(fid, datetime.fromisoformat(f"{day}T{hhmm}:00"), desc, Telemetry(loc, **tel))


@pytest.fixture
def mf():
    return make_frame


@pytest.fixture
def agent():
    return SecurityAnalystAgent()


@pytest.fixture
def demo():
    a = SecurityAnalystAgent()
    a.ingest(build_demo_scenario())
    return a
