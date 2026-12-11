"""The ledger: what the agent has seen, applied to, declined and left pending.

Everything the agent remembers about its own past lives here, in one SQLite file.
That is what lets it stay quiet: 'I already handled this' must be a lookup, not a hunch.
"""

from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator

from .models import Decision, Opportunity

SCHEMA = """
CREATE TABLE IF NOT EXISTS opportunities (
    id TEXT PRIMARY KEY,
    source TEXT NOT NULL,
    fingerprint TEXT NOT NULL,
    title TEXT NOT NULL,
    deadline TEXT NOT NULL,
    version TEXT NOT NULL,
    first_seen TEXT NOT NULL,
    last_seen TEXT NOT NULL,
    raw TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_opp_fingerprint ON opportunities(fingerprint);

CREATE TABLE IF NOT EXISTS applications (
    opportunity_id TEXT PRIMARY KEY,
    status TEXT NOT NULL,          -- submitted | approved | rejected | withdrawn
    updated_at TEXT NOT NULL,
    note TEXT
);

CREATE TABLE IF NOT EXISTS decisions (
    event_id TEXT PRIMARY KEY,
    opportunity_id TEXT,
    verdict TEXT NOT NULL,
    reason_code TEXT NOT NULL,
    decided_at TEXT NOT NULL,
    payload TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS approvals (
    id TEXT PRIMARY KEY,
    opportunity_id TEXT NOT NULL,
    action TEXT NOT NULL,
    payload TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending',  -- pending | approved | rejected | expired
    created_at TEXT NOT NULL,
    resolved_at TEXT
);
"""


class Ledger:
    def __init__(self, path: str | Path = "ledger.sqlite3") -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as conn:
            conn.executescript(SCHEMA)

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self.path)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        finally:
            conn.close()

    # ---------------------------------------------------------------- opportunities
    def seen(self, opportunity_id: str) -> bool:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT 1 FROM opportunities WHERE id = ?", (opportunity_id,)
            ).fetchone()
        return row is not None

    def last_version(self, opportunity_id: str) -> str | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT version FROM opportunities WHERE id = ?", (opportunity_id,)
            ).fetchone()
        return row["version"] if row else None

    def find_by_fingerprint(self, fingerprint: str) -> list[sqlite3.Row]:
        with self._connect() as conn:
            return conn.execute(
                "SELECT * FROM opportunities WHERE fingerprint = ?", (fingerprint,)
            ).fetchall()

    def record_opportunity(self, opp: Opportunity) -> None:
        with self._connect() as conn:
            existing = conn.execute(
                "SELECT first_seen FROM opportunities WHERE id = ?", (opp.id,)
            ).fetchone()
            first_seen = existing["first_seen"] if existing else opp.fetched_at.isoformat()
            conn.execute(
                """
                INSERT INTO opportunities (id, source, fingerprint, title, deadline, version, first_seen, last_seen, raw)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    fingerprint = excluded.fingerprint,
                    title = excluded.title,
                    deadline = excluded.deadline,
                    version = excluded.version,
                    last_seen = excluded.last_seen,
                    raw = excluded.raw
                """,
                (
                    opp.id,
                    opp.source,
                    opp.fingerprint(),
                    opp.title,
                    opp.deadline.isoformat(),
                    opp.version(),
                    first_seen,
                    opp.fetched_at.isoformat(),
                    json.dumps(opp.__dict__, ensure_ascii=False, default=str),
                ),
            )

    # ---------------------------------------------------------------- applications
    def application_status(self, opportunity_id: str) -> str | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT status FROM applications WHERE opportunity_id = ?",
                (opportunity_id,),
            ).fetchone()
        return row["status"] if row else None

    def open_application_count(self) -> int:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT COUNT(*) AS n FROM applications WHERE status IN ('submitted','approved')"
            ).fetchone()
        return int(row["n"])

    def set_application(self, opportunity_id: str, status: str, note: str = "") -> None:
        from .models import now as _now

        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO applications (opportunity_id, status, updated_at, note)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(opportunity_id) DO UPDATE SET status = excluded.status,
                    updated_at = excluded.updated_at, note = excluded.note
                """,
                (opportunity_id, status, _now().isoformat(), note),
            )

    # ------------------------------------------------------------------ decisions
    def already_decided(self, event_id: str) -> bool:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT 1 FROM decisions WHERE event_id = ?", (event_id,)
            ).fetchone()
        return row is not None

    def record_decision(self, decision: Decision) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO decisions (event_id, opportunity_id, verdict, reason_code, decided_at, payload)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    decision.event_id,
                    decision.opportunity_id,
                    decision.verdict,
                    decision.reason_code,
                    decision.decided_at.isoformat(),
                    json.dumps(decision.to_dict(), ensure_ascii=False),
                ),
            )

    def decisions(self) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT payload FROM decisions ORDER BY decided_at"
            ).fetchall()
        return [json.loads(r["payload"]) for r in rows]

    # ------------------------------------------------------------------- approvals
    def create_approval(
        self, approval_id: str, opportunity_id: str, action: str, payload: dict[str, Any]
    ) -> None:
        from .models import now as _now

        with self._connect() as conn:
            conn.execute(
                """
                INSERT OR IGNORE INTO approvals (id, opportunity_id, action, payload, status, created_at)
                VALUES (?, ?, ?, ?, 'pending', ?)
                """,
                (
                    approval_id,
                    opportunity_id,
                    action,
                    json.dumps(payload, ensure_ascii=False),
                    _now().isoformat(),
                ),
            )

    def approval(self, approval_id: str) -> sqlite3.Row | None:
        with self._connect() as conn:
            return conn.execute(
                "SELECT * FROM approvals WHERE id = ?", (approval_id,)
            ).fetchone()

    def resolve_approval(self, approval_id: str, status: str) -> None:
        from .models import now as _now

        with self._connect() as conn:
            conn.execute(
                "UPDATE approvals SET status = ?, resolved_at = ? WHERE id = ?",
                (status, _now().isoformat(), approval_id),
            )

    def pending_approvals(self) -> list[sqlite3.Row]:
        with self._connect() as conn:
            return conn.execute(
                "SELECT * FROM approvals WHERE status = 'pending' ORDER BY created_at"
            ).fetchall()
