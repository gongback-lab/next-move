"""The decision gates.

Order matters. Each gate exists because the person would be annoyed if the agent got past
it: a second notice for the same contest, an application for something they cannot enter,
work started in a week they are already full, or an email sent without their answer.

The gates are deterministic on purpose. The model's job (see deep_engine.py) is to read the
source, pick up what changed, and write the artifact; the gates keep it from acting when it
should not, which is the half of the brief that is easiest to get wrong.
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta
from typing import Any

from . import drafts
from .models import Decision, Event, Opportunity, Profile, now
from .store import Ledger
from .tools import ToolBox

AVOID_CODE = "PREFERENCE_AVOID"
INTEREST_MIN_HITS = 1

# '공모전' is not a taste. If every interest is a bucket name, every bucket matches, and
# the agent ends up announcing everything - which is the same as announcing nothing.
GENERIC_WORDS = {"공모전", "해커톤", "체험단", "설문", "모집", "이벤트", "contest", "hackathon"}


class Policy:
    def __init__(
        self,
        *,
        profile: Profile,
        ledger: Ledger,
        tools: ToolBox,
        clock=now,
    ) -> None:
        self.profile = profile
        self.ledger = ledger
        self.tools = tools
        self.clock = clock

    # ------------------------------------------------------------------ entry point
    def evaluate(self, event: Event) -> Decision:
        if event.type == "opportunity.new":
            return self._new(event)
        if event.type == "opportunity.updated":
            return self._updated(event)
        if event.type == "approval.result":
            return self._approval_result(event)
        if event.type == "mail.received":
            return self._mail(event)
        if event.type == "calendar.changed":
            return self._silent(event, "CALENDAR_CHANGE_NOTED", "일정 변경만으로는 할 일이 생기지 않습니다.")
        return self._silent(event, "NOTHING_DUE", "확인할 새 사실이 없습니다.")

    # ------------------------------------------------------------------- new item
    def _new(self, event: Event) -> Decision:
        opp = Opportunity.from_dict(event.payload["opportunity"])
        source = self.tools.read_source(opp.id)
        evidence = [f"원문 {opp.source_url}" if opp.source_url else f"원문 {opp.id}"]

        # The document is the authority. If the event and the document disagree, the
        # document wins and the difference is recorded.
        if source.get("found") and source.get("deadline"):
            doc_deadline = source["deadline"]
            if str(doc_deadline) != opp.deadline.isoformat():
                opp.deadline = _parse(doc_deadline)
                evidence.append(f"이벤트의 마감({doc_deadline})과 원문을 대조해 원문 기준으로 확정")

        ledger_state = self.tools.read_ledger(opp.id)
        if ledger_state["seen_before"] and ledger_state["last_version"] == opp.version():
            return self._silent(event, "DUPLICATE_SEEN", "같은 공고를 이미 확인했습니다.", opp=opp, evidence=evidence)

        same = self.tools.find_same_event(opp)
        others = [m for m in same["matches"] if m["id"] != opp.id]
        if others:
            return self._silent(
                event,
                "DUPLICATE_CROSS_SOURCE",
                f"같은 공고가 이미 다른 출처({others[0]['source']})로 들어와 있습니다.",
                opp=opp,
                evidence=evidence + [f"동일 지문: {others[0]['id']}"],
            )

        if ledger_state["application_status"] in ("submitted", "approved"):
            return self._silent(event, "ALREADY_APPLIED", "이미 신청한 건입니다.", opp=opp, evidence=evidence)

        if opp.deadline <= self.clock():
            return self._silent(event, "CLOSED", "마감이 지난 공고입니다.", opp=opp, evidence=evidence)

        ineligible = self._eligibility_problem(opp)
        if ineligible:
            code, why = ineligible
            return self._decline(event, code, why, opp=opp, evidence=evidence)

        if self._avoids(opp):
            return self._decline(
                event, AVOID_CODE, "피하고 싶다고 해 둔 주제와 겹칩니다.", opp=opp, evidence=evidence
            )

        hits = self._interest_hits(opp)
        if hits < INTEREST_MIN_HITS:
            return self._silent(
                event,
                "NO_MATCH",
                "관심 분야·목표와 겹치는 부분이 없어 알리지 않습니다.",
                opp=opp,
                evidence=evidence,
            )
        evidence.append(f"관심 키워드 {hits}개 일치")

        capacity = self._capacity_problem(opp, ledger_state["open_applications"])
        if capacity:
            return self._defer(event, "DEFER_CAPACITY", capacity, opp=opp, evidence=evidence)

        return self._act_new(opp, event, evidence)

    # ---------------------------------------------------------------- updated item
    def _updated(self, event: Event) -> Decision:
        opp = Opportunity.from_dict(event.payload["opportunity"])
        previous = event.payload.get("previous") or {}
        self.tools.read_source(opp.id)
        state = self.tools.read_ledger(opp.id)
        evidence = [f"원문 {opp.source_url}" if opp.source_url else f"원문 {opp.id}"]

        if not state["seen_before"]:
            return self._new(event)

        prev_deadline = _parse(previous["deadline"]) if previous.get("deadline") else None
        prev_requirements = previous.get("requirements") or []
        status = state["application_status"]

        if prev_deadline and opp.deadline < prev_deadline:
            note = self.tools.write_artifact(
                f"change_{opp.id}.md",
                drafts.change_note(
                    opp,
                    "마감",
                    prev_deadline.strftime("%Y-%m-%d %H:%M"),
                    opp.deadline.strftime("%Y-%m-%d %H:%M"),
                ),
            )
            decision = Decision(
                event_id=event.id,
                opportunity_id=opp.id,
                verdict="act",
                reason_code="DEADLINE_MOVED_EARLIER",
                reason="마감이 앞당겨졌습니다. 준비 일정을 당겨야 합니다.",
                evidence=evidence
                + [f"마감 {prev_deadline:%m-%d %H:%M} → {opp.deadline:%m-%d %H:%M}"],
                steps=self.tools_steps(),
                artifacts=[note["path"]],
            )
            self._record(opp, decision)
            return decision

        added = [r for r in opp.requirements if r not in prev_requirements]
        if added and status in ("submitted", "approved"):
            note = self.tools.write_artifact(
                f"change_{opp.id}.md",
                drafts.change_note(opp, "제출물", ", ".join(prev_requirements) or "없음", ", ".join(opp.requirements)),
            )
            decision = Decision(
                event_id=event.id,
                opportunity_id=opp.id,
                verdict="act",
                reason_code="REQUIREMENTS_CHANGED",
                reason="이미 신청한 건에 제출물 요건이 추가됐습니다.",
                evidence=evidence + [f"추가 요건: {', '.join(added)}"],
                steps=self.tools_steps(),
                artifacts=[note["path"]],
            )
            self._record(opp, decision)
            return decision

        if self._eligibility_problem(opp) and status in ("submitted", "approved"):
            code, why = self._eligibility_problem(opp)  # type: ignore[misc]
            return self._decline(event, "ELIGIBILITY_NARROWED", why, opp=opp, evidence=evidence)

        if prev_deadline and opp.deadline > prev_deadline:
            return self._silent(event, "DEADLINE_EXTENDED", "마감이 늘어나 지금 할 일은 없습니다.", opp=opp, evidence=evidence)

        return self._silent(event, "NO_MEANINGFUL_CHANGE", "준비에 영향을 주는 변화가 없습니다.", opp=opp, evidence=evidence)

    # ------------------------------------------------------------ approval result
    def _approval_result(self, event: Event) -> Decision:
        approval_id = event.payload["approval_id"]
        row = self.ledger.approval(approval_id)
        if row is None:
            return self._silent(event, "UNKNOWN_APPROVAL", "기록에 없는 승인 요청입니다.")
        if event.payload.get("result") == "approved":
            self.ledger.resolve_approval(approval_id, "approved")
            self.ledger.set_application(row["opportunity_id"], "submitted", note=f"approval {approval_id}")
            title = json.loads(row["payload"]).get("title", row["opportunity_id"])
            decision = Decision(
                event_id=event.id,
                opportunity_id=row["opportunity_id"],
                verdict="act",
                reason_code="OUTWARD_ACTION_EXECUTED",
                reason="승인을 받아 신청을 접수하고, 접수 사실을 기록했습니다.",
                evidence=[f"승인 {approval_id}", f"대상 {row['action']}"],
                pending_action={"title": title},
            )
            self.ledger.record_decision(decision)
            return decision
        self.ledger.resolve_approval(approval_id, "rejected")
        self.ledger.set_application(row["opportunity_id"], "rejected", note=f"approval {approval_id}")
        title = json.loads(row["payload"]).get("title", row["opportunity_id"])
        decision = Decision(
            event_id=event.id,
            opportunity_id=row["opportunity_id"],
            verdict="silent",
            reason_code="APPROVAL_REJECTED",
            reason="승인하지 않으셨으므로 보내지 않았고, 같은 건을 다시 묻지 않습니다.",
            evidence=[f"승인 {approval_id}", "거절 기록 저장"],
            pending_action={"title": title},
        )
        self.ledger.record_decision(decision)
        return decision

    # ----------------------------------------------------------------- mail input
    def _mail(self, event: Event) -> Decision:
        payload = event.payload
        opp_id = payload.get("opportunity_id")
        intent = payload.get("intent", "notice")
        if intent == "acceptance" and opp_id:
            opp = Opportunity.from_dict(payload["opportunity"])
            note = self.tools.write_artifact(
                f"acceptance_{opp.id}.md",
                f"""# 선정 안내 — {opp.title}

- 안내 출처: {payload.get('from', '메일')}
- 다음 할 일: 후기·결과물 마감 확인, 제출 형식 확인
- 원문: {opp.source_url}

메일 원문에서 마감과 요구사항을 확인한 뒤, 필요한 제출물만 준비하면 됩니다.
""",
            )
            decision = Decision(
                event_id=event.id,
                opportunity_id=opp.id,
                verdict="act",
                reason_code="ACCEPTANCE_PREPARED",
                reason="선정 안내가 와서 다음 단계를 정리했습니다.",
                evidence=[f"메일 {event.payload.get('message_id', '')}"],
                steps=self.tools_steps(),
                artifacts=[note["path"]],
            )
            self._record(opp, decision)
            return decision
        return self._silent(event, "MAIL_NO_ACTION", "이 메일로 달라지는 일이 없습니다.")

    # --------------------------------------------------------------------- gates
    def _eligibility_problem(self, opp: Opportunity) -> tuple[str, str] | None:
        el = opp.eligibility
        if el.min_age is not None and self.profile.age < el.min_age:
            return ("INELIGIBLE_AGE", f"만 {el.min_age}세 이상 대상입니다(현재 만 {self.profile.age}세).")
        if el.max_age is not None and self.profile.age > el.max_age:
            return ("INELIGIBLE_AGE", f"만 {el.max_age}세 이하 대상입니다(현재 만 {self.profile.age}세).")
        if el.student_only and self.profile.student_status not in ("enrolled", "graduated"):
            return ("INELIGIBLE_STUDENT", "재학생 전용 공고입니다.")
        if el.regions and self.profile.region not in el.regions:
            return ("INELIGIBLE_REGION", f"{', '.join(el.regions)} 지역 대상입니다.")
        if not opp.team_allowed and not self._solo_ok(opp):
            return ("INELIGIBLE_TEAM", "개인 참가가 열려 있지 않습니다.")
        return None

    def _solo_ok(self, opp: Opportunity) -> bool:
        return opp.eligibility.team_size[0] <= 1

    def _avoids(self, opp: Opportunity) -> bool:
        text = f"{opp.title} {opp.body}".lower()
        return any(word and word.lower() in text for word in self.profile.avoid)

    def _interest_hits(self, opp: Opportunity) -> int:
        text = f"{opp.title} {opp.body}".lower()
        words = [
            w.lower()
            for w in (*self.profile.interests, *self.profile.goals)
            if len(w) >= 2 and w.lower() not in GENERIC_WORDS
        ]
        return sum(1 for w in words if w in text)

    def _capacity_problem(self, opp: Opportunity, open_items: int) -> str | None:
        if open_items >= self.profile.max_open_items:
            return f"진행 중인 건이 {open_items}개로 한도({self.profile.max_open_items})에 닿았습니다."
        if opp.effort_hours and opp.effort_hours > self.profile.weekly_hours:
            return (
                f"필요한 시간이 약 {opp.effort_hours:g}시간으로 주당 여유({self.profile.weekly_hours:g}시간)를 넘습니다."
            )
        return None

    # ---------------------------------------------------------------- outcomes
    def _act_new(self, opp: Opportunity, event: Event, evidence: list[str]) -> Decision:
        draft_name = f"draft_{opp.id}.md"
        ics_name = f"deadline_{opp.id}.ics"
        calendar_note = "마감 24시간 전 알림을 캘린더에 넣었습니다."
        draft = self.tools.write_artifact(draft_name, drafts.application_draft(opp, self.profile, calendar_note))
        ics = self.tools.write_artifact(ics_name, drafts.calendar_ics(opp))

        approval = self.tools.request_approval(
            approval_id=f"ap-{opp.id}",
            opportunity_id=opp.id,
            action="submit_application",
            payload={
                "title": opp.title,
                "deadline": opp.deadline.isoformat(),
                "draft": draft["path"],
                "source_url": opp.source_url,
                "note": "접수는 승인 후에만 진행합니다.",
            },
        )

        decision = Decision(
            event_id=event.id,
            opportunity_id=opp.id,
            verdict="act",
            reason_code="NEW_MATCH_PREPARED",
            reason="관심 분야와 맞고 아직 신청 전이라 지원 초안과 일정을 준비했습니다. 접수는 승인 대기입니다.",
            evidence=evidence
            + [f"마감 {opp.deadline:%m-%d %H:%M}", f"제출물 {len(opp.requirements)}항목"],
            steps=self.tools_steps(),
            artifacts=[draft["path"], ics["path"]],
            approval_required=True,
            pending_action={
                "approval_id": approval["approval_id"],
                "action": "submit_application",
                "deadline": opp.deadline.isoformat(),
            },
            next_check=opp.deadline - timedelta(days=1),
        )
        self._record(opp, decision)
        return decision

    def _silent(
        self,
        event: Event,
        code: str,
        reason: str,
        *,
        opp: Opportunity | None = None,
        evidence: list[str] | None = None,
    ) -> Decision:
        decision = Decision(
            event_id=event.id,
            opportunity_id=opp.id if opp else event.payload.get("opportunity_id"),
            verdict="silent",
            reason_code=code,
            reason=reason,
            evidence=evidence or [],
            steps=self.tools_steps(),
        )
        if opp:
            self._record(opp, decision, record_decision=True)
        else:
            self.ledger.record_decision(decision)
        return decision

    def _decline(
        self,
        event: Event,
        code: str,
        reason: str,
        *,
        opp: Opportunity,
        evidence: list[str],
    ) -> Decision:
        decision = Decision(
            event_id=event.id,
            opportunity_id=opp.id,
            verdict="decline",
            reason_code=code,
            reason=reason,
            evidence=evidence,
            steps=self.tools_steps(),
        )
        self._record(opp, decision)
        return decision

    def _defer(
        self,
        event: Event,
        code: str,
        reason: str,
        *,
        opp: Opportunity,
        evidence: list[str],
    ) -> Decision:
        next_check = max(self.clock() + timedelta(days=2), opp.deadline - timedelta(days=3))
        decision = Decision(
            event_id=event.id,
            opportunity_id=opp.id,
            verdict="defer",
            reason_code=code,
            reason=f"{reason} 마감 사흘 전에 다시 확인합니다.",
            evidence=evidence,
            steps=self.tools_steps(),
            next_check=next_check,
        )
        self._record(opp, decision)
        return decision

    # ------------------------------------------------------------------ plumbing
    def _record(self, opp: Opportunity, decision: Decision, *, record_decision: bool = True) -> None:
        self.ledger.record_opportunity(opp)
        if record_decision:
            self.ledger.record_decision(decision)

    def tools_steps(self) -> list[dict[str, Any]]:
        return list(getattr(self.tools, "steps", []))


def _parse(value: str | datetime) -> datetime:
    if isinstance(value, datetime):
        return value
    return Opportunity.from_dict(
        {
            "id": "x",
            "source": "x",
            "title": "x",
            "deadline": value,
            "opened_at": value,
        }
    ).deadline
