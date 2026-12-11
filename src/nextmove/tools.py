"""Read tools.

The brief for this hackathon is explicit: the agent must use at least one read tool to
check the source document or the previous state before it decides. These are those tools.
Each one is a plain function with a JSON-serialisable result, so the same functions can be
handed to Deep Agents unchanged (see deep_engine.py) or called directly by the offline
engine used for reproducible runs.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Callable

from .models import Opportunity, Profile
from .store import Ledger


class ToolBox:
    def __init__(
        self,
        *,
        sources_dir: str | Path,
        profile: Profile,
        ledger: Ledger,
        artifacts_dir: str | Path,
        trace: Callable[[str, dict[str, Any]], None] | None = None,
    ) -> None:
        self.sources_dir = Path(sources_dir)
        self.profile = profile
        self.ledger = ledger
        self.artifacts_dir = Path(artifacts_dir)
        self._trace = trace
        self.steps: list[dict[str, Any]] = []

    def _log(self, name: str, args: dict[str, Any], result: Any) -> None:
        self.steps.append({"tool": name, "args": args, "result": result})
        if self._trace:
            self._trace(name, {"args": args, "result": result})

    # ------------------------------------------------------------------ read tools
    def read_source(self, opportunity_id: str) -> dict[str, Any]:
        """Open the announcement document itself and return its text.

        Live mode would fetch source_url here. For reproducible runs the same document is
        read from data/sources/<id>.json, which is byte-identical to what was fetched.
        """
        path = self.sources_dir / f"{opportunity_id}.json"
        if not path.exists():
            result = {"found": False, "opportunity_id": opportunity_id}
            self._log("read_source", {"opportunity_id": opportunity_id}, result)
            return result
        data = json.loads(path.read_text(encoding="utf-8"))
        result = {
            "found": True,
            "opportunity_id": opportunity_id,
            "title": data.get("title"),
            "deadline": data.get("deadline"),
            "requirements": data.get("requirements", []),
            "eligibility": data.get("eligibility", {}),
            "body_excerpt": (data.get("body") or "")[:600],
            "source_url": data.get("source_url"),
        }
        self._log("read_source", {"opportunity_id": opportunity_id}, result)
        return result

    def read_profile(self) -> dict[str, Any]:
        p = self.profile
        result = {
            "name": p.name,
            "age": p.age,
            "student_status": p.student_status,
            "region": p.region,
            "goals": p.goals,
            "interests": p.interests,
            "avoid": p.avoid,
            "weekly_hours": p.weekly_hours,
            "max_open_items": p.max_open_items,
        }
        self._log("read_profile", {}, result)
        return result

    def read_ledger(self, opportunity_id: str) -> dict[str, Any]:
        result = {
            "opportunity_id": opportunity_id,
            "seen_before": self.ledger.seen(opportunity_id),
            "last_version": self.ledger.last_version(opportunity_id),
            "application_status": self.ledger.application_status(opportunity_id),
            "open_applications": self.ledger.open_application_count(),
        }
        self._log("read_ledger", {"opportunity_id": opportunity_id}, result)
        return result

    def find_same_event(self, opportunity: Opportunity) -> dict[str, Any]:
        rows = self.ledger.find_by_fingerprint(opportunity.fingerprint())
        result = {
            "fingerprint": opportunity.fingerprint(),
            "matches": [
                {"id": r["id"], "source": r["source"], "title": r["title"]} for r in rows
            ],
        }
        self._log("find_same_event", {"opportunity_id": opportunity.id}, result)
        return result

    def read_past_decisions(self, keyword: str = "") -> dict[str, Any]:
        items = self.ledger.decisions()
        if keyword:
            items = [d for d in items if keyword.lower() in json.dumps(d, ensure_ascii=False).lower()]
        result = {"count": len(items), "recent": items[-5:]}
        self._log("read_past_decisions", {"keyword": keyword}, result)
        return result

    # ----------------------------------------------------------------- write tools
    def write_artifact(self, name: str, text: str) -> dict[str, Any]:
        """Write a ready-to-use file (draft, calendar entry, checklist)."""
        self.artifacts_dir.mkdir(parents=True, exist_ok=True)
        path = self.artifacts_dir / name
        path.write_text(text, encoding="utf-8")
        result = {"path": str(path), "bytes": len(text.encode("utf-8"))}
        self._log("write_artifact", {"name": name}, result)
        return result

    def request_approval(
        self, approval_id: str, opportunity_id: str, action: str, payload: dict[str, Any]
    ) -> dict[str, Any]:
        """Put an outward-facing action in the queue. Nothing leaves the machine until the
        person answers, and a rejection is remembered so the same thing is never asked twice."""
        self.ledger.create_approval(approval_id, opportunity_id, action, payload)
        result = {"approval_id": approval_id, "action": action, "status": "pending"}
        self._log("request_approval", {"approval_id": approval_id, "action": action}, result)
        return result

    # ------------------------------------------------------------------ langchain
    def as_langchain_tools(self) -> list[Callable[..., Any]]:
        """Expose the read tools to Deep Agents with docstrings as their descriptions."""
        return [
            self.read_source,
            self.read_profile,
            self.read_ledger,
            self.find_same_event,
            self.read_past_decisions,
            self.write_artifact,
            self.request_approval,
        ]
