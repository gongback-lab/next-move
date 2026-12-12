"""Local demo server for the 3-minute demo video.

It serves one page and two endpoints. `POST /api/run` actually runs the offline engine
(the same Runner the tests use) in a throwaway state directory and returns the tool calls,
the decision, the notice and the artifacts it produced. Nothing is pre-recorded: the page
shows what the engine returned for that click.

Run:
    PYTHONPATH=src python demo/server.py 8765
"""

from __future__ import annotations

import json
import shutil
import sys
import tempfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from nextmove.engine import Runner, default_paths  # noqa: E402
from nextmove.models import Event  # noqa: E402

SCENES = [
    ("01_new_match", "새 공고 · 맞는 공고", "관심 분야에 맞고 아직 신청 전 → 초안과 일정을 만들고 접수는 승인 대기"),
    ("02_duplicate_cross_source", "중복 · 다른 사이트", "같은 공고가 다른 사이트에서 또 도착 → 아무 말도 하지 않음"),
    ("06_approval_rejected", "승인 거절", "사람이 접수를 거절 → 보내지 않고, 다시 묻지 않음"),
    ("03_ineligible_student_only", "자격 미달", "재학생 전용 공고 → 추천하지 않고 이유만 남김"),
]

HTML = (ROOT / "demo" / "index.html").read_text(encoding="utf-8")


def _runner_for(workdir: Path) -> Runner:
    paths = default_paths(ROOT)
    return Runner(
        profile_path=paths["profile_path"],
        sources_dir=paths["sources_dir"],
        ledger_path=workdir / "ledger.sqlite3",
        artifacts_dir=workdir / "outbox",
        trace_path=workdir / "trace.jsonl",
    )


def run_scene(name: str) -> dict:
    scenario_path = ROOT / "scenarios" / f"{name}.json"
    data = json.loads(scenario_path.read_text(encoding="utf-8"))
    workdir = Path(tempfile.mkdtemp(prefix="nextmove-demo-"))
    try:
        runner = _runner_for(workdir)
        events = [Event.from_dict(e) for e in data["events"]]
        results = []
        for event in events:
            decision = runner.run(event)
            artifacts = []
            for path in decision.artifacts:
                p = Path(path)
                if p.exists():
                    artifacts.append(
                        {
                            "name": p.name,
                            "text": p.read_text(encoding="utf-8")[:4000],
                        }
                    )
            results.append(
                {
                    "event": {"id": event.id, "type": event.type},
                    "steps": runner.tools.steps,
                    "decision": decision.to_dict(),
                    "notice": runner.notice(decision, {e.id: e for e in events}),
                    "artifacts": artifacts,
                }
            )
        return {"scene": name, "title": data.get("title", ""), "results": results}
    finally:
        shutil.rmtree(workdir, ignore_errors=True)


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args) -> None:  # keep the console quiet
        pass

    def _send(self, code: int, body: bytes, ctype: str) -> None:
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:
        url = urlparse(self.path)
        if url.path in ("/", "/index.html"):
            self._send(200, HTML.encode("utf-8"), "text/html; charset=utf-8")
            return
        if url.path == "/api/scenes":
            self._send(
                200,
                json.dumps([{"id": s, "title": t, "why": w} for s, t, w in SCENES], ensure_ascii=False).encode(),
                "application/json; charset=utf-8",
            )
            return
        self._send(404, b"not found", "text/plain; charset=utf-8")

    def do_POST(self) -> None:
        url = urlparse(self.path)
        if url.path != "/api/run":
            self._send(404, b"not found", "text/plain; charset=utf-8")
            return
        qs = parse_qs(url.query)
        name = (qs.get("scene") or ["01_new_match"])[0]
        if not (ROOT / "scenarios" / f"{name}.json").exists():
            self._send(400, json.dumps({"error": "unknown scene"}).encode(), "application/json")
            return
        payload = json.dumps(run_scene(name), ensure_ascii=False).encode()
        self._send(200, payload, "application/json; charset=utf-8")


def main() -> int:
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8765
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    print(f"serving on http://127.0.0.1:{port}")
    server.serve_forever()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
