"""Produce the five execution records that go with the submission.

Each record is one realistic event, the tools it called, the decision and the files it left.
They are written to runs/<scenario>/ and committed, so a judge can read the behaviour without
running anything, then reproduce it with `nextmove replay --all`.

    python scripts/reference_run.py
"""

from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from nextmove.engine import Runner, default_paths  # noqa: E402
from nextmove.models import Event  # noqa: E402

CASES = [
    ("01_new_match.json", "새 공고가 맞으면 초안과 일정을 준비하고, 접수는 승인 대기로 둔다"),
    ("02_duplicate_cross_source.json", "같은 공고가 다른 사이트에서 또 들어오면 조용히 넘긴다"),
    ("03_ineligible_student_only.json", "자격이 맞지 않으면 추천하지 않는다"),
    ("04_deadline_moved_earlier.json", "마감이 앞당겨지면 일정을 다시 잡는다"),
    ("06_approval_rejected.json", "승인하지 않은 건은 보내지 않고, 다시 묻지 않는다"),
]


def main() -> int:
    out_root = ROOT / "runs"
    state_root = ROOT / "state" / "reference"
    for path in (out_root, state_root):
        if path.exists():
            shutil.rmtree(path)
    out_root.mkdir(parents=True)

    index = []
    for scenario_name, why in CASES:
        data = json.loads((ROOT / "scenarios" / scenario_name).read_text(encoding="utf-8"))
        events = {e["id"]: Event.from_dict(e) for e in data["events"]}
        name = Path(scenario_name).stem
        paths = default_paths(ROOT)
        state = state_root / name
        runner = Runner(
            profile_path=paths["profile_path"],
            sources_dir=paths["sources_dir"],
            ledger_path=state / "ledger.sqlite3",
            artifacts_dir=state / "outbox",
            trace_path=state / "trace.jsonl",
        )
        decisions = [runner.run(e) for e in events.values()]

        case_dir = out_root / name
        case_dir.mkdir()
        (case_dir / "input.json").write_text(
            json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        (case_dir / "decisions.json").write_text(
            json.dumps([d.to_dict() for d in decisions], ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        shutil.copy(state / "trace.jsonl", case_dir / "trace.jsonl")
        if (state / "outbox").exists():
            shutil.copytree(state / "outbox", case_dir / "outbox")

        lines = [f"# {name}", "", f"확인하려는 장면: {why}", ""]
        for decision in decisions:
            lines.append(f"- 판단: **{decision.verdict}** / `{decision.reason_code}`")
            lines.append(f"  - 이유: {decision.reason}")
            for item in decision.evidence:
                lines.append(f"  - 근거: {item}")
            if decision.artifacts:
                lines.append("  - 만든 파일: " + ", ".join(Path(a).name for a in decision.artifacts))
            if decision.approval_required:
                lines.append("  - 승인 대기: 접수는 사람의 승인 전에는 나가지 않음")
            lines.append(f"  - 도구 호출: {len(decision.steps)}회")
        (case_dir / "README.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
        index.append((name, why, decisions[-1].verdict, decisions[-1].reason_code))

    summary = ["# 핵심 실행 기록 5건", "", "| 기록 | 장면 | 마지막 판단 | 코드 |", "| --- | --- | --- | --- |"]
    summary += [f"| [{n}]({n}/README.md) | {w} | {v} | `{c}` |" for n, w, v, c in index]
    (out_root / "README.md").write_text("\n".join(summary) + "\n", encoding="utf-8")
    print("\n".join(summary))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
