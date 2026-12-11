"""The offline engine.

This is the runtime used for reproducible runs: the same event stream, the same tools, the
same gates, the same artifacts, with no model call and no network. deep_engine.py swaps this
loop for a Deep Agents graph without changing the tools or the policy.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import yaml

from .models import Decision, Event, Opportunity, Profile
from .policy import Policy
from .store import Ledger
from .tools import ToolBox
from .tracing import Tracer


class Runner:
    def __init__(
        self,
        *,
        profile_path: str | Path,
        sources_dir: str | Path,
        ledger_path: str | Path,
        artifacts_dir: str | Path,
        trace_path: str | Path,
    ) -> None:
        self.profile = Profile.from_dict(
            yaml.safe_load(Path(profile_path).read_text(encoding="utf-8"))
        )
        self.tracer = Tracer(trace_path)
        self.ledger = Ledger(ledger_path)
        self.tools = ToolBox(
            sources_dir=sources_dir,
            profile=self.profile,
            ledger=self.ledger,
            artifacts_dir=artifacts_dir,
            trace=self.tracer.tool,
        )
        self.policy = Policy(profile=self.profile, ledger=self.ledger, tools=self.tools)

    # ------------------------------------------------------------------------ run
    def run(self, event: Event) -> Decision:
        self.tools.steps = []
        self.tracer.event(
            {"id": event.id, "type": event.type, "at": event.at.isoformat(), "payload": event.payload}
        )
        decision = self.policy.evaluate(event)
        self.tracer.decision(decision.to_dict())
        return decision

    def replay(self, scenario_path: str | Path) -> list[Decision]:
        scenario = json.loads(Path(scenario_path).read_text(encoding="utf-8"))
        return [self.run(Event.from_dict(e)) for e in scenario["events"]]

    def ledger_title(self, opportunity_id: str) -> str:
        with self.ledger._connect() as conn:  # single lookup, no model call
            row = conn.execute(
                "SELECT title FROM opportunities WHERE id = ?", (opportunity_id,)
            ).fetchone()
        return row["title"] if row else opportunity_id

    # --------------------------------------------------------------------- output
    def notice(self, decision: Decision, events: dict[str, Event]) -> str:
        """The one message the person would see. Silent and declined items say nothing."""
        if decision.verdict == "silent":
            return ""
        event = events.get(decision.event_id)
        opp = None
        if event and event.payload.get("opportunity"):
            opp = Opportunity.from_dict(event.payload["opportunity"])
        title = ""
        if opp:
            title = opp.title
        elif event and event.payload.get("title"):
            title = event.payload["title"]
        elif decision.pending_action and decision.pending_action.get("title"):
            title = decision.pending_action["title"]
        elif decision.opportunity_id:
            title = self.ledger_title(decision.opportunity_id)
        lines = [f"[{decision.verdict.upper()}] {title}".rstrip(), f"이유: {decision.reason}"]
        if decision.artifacts:
            lines.append("준비한 파일: " + ", ".join(Path(a).name for a in decision.artifacts))
        if decision.approval_required:
            lines.append("바깥으로 나가는 접수는 승인을 기다립니다.")
        if decision.next_check:
            lines.append(f"다음 확인: {decision.next_check:%m-%d %H:%M}")
        return "\n".join(lines)


def default_paths(root: str | Path = ".") -> dict[str, str]:
    base = Path(root)
    return {
        "profile_path": base / "data" / "profile.yaml",
        "sources_dir": base / "data" / "sources",
        "ledger_path": base / "state" / "ledger.sqlite3",
        "artifacts_dir": base / "state" / "outbox",
        "trace_path": base / "state" / "trace.jsonl",
    }


__all__: list[Any] = ["Runner", "default_paths"]
