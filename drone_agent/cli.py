"""Command line interface.

  python -m drone_agent.cli demo                 # full walkthrough on the built-in day
  python -m drone_agent.cli ask "show all truck events"
  python -m drone_agent.cli query --object truck
  python -m drone_agent.cli query --between 00:00-01:00
  python -m drone_agent.cli report
  python -m drone_agent.cli chat                 # interactive follow-up Q&A
Add --scenario file.json to use your own frames and --db drone.db to persist the index.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import List

from .agent import SecurityAnalystAgent
from .llm import AnthropicLLM
from .models import Frame, Severity
from .simulator import build_demo_scenario


def load_frames(path: str | None) -> List[dict] | List[Frame]:
    if not path:
        return build_demo_scenario()
    return json.loads(Path(path).read_text())


def build_agent(args) -> SecurityAnalystAgent:
    llm = None
    if getattr(args, "llm", False):
        llm = AnthropicLLM()
    agent = SecurityAnalystAgent(db_path=getattr(args, "db", None) or ":memory:", llm=llm)
    agent.ingest(load_frames(getattr(args, "scenario", None)))
    return agent


def hr(title: str) -> None:
    print(f"\n{'=' * 8} {title} {'=' * (60 - len(title))}")


def cmd_demo(args) -> None:
    agent = SecurityAnalystAgent(db_path=args.db or ":memory:", llm=AnthropicLLM() if args.llm else None)
    hr("1. LIVE PROCESSING  (telemetry + frame -> log + alerts)")
    for r in agent.ingest(load_frames(args.scenario)):
        f = r.frame
        t = f.telemetry
        print(f"\nFrame {f.frame_id:>2} | {f.ts:%H:%M} | drone@{t.location} alt={t.altitude:.0f}m bat={t.battery:.0f}%")
        print(f"  VLM : {f.description}")
        for line in r.log:
            print(f"  LOG : {line}")
        for a in r.alerts:
            print(f"  >>> ALERT [{a.severity.name}] {a.message}")
    hr("2. INDEXED FRAME QUERIES")
    for q in ["show all truck events", "What happened between 00:00 and 01:00?", "anything at the storage shed"]:
        print(f"\nQ: {q}\n{agent.ask(q).text}")
    hr("3. CONTEXT-AWARE FOLLOW-UP Q&A")
    for q in ["How many times did the blue ford f150 enter today?", "What objects were in the video?",
              "Any suspicious activity?", "What should I do?"]:
        a = agent.ask(q)
        print(f"\nQ: {q}\n{a.text}")
    hr("4. VIDEO SUMMARY")
    print(agent.summary_one_line())
    hr("5. SEMANTIC FRAME SEARCH")
    print(agent.ask("someone trying to break in with a tool").text)
    if agent.errors:
        print("\nSkipped invalid frames:", agent.errors)


def cmd_ask(args) -> None:
    print(build_agent(args).ask(args.question).text)


def cmd_query(args) -> None:
    agent = build_agent(args)
    tf = tt = None
    if args.between:
        tf, tt = args.between.split("-")
    rows = agent.index.detections(obj=args.object, zone=args.zone, activity=args.activity, tod_from=tf, tod_to=tt)
    for r in rows:
        print(f"{r['ts'][11:16]}  {r['display']:<20} {r['activity']:<8} {r['zone']:<14} frame {r['frame_id']}")
    print(f"-- {len(rows)} row(s)")


def cmd_report(args) -> None:
    print(build_agent(args).report())


def cmd_chat(args) -> None:
    agent = build_agent(args)
    print("Drone Security Analyst - ask about the day (empty line to quit).")
    while True:
        try:
            q = input("you> ").strip()
        except EOFError:
            break
        if not q:
            break
        print(agent.ask(q).text, "\n")


def main(argv=None) -> None:
    p = argparse.ArgumentParser(prog="drone_agent", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--scenario", help="JSON file of frames (default: built-in demo day)")
    p.add_argument("--db", help="SQLite path to persist the frame index (default: in-memory)")
    p.add_argument("--llm", action="store_true", help="use Anthropic LLM for open-ended questions (needs API key)")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("demo").set_defaults(fn=cmd_demo)
    a = sub.add_parser("ask"); a.add_argument("question"); a.set_defaults(fn=cmd_ask)
    q = sub.add_parser("query")
    q.add_argument("--object"); q.add_argument("--zone"); q.add_argument("--activity")
    q.add_argument("--between", help="HH:MM-HH:MM time-of-day window (may wrap midnight)")
    q.set_defaults(fn=cmd_query)
    sub.add_parser("report").set_defaults(fn=cmd_report)
    sub.add_parser("chat").set_defaults(fn=cmd_chat)
    args = p.parse_args(argv)
    args.fn(args)


if __name__ == "__main__":
    main()
