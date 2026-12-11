"""Trace: every run leaves a file that shows input, evidence, tools and the outcome.

The brief asks to be able to follow what the agent did (LangSmith trace or equivalent).
This writer is the 'or equivalent': one JSONL line per step, in order, plus a readable
summary at the end of each event. When LANGCHAIN_TRACING_V2 / LANGSMITH_API_KEY are set,
deep_engine.py also sends the same run to LangSmith; nothing else changes.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .models import now


class Tracer:
    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def _write(self, record: dict[str, Any]) -> None:
        with self.path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(record, ensure_ascii=False) + "\n")

    def event(self, event: dict[str, Any]) -> None:
        self._write({"at": now().isoformat(), "kind": "input", "event": event})

    def tool(self, name: str, detail: dict[str, Any]) -> None:
        self._write({"at": now().isoformat(), "kind": "tool", "tool": name, "detail": detail})

    def decision(self, decision: dict[str, Any]) -> None:
        self._write({"at": now().isoformat(), "kind": "decision", "decision": decision})

    def note(self, message: str, **extra: Any) -> None:
        self._write({"at": now().isoformat(), "kind": "note", "message": message, **extra})
