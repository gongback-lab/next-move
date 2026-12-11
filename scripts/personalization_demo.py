"""One notice, three people, three different answers.

The judging brief asks that changing one of the user's goals, preferences or history changes
the behaviour in a sensible way. This script is that demonstration, and the output is meant to
be pasted into the manual.

    python scripts/personalization_demo.py
"""

from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from nextmove.engine import Runner  # noqa: E402
from nextmove.models import Event  # noqa: E402

PEOPLE = {
    "정민서 (AI 공모전을 노리는 사람)": {},
    "정민서, 관심사가 요리로 바뀐 경우": {"interests": ["요리", "사진"], "goals": ["자격증"]},
    "정민서, 이번 주에 쓸 수 있는 시간이 2시간뿐인 경우": {"weekly_hours": 2},
}


def main() -> int:
    base = yaml.safe_load((ROOT / "data" / "profile.yaml").read_text(encoding="utf-8"))
    notice = json.loads((ROOT / "scenarios" / "01_new_match.json").read_text(encoding="utf-8"))["events"][0]
    workdir = ROOT / "state" / "personalization"
    if workdir.exists():
        shutil.rmtree(workdir)

    for index, (label, overrides) in enumerate(PEOPLE.items()):
        person_dir = workdir / f"p{index}"
        person_dir.mkdir(parents=True)
        profile = {**base, **overrides}
        (person_dir / "profile.yaml").write_text(
            yaml.safe_dump(profile, allow_unicode=True), encoding="utf-8"
        )
        runner = Runner(
            profile_path=person_dir / "profile.yaml",
            sources_dir=ROOT / "data" / "sources",
            ledger_path=person_dir / "ledger.sqlite3",
            artifacts_dir=person_dir / "outbox",
            trace_path=person_dir / "trace.jsonl",
        )
        decision = runner.run(Event.from_dict(notice))
        print(f"{label}\n  -> {decision.verdict:<8} {decision.reason_code:<24} {decision.reason}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
