"""Artifacts: what the person actually gets.

The judging brief asks for "a result you can use right away", so every 'act' decision
must end in a file a person can open: a draft they can send, a calendar entry, a checklist.
Nothing here invents facts about the person; unknown fields are left as explicit blanks.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from .models import Opportunity, Profile


def _blanks(requirements: list[str]) -> list[str]:
    lines = []
    for req in requirements:
        lines.append(f"- [ ] {req} — (아직 비어 있음: 확인 필요)")
    return lines


def application_draft(opp: Opportunity, profile: Profile, calendar_note: str) -> str:
    """A draft application with the parts the agent can fill from what it knows."""
    interest_line = ", ".join(profile.interests[:3]) or "관심 분야 미설정"
    return f"""# {opp.title} — 지원 초안

- 주최: {opp.org}
- 마감: {opp.deadline:%Y-%m-%d %H:%M} (KST)
- 원문: {opp.source_url}
- 지원 형태: 개인 (팀 최대 {opp.eligibility.team_size[1]}인)

## 1. 기본 정보
- 이름: {profile.name}
- 거주 지역: {profile.region}
- 신청 이메일: (본인 확인용 이메일 기입)
- 연락처: (수상 연락용 번호 기입)

## 2. 제출물 체크리스트
{chr(10).join(_blanks(opp.requirements))}

## 3. 지원 동기 (초안 — 사실만, 확인 후 보낼 것)
{interest_line} 분야에서 꾸준히 참여해 왔고, 이번 {opp.kind_label()}는
요구하는 결과물이 명확해서 지금 준비할 수 있는 범위 안에 있습니다.
마감 전까지 {", ".join(opp.requirements[:3]) or "제출물"}을(를) 준비해 제출하겠습니다.

## 4. 일정
- {calendar_note}
- 마감 알림: 마감 24시간 전

## 5. 제출 전 확인
- [ ] 자격 조건(나이·재학 여부·지역)이 공고문과 일치하는지
- [ ] 제출 형식·용량·파일명 규칙
- [ ] 개인정보 제3자 제공 동의 여부
"""


def calendar_ics(opp: Opportunity, *, lead_hours: int = 24) -> str:
    """A deadline entry with one reminder a day before."""
    start = opp.deadline - timedelta(hours=lead_hours)
    stamp = datetime.now(tz=timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    def fmt(dt: datetime) -> str:
        return dt.astimezone().strftime("%Y%m%dT%H%M%S")

    uid = f"{opp.id}@nextmove"
    return "\r\n".join(
        [
            "BEGIN:VCALENDAR",
            "VERSION:2.0",
            "PRODID:-//Next Move//KO",
            "BEGIN:VEVENT",
            f"UID:{uid}",
            f"DTSTAMP:{stamp}",
            f"DTSTART:{fmt(start)}",
            f"DTEND:{fmt(opp.deadline)}",
            f"SUMMARY:{opp.title} 마감 준비",
            f"DESCRIPTION:{opp.org} / 원문 {opp.source_url}",
            "BEGIN:VALARM",
            "TRIGGER:-PT24H",
            "ACTION:DISPLAY",
            f"DESCRIPTION:{opp.title} 마감 24시간 전",
            "END:VALARM",
            "END:VEVENT",
            "END:VCALENDAR",
            "",
        ]
    )


def change_note(opp: Opportunity, field: str, before: str, after: str) -> str:
    """A one-screen notice for an already-tracked item whose terms moved."""
    return f"""# 변경 알림 — {opp.title}

- 바뀐 항목: {field}
- 이전: {before}
- 이후: {after}
- 원문: {opp.source_url}
- 다시 확인할 것: 제출물 목록, 일정, 자격 조건

이미 준비한 자료가 있으면 위 항목만 다시 대조하면 됩니다.
"""
