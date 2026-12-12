"""The Deep Agents runtime.

The graph is the part of this project that decides *what the change means*: it reads the
source document with a tool, compares it with the ledger, and writes the artifact in the
person's own voice. The deterministic gates in policy.py then check the result, because a
notice sent when nothing changed costs the person more than a missed one.

Run:
    NEXTMOVE_MODEL=anthropic:claude-sonnet-4-5 python -m nextmove.cli deep scenarios/01_new_match.json

Without a model credential this module raises DeepEngineUnavailable instead of pretending to
have run. The offline engine (engine.py) is the reproducible path and uses the same tools.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from .models import Decision, Event, Opportunity
from .policy import Policy
from .tools import ToolBox

SYSTEM_PROMPT = """당신은 한 사람의 개인 비서 '다음수'입니다.

역할: 새 공고나 변경 사항이 들어왔을 때, 그 사람에게 지금 할 일이 생기는지 판단하고,
생기면 바로 쓸 수 있는 결과물을 만들어 둡니다. 할 일이 없으면 아무 말도 하지 않습니다.

반드시 지킬 것:
1. read_source로 원문을 먼저 읽고, 마감·자격·제출물을 원문 기준으로 확인합니다.
2. read_ledger와 find_same_event로 이미 본 공고인지, 이미 신청했는지 확인합니다.
3. 판단 순서: 중복 → 이미 신청 → 마감 지남 → 자격 미달 → 관심 밖 → 여력 부족 → 실행.
4. 외부로 나가는 행동(접수·메일·게시)은 반드시 request_approval로 승인을 받습니다.
   승인 없이 접수했다고 말하지 않습니다.
5. 결과물은 write_artifact로, 최종 판단은 write_decision으로 파일에 남깁니다.
   사람이 바로 열어 쓸 수 있어야 합니다.
6. 판단은 아래 형식으로 write_decision에 넣습니다.

{"verdict": "act|silent|decline|defer",
 "reason_code": "짧은_영문_코드",
 "reason": "한국어 한두 문장",
 "evidence": ["원문에서 확인한 근거"],
 "artifacts": ["만든 파일 경로"]}

숫자·마감·자격을 지어내지 않습니다. 확인하지 못한 것은 확인하지 못했다고 씁니다.
"""


class DeepEngineUnavailable(RuntimeError):
    pass


def _model_from_env() -> str:
    model = os.environ.get("NEXTMOVE_MODEL")
    if not model:
        raise DeepEngineUnavailable(
            "NEXTMOVE_MODEL is not set. Set it to a provider:model string "
            "(for example anthropic:claude-sonnet-4-5 or openai:gpt-4.1) and provide that "
            "provider's API key. The offline engine needs no credential."
        )
    return model


def build_agent(tools: ToolBox, *, model: str | None = None) -> Any:
    from deepagents import create_deep_agent

    agent = create_deep_agent(
        model=model or _model_from_env(),
        tools=tools.as_langchain_tools(),
        system_prompt=SYSTEM_PROMPT,
        interrupt_on={"request_approval": True},
        name="next-move",
    )
    return agent


def run_deep(
    *,
    event: Event,
    tools: ToolBox,
    policy: Policy,
    workspace: str | Path,
    model: str | None = None,
) -> Decision:
    """Let the graph decide, then let the gates check it.

    The model's decision is accepted only when it does not contradict a gate. When it does,
    the gate's decision is kept and the disagreement is recorded in the evidence, so the
    person sees the stricter answer and the reviewer sees both.
    """
    workspace = Path(workspace)
    workspace.mkdir(parents=True, exist_ok=True)
    # write_decision writes into the run workspace, so the gate can read the model's own file.
    tools.workspace = workspace
    agent = build_agent(tools, model=model)
    prompt = (
        "다음 이벤트를 처리하세요.\n\n"
        + json.dumps(event.__dict__, ensure_ascii=False, default=str, indent=2)
    )
    result = agent.invoke({"messages": [{"role": "user", "content": prompt}]})

    decision_file = workspace / "decision.json"
    if not decision_file.exists():
        raise DeepEngineUnavailable("the graph finished without writing decision.json")
    drafted = json.loads(decision_file.read_text(encoding="utf-8"))

    gate = policy.evaluate(event)
    proposed = Decision(
        event_id=event.id,
        opportunity_id=(event.payload.get("opportunity") or {}).get("id"),
        verdict=drafted.get("verdict", "silent"),
        reason_code=drafted.get("reason_code", "MODEL_DECISION"),
        reason=drafted.get("reason", ""),
        evidence=list(drafted.get("evidence") or []),
        artifacts=[str(a) for a in drafted.get("artifacts") or []],
        approval_required=drafted.get("verdict") == "act",
    )
    if _contradicts(gate, proposed):
        gate.evidence.append(f"모델 판단({proposed.verdict}/{proposed.reason_code})과 규칙이 달라 규칙을 따랐습니다.")
        gate.steps.append({"tool": "gate_override", "args": {}, "result": proposed.to_dict()})
        return gate
    return proposed


def _contradicts(gate: Decision, proposed: Decision) -> bool:
    permissive = {"act", "defer"}
    restrictive = {"silent", "decline"}
    if gate.verdict in restrictive and proposed.verdict in permissive:
        return True
    if gate.verdict == "act" and proposed.verdict == "silent" and gate.reason_code in {
        "DEADLINE_MOVED_EARLIER",
        "REQUIREMENTS_CHANGED",
    }:
        # Missing a moved deadline is the expensive mistake; keep the gate's warning.
        return True
    return False


def event_opportunity(event: Event) -> Opportunity | None:
    data = event.payload.get("opportunity")
    return Opportunity.from_dict(data) if data else None
