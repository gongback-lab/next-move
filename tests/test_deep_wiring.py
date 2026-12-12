"""Wiring test for the Deep Agents path.

This does not call a language model. It builds the real `create_deep_agent` graph from
deep_engine.build_agent with a stub chat model, which is enough to catch the failures that
actually happen when wiring is wrong: tools without an argument schema, a name collision,
or an interrupt configuration the graph rejects.

A real model run needs a provider credential and is documented in the README.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage
from langchain_core.outputs import ChatGeneration, ChatResult

from nextmove.cli import _runner
from nextmove.deep_engine import build_agent

ROOT = Path(__file__).resolve().parents[1]

BOUND: list[str] = []


class _StubModel(BaseChatModel):
    @property
    def _llm_type(self) -> str:
        return "stub"

    def _generate(self, messages, stop=None, run_manager=None, **kwargs):  # noqa: ANN001
        return ChatResult(generations=[ChatGeneration(message=AIMessage(content="확인했습니다."))])

    def bind_tools(self, tools, **kwargs):  # noqa: ANN001
        BOUND.clear()
        BOUND.extend(getattr(t, "name", type(t).__name__) for t in tools)
        return self


def test_deep_graph_builds_and_binds_our_tools() -> None:
    BOUND.clear()
    runner = _runner(ROOT)
    agent = build_agent(runner.tools, model=_StubModel())

    assert type(agent).__name__ == "CompiledStateGraph"
    # The graph binds tools when it runs, so a single invoke is what proves the wiring.
    agent.invoke({"messages": [{"role": "user", "content": "배선 확인용 호출"}]})
    assert BOUND, "the graph ran without binding any tool"
    for name in [
        "read_source",
        "read_profile",
        "read_ledger",
        "find_same_event",
        "read_past_decisions",
        "write_artifact",
        "request_approval",
        "write_decision",
    ]:
        assert name in BOUND, f"{name} was not bound to the graph's model"


def test_write_decision_tool_saves_json(tmp_path: Path) -> None:
    runner = _runner(ROOT)
    runner.tools.workspace = tmp_path
    result = runner.tools.write_decision(
        verdict="act",
        reason_code="NEW_MATCH_PREPARED",
        reason="관심 분야와 맞습니다.",
        evidence=["원문 확인"],
        artifacts=[],
    )
    assert result["saved"] is True
    saved = (tmp_path / "decision.json").read_text(encoding="utf-8")
    assert "NEW_MATCH_PREPARED" in saved


def test_write_decision_rejects_unknown_verdict(tmp_path: Path) -> None:
    runner = _runner(ROOT)
    runner.tools.workspace = tmp_path
    result = runner.tools.write_decision(
        verdict="maybe", reason_code="X", reason="", evidence=[], artifacts=[]
    )
    assert result["saved"] is False
    assert not (tmp_path / "decision.json").exists()
