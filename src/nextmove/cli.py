"""Command line: replay the reference scenarios, or run one event through Deep Agents."""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path

from .engine import Runner, default_paths
from .models import Event

ROOT = Path(__file__).resolve().parents[2]


def _runner(root: Path, reset: bool = False, run_name: str | None = None) -> Runner:
    paths = default_paths(root)
    state = Path(paths["ledger_path"]).parent
    if run_name:
        state = state / "runs" / run_name
        paths = {
            "profile_path": paths["profile_path"],
            "sources_dir": paths["sources_dir"],
            "ledger_path": state / "ledger.sqlite3",
            "artifacts_dir": state / "outbox",
            "trace_path": state / "trace.jsonl",
        }
    if reset and state.exists():
        shutil.rmtree(state)
    return Runner(**paths)


def cmd_replay(args: argparse.Namespace) -> int:
    root = Path(args.root)
    scenarios = (
        sorted((root / "scenarios").glob("*.json"))
        if args.all
        else [Path(args.scenario)]
    )
    if not scenarios:
        print("no scenario files", file=sys.stderr)
        return 2
    total: dict[str, int] = {"act": 0, "silent": 0, "decline": 0, "defer": 0}
    for path in scenarios:
        data = json.loads(path.read_text(encoding="utf-8"))
        events = {e["id"]: Event.from_dict(e) for e in data["events"]}
        # Each reference scenario gets its own ledger so that the reason it was written
        # for is the reason it shows. A real timeline is cumulative; see --keep-state.
        runner = _runner(root, reset=not args.keep_state, run_name=None if args.keep_state else path.stem)
        print(f"\n=== {path.stem} — {data.get('title', '')}")
        for event in events.values():
            decision = runner.run(event)
            total[decision.verdict] = total.get(decision.verdict, 0) + 1
            mark = {"act": "ACT", "silent": "…", "decline": "DECLINE", "defer": "DEFER"}[decision.verdict]
            print(f"  [{mark}] {decision.reason_code:<28} {decision.reason}")
            notice = runner.notice(decision, events)
            if notice:
                print("      " + notice.replace("\n", "\n      "))
            if decision.artifacts:
                for art in decision.artifacts:
                    print(f"      file: {art}")
    print(f"\ntotal: {total}")
    print(f"state: {default_paths(root)['ledger_path'].parent}")
    return 0


def cmd_deep(args: argparse.Namespace) -> int:
    from .deep_engine import run_deep

    root = Path(args.root)
    runner = _runner(root)
    data = json.loads(Path(args.scenario).read_text(encoding="utf-8"))
    event = Event.from_dict(data["events"][0])
    decision = run_deep(
        event=event,
        tools=runner.tools,
        policy=runner.policy,
        workspace=root / "state" / "deep",
    )
    print(json.dumps(decision.to_dict(), ensure_ascii=False, indent=2))
    return 0


def cmd_report(args: argparse.Namespace) -> int:
    root = Path(args.root)
    paths = default_paths(root)
    from .store import Ledger

    ledger = Ledger(paths["ledger_path"])
    decisions = ledger.decisions()
    counts: dict[str, int] = {}
    for d in decisions:
        counts[d["verdict"]] = counts.get(d["verdict"], 0) + 1
    print(json.dumps({"decisions": len(decisions), "by_verdict": counts}, ensure_ascii=False, indent=2))
    for d in decisions:
        print(f"{d['decided_at'][:16]} {d['verdict']:<8} {d['reason_code']:<28} {d['reason']}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="nextmove")
    parser.add_argument("--root", default=str(ROOT))
    sub = parser.add_subparsers(dest="command", required=True)

    p_replay = sub.add_parser("replay", help="replay scenarios through the offline engine")
    p_replay.add_argument("scenario", nargs="?")
    p_replay.add_argument("--all", action="store_true")
    p_replay.add_argument("--keep-state", action="store_true")
    p_replay.set_defaults(func=cmd_replay)

    p_deep = sub.add_parser("deep", help="run one event through Deep Agents")
    p_deep.add_argument("scenario")
    p_deep.set_defaults(func=cmd_deep)

    p_report = sub.add_parser("report", help="print every decision on record")
    p_report.set_defaults(func=cmd_report)

    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
