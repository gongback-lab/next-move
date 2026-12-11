from __future__ import annotations

import json
from pathlib import Path

import pytest
import yaml

from nextmove.engine import Runner
from nextmove.models import Event

ROOT = Path(__file__).resolve().parents[1]


def build(tmp_path: Path, profile_overrides: dict | None = None) -> Runner:
    tmp_path.mkdir(parents=True, exist_ok=True)
    profile = yaml.safe_load((ROOT / "data" / "profile.yaml").read_text(encoding="utf-8"))
    profile.update(profile_overrides or {})
    profile_path = tmp_path / "profile.yaml"
    profile_path.write_text(yaml.safe_dump(profile, allow_unicode=True), encoding="utf-8")
    return Runner(
        profile_path=profile_path,
        sources_dir=ROOT / "data" / "sources",
        ledger_path=tmp_path / "ledger.sqlite3",
        artifacts_dir=tmp_path / "outbox",
        trace_path=tmp_path / "trace.jsonl",
    )


def scenario(name: str) -> list[Event]:
    data = json.loads((ROOT / "scenarios" / name).read_text(encoding="utf-8"))
    return [Event.from_dict(e) for e in data["events"]]


def test_new_match_prepares_files_and_waits_for_approval(tmp_path: Path) -> None:
    runner = build(tmp_path)
    decision = runner.run(scenario("01_new_match.json")[0])

    assert decision.verdict == "act"
    assert decision.reason_code == "NEW_MATCH_PREPARED"
    assert decision.approval_required is True
    assert len(decision.artifacts) == 2
    for path in decision.artifacts:
        assert Path(path).exists()
    pending = runner.ledger.pending_approvals()
    assert len(pending) == 1 and pending[0]["status"] == "pending"


def test_same_notice_from_another_site_is_silent(tmp_path: Path) -> None:
    runner = build(tmp_path)
    first, second = scenario("02_duplicate_cross_source.json")
    runner.run(first)
    decision = runner.run(second)

    assert decision.verdict == "silent"
    assert decision.reason_code == "DUPLICATE_CROSS_SOURCE"
    assert runner.notice(decision, {second.id: second}) == ""


def test_student_only_notice_is_declined(tmp_path: Path) -> None:
    runner = build(tmp_path)
    decision = runner.run(scenario("03_ineligible_student_only.json")[0])

    assert decision.verdict == "decline"
    assert decision.reason_code == "INELIGIBLE_STUDENT"


def test_same_student_notice_is_a_match_for_a_student(tmp_path: Path) -> None:
    runner = build(tmp_path, {"student_status": "enrolled", "interests": ["AI", "해커톤"]})
    decision = runner.run(scenario("03_ineligible_student_only.json")[0])

    # It passes the eligibility gate now; it is deferred only because 20 hours does not fit
    # a 12-hour week, which is a different, and correct, reason to hold back.
    assert decision.verdict in ("act", "defer")
    assert decision.reason_code != "INELIGIBLE_STUDENT"


def test_deadline_moved_earlier_changes_the_plan(tmp_path: Path) -> None:
    runner = build(tmp_path)
    first, update = scenario("04_deadline_moved_earlier.json")
    runner.run(first)
    decision = runner.run(update)

    assert decision.verdict == "act"
    assert decision.reason_code == "DEADLINE_MOVED_EARLIER"
    assert decision.artifacts and "12-18" in Path(decision.artifacts[0]).read_text(encoding="utf-8")


def test_approval_submits_and_is_recorded(tmp_path: Path) -> None:
    runner = build(tmp_path)
    new, approval = scenario("05_approval_flow.json")
    runner.run(new)
    decision = runner.run(approval)

    assert decision.verdict == "act"
    assert decision.reason_code == "OUTWARD_ACTION_EXECUTED"
    assert runner.ledger.application_status("contest-ai-life-essay") == "submitted"


def test_rejection_is_remembered_and_not_asked_again(tmp_path: Path) -> None:
    runner = build(tmp_path)
    new, rejection = scenario("06_approval_rejected.json")
    runner.run(new)
    decision = runner.run(rejection)

    assert decision.verdict == "silent"
    assert decision.reason_code == "APPROVAL_REJECTED"
    assert runner.ledger.application_status("contest-ai-life-essay") == "rejected"
    assert runner.ledger.pending_approvals() == []


def test_out_of_scope_notice_is_silent(tmp_path: Path) -> None:
    runner = build(tmp_path)
    decision = runner.run(scenario("07_not_relevant.json")[0])

    assert decision.verdict == "silent"
    assert decision.reason_code == "NO_MATCH"


def test_notice_over_weekly_capacity_is_deferred(tmp_path: Path) -> None:
    runner = build(tmp_path)
    decision = runner.run(scenario("08_capacity_defer.json")[0])

    assert decision.verdict == "defer"
    assert decision.next_check is not None


def test_changing_one_interest_changes_the_verdict(tmp_path: Path) -> None:
    notice = scenario("01_new_match.json")[0]
    interested = build(tmp_path / "a")
    uninterested = build(tmp_path / "b", {"interests": ["요리", "사진"], "goals": ["자격증"]})

    assert interested.run(notice).verdict == "act"
    assert uninterested.run(notice).verdict == "silent"


def test_trace_holds_input_tools_and_decision(tmp_path: Path) -> None:
    runner = build(tmp_path)
    runner.run(scenario("01_new_match.json")[0])
    lines = [json.loads(l) for l in (tmp_path / "trace.jsonl").read_text(encoding="utf-8").splitlines()]

    kinds = [l["kind"] for l in lines]
    assert kinds[0] == "input" and kinds[-1] == "decision"
    tools_used = {l["tool"] for l in lines if l["kind"] == "tool"}
    assert {"read_source", "read_ledger", "write_artifact", "request_approval"} <= tools_used


def test_calendar_entry_is_valid_ics(tmp_path: Path) -> None:
    runner = build(tmp_path)
    decision = runner.run(scenario("01_new_match.json")[0])
    ics = next(Path(p) for p in decision.artifacts if p.endswith(".ics"))
    text = ics.read_text(encoding="utf-8")

    assert text.startswith("BEGIN:VCALENDAR") and text.rstrip().endswith("END:VCALENDAR")
    assert "BEGIN:VEVENT" in text and "TRIGGER:-PT24H" in text


@pytest.mark.parametrize(
    "event_type,expected",
    [
        ("calendar.changed", "CALENDAR_CHANGE_NOTED"),
        ("tick", "NOTHING_DUE"),
    ],
)
def test_quiet_events_stay_quiet(tmp_path: Path, event_type: str, expected: str) -> None:
    runner = build(tmp_path)
    event = Event.from_dict({"id": "x", "type": event_type, "at": "2026-12-11T10:00:00+09:00", "payload": {}})
    decision = runner.run(event)
    assert decision.verdict == "silent"
    assert decision.reason_code == expected
