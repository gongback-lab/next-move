"""Tools the agent can call.

The brief for this hackathon is explicit: the agent must use at least one read tool to
check the source document or the previous state before it decides, and every outward-facing
action waits for the person's approval. These are those tools.

Each one is a plain function with a JSON-serialisable result and an explicit argument schema,
so the same functions can be handed to Deep Agents unchanged (see deep_engine.py) or called
directly by the offline engine used for reproducible runs.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Callable

from pydantic import BaseModel, Field

from .models import Opportunity, Profile
from .store import Ledger


class ReadSourceArgs(BaseModel):
    opportunity_id: str = Field(description="공고 ID (예: contest-youth-ai-2027)")


class NoArgs(BaseModel):
    pass


class ReadLedgerArgs(BaseModel):
    opportunity_id: str = Field(description="장부에서 확인할 공고 ID")


class FindSameEventArgs(BaseModel):
    opportunity_id: str = Field(description="다른 출처에서 같은 공고인지 확인할 공고 ID")


class ReadPastDecisionsArgs(BaseModel):
    keyword: str = Field(default="", description="판단 기록에서 찾을 단어 (비우면 최근 5건)")


class WriteArtifactArgs(BaseModel):
    name: str = Field(description="저장할 파일 이름 (예: draft_contest-youth-ai-2027.md)")
    text: str = Field(description="파일 내용 전체. 사람이 바로 열어 쓸 수 있어야 합니다.")


class RequestApprovalArgs(BaseModel):
    approval_id: str = Field(description="승인 요청 ID (예: ap-01)")
    opportunity_id: str = Field(description="대상 공고 ID")
    action: str = Field(description="바깥으로 나가는 행동 (예: submit_application)")
    payload: dict[str, Any] = Field(
        default_factory=dict, description="승인 화면에 보여 줄 값 (접수 링크, 제출물, 마감)"
    )


class WriteDecisionArgs(BaseModel):
    verdict: str = Field(description="act | silent | decline | defer 중 하나")
    reason_code: str = Field(description="짧은 영문 코드 (예: NEW_MATCH_PREPARED)")
    reason: str = Field(description="한국어 한두 문장")
    evidence: list[str] = Field(default_factory=list, description="원문·장부에서 확인한 근거")
    artifacts: list[str] = Field(default_factory=list, description="만든 파일 경로")


class ToolBox:
    def __init__(
        self,
        *,
        sources_dir: str | Path,
        profile: Profile,
        ledger: Ledger,
        artifacts_dir: str | Path,
        trace: Callable[[str, dict[str, Any]], None] | None = None,
        workspace: str | Path | None = None,
    ) -> None:
        self.sources_dir = Path(sources_dir)
        self.profile = profile
        self.ledger = ledger
        self.artifacts_dir = Path(artifacts_dir)
        self.workspace = Path(workspace) if workspace else self.artifacts_dir.parent
        self._trace = trace
        self.steps: list[dict[str, Any]] = []

    def _log(self, name: str, args: dict[str, Any], result: Any) -> None:
        self.steps.append({"tool": name, "args": args, "result": result})
        if self._trace:
            self._trace(name, {"args": args, "result": result})

    # ------------------------------------------------------------------ read tools
    def read_source(self, opportunity_id: str) -> dict[str, Any]:
        """공고 원문을 직접 열어 제목·마감·자격·제출물을 확인합니다.

        이벤트에 실린 값과 원문이 다르면 원문이 기준입니다.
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
            "org": data.get("org"),
            "deadline": data.get("deadline"),
            "requirements": data.get("requirements", []),
            "eligibility": data.get("eligibility", {}),
            "body_excerpt": (data.get("body") or "")[:600],
            "source_url": data.get("source_url"),
        }
        self._log("read_source", {"opportunity_id": opportunity_id}, result)
        return result

    def read_profile(self) -> dict[str, Any]:
        """이 비서가 돕는 사람의 조건(나이·재학·지역·관심·주당 시간)을 읽습니다."""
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
        """장부에서 이미 본 공고인지, 이미 신청했는지, 진행 중인 건수를 확인합니다."""
        result = {
            "opportunity_id": opportunity_id,
            "seen_before": self.ledger.seen(opportunity_id),
            "last_version": self.ledger.last_version(opportunity_id),
            "application_status": self.ledger.application_status(opportunity_id),
            "open_applications": self.ledger.open_application_count(),
        }
        self._log("read_ledger", {"opportunity_id": opportunity_id}, result)
        return result

    def find_same_event(self, opportunity_id: str | Opportunity) -> dict[str, Any]:
        """다른 사이트에서 온 같은 공고인지(기관·제목·마감 지문) 장부와 대조합니다."""
        if isinstance(opportunity_id, Opportunity):
            target: Opportunity | None = opportunity_id
            opportunity_id = opportunity_id.id
        else:
            data = None
            path = self.sources_dir / f"{opportunity_id}.json"
            if path.exists():
                data = json.loads(path.read_text(encoding="utf-8"))
            target = Opportunity.from_dict(data) if data else None
        if target is None:
            result = {"opportunity_id": opportunity_id, "matches": [], "fingerprint": None}
            self._log("find_same_event", {"opportunity_id": opportunity_id}, result)
            return result
        rows = self.ledger.find_by_fingerprint(target.fingerprint())
        result = {
            "opportunity_id": opportunity_id,
            "fingerprint": target.fingerprint(),
            "matches": [
                {"id": r["id"], "source": r["source"], "title": r["title"]} for r in rows
            ],
        }
        self._log("find_same_event", {"opportunity_id": opportunity_id}, result)
        return result

    def read_past_decisions(self, keyword: str = "") -> dict[str, Any]:
        """과거 판단 기록을 읽어 같은 이유로 다시 묻지 않도록 확인합니다."""
        items = self.ledger.decisions()
        if keyword:
            items = [d for d in items if keyword.lower() in json.dumps(d, ensure_ascii=False).lower()]
        result = {"count": len(items), "recent": items[-5:]}
        self._log("read_past_decisions", {"keyword": keyword}, result)
        return result

    # ----------------------------------------------------------------- write tools
    def write_artifact(self, name: str, text: str) -> dict[str, Any]:
        """사람이 바로 쓸 수 있는 결과물(지원 초안·캘린더·체크리스트)을 파일로 남깁니다."""
        self.artifacts_dir.mkdir(parents=True, exist_ok=True)
        path = self.artifacts_dir / name
        path.write_text(text, encoding="utf-8")
        result = {"path": str(path), "bytes": len(text.encode("utf-8"))}
        self._log("write_artifact", {"name": name}, result)
        return result

    def request_approval(
        self, approval_id: str, opportunity_id: str, action: str, payload: dict[str, Any] | None = None
    ) -> dict[str, Any]:
        """바깥으로 나가는 행동(접수·메일·게시)을 승인 대기열에 올립니다.

        승인 전에는 아무것도 나가지 않습니다. 거절은 기록되어 같은 건을 다시 묻지 않습니다.
        """
        self.ledger.create_approval(approval_id, opportunity_id, action, payload or {})
        result = {"approval_id": approval_id, "action": action, "status": "pending"}
        self._log("request_approval", {"approval_id": approval_id, "action": action}, result)
        return result

    def write_decision(
        self,
        verdict: str,
        reason_code: str,
        reason: str,
        evidence: list[str] | None = None,
        artifacts: list[str] | None = None,
    ) -> dict[str, Any]:
        """최종 판단을 decision.json으로 남깁니다. 마지막에 한 번 호출합니다."""
        if verdict not in {"act", "silent", "decline", "defer"}:
            return {"error": "verdict must be act|silent|decline|defer", "saved": False}
        self.workspace.mkdir(parents=True, exist_ok=True)
        path = self.workspace / "decision.json"
        payload = {
            "verdict": verdict,
            "reason_code": reason_code,
            "reason": reason,
            "evidence": list(evidence or []),
            "artifacts": list(artifacts or []),
        }
        path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        result = {"saved": True, "path": str(path), "verdict": verdict}
        self._log("write_decision", {"verdict": verdict, "reason_code": reason_code}, result)
        return result

    # ------------------------------------------------------------------ langchain
    def as_langchain_tools(self) -> list[Any]:
        """Expose the same functions to Deep Agents with explicit argument schemas."""
        from langchain_core.tools import StructuredTool

        specs = [
            (self.read_source, "read_source", ReadSourceArgs),
            (self.read_profile, "read_profile", NoArgs),
            (self.read_ledger, "read_ledger", ReadLedgerArgs),
            (self.find_same_event, "find_same_event", FindSameEventArgs),
            (self.read_past_decisions, "read_past_decisions", ReadPastDecisionsArgs),
            (self.write_artifact, "write_artifact", WriteArtifactArgs),
            (self.request_approval, "request_approval", RequestApprovalArgs),
            (self.write_decision, "write_decision", WriteDecisionArgs),
        ]
        tools: list[Any] = []
        for fn, name, schema in specs:
            tools.append(
                StructuredTool.from_function(
                    func=fn,
                    name=name,
                    description=(fn.__doc__ or name).strip(),
                    args_schema=schema,
                )
            )
        return tools
