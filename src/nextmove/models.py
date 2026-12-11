"""Domain objects.

Everything the agent sees or produces is one of these. They are deliberately small:
a judge should be able to read this file and know exactly what the agent can know.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field, asdict
from datetime import date, datetime, timedelta, timezone
from typing import Any, Literal

KST = timezone(timedelta(hours=9))


def now() -> datetime:
    return datetime.now(tz=KST)


def parse_dt(value: str) -> datetime:
    """Parse an ISO datetime or date. Naive values are read as KST (the person's zone)."""
    text = value.strip().replace("Z", "+00:00")
    if len(text) == 10:  # date only -> end of that day in KST
        d = date.fromisoformat(text)
        return datetime(d.year, d.month, d.day, 23, 59, tzinfo=KST)
    dt = datetime.fromisoformat(text)
    return dt if dt.tzinfo else dt.replace(tzinfo=KST)


@dataclass(frozen=True)
class Eligibility:
    min_age: int | None = None
    max_age: int | None = None
    student_only: bool = False
    regions: list[str] = field(default_factory=list)  # empty = no regional limit
    team_size: tuple[int, int] = (1, 6)

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None) -> "Eligibility":
        data = data or {}
        team = data.get("team_size") or [1, 6]
        return cls(
            min_age=data.get("min_age"),
            max_age=data.get("max_age"),
            student_only=bool(data.get("student_only", False)),
            regions=list(data.get("regions") or []),
            team_size=(int(team[0]), int(team[1])),
        )

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["team_size"] = list(self.team_size)
        return d


@dataclass
class Opportunity:
    """One announcement, as read from one source."""

    id: str
    source: str
    source_url: str
    title: str
    org: str
    kind: Literal["contest", "hackathon", "campaign", "survey", "other"]
    deadline: datetime
    opened_at: datetime
    eligibility: Eligibility
    requirements: list[str] = field(default_factory=list)
    prize: str = ""
    effort_hours: float | None = None
    team_allowed: bool = True
    body: str = ""
    fetched_at: datetime = field(default_factory=now)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Opportunity":
        return cls(
            id=data["id"],
            source=data["source"],
            source_url=data.get("source_url", ""),
            title=data["title"],
            org=data.get("org", ""),
            kind=data.get("kind", "other"),
            deadline=parse_dt(data["deadline"]),
            opened_at=parse_dt(data["opened_at"]),
            eligibility=Eligibility.from_dict(data.get("eligibility")),
            requirements=list(data.get("requirements") or []),
            prize=data.get("prize", ""),
            effort_hours=data.get("effort_hours"),
            team_allowed=bool(data.get("team_allowed", True)),
            body=data.get("body", ""),
            fetched_at=parse_dt(data["fetched_at"]) if data.get("fetched_at") else now(),
        )

    def kind_label(self) -> str:
        return {
            "contest": "공모전",
            "hackathon": "해커톤",
            "campaign": "체험단",
            "survey": "설문",
            "other": "모집",
        }.get(self.kind, "모집")

    def fingerprint(self) -> str:
        """Same event announced by two platforms has the same fingerprint."""
        basis = "|".join(
            [
                _norm(self.org),
                _norm(self.title),
                self.deadline.date().isoformat(),
            ]
        )
        return hashlib.sha256(basis.encode("utf-8")).hexdigest()[:16]

    def version(self) -> str:
        """Changes whenever anything the person cares about changes."""
        basis = json.dumps(
            {
                "deadline": self.deadline.isoformat(),
                "requirements": self.requirements,
                "eligibility": self.eligibility.to_dict(),
                "prize": self.prize,
            },
            ensure_ascii=False,
            sort_keys=True,
        )
        return hashlib.sha256(basis.encode("utf-8")).hexdigest()[:16]


def _norm(text: str) -> str:
    return "".join(ch for ch in text.lower() if ch.isalnum())


@dataclass
class Profile:
    """The one person this agent works for."""

    name: str
    birth_date: date
    student_status: Literal["none", "enrolled", "graduated"]
    region: str
    goals: list[str]
    interests: list[str]
    avoid: list[str]
    weekly_hours: float
    quiet_days_before_deadline: int = 0
    max_open_items: int = 12

    @property
    def age(self) -> int:
        today = now().date()
        years = today.year - self.birth_date.year
        if (today.month, today.day) < (self.birth_date.month, self.birth_date.day):
            years -= 1
        return years

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Profile":
        return cls(
            name=data["name"],
            birth_date=date.fromisoformat(str(data["birth_date"])),
            student_status=data.get("student_status", "none"),
            region=data.get("region", ""),
            goals=list(data.get("goals") or []),
            interests=list(data.get("interests") or []),
            avoid=list(data.get("avoid") or []),
            weekly_hours=float(data.get("weekly_hours", 10)),
            quiet_days_before_deadline=int(data.get("quiet_days_before_deadline", 0)),
            max_open_items=int(data.get("max_open_items", 12)),
        )


@dataclass
class Event:
    """One thing that happened in the world, handed to the agent."""

    id: str
    type: Literal[
        "opportunity.new",
        "opportunity.updated",
        "mail.received",
        "calendar.changed",
        "approval.result",
        "tick",
    ]
    at: datetime
    payload: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Event":
        return cls(
            id=data["id"],
            type=data["type"],
            at=parse_dt(data["at"]),
            payload=data.get("payload") or {},
        )


Verdict = Literal["act", "silent", "decline", "defer", "hold"]


@dataclass
class Decision:
    """What the agent decided, why, and what it left behind."""

    event_id: str
    opportunity_id: str | None
    verdict: Verdict
    reason_code: str
    reason: str
    evidence: list[str] = field(default_factory=list)
    steps: list[dict[str, Any]] = field(default_factory=list)
    artifacts: list[str] = field(default_factory=list)
    approval_required: bool = False
    pending_action: dict[str, Any] | None = None
    next_check: datetime | None = None
    decided_at: datetime = field(default_factory=now)

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["decided_at"] = self.decided_at.isoformat()
        d["next_check"] = self.next_check.isoformat() if self.next_check else None
        return d

    def speaks(self) -> bool:
        """A silent or declined item must not produce a notification."""
        return self.verdict in ("act", "hold", "defer")
